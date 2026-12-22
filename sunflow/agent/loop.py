"""本地 tool-use Agent loop：模型选工具，工具在本地执行，结果带溯源。

与 skills 引擎的分工：
  - skills 引擎的 _TIMEOUT_S = 8s 是「单轮模型解释」预算，保持不动
  - Agent loop 单独用 SUNFLOW_AGENT_TIMEOUT（默认 30s）总预算 + 轮次上限，
    否则多轮工具调用必然被 8s 卡死降级

降级路径（无 key / 异常 / 超时 / 轮次耗尽）一律返回确定性文本，
不烧 token、可复现，且不谎称模型做过工具调用。
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any

from sunflow.llm.client import build_llm, llm_config
from sunflow.ontology.enums import Role

from . import tools
from .trace import AgentTrace

DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_TURNS = 6

SYSTEM_PROMPT = """你是 SunFlow CRM 的角色助理，服务对象是正在办理 SOP 任务的经办人。

铁律：
1. 只能依据工具返回的事实回答。绝不凭空编造客户名、金额、容量、日期、结论。
2. 字段预填值只能来自 skill_invoke 工具的返回；它带回 audit_id 与 source_ref，回答时要引用。
3. 你没有确认节点、提交任务、审批、派单、签署的权限，也不要建议系统已自动完成这些动作。
   人工确认（interrupt / confirm）只能由人执行。
4. 遇到「有没有依据 / 为什么这么填」这类问题，先用 list_source_cards、get_skill_catalog、
   get_form_fields、get_audit 查证，再回答。
5. 需要产出表单预填时，先 get_skill_catalog 选对 Skill，再 get_form_fields 核对字段白名单，
   最后调 skill_invoke。若返回 unresolved 或 rejected，如实说明。
6. 用简洁中文作答，不超过 5 句；涉及数值时务必带上它来自哪份资料或哪个 audit_id。
7. 要执行动作就直接发起 tool_calls，不要在正文里写「接下来我将调用…」然后结束回复。
   最终答复必须建立在已经执行过的工具结果之上。

