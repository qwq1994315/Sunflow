"""Agent 抽象：角色、权限、工具。"""
from __future__ import annotations

from dataclasses import dataclass, field

from sunflow.ontology.enums import Role


@dataclass(frozen=True)
class AgentSpec:
    """一个 Agent（角色）的静态定义。"""

    role: Role
    display_name: str            # 如「内部销售经理」
    owns_tasks: tuple[str, ...]  # 负责的 SOP 子任务 key（认领制任务为认领后的负责人）
    description: str = ""
    can_approve: bool = False    # 是否有审批权（销管：SOP 审核 / 线下投决）
    tools: tuple[str, ...] = field(default=())   # 可调用的工具名（预留）

    def brief(self) -> str:
        return f"{self.display_name}（{self.role.value}）"
