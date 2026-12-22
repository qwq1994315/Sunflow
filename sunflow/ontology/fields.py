"""字段本体：字段规格（FieldSpec）与字段填充（FieldFill）。

FieldSpec 描述「应该有什么」——节点表单的字段契约；
FieldFill 描述「实际填了什么」——值 + 填充模式 + 溯源 + 确认状态。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sunflow.ontology.enums import FieldMode
from sunflow.ontology.provenance import SourceRef


@dataclass(frozen=True)
class FieldSpec:
    """字段规格：某节点表单中的一个字段。"""

    name: str                 # 机器名，如 grid_voltage
    label: str                # 展示名，如「并网电压」
    type: str = "text"        # text | number | select | multi | upload
    required: bool = False
    node: str = ""            # 归属 SOP 节点 key（lead/convert 或 6 节点）
    options: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name, "label": self.label, "type": self.type,
            "required": self.required, "node": self.node,
            "options": list(self.options),
        }


@dataclass
class FieldFill:
    """字段填充：规则库的一次产出（值 + 来源 + 模式 + 确认状态）。"""

    spec: FieldSpec
    value: Any
    mode: FieldMode
    provenance: SourceRef | None = None
    note: str = ""            # 规则说明，如「按账单抬头提取」
    confirmed: bool = False

    # ---- 序列化（LangGraph 状态要求可序列化） ----
    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.spec.name,
            "label": self.spec.label,
            "node": self.spec.node,
            "type": self.spec.type,
            "required": self.spec.required,
            "value": self.value,
            "mode": self.mode.value,
            "provenance": self.provenance.to_dict() if self.provenance else None,
            "note": self.note,
            "confirmed": self.confirmed,
        }

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "FieldFill":
        spec = FieldSpec(
            name=d["field"], label=d["label"], node=d.get("node", ""),
            type=d.get("type", "text"), required=d.get("required", False),
        )
        prov = SourceRef.from_dict(d["provenance"]) if d.get("provenance") else None
        return FieldFill(
            spec=spec, value=d.get("value"), mode=FieldMode(d.get("mode", "manual")),
            provenance=prov, note=d.get("note", ""), confirmed=d.get("confirmed", False),
        )

    # ---- 展示 ----
    def provenance_brief(self) -> str:
        return self.provenance.brief() if self.provenance else "（无来源 · 手动）"

    def mode_badge(self) -> str:
        return {
            FieldMode.SILENT: "✦ 静默填充",
            FieldMode.SUGGEST: "✦ AI 建议",
            FieldMode.CALC: "✦ AI 计算",
            FieldMode.MANUAL: "🖐 无数据源",
        }[self.mode]