当前角色：{role_name}（{role}）
可用能力标签：{caps}
当前项目：{project_id}；当前子任务：{task_key}
"""


# 真实模型偶尔会「承诺式收尾」：正文里写"接下来我将调用 X"却不带 tool_calls。
# 此时不能当作最终答复，应让模型把计划真正执行完，否则用户看到的是没干活的回答。
_PLAN_MARKERS = ("接下来", "下面", "我将", "我会", "随后", "接着", "准备", "现在来", "下一步")
_ACTION_MARKERS = ("调用", "执行", "预填", "查询", "使用 S", "使用S", "获取", "查看")


def _looks_like_plan_only(text: str) -> bool:
    t = (text or "").strip()
    if not t or len(t) > 400:
        return False
    return any(m in t for m in _PLAN_MARKERS) and any(a in t for a in _ACTION_MARKERS)


_UNSOURCED_NUM = re.compile(
    r"\d+(?:\.\d+)?\s*(?:MW|kW|%|k€|万元|万|元|个|条|天|项|次)|\b(?:AUD|AGT|CT|LD|O|P)-?\d{4,}",
    re.IGNORECASE)


def _looks_like_unsourced_numbers(text: str) -> bool:
    """回答里出现具体数值/编号，但本轮之前没有任何工具调用 → 幻觉风险。"""
    return bool(_UNSOURCED_NUM.search(text or ""))


def _degraded_answer(trace: AgentTrace, reason: str) -> str:
    bits = [f"[确定性降级] {reason}。"]
    if trace.steps:
        names = [s["name"] for s in trace.steps if s["type"] == "tool" and s.get("name")]
        if names:
            bits.append("已执行的工具：" + "、".join(names) + "。")
    bits.append("可先用 /api/agent/tools 与 /api/skills/prefill 做确定性验证。")
    return "".join(bits)


def run(message: str, role: str = "ism", project_id: str = "demo",
        task_key: str = "", llm: Any = None, messages: list[dict[str, Any]] | None = None,
        max_turns: int | None = None, timeout: float | None = None,
        agent: str | None = None, system: str | None = None) -> dict[str, Any]:
    """跑一轮 Agent loop。llm 可注入假通道用于可复现测试。"""
    t0 = time.time()
    cfg = llm_config()
    caps = tools.role_caps(role)
    trace = AgentTrace(caps["role"], project_id, task_key, message,
                       cfg["model"], cfg["provider"])
    schemas = tools.tools_for(role, agent)
    turns_cap = int(max_turns or os.environ.get("SUNFLOW_AGENT_MAX_TURNS", DEFAULT_MAX_TURNS))
    budget = float(timeout or os.environ.get("SUNFLOW_AGENT_TIMEOUT", DEFAULT_TIMEOUT))
    client = llm if llm is not None else build_llm()

    sys = (system or SYSTEM_PROMPT).format(
        role_name=caps["display_name"], role=caps["role"],
        caps="、".join(caps["caps"]), project_id=project_id,
        task_key=task_key or "（未指定）")
    convo: list[dict[str, Any]] = [{"role": "system", "content": sys}]
    if messages:
        convo += [m for m in messages if m.get("role") in ("user", "assistant")]
    convo.append({"role": "user", "content": message})

    answer = ""
    channel = "mock"
    degraded = True
    error: str | None = None
    turns = 0

    try:
        for turn in range(1, turns_cap + 1):
            if time.time() - t0 > budget:
                error = f"总耗时超过 {budget:g}s 预算"
                break
            out = client.chat(convo, tools=schemas)
            turns = turn
            trace.model_step(turn, convo, out)
            if out.get("mock"):
                error = "模型通道未配置（MockLLM）"
                break
            calls = out.get("tool_calls") or []
            content = out.get("content") or ""
            if not calls:
                # 计划式收尾不算答复：追问一轮，逼模型把 tool_calls 真正发出来。
                # 仍受轮次上限与总预算约束，不会无限循环。
                if turn < turns_cap and _looks_like_plan_only(content):
                    convo.append({"role": "assistant", "content": content})
                    convo.append({"role": "user", "content":
                                  "请立即用 tool_calls 执行上述计划，不要再用文字复述计划；"
                                  "完成后基于工具返回的真实结果给出最终答复。"})
                    continue
                # 工作 Agent：一次工具都没调就报具体数字/编号 → 逼它先查再答
                has_tool = any(s["type"] == "tool" for s in trace.steps)
                if (agent == "work" and not has_tool and turn < turns_cap
                        and _looks_like_unsourced_numbers(content)):
                    convo.append({"role": "assistant", "content": content})
                    convo.append({"role": "user", "content":
                                  "你没有调用任何查询工具就给出了具体数字或编号，违反「只依据真实数据回答」的铁律。"
                                  "请立即发起 tool_calls 查询真实数据，再基于工具返回结果作答；"
                                  "若查不到相关数据，就明确说没有数据，不要编造。"})
                    continue
                answer = content.strip()
                channel = "model"
                degraded = False
                break
            # 回填 assistant（含 tool_calls），再逐个执行工具
            convo.append({
                "role": "assistant", "content": content,
                "tool_calls": [{"id": c.get("id") or f"call_{turn}_{i}",
                                "type": "function",
                                "function": {"name": c.get("name", ""),
                                             "arguments": c.get("arguments") or "{}"}}
                               for i, c in enumerate(calls)],
            })
            for c in calls:
                if time.time() - t0 > budget:
                    error = f"总耗时超过 {budget:g}s 预算"
                    break
                result = tools.execute(c.get("name", ""), c.get("arguments") or "{}",
                                      caps["role"], agent)
                trace.tool_step(turn, c, result if isinstance(result, dict) else {"result": result})
                convo.append({"role": "tool",
                              "tool_call_id": c.get("id") or f"call_{turn}_0",
                              "content": json.dumps(result, ensure_ascii=False, default=str)[:12000]})
            if error:
                break
        else:
            error = f"达到轮次上限 {turns_cap}"
    except Exception as e:  # noqa: BLE001
        error = f"Agent loop 异常：{e}"

    if not answer:
        answer = _degraded_answer(trace, error or "未完成模型回复")
        channel = "degraded"
        degraded = True
    trace.finish(answer, channel, degraded, error)
    elapsed = round((time.time() - t0) * 1000, 1)
    run_id = trace.record(elapsed, turns)

    return {
        "ok": not degraded,
        "answer": answer,
        "channel": channel,
        "degraded": degraded,
        "error": error,
        "turns": turns,
        "max_turns": turns_cap,
        "timeout_s": budget,
        "role": caps["role"],
        "agent": agent or "all",
        "tools_available": [t["function"]["name"] for t in schemas],
        "tool_calls": [s["name"] for s in trace.steps
                       if s["type"] == "tool" and s.get("name")],
        "source_refs": trace.source_refs(),
        "audit_ids": trace.audit_ids(),
        "audit_id": run_id,
        "elapsed_ms": elapsed,
        "config": cfg,
    }


def status() -> dict[str, Any]:
    cfg = llm_config()
    return {
        "engine": "sunflow.agent.tool-loop",
        "version": "0.1",
        "config": cfg,
        "max_turns": int(os.environ.get("SUNFLOW_AGENT_MAX_TURNS", DEFAULT_MAX_TURNS)),
        "timeout_s": float(os.environ.get("SUNFLOW_AGENT_TIMEOUT", DEFAULT_TIMEOUT)),
        "tools_registered": len(tools.TOOL_SCHEMAS),
        "agents": {
            "sop": {"purpose": "SOP 任务表单字段预填 + 溯源解释",
                    "tools": [t["function"]["name"] for t in tools.tools_for("ism", "sop")]},
            "work": {"purpose": "非 SOP 工作对话（问 CRM AI）",
                     "tools": [t["function"]["name"] for t in tools.tools_for("ism", "work")]},
        },
        "roles": {r.value.lower(): tools.role_caps(r.value)["tools"] for r in Role},
        "boundaries": ["模型不直接写字段", "字段只经 crm.skill.invoke 产出",
                       "不暴露 confirm/task_done/approve", "每轮记入审计",
                       "超时/无 key 降级确定性文本"],
    }
