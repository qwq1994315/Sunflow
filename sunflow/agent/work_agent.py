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
2. 涉及项目、待办、审批、SOP 流程、资料来源的问题，先调对应查询工具再回答，并在回答里引用具体名称；
   纯打开/切换视图类指令也要顺带查一次真实数据，给出一两个具体名称或数字，不要只说「已打开」。
3. 你没有表单预填、确认、审批、提交、签署的权限；用户要填表单时，提示去对应办理页由 SOP 任务 Agent 处理。
4. 用简洁中文作答，不超过 5 句；绝不编造任何编号或 audit_id——本次审计号由系统在回答下方单独标注。
5. 要执行动作就直接发起 tool_calls，不要在正文里写「接下来我将调用…」然后结束回复。

当前角色：{role_name}（{role}）
当前项目：{project_id}；当前子任务：{task_key}
"""


def chat(message: str, role: str = "ism", project_id: str = "demo",
         task_key: str = "", messages: list[dict[str, Any]] | None = None,
         context: str = "", llm: Any = None) -> dict[str, Any]:
    """context：前端已执行的工作区动作说明，作为系统上下文注入，避免模型把它当成自己的回复复述。"""
    system = WORK_SYSTEM_PROMPT
    if context:
        system += "\n本次系统已执行的工作区动作：" + context.replace("{", "(").replace("}", ")")
    return loop.run(message, role=role, project_id=project_id, task_key=task_key,
                    llm=llm, messages=messages, agent="work", system=system)


def status() -> dict[str, Any]:
    return {"agent": "work", "purpose": "非 SOP 工作对话（问 CRM AI）",
            "boundary": "只读工具；不写字段、不确认、不推进流程；回答带 audit_id"}
