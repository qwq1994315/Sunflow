"""正式 SOP（OpportunitySOP）：子任务级 StateGraph（2026-11-03 修订版）。

6 阶段 19 个子任务；阶段内多角色接力；两处并行汇合：
- 踏勘任务链（assign→accept→result）∥ 尽调收资（dd）→ 均完成才开综合评估
- 法务合规 ∥ 财务合规 → 均完成才进技经评估
每个 HITL 子任务在 interrupt() 处等待人工确认，auto 子任务自动办结。
阶段门禁事件在进入该阶段首个子任务时发出（并行首任务重复由 events reducer 去重）。

拓扑（sops.meta.SOP_EDGES）：
ic.submit → ic.review → quote.claim → quote.generate → quote.sign
quote.sign → survey.assign → survey.accept → survey.result ┐
quote.sign → survey.dd ────────────────────────────────────┴→ assess.assign
→ assess.solution → assess.material → (assess.legal ∥ assess.finance)
→ assess.tech → assess.decision → assess.approve → contract.sign → closing.sign
"""
from __future__ import annotations

from typing import Any

from langgraph.errors import NodeInterrupt
from langgraph.graph import END, START, StateGraph

from sunflow.sops.kernel import execute_auto_task, execute_node, gate_event, handoff_events
from sunflow.sops.meta import (
    FOLDED_INTO, NEXT_TASKS, PRED_TASKS, SOP_TASKS, TASK_LABELS, TASK_NODE,
    TASK_ORDER, build_sop_edges,
)
from sunflow.sops.state import FlowState

_LAST_TASK = TASK_ORDER[-1]
_FOLDED = {k for ks in FOLDED_INTO.values() for k in ks}   # 折叠进宿主的 auto 任务（不成节点）
_SPEC = {t.key: t for t in SOP_TASKS}


def _folded_events(task_key: str) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """宿主任务代发折叠系统动作的事件与状态（如 survey.result 代发 分配踏勘/接单）。"""
    from sunflow.agents.registry import task_owner_agent
    events: list[dict[str, Any]] = []
    status: dict[str, str] = {}
    for fk in FOLDED_INTO.get(task_key, ()):
        spec = _SPEC[fk]
        owner = task_owner_agent(fk)
        status[fk] = "done"
        events.append({
            "type": "task_auto", "task": fk, "label": spec.label,
            "owner": owner.brief(),
            "text": spec.auto_text or f"{spec.label} · 系统自动办结",
        })
    return events, status


def _join_guard(state: FlowState, task_key: str) -> None:
    """多前驱汇聚守卫：并行支线未全部完成时不执行本任务。

    LangGraph 的跨 interrupt 扇入不会等待不同 superstep 完成的父任务（会在每个父
    完成时各触发一次），因此汇聚点自查 node_status：未齐则 NodeInterrupt 跳过，
    等下一条支线完成时再次触发，齐了才真正执行。
    """
    preds = PRED_TASKS.get(task_key, ())
    if len(preds) <= 1:
        return
    ns = state.get("node_status", {})
    pending = [p for p in preds if ns.get(p) != "done"]
    if pending:
        raise NodeInterrupt(
            f"等待并行支线汇合：{'、'.join(TASK_LABELS.get(p, p) for p in pending)}"
        )


def _make_task_node(task_key: str):
    def node(state: FlowState) -> dict[str, Any]:
        _join_guard(state, task_key)
        label = TASK_LABELS[task_key]
        update = execute_node(dict(state), task_key, label)
        gate = gate_event(task_key)
        fev, fstatus = _folded_events(task_key)
        update["events"] = ([gate] if gate else []) + fev + update["events"] + handoff_events(task_key, dict(state))
        if fstatus:
            update["node_status"] = {**fstatus, **update["node_status"]}
        _apply_stage(state, update, task_key)
        return update

    node.__name__ = f"sop_{task_key.replace('.', '_')}"
    return node


def _make_auto_task_node(task_key: str):
    def node(state: FlowState) -> dict[str, Any]:
        _join_guard(state, task_key)
        update = execute_auto_task(dict(state), task_key)
        gate = gate_event(task_key)
        update["events"] = ([gate] if gate else []) + update["events"] + handoff_events(task_key, dict(state))
        _apply_stage(state, update, task_key)
        return update

    node.__name__ = f"sop_{task_key.replace('.', '_')}"
    return node


def _apply_stage(state: FlowState, update: dict[str, Any], task_key: str) -> None:
    """把当前推进到的阶段写入 opportunity 投影；终点置 signed。

    阶段投影取「本任务的后继」中第一个任务所属阶段；无后继 = 签约完成。
    并行支线未完成时投影仍指向汇聚点阶段（事件流里的 branch_wait 说明真实等待）。
    """
    from sunflow.sops.meta import NODE_LABELS
    world = dict(state.get("world") or {})
    opp = dict(world.get("opportunity") or {})
    succs = NEXT_TASKS.get(task_key, ())
    if not succs:
        opp["signed"] = True
        opp["stage"] = "签约完成"
        update["signed"] = True
    else:
        stage_node = TASK_NODE.get(succs[0], "")
        opp["stage"] = NODE_LABELS.get(stage_node, opp.get("stage", ""))
        opp["current_task"] = TASK_LABELS.get(succs[0], succs[0])
    world["opportunity"] = opp
    update["world"] = world


def build_opportunity_sop(checkpointer=None):
    """构建正式 SOP 子任务图（线性接力 + 嵌套并行 + 每任务 HITL 确认）。"""
    edges = build_sop_edges()
    g = StateGraph(FlowState)
    for t in SOP_TASKS:
        if t.key in _FOLDED:
            continue   # 折叠任务不成节点（事件由宿主代发）
        if t.auto:
            g.add_node(t.key, _make_auto_task_node(t.key))
        else:
            g.add_node(t.key, _make_task_node(t.key))
    g.add_edge(START, TASK_ORDER[0])
    for a, b in edges:
        g.add_edge(a, b)
    g.add_edge(_LAST_TASK, END)
    return g.compile(checkpointer=checkpointer) if checkpointer else g.compile()
