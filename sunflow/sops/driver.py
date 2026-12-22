"""图驱动辅助：统一处理 pending interrupt 的发现与恢复（含并行多中断）。

LangGraph 1.x：多个并行任务同时 interrupt 时，Command(resume=...) 必须传
{interrupt_id: answer} 形式的映射（单中断直接传 answer 即可）。
"""
from __future__ import annotations

from typing import Any

from langgraph.types import Command


def pending_interrupts(graph: Any, cfg: dict[str, Any]) -> list[Any]:
    """取当前图上全部待确认的 interrupt（并行任务会有多个）。"""
    snap = graph.get_state(cfg)
    if not snap.next:
        return []
    tasks = snap.tasks or ()
    out: list[Any] = []
    for t in (tasks.values() if isinstance(tasks, dict) else tasks):
        if getattr(t, "interrupts", None):
            out.extend(list(t.interrupts))
    return out


def interrupt_payload(intr: Any) -> dict[str, Any]:
    """从 interrupt 对象取确认表单 payload。"""
    value = getattr(intr, "value", None)
    if value is None and isinstance(intr, (list, tuple)):
        value = intr[0].value if intr else None
    return value if isinstance(value, dict) else {}


def resume_command(intrs: list[Any], answer: dict[str, Any]) -> Command:
    """单中断直接恢复；并行多中断按 {interrupt_id: answer} 映射恢复。"""
    if len(intrs) <= 1:
        return Command(resume=answer)
    return Command(resume={getattr(i, "id", None): answer for i in intrs})
