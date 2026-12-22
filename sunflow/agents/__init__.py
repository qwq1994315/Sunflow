"""Agent 层：SOP 子任务的负责角色（10 个）。

Agent = 角色 + 子任务归属 + 权限 + 可用工具。
报价任务为认领制（认领人=任务负责人），踏勘分配负责人继承报价最终任务人。
"""
from sunflow.agents.base import AgentSpec
from sunflow.agents.registry import AGENTS, TASK_OWNER, node_owner_agent, task_owner_agent

__all__ = ["AgentSpec", "AGENTS", "TASK_OWNER", "node_owner_agent", "task_owner_agent"]
