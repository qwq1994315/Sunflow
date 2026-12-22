"""前置流（Preflow · 线索流转）：录入线索 → 线索转商机。

独立于正式 SOP——转商机完成后才由 CLI 切入正式 SOP 图。
"""
from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from sunflow.sops.kernel import execute_node
from sunflow.sops.state import FlowState


def _lead_node(state: FlowState) -> dict[str, Any]:
    update = execute_node(dict(state), "lead", "录入线索")
    # 确认后：线索入池（把确认值写回本体实体投影）
    fills = update["fills"]
    lead = dict((state.get("world") or {}).get("lead") or {})
    lead.update({
        "name": fills.get("lead_name", {}).get("value", ""),
        "channel": fills.get("channel", {}).get("value", ""),
        "requirement": fills.get("requirement", {}).get("value", ""),
        "station_type": fills.get("station_type", {}).get("value", ""),
        "solution_type": fills.get("solution_type", {}).get("value", ""),
        "address": fills.get("address", {}).get("value", ""),
        "region": fills.get("region", {}).get("value", ""),
        "contact": {
            "name": fills.get("contact_name", {}).get("value", ""),
            "title": fills.get("contact_title", {}).get("value", ""),
            "phone": fills.get("contact_phone", {}).get("value", ""),
            "email": fills.get("contact_email", {}).get("value", ""),
        },
        "status": "已确认 · 已入线索池",
    })
    update["world"] = {"lead": lead}
    update["lead_confirmed"] = True
    update["events"] = update["events"] + [
        {"type": "milestone", "text": "线索 #L-2026-118 已确认入池 → 进入「线索转商机」"}
    ]
    return update


def _convert_node(state: FlowState) -> dict[str, Any]:
    update = execute_node(dict(state), "convert", "线索转商机")
    fills = update["fills"]
    world = state.get("world") or {}
    lead = world.get("lead") or {}
    sop_template = fills.get("sop_template", {}).get("value", "商机-意大利_车棚_SOP V18")
    opportunity = {
        "opp_id": "O-2026-042",
        "name": fills.get("opp_name", {}).get("value", lead.get("name", "")),
        "customer": fills.get("customer", {}).get("value", ""),
        "sop_template": sop_template,
        "solution_type": lead.get("station_type", "车棚"),
        "region": lead.get("region", "意大利"),
        "stage": "初步沟通",
    }
    update["world"] = {"opportunity": opportunity}
    update["converted"] = True
    update["sop_template"] = sop_template
    update["events"] = update["events"] + [
        {"type": "sop_matched", "template": sop_template,
         "text": f"SOP「{sop_template}」生效 · 正式 6 节点流程开启"}
    ]
    return update


def build_preflow(checkpointer=None):
    """构建前置流图：START → lead → convert → END（interrupt 需传 checkpointer）。"""
    g = StateGraph(FlowState)
    g.add_node("lead", _lead_node)
    g.add_node("convert", _convert_node)
    g.add_edge(START, "lead")
    g.add_edge("lead", "convert")
    g.add_edge("convert", END)
    return g.compile(checkpointer=checkpointer) if checkpointer else g.compile()
