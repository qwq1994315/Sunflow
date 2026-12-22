"""LLM 客户端：MockLLM（默认，确定性）与 OpenAICompatibleLLM（可选）。

分工（与规则库严格区分）：
  - node_intro / infer_explain：只产文本，不写字段（原有能力）
  - chat：带 tools 的多轮通道，供 sunflow.agent 的 tool loop 使用

百炼（阿里云 Model Studio）走 OpenAI 兼容模式即可，无需额外 SDK：
    SUNFLOW_LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
    SUNFLOW_LLM_API_KEY=sk-…        （也接受 DASHSCOPE_API_KEY）
    SUNFLOW_LLM_MODEL=qwen-plus     （支持 function calling / tools）

密钥只从环境变量读取；服务启动入口会调用 load_dotenv() 载入项目根目录 .env
（不覆盖已有环境变量）。纯库调用与回归测试不自动加载，保证零 token 可复现。
.env 已在 .gitignore 中排除，绝不进仓库，也不出现在 llm_config() 的返回值里。
"""
from __future__ import annotations

import os
from typing import Any, Protocol

from sunflow.agents.registry import node_owner_agent
from sunflow.ontology.fields import FieldFill

# 百炼华北2（北京）OpenAI 兼容端点；新加坡地域改用
# https://dashscope-intl.aliyuncs.com/compatible-mode/v1
BAILIAN_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEFAULT_MODEL = "qwen-plus"


def load_dotenv() -> None:
    """轻量载入项目根目录 .env（无需 python-dotenv），不覆盖已有环境变量。"""
    if os.environ.get("SUNFLOW_LLM_API_KEY") or os.environ.get("DASHSCOPE_API_KEY"):
        return
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env")
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = (part.strip() for part in line.split("=", 1))
                val = val.strip('"').strip("'")
                if key and val and key not in os.environ:
                    os.environ[key] = val
    except OSError:
        pass


def _fill_dict(fill: Any) -> dict[str, Any]:
    """FieldFill 与 rules.base.Fill 的 to_dict 同构，统一取数，不依赖展示方法。"""
    return fill.to_dict() if hasattr(fill, "to_dict") else dict(fill)


def _fill_brief(fill: Any) -> str:
    d = _fill_dict(fill)
    prov = d.get("provenance")
    src = ((prov.get("ref_id") or prov.get("title") or "（无来源 · 手动）")
           if isinstance(prov, dict) else (str(prov) if prov else "（无来源 · 手动）"))
    return f"- {d.get('label')}: {d.get('value')!r}（模式 {d.get('mode')} · 溯源 {src}）"


def llm_config() -> dict[str, Any]:
    """当前通道配置（供 /api/agent/status 展示，绝不返回密钥明文）。"""
    key = os.environ.get("SUNFLOW_LLM_API_KEY") or os.environ.get("DASHSCOPE_API_KEY") or ""
    base = os.environ.get("SUNFLOW_LLM_BASE_URL", BAILIAN_BASE_URL)
    return {
        "base_url": base,
        "model": os.environ.get("SUNFLOW_LLM_MODEL", DEFAULT_MODEL),
        "api_key_set": bool(key),
        "api_key_source": ("SUNFLOW_LLM_API_KEY" if os.environ.get("SUNFLOW_LLM_API_KEY")
                           else "DASHSCOPE_API_KEY" if os.environ.get("DASHSCOPE_API_KEY") else None),
        "provider": "bailian" if "dashscope" in base else "openai-compatible",
    }


class LLMClient(Protocol):
    """LLM 通道协议：节点话术 + 推断解释 + 带工具的对话。不直接写字段。"""

    def node_intro(self, node: str, label: str, fills: list[FieldFill]) -> str: ...

    def infer_explain(self, node: str, fill: FieldFill) -> str: ...

    def chat(self, messages: list[dict[str, Any]],
             tools: list[dict[str, Any]] | None = None) -> dict[str, Any]: ...


