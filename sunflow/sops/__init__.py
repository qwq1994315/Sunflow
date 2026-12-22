"""SOP 层：用 LangGraph 定义流程。

两条独立的图：
- Preflow（前置 · 线索流转）：录入线索 → 线索转商机，不属于正式 SOP
- OpportunitySOP（正式 6 节点）：初步沟通 ⇢ 测算与报价 ⇢ 踏勘和尽调
  ⇢ 综合评估 ⇢ 意向合同签署 ⇢ 签约完成

每个节点的执行范式（AI Native 内核）：
1. 组装上下文（本体实体 + 已确认字段）
2. 规则库产出候选填充（静默/建议/计算/手动 + 溯源）
3. interrupt() 暂停等待人工确认（HITL，对应原型「确认，完成本节点」）
4. 确认后归档、写回实体、移交下一角色（Agent）
"""
from sunflow.sops.meta import NODE_ORDER, NODE_LABELS, NODE_TASKS, PRE_NODES, PRE_LABELS, TASK_ORDER, TASK_LABELS, TASK_NODE, SOP_TASKS
from sunflow.sops.state import FlowState
from sunflow.sops.preflow import build_preflow
from sunflow.sops.opportunity import build_opportunity_sop

__all__ = [
    "NODE_ORDER", "NODE_LABELS", "NODE_TASKS", "PRE_NODES", "PRE_LABELS", "TASK_ORDER", "TASK_LABELS", "TASK_NODE", "SOP_TASKS",
    "FlowState", "build_preflow", "build_opportunity_sop",
]
