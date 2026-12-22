"""LLM 接入层：与规则库严格分工。

规则库决定字段（确定性、可回归），LLM 负责：
1. 节点确认前后的「话术生成」（对应原型 Chat 区消息）
2. 推断依据的解释性文本
3. 带 tools 的多轮对话（sunflow.agent 的 tool loop），模型只选工具、不直接写字段

默认 MockLLM（零依赖、确定性输出，验证产品思考不烧 token）；
设置 SUNFLOW_LLM_API_KEY / DASHSCOPE_API_KEY 后切换百炼（OpenAI 兼容）通道。
"""
from sunflow.llm.client import (
    BAILIAN_BASE_URL, DEFAULT_MODEL, LLMClient, MockLLM, build_llm, llm_config,
)

__all__ = ["LLMClient", "MockLLM", "build_llm", "llm_config",
           "BAILIAN_BASE_URL", "DEFAULT_MODEL"]
