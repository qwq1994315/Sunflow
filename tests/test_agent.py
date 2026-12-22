"""Agent 能力回归测试（零 token、完全可复现）。

覆盖 L0 通道配置 + L1 tool loop：
  配置默认指向百炼 → Mock 降级不谎称工具 → 权限过滤 → 协议调用带溯源
  → 多轮 loop → 轮次上限/异常降级 → 每轮记入审计
"""
from __future__ import annotations

import os
import sys

from sunflow.agent import execute, loop, role_caps, run, status, tools_for
from sunflow.llm.client import BAILIAN_BASE_URL, DEFAULT_MODEL, MockLLM, llm_config
from sunflow.skills import engine


class FakeLLM:
    """可复现的假通道：catalog → skill_invoke → 文本答案。"""

    def __init__(self, fail_tool: bool = False, endless: bool = False) -> None:
        self.n = 0
        self.fail_tool = fail_tool
        self.endless = endless

    def chat(self, messages, tools=None):
        self.n += 1
        if self.endless:
            return {"role": "assistant", "content": "", "model": "fake", "mock": False,
                    "tool_calls": [{"id": f"c{self.n}", "name": "get_sop_meta",
                                    "arguments": "{}"}]}
        if self.n == 1:
            name = "no_such_tool" if self.fail_tool else "get_skill_catalog"
            return {"role": "assistant", "content": "", "model": "fake", "mock": False,
                    "tool_calls": [{"id": "c1", "name": name, "arguments": "{}"}]}
        if self.n == 2:
            return {"role": "assistant", "content": "", "model": "fake", "mock": False,
                    "tool_calls": [{"id": "c2", "name": "skill_invoke", "arguments":
                                    '{"skill_name":"S01","kind":"lead",'
                                    '"project_id":"demo","task_key":"lead"}'}]}
        return {"role": "assistant", "content": "已按 S01 产出带溯源预填，详见 audit_id。",
                "tool_calls": [], "model": "fake", "mock": False}


class PlanOnlyLLM:
    """复现真实模型的「承诺式收尾」：先查目录，再写计划却不带 tool_calls。"""

    def __init__(self) -> None:
        self.n = 0

    def chat(self, messages, tools=None):
        self.n += 1
        if self.n == 1:
            return {"role": "assistant", "content": "", "model": "fake", "mock": False,
                    "tool_calls": [{"id": "c1", "name": "get_skill_catalog", "arguments": "{}"}]}
        if self.n == 2:
            return {"role": "assistant", "model": "fake", "mock": False, "tool_calls": [],
                    "content": "接下来我将调用 skill_invoke 执行预填，并附上依据。"}
        if self.n == 3:
            return {"role": "assistant", "content": "", "model": "fake", "mock": False,
                    "tool_calls": [{"id": "c3", "name": "skill_invoke", "arguments":
                                    '{"skill_name":"S01","kind":"lead",'
                                    '"project_id":"demo","task_key":"lead"}'}]}
        return {"role": "assistant", "content": "已按 S01 产出带溯源预填，详见 audit_id。",
                "tool_calls": [], "model": "fake", "mock": False}


