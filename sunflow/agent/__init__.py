"""Agent 能力层：本地 tool-use loop（模型选工具，工具在本地执行）。

- tools.py：把 crm.skill.invoke 与只读数据接口暴露成 function tools，按角色权限过滤
- loop.py：多轮 tool loop，轮次/总超时预算，无 key 或异常时降级确定性文本
- trace.py：每轮模型与工具调用记入 skills 引擎的审计体系

设计底线：规则引擎管确定性、模型管非确定性且全程可溯源、AI 决定字段而人决定确认。
"""
from sunflow.agent.loop import run, status
from sunflow.agent.tools import TOOL_SCHEMAS, execute, role_caps, tools_for

__all__ = ["run", "status", "tools_for", "role_caps", "execute", "TOOL_SCHEMAS"]
