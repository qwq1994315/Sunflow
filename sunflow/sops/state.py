"""LangGraph 状态定义（TypedDict + reducer，全部可序列化）。"""
from __future__ import annotations

from typing import Annotated, Any, TypedDict


def merge_dict(prev: dict | None, update: dict | None) -> dict:
    out = dict(prev or {})
    out.update(update or {})
    return out


def append_list(prev: list | None, update: list | None) -> list:
    out = list(prev or [])
    out.extend(update or [])
    return out


def reduce_events(prev: list | None, update: list | None) -> list:
    """追加事件流；并行支线同 superstep 产生的重复门禁事件按 (type, to_node) 去重。"""
    out = list(prev or [])
    seen_gates = {(e.get("type"), e.get("to_node")) for e in out if e.get("type") == "gate_passed"}
    for e in (update or []):
        if e.get("type") == "gate_passed":
            key = (e.get("type"), e.get("to_node"))
            if key in seen_gates:
                continue
            seen_gates.add(key)
        out.append(e)
    return out


class FlowState(TypedDict, total=False):
    """前置流与正式 SOP 共用的状态模式。

    - world        本体实体的可序列化投影（lead / opportunity / attachments）
    - fills        field name -> fill dict（含溯源、模式、确认状态）
    - node_status  node -> pending | active | done
    - events       append-only 事件流（规则命中、确认、归档、移交）
    """

    # 输入
    seed: str                       # 种子数据键（"huawei"）

    # 本体载荷
    world: Annotated[dict[str, Any], merge_dict]

    # SOP 执行
    current_node: str
    node_status: Annotated[dict[str, str], merge_dict]
    fills: Annotated[dict[str, dict[str, Any]], merge_dict]
    events: Annotated[list[dict[str, Any]], reduce_events]

    # 业务结论
    lead_confirmed: bool
    converted: bool
    sop_template: str
    signed: bool
