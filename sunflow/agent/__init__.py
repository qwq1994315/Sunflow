"""Agent 能力层（一阶段：按职责切分两个 Agent）。

- sop_agent.py：SOP 任务处理 Agent，表单字段预填 + 溯源（预填逻辑 / 来源两层）
- work_agent.py：非 SOP 工作 Agent，「问 CRM AI」等日常对话，只读
- loop.py：两者共享的 tool-use 内核（多轮、超时、降级、审计）
- tools.py：按 Agent 职责 + 角色权限过滤的 function tools
- trace.py：每轮模型与工具调用记入 skills 引擎的审计体系

角色不再是 Agent，而是两个 Agent 的输入上下文（决定能填哪张表单、能读哪些资料）。
设计底线：规则引擎管确定性、模型管非确定性且全程可溯源、AI 决定字段而人决定确认。
"""
from sunflow.agent import sop_agent, work_agent
from sunflow.agent.loop import run, status
from sunflow.agent.tools import TOOL_SCHEMAS, execute, role_caps, tools_for

__all__ = ["run", "status", "tools_for", "role_caps", "execute", "TOOL_SCHEMAS",
           "sop_agent", "work_agent"]
