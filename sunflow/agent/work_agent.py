"""非 SOP 工作 Agent：处理「问 CRM AI」这类与 SOP 任务表单无关的对话。

只读边界：可查项目/待办/审批/SOP 元信息/资料卡/审计，绝不写字段、不确认、不推进流程。
复用 loop.run 的 tool-use 内核，但工具集固定为 work，系统提示词独立。
"""
from __future__ import annotations

from typing import Any

from . import loop

WORK_SYSTEM_PROMPT = """你是 SunFlow CRM 的「工作助理 Agent」，处理与 SOP 任务表单无关的日常问题。

铁律：
1. 只依据工具返回的真实数据回答，绝不编造客户名、金额、容量、日期、结论。
2. 涉及项目、待办、审批、SOP 流程、资料来源的问题，先调对应查询工具再回答，并在回答里引用具体名称。
3. 你没有表单预填、确认、审批、提交、签署的权限；用户要填表单时，提示去对应办理页由 SOP 任务 Agent 处理。
4. 用简洁中文作答，不超过 5 句；结尾附上本次 audit_id 便于核对。
5. 要执行动作就直接发起 tool_calls，不要在正文里写「接下来我将调用…」然后结束回复。

当前角色：{role_name}（{role}）
当前项目：{project_id}；当前子任务：{task_key}
"""


def chat(message: str, role: str = "ism", project_id: str = "demo",
         task_key: str = "", messages: list[dict[str, Any]] | None = None,
         llm: Any = None) -> dict[str, Any]:
    return loop.run(message, role=role, project_id=project_id, task_key=task_key,
                    llm=llm, messages=messages, agent="work", system=WORK_SYSTEM_PROMPT)


def status() -> dict[str, Any]:
    return {"agent": "work", "purpose": "非 SOP 工作对话（问 CRM AI）",
            "boundary": "只读工具；不写字段、不确认、不推进流程；回答带 audit_id"}