class MockLLM:
    """确定性模拟通道：产品思考验证阶段的主力，保证回归可复现。

    chat() 明确返回「不支持工具」的信号，Agent loop 据此走降级路径，
    因此没有 key 时全链路仍然可测、可复现。
    """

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

    def chat(self, messages: list[dict[str, Any]],
             tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        # 无模型时仍给一段确定性文本，绝不假装有 tool_calls
        last = next((m.get("content", "") for m in reversed(messages)
                     if m.get("role") == "user"), "")
        return {"role": "assistant",
                "content": f"[确定性降级] 未配置模型通道，无法自主编排工具。已收到：{str(last)[:80]}。",
                "tool_calls": [], "mock": True}


class OpenAICompatibleLLM:
    """OpenAI 兼容通道（百炼 Qwen / DeepSeek / GLM / OpenAI 均可）。"""

    def __init__(self) -> None:
        from openai import OpenAI  # 延迟导入，可选依赖
        key = os.environ.get("SUNFLOW_LLM_API_KEY") or os.environ.get("DASHSCOPE_API_KEY")
        if not key:
            raise RuntimeError("缺少 SUNFLOW_LLM_API_KEY / DASHSCOPE_API_KEY")
        self._client = OpenAI(
            base_url=os.environ.get("SUNFLOW_LLM_BASE_URL", BAILIAN_BASE_URL),
            api_key=key,
            timeout=float(os.environ.get("SUNFLOW_LLM_TIMEOUT", "20")),
            max_retries=0,
        )
        self._model = os.environ.get("SUNFLOW_LLM_MODEL", DEFAULT_MODEL)
        self._temperature = float(os.environ.get("SUNFLOW_LLM_TEMPERATURE", "0.3"))

    def chat(self, messages: list[dict[str, Any]],
             tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """统一返回 dict，屏蔽 SDK 版本差异；tool_calls 归一成 [{id,name,arguments}]。"""
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": self._temperature,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        resp = self._client.chat.completions.create(**kwargs)
        msg = resp.choices[0].message
        calls: list[dict[str, Any]] = []
        for tc in (getattr(msg, "tool_calls", None) or []):
            fn = getattr(tc, "function", None)
            calls.append({
                "id": getattr(tc, "id", "") or "",
                "name": getattr(fn, "name", "") if fn else "",
                "arguments": getattr(fn, "arguments", "{}") if fn else "{}",
            })
        usage = getattr(resp, "usage", None)
        return {
            "role": "assistant",
            "content": getattr(msg, "content", None) or "",
            "tool_calls": calls,
            "model": getattr(resp, "model", self._model),
            "usage": {"prompt_tokens": getattr(usage, "prompt_tokens", 0),
                      "completion_tokens": getattr(usage, "completion_tokens", 0)} if usage else None,
            "mock": False,
        }

    def _complete(self, system: str, user: str) -> str:
        out = self.chat([{"role": "system", "content": system},
                         {"role": "user", "content": user}])
        return (out.get("content") or "").strip()

    def node_intro(self, node: str, label: str, fills: list[FieldFill]) -> str:
        agent = node_owner_agent(node)
        lines = "\n".join(_fill_brief(f) for f in fills)
        return self._complete(
            "你是 SunFlow CRM 的 AI 助理，用简洁中文向经办人播报节点开场，"
            "说明 AI 预填的构成与溯源可信度，不超过 3 句话。",
            f"节点「{label}」（负责角色 {agent.brief()}），预填字段如下：\n{lines}",
        )

    def infer_explain(self, node: str, fill: FieldFill) -> str:
        d = _fill_dict(fill)
        prov = d.get("provenance")
        src = (prov.get("ref_id") if isinstance(prov, dict) else str(prov)) or "（无来源）"
        return self._complete(
            "你是 SunFlow CRM 的 AI 助理，用一句话解释某字段预填值的来源与可信度。",
            f"字段「{d.get('label')}」值 {d.get('value')!r}，模式 {d.get('mode')}，"
            f"溯源 {src}，备注 {d.get('note', '')}",
        )


def build_llm() -> LLMClient:
    """工厂：配置了 API Key 且 SDK 可用则走真实通道，否则 Mock。"""
    if os.environ.get("SUNFLOW_LLM_API_KEY") or os.environ.get("DASHSCOPE_API_KEY"):
        try:
            return OpenAICompatibleLLM()
        except Exception:  # 缺 openai 包、key 无效等
            pass
    return MockLLM()
