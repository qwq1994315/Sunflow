"""溯源（Provenance）：每个字段值「从哪来」。

AI Native 的信任基础不是「AI 说得像」，而是每个预填值都能点开一条
原始记录 / 文件 / 规则日志，并诚实区分：
- real  ：有原始记录或文件，可逐字核对
- infer ：AI 推断 / 规则推导，无原始文件，仅列依据
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sunflow.ontology.enums import ProvenanceKind


@dataclass(frozen=True)
class SourceRef:
    """一条不可变的来源引用。"""

    ref_id: str                       # 唯一 ID，如 CARD-001 / REC-2026-10-14 / RULE-SOP-MATCH
    kind: ProvenanceKind              # 来源类型
    title: str                        # 展示标题，如「L. Ferrari · 华威科技 名片（正面）」
    verdict: str = "real"             # real | infer
    excerpt: tuple[str, ...] = ()     # 原始内容摘录（逐行）
    meta: tuple[tuple[str, str], ...] = ()  # 元信息 [(k, v), ...]
    confidence: float | None = None   # OCR/识别置信度（infer 类可为 None）

    def to_dict(self) -> dict[str, Any]:
        return {
            "ref_id": self.ref_id,
            "kind": self.kind.value,
            "title": self.title,
            "verdict": self.verdict,
            "excerpt": list(self.excerpt),
            "meta": [[k, v] for k, v in self.meta],
            "confidence": self.confidence,
        }

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "SourceRef":
        return SourceRef(
            ref_id=d["ref_id"],
            kind=ProvenanceKind(d["kind"]),
            title=d["title"],
            verdict=d.get("verdict", "infer"),
            excerpt=tuple(d.get("excerpt", [])),
            meta=tuple((k, v) for k, v in d.get("meta", [])),
            confidence=d.get("confidence"),
        )

    def brief(self) -> str:
        """一行式溯源摘要，供 CLI/事件流展示。"""
        tag = {"ocr": "OCR", "record": "沟通记录", "attachment": "附件库",
               "rule": "规则引擎", "llm_inference": "AI 推断", "manual": "人工"}[self.kind.value]
        conf = f" · 置信 {self.confidence:.2f}" if self.confidence is not None else ""
        return f"[{self.ref_id} {tag} · {self.verdict}]{conf}"


class SourceLibrary:
    """来源库：注册所有可引用的来源实体，供规则库产出 FieldFill 时取用。"""

    def __init__(self) -> None:
        self._refs: dict[str, SourceRef] = {}

    def add(self, ref: SourceRef) -> SourceRef:
        self._refs[ref.ref_id] = ref
        return ref

    def get(self, ref_id: str) -> SourceRef | None:
        return self._refs.get(ref_id)

    def require(self, ref_id: str) -> SourceRef:
        ref = self._refs.get(ref_id)
        if ref is None:
            raise KeyError(f"来源未注册: {ref_id}")
        return ref

    def all(self) -> list[SourceRef]:
        return list(self._refs.values())
