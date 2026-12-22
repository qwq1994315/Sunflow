"""LLM 接入层：与规则库严格分工。

规则库决定字段（确定性、可回归），LLM 负责：
1. 节点确认前后的「话术生成」（对应原型 Chat 区消息）
2. 推断依据的解释性文本

默认 MockLLM（零依赖、确定性输出，验证产品思考不烧 token）；
设置环境变量后切换 OpenAI 兼容通道。
"""
from sunflow.llm.client import LLMClient, MockLLM, build_llm

__all__ = ["LLMClient", "MockLLM", "build_llm"]
