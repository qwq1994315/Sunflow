"""预装 Skill 能力层：注册表 / 执行引擎 / 输入适配。

对外入口见 engine.invoke / engine.prefill / engine.override / engine.audit。
协议 spec/contracts/skill-call.schema.json；规则 MOD-11。
"""
from . import catalog, engine, sources

__all__ = ["catalog", "engine", "sources"]
