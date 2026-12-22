"""SOP 子任务执行内核：前置流与正式 SOP 共用的任务范式。

一次子任务执行 = 规则产出 → interrupt 人工确认 → 确认回写 → 归档/移交事件。
auto 任务（认领/分配/接单等系统动作）无 HITL 表单，自动办结并记事件。
"""
from __future__ import annotations

from typing import Any

from langgraph.types import interrupt

from sunflow.agents.registry import task_owner_agent
from sunflow.ontology.fields import FieldFill
from sunflow.rules import RuleContext, RuleEngine, build_default_engine
from sunflow.data.seed import get_seed
from sunflow.llm import build_llm
from sunflow.sops.meta import NODE_TASKS, TASK_LABELS, TASK_NODE

_ENGINE: RuleEngine | None = None


def engine() -> RuleEngine:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = build_default_engine()
    return _ENGINE


def _confirmed_values(state: dict[str, Any]) -> dict[str, Any]:
    return {
        name: f.get("value")
        for name, f in (state.get("fills") or {}).items()
        if f.get("confirmed") and f.get("value") not in (None, "")
    }


def execute_auto_task(state: dict[str, Any], task_key: str) -> dict[str, Any]:
    """系统自动动作（认领 / 分配 / 接单）：无表单，直接办结并记事件。"""
    spec_auto_text = ""
    from sunflow.sops.meta import SOP_TASKS
    for t in SOP_TASKS:
        if t.key == task_key:
            spec_auto_text = t.auto_text
            break
    owner = task_owner_agent(task_key)
    return {
        "world": {},
        "fills": {},
        "node_status": {task_key: "done"},
        "events": [
            {"type": "task_auto", "task": task_key, "label": TASK_LABELS.get(task_key, task_key),
             "owner": owner.brief(), "text": spec_auto_text or f"{TASK_LABELS.get(task_key, task_key)} · 系统自动办结"}
        ],
    }


def execute_node(state: dict[str, Any], task_key: str, label: str) -> dict[str, Any]:
    """在子任务内执行「规则产出 → 等待人工确认 → 回写」。

    interrupt() 的 payload 即「人类看到的确认表单」；
    resume 值形如 {"edits": {field: value}}，人工可改选/改填任意预填值。
    注意：interrupt 恢复时任务函数会重放，规则执行必须幂等（规则均为纯函数）。
    并行任务（法务/财务）在同一 superstep 各自 interrupt，resume 值会同时送达。
    """
    world, sources = get_seed()
    world = {**world, **(state.get("world") or {})}   # 以状态中的最新世界为准
    ctx = RuleContext(task_key, world, sources, _confirmed_values(state))
    fills: list[FieldFill] = engine().execute(task_key, ctx)

    agent = task_owner_agent(task_key)
    llm = build_llm()
    intro = llm.node_intro(task_key, label, fills)
    payload = {
        "node": task_key,
        "label": label,
        "owner": agent.brief(),
        "owner_role": agent.role.value,
        "intro": intro,
        "fields": [f.to_dict() for f in fills],
        "hint": "确认即完成本子任务；可在 edits 中修改任意预填值。",
    }

    answer: dict[str, Any] = interrupt(payload) or {}
    edits: dict[str, Any] = answer.get("edits") or {}

    # 回写：人工修改优先；静默填充自动确认；手动字段录值后确认
    merged: dict[str, dict[str, Any]] = {}
    for f in fills:
        d = f.to_dict()
        if f.spec.name in edits:
            d["value"] = edits[f.spec.name]
            d["note"] += " · 人工修改"
        d["confirmed"] = (f.mode.value != "manual") or bool(d["value"])
        merged[f.spec.name] = d

    events = [
        {
            "type": "node_confirmed",
            "node": task_key,
            "label": label,
            "owner": agent.brief(),
            "silent": sum(1 for f in fills if f.mode.value == "silent"),
            "suggest": sum(1 for f in fills if f.mode.value == "suggest"),
            "calc": sum(1 for f in fills if f.mode.value == "calc"),
            "manual": sum(1 for f in fills if f.mode.value == "manual"),
            "edited": sorted(edits.keys()),
            "provenance_real": sum(1 for f in fills if f.provenance and f.provenance.verdict == "real"),
            "provenance_infer": sum(1 for f in fills if f.provenance and f.provenance.verdict == "infer"),
            "intro": intro,
        }
    ]
    return {
        "world": {},
        "fills": merged,
        "node_status": {task_key: "done"},
        "events": events,
    }


def handoff_events(task_key: str, state: dict[str, Any]) -> list[dict[str, Any]]:
    """子任务办结 → 按边拓扑移交后继任务负责角色。

    - 后继有多个（报价签署 → 踏勘链 ∥ 尽调收资）：每条支线各发一个开启事件
    - 后继是多前驱汇聚点且其他支线未完成：发「支线完成、等待汇合」事件（不提前开启）
    - 无后继：SOP 全流程办结
    """
    from sunflow.sops.meta import NEXT_TASKS, PRED_TASKS
    succs = NEXT_TASKS.get(task_key, ())
    if not succs:
        return [{"type": "sop_done", "task": task_key, "text": "商机 SOP 全流程办结 · 归档成单"}]
    ns = state.get("node_status", {})
    events: list[dict[str, Any]] = []
    for nxt in succs:
        preds = PRED_TASKS.get(nxt, ())
        siblings_pending = [p for p in preds if p != task_key and ns.get(p) != "done"]
        if siblings_pending:
            events.append({
                "type": "branch_wait",
                "task": task_key,
                "waiting_for": siblings_pending,
                "text": f"「{TASK_LABELS.get(task_key, task_key)}」支线完成 · 等待并行支线「"
                        + "、".join(TASK_LABELS.get(p, p) for p in siblings_pending)
                        + "」完成后汇合",
            })
            continue
        nxt_agent = task_owner_agent(nxt)
        events.append({
            "type": "handoff",
            "task": task_key,
            "next": nxt,
            "next_label": TASK_LABELS.get(nxt, nxt),
            "next_owner": nxt_agent.brief(),
            "text": f"「{TASK_LABELS.get(nxt, nxt)}」已开启 · 由 {nxt_agent.brief()} 接手办理",
        })
    return events


def gate_event(task_key: str) -> dict[str, Any] | None:
    """阶段首任务进入时发门禁事件（同阶段并行首任务会重复发，由 state.reduce_events 按 to_node 去重）。"""
    from sunflow.sops.meta import FIRST_TASKS, NODE_GATE, NODE_LABELS, NODE_ORDER
    node = TASK_NODE.get(task_key, "")
    if not node or task_key not in FIRST_TASKS.get(node, ()):
        return None
    if node == NODE_ORDER[0]:
        return None   # 01 初步沟通的开启由前置「转商机 · SOP 匹配」事件承载
    cond = NODE_GATE.get(node, "")
    idx = NODE_ORDER.index(node)
    prev = NODE_ORDER[idx - 1]
    return {
        "type": "gate_passed",
        "task": task_key,
        "from_node": prev,
        "to_node": node,
        "text": f"门禁通过：{cond} → 「{NODE_LABELS.get(node, node)}」阶段开启",
    }


def node_done(state: dict[str, Any], node: str) -> bool:
    """某 SOP 阶段的全部子任务是否办结。"""
    ns = state.get("node_status", {})
    return all(ns.get(t) == "done" for t in NODE_TASKS.get(node, ()))