def test_agent_ability() -> None:
    # 1. L0：默认通道指向百炼，qwen-plus；不返回密钥明文
    cfg = llm_config()
    assert cfg["base_url"] == BAILIAN_BASE_URL
    assert cfg["model"] == DEFAULT_MODEL
    assert cfg["provider"] == "bailian"
    assert "api_key" not in str(cfg) or "api_key_set" in cfg
    assert not any(k.lower() in ("key", "token") and isinstance(v, str) and len(v) > 20
                   for k, v in cfg.items())

    # 2. 无 key 时 MockLLM 明确不给 tool_calls
    m = MockLLM().chat([{"role": "user", "content": "hi"}], tools=[{"type": "function"}])
    assert m["mock"] is True and m["tool_calls"] == []

    # 3. 工具注册与角色权限：10 个角色、8 个工具；推进流程的动作不在其中
    s = status()
    assert s["tools_registered"] == 11 and len(s["roles"]) == 10
    assert set(s["agents"]) == {"sop", "work"}
    sop_names = {t["function"]["name"] for t in tools_for("ism", "sop")}
    work_names = {t["function"]["name"] for t in tools_for("ism", "work")}
    assert "skill_invoke" in sop_names and "skill_invoke" not in work_names
    assert "list_projects" in work_names and "list_todos" in work_names
    names = {t["function"]["name"] for t in tools_for("ism")}
    assert "skill_invoke" in names and "get_audit" in names
    forbidden = {"confirm", "task_done", "approve", "pool_claim", "interrupt"}
    assert not (names & forbidden), "推进流程的动作不应暴露给模型"
    assert role_caps("pm")["can_approve"] is True

    # 4. 未注册 / 越权工具被拒，不落到引擎
    assert execute("no_such_tool", "{}", "ISM")["error"].startswith("工具未注册")
    assert execute("skill_override", "{}", "ISM").get("error") is None  # 有 prefill.confirm 能力
    assert execute("skill_invoke", "not-json", "ISM")["error"].startswith("工具参数")
    assert execute("skill_invoke", "{}", "ISM", agent="work")["error"].startswith("当前角色无权")

    # 5. skill_invoke 走 crm.skill.invoke 协议：字段带溯源、有 audit_id、不代表已确认
    out = execute("skill_invoke",
                  '{"skill_name":"S01","kind":"lead","project_id":"demo","task_key":"lead"}', "ISM")
    assert out.get("verified_by") == "crm.skill.invoke"
    assert out["audit_id"] and len(out["fills"]) > 0
    assert all(f["source_ref"] for f in out["fills"]), "INV-3：预填值必须带溯源"
    assert engine.audit(out["audit_id"]) is not None
    # R2：Skill 与 kind 挂载不符时拒绝
    bad = execute("skill_invoke", '{"skill_name":"S07","kind":"lead"}', "ISM")
    assert "error" in bad

    # 6. 多轮 tool loop（假 LLM），模型通道、工具调用、溯源、审计
    r = run("把录入线索的表单预填一下", role="ism", llm=FakeLLM())
    assert r["ok"] is True and r["channel"] == "model" and r["degraded"] is False
    assert r["turns"] == 3 and r["tool_calls"] == ["get_skill_catalog", "skill_invoke"]
    assert r["audit_ids"] and r["source_refs"]
    rec = engine.audit(r["audit_id"])
    assert rec["kind"] == "agent.run" and rec["tool_calls"] == 2
    assert [x["type"] for x in rec["steps"]] == ["model", "tool", "model", "tool", "model"]

    # 7. 工具报错不终止 loop（错误作为 tool 消息回给模型）
    r2 = run("随便看看", role="ism", llm=FakeLLM(fail_tool=True))
    assert r2["ok"] is True and "no_such_tool" in r2["tool_calls"]

    # 8. 承诺式收尾被追问一轮，模型最终真正发起 skill_invoke
    assert loop._looks_like_plan_only("接下来我将调用 skill_invoke 执行预填") is True
    assert loop._looks_like_plan_only("已按 S01 产出带溯源预填，详见 audit_id。") is False
    rp = run("把线索表单预填一下", role="ism", llm=PlanOnlyLLM())
    assert rp["ok"] is True and rp["degraded"] is False
    assert rp["turns"] == 4 and "skill_invoke" in rp["tool_calls"]
    assert rp["audit_ids"] and rp["source_refs"], "追问后应真正产出带溯源预填"

    # 9. 轮次上限与无 key 降级
    r3 = run("循环", role="ism", llm=FakeLLM(endless=True), max_turns=3)
    assert r3["degraded"] is True and r3["turns"] == 3 and "轮次上限" in r3["error"]
    saved = os.environ.pop("SUNFLOW_LLM_API_KEY", None)
    saved2 = os.environ.pop("DASHSCOPE_API_KEY", None)
    try:
        r4 = run("没有 key", role="ism")
        assert r4["degraded"] is True and r4["channel"] == "degraded"
        assert "模型通道未配置" in r4["error"]
    finally:
        if saved:
            os.environ["SUNFLOW_LLM_API_KEY"] = saved
        if saved2:
            os.environ["DASHSCOPE_API_KEY"] = saved2

    print("✓ 全部断言通过：百炼通道配置 · 8 工具权限过滤 · crm.skill.invoke 溯源 · "
          "多轮 tool loop · 降级/轮次上限 · 每轮审计")


def test_two_agents() -> None:
    """一阶段架构：SOP Agent 预填 + 两层溯源，Work Agent 只读对话。"""
    from sunflow.agent import sop_agent, work_agent

    # 1. SOP Agent：角色 + 任务即可自助预填，字段带溯源
    p = sop_agent.prefill(role="sm", task_key="lead")
    assert p["ok"] is True and p["agent"] == "sop" and p["task_key"] == "lead"
    assert p["fills"] and all(f["source_ref"] for f in p["fills"]), "INV-3 每个值必须带溯源"
    assert p["audit_id"]

    # 2. 角色越权：PM 不负责 lead
    bad = sop_agent.prefill(role="pm", task_key="lead")
    assert bad["ok"] is False and "不负责" in bad["error"]

    # 3. 点溯源：逻辑层 + 来源层都要有
    e = sop_agent.explain("线索名称", role="sm", task_key="lead")
    assert e["ok"] is True and e["agent"] == "sop"
    assert e["logic"]["mode_cn"] and e["logic"]["rule_name"] and e["logic"]["flow_trace"]
    assert e["source"]["ref_id"] and e["source"]["excerpt"]
    assert e["narrative"] and e["channel"] in ("model", "rule_template")
    assert e["audit_id"]

    # 4. Work Agent：注入假通道，确认工具集为只读且能跑 loop
    class Q:
        def __init__(self): self.n = 0
        def chat(self, messages, tools=None):
            self.n += 1
            if self.n == 1:
                return {"role": "assistant", "content": "", "model": "fake", "mock": False,
                        "tool_calls": [{"id": "w1", "name": "list_todos",
                                        "arguments": '{"role":"ism"}'}]}
            return {"role": "assistant", "content": "今天有 3 条待办，audit_id 见上。",
                    "tool_calls": [], "model": "fake", "mock": False}

    w = work_agent.chat("我今天要办什么", role="ism", llm=Q())
    assert w["ok"] is True and w["agent"] == "work" and w["channel"] == "model"
    assert w["tool_calls"] == ["list_todos"]
    assert "skill_invoke" not in w["tools_available"]

    print("✓ 两 Agent 架构通过：SOP 预填带溯源 · 角色越权拒绝 · 逻辑/来源两层解释 · Work 只读对话")


if __name__ == "__main__":
    test_agent_ability()
    test_two_agents()
    sys.exit(0)
