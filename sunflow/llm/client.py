"""LLM 客户端：MockLLM（默认，确定性）与 OpenAICompatibleLLM（可选）。"""
from __future__ import annotations

import os
from typing import Protocol

from sunflow.agents.registry import node_owner_agent
from sunflow.ontology.fields import FieldFill


class LLMClient(Protocol):
    """LLM 通道协议：节点话术 + 推断解释。不写字段，只产文本。"""

    def node_intro(self, node: str, label: str, fills: list[FieldFill]) -> str: ...

    def infer_explain(self, node: str, fill: FieldFill) -> str: ...


class MockLLM:
    """确定性模拟通道：产品思考验证阶段的主力，保证回归可复现。"""

    def node_intro(self, node: str, label: str, fills: list[FieldFill]) -> str:
        agent = node_owner_agent(node)
        silent = sum(1 for f in fills if f.mode.value == "silent")
        suggest = sum(1 for f in fills if f.mode.value == "suggest")
        calc = sum(1 for f in fills if f.mode.value == "calc")
        manual = sum(1 for f in fills if f.mode.value == "manual")
        parts = [f"已打开「{label}」节点，由 {agent.brief()} 负责。"]
        bits = []
        if silent:
            bits.append(f"静默填充 {silent} 项")
        if suggest:
            bits.append(f"AI 建议 {suggest} 项待确认")
        if calc:
            bits.append(f"AI 计算 {calc} 项（可复算）")
        if manual:
            bits.append(f"{manual} 项无数据源需手动录入")
        if bits:
            parts.append("规则库产出：" + "，".join(bits) + "。")
        parts.append("每项预填均带来源溯源，可点开原始记录核对。")
        return "".join(parts)

    def infer_explain(self, node: str, fill: FieldFill) -> str:
        if fill.provenance is None:
            return "该项无数据源，AI 不做预填，请手动录入。"
        if fill.provenance.verdict == "real":
            return f"取自 {fill.provenance.title}，可逐字核对。"
        return f"由 {fill.provenance.title} 推导（{fill.note}），属推断值，请确认后再提交。"


class OpenAICompatibleLLM:
    """OpenAI 兼容通道（DeepSeek / Qwen / GLM / OpenAI 均可）。

    环境变量：
        SUNFLOW_LLM_BASE_URL  https://api.deepseek.com/v1 等
        SUNFLOW_LLM_API_KEY   sk-…
        SUNFLOW_LLM_MODEL     deepseek-chat 等
    """

    def __init__(self) -> None:
        from openai import OpenAI  # 延迟导入，可选依赖
        self._client = OpenAI(
            base_url=os.environ.get("SUNFLOW_LLM_BASE_URL", "https://api.openai.com/v1"),
            api_key=os.environ["SUNFLOW_LLM_API_KEY"],
        )
        self._model = os.environ.get("SUNFLOW_LLM_MODEL", "gpt-4o-mini")

    def _complete(self, system: str, user: str) -> str:
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0.3,
        )
        return (resp.choices[0].message.content or "").strip()

    def node_intro(self, node: str, label: str, fills: list[FieldFill]) -> str:
        agent = node_owner_agent(node)
        lines = "\n".join(
            f"- {f.spec.label}: {f.value!r}（{f.mode_badge()} · 溯源 {f.provenance_brief()}）"
            for f in fills
        )
        return self._complete(
            "你是 SunFlow CRM 的 AI 助理，用简洁中文向经办人播报节点开场，"
            "说明 AI 预填的构成与溯源可信度，不超过 3 句话。",
            f"节点「{label}」（负责角色 {agent.brief()}），预填字段如下：\n{lines}",
        )

    def infer_explain(self, node: str, fill: FieldFill) -> str:
        return self._complete(
            "你是 SunFlow CRM 的 AI 助理，用一句话解释某字段预填值的来源与可信度。",
            f"字段「{fill.spec.label}」值 {fill.value!r}，模式 {fill.mode.value}，"
            f"溯源 {fill.provenance_brief()}，备注 {fill.note}",
        )


def build_llm() -> LLMClient:
    """工厂：配置了 API Key 则走真实通道，否则 Mock。"""
    if os.environ.get("SUNFLOW_LLM_API_KEY"):
        try:
            return OpenAICompatibleLLM()
        except Exception:  # 缺 openai 包等
            pass
    return MockLLM()
