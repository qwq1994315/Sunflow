"""AI 执行规则库（Rules Engine）。

职责边界（与 LLM 层严格分工）：
- 规则库决定「字段填什么、以什么模式填、溯源到哪条记录」——确定性、可回归测试；
- LLM 层只负责表达与推理（生成确认话术、解释推断依据），不直接写字段。

四种模式（FieldMode）：静默填充 / AI 建议 / AI 计算 / 无数据源手动。
"""
from sunflow.rules.base import Fill, Rule, RuleContext, RuleEngine
from sunflow.rules.builtin import build_default_engine

__all__ = ["Fill", "Rule", "RuleContext", "RuleEngine", "build_default_engine"]
