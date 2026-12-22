#!/usr/bin/env python3
"""把端到端旅程的真实运行数据导出为 JSON，并注入 index.template.html 生成独立页面。

用法：python3 sunflow/web/export_journey.py   （在工程根目录执行）
产出：sunflow/web/index.html（自包含，可直接双击打开或挂到任意静态服务器）
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from sunflow.agents.registry import AGENTS
from sunflow.data.seed import get_seed
from sunflow.rules import build_default_engine
from sunflow.sops import NODE_LABELS, NODE_ORDER, TASK_LABELS, build_opportunity_sop, build_preflow
from sunflow.sops.driver import pending_interrupts, resume_command
from sunflow.sops.meta import PRE_LABELS, PRE_NODES

ROOT = Path(__file__).resolve().parent
WEB = ROOT


def _interrupt_payload(intr: Any) -> dict[str, Any]:
    value = getattr(intr, "value", None)
    if value is None and isinstance(intr, (list, tuple)):
        value = intr[0].value if intr else None
    return value if isinstance(value, dict) else {}


def _drive_collect(graph: Any, init: dict[str, Any], thread: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """驱动带 interrupt 的图到结束，收集每次 interrupt 的确认表单 payload（含并行多中断）。"""
    cfg = {"configurable": {"thread_id": thread}}
    state = graph.invoke(init, cfg)
    payloads: list[dict[str, Any]] = []
    for _ in range(64):
        intrs = pending_interrupts(graph, cfg)
        if not intrs:
            return state, payloads
        payloads.extend(_interrupt_payload(i) for i in intrs)
        state = graph.invoke(resume_command(intrs, {"edits": {}}), cfg)
    raise RuntimeError("interrupt 循环异常")


def _stats(state: dict[str, Any]) -> dict[str, Any]:
    fills = state.get("fills", {})
    modes = {"silent": 0, "suggest": 0, "calc": 0, "manual": 0}
    verdicts = {"real": 0, "infer": 0, "none": 0}
    for f in fills.values():
        modes[f.get("mode", "manual")] += 1
        prov = f.get("provenance")
        if prov is None or prov.get("kind") == "manual":
            verdicts["none"] += 1
        else:
            verdicts[prov.get("verdict", "infer")] += 1
    return {"total": len(fills), "modes": modes, "verdicts": verdicts}


def export() -> dict[str, Any]:
    world, sources = get_seed()
    init: dict[str, Any] = {"seed": "huawei", "world": world, "fills": {}, "events": [], "node_status": {}}

    pre_graph = build_preflow(checkpointer=MemorySaver())
    pre_state, pre_payloads = _drive_collect(pre_graph, init, "pre")

    sop_state = dict(pre_state)
    sop_state.setdefault("node_status", {})
    sop_graph = build_opportunity_sop(checkpointer=MemorySaver())
    final, sop_payloads = _drive_collect(sop_graph, sop_state, "sop")

    engine = build_default_engine()
    rules = {}
    for node in (*PRE_NODES, *NODE_ORDER):
        rules[node] = engine.describe(node)

    agents = []
    for role, spec in AGENTS.items():
        agents.append({
            "role": role.value,
            "display_name": spec.display_name,
            "description": spec.description,
            "tools": list(spec.tools),
            "owns_tasks": list(spec.owns_tasks),
            "can_approve": bool(getattr(spec, "can_approve", False)),
        })

    opp = (final.get("world") or {}).get("opportunity") or {}
    data = {
        "meta": {
            "title": "SunFlow AI-Native · 工程验证",
            "engine": "LangGraph StateGraph + interrupt() HITL + MemorySaver",
            "sop_template": opp.get("sop_template", "-"),
        },
        "pre_nodes": pre_payloads,
        "sop_nodes": sop_payloads,
        "events": final.get("events", []),
        "stats": _stats(final),
        "signed": final.get("signed", False),
        "opportunity": {
            "name": opp.get("name", "-"),
            "account": opp.get("account", "-"),
            "amount": opp.get("amount"),
            "contract_no": opp.get("contract_no", "-"),
            "sop_template": opp.get("sop_template", "-"),
        },
        "sources": [s.to_dict() for s in sources.all()],
        "rules": rules,
        "agents": agents,
        "node_labels": {**PRE_LABELS, **TASK_LABELS},
    }

    # 注入模板生成独立 HTML
    tpl = (WEB / "index.template.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False)
    html = tpl.replace("/*__JOURNEY_JSON__*/null", payload)
    (WEB / "index.html").write_text(html, encoding="utf-8")
    (WEB / "journey.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    n_fields = data["stats"]["total"]
    print(f"已导出：{WEB / 'index.html'}（{len(pre_payloads) + len(sop_payloads)} 节点 · {n_fields} 字段 · "
          f"{len(data['sources'])} 条来源实体）")
    return data


if __name__ == "__main__":
    export()
