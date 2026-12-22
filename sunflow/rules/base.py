"""规则库核心抽象：Rule / Fill / RuleContext / RuleEngine。"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from typing import Any, Iterable

from sunflow.ontology.enums import FieldMode
from sunflow.ontology.fields import FieldSpec
from sunflow.ontology.provenance import SourceLibrary, SourceRef


@dataclass(frozen=True)
class Fill:
    """规则的一次产出：某字段的一个候选填充。"""

    spec: FieldSpec
    value: Any
    mode: FieldMode
    provenance: SourceRef | None = None
    note: str = ""
    rule_id: str = ""      # 由 RuleEngine.execute 回填：哪条规则填的（供按来源分组展示）
    rule_name: str = ""    # 规则中文名，如「电费账单提取」

    def to_dict(self) -> dict[str, Any]:
        """与 FieldFill.to_dict 同构，供 LangGraph 状态与确认 payload 使用。"""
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
            "rule_id": self.rule_id,
            "rule_name": self.rule_name,
            "confirmed": False,
        }


class RuleContext:
    """规则执行的只读上下文（含已确认字段，供 CALC 类规则复算）。"""

    def __init__(
        self,
        node: str,
        world: dict[str, Any],
        sources: SourceLibrary,
        confirmed: dict[str, Any] | None = None,
    ) -> None:
        self.node = node
        self.world = world            # {"lead": …, "opportunity": …, "attachments": …}
        self.sources = sources
        self.confirmed = confirmed or {}

    def lead(self) -> dict[str, Any]:
        return self.world.get("lead", {})

    def opportunity(self) -> dict[str, Any]:
        return self.world.get("opportunity", {})


class Rule(ABC):
    """一条 AI 执行规则。applies_to 声明生效节点（"*" 表示全部）。"""

    id: str = ""
    name: str = ""
    priority: int = 100          # 数值越小越先执行；同字段以高优先级（小数值）为准
    applies_to: tuple[str, ...] = ("*",)

    @abstractmethod
    def run(self, ctx: RuleContext) -> list[Fill]:
        """产出若干候选填充；无产出返回空列表。"""

    def matches(self, node: str) -> bool:
        return "*" in self.applies_to or node in self.applies_to


class RuleEngine:
    """规则引擎：按节点聚合规则产出，去重（同字段取优先级最高者）。"""

    def __init__(self, rules: Iterable[Rule]) -> None:
        self.rules: list[Rule] = sorted(rules, key=lambda r: r.priority)

    def execute(self, node: str, ctx: RuleContext) -> list[Fill]:
        picked: dict[str, Fill] = {}
        prio: dict[str, int] = {}
        for rule in self.rules:
            if not rule.matches(node):
                continue
            for fill in rule.run(ctx):
                if fill.spec.node and fill.spec.node != node:
                    continue  # 防御：规则不得跨节点写字段
                prev_prio = prio.get(fill.spec.name)
                if prev_prio is None or rule.priority < prev_prio:
                    picked[fill.spec.name] = replace(fill, rule_id=rule.id, rule_name=rule.name)
                    prio[fill.spec.name] = rule.priority
        # 排序：静默 → 建议 → 计算 → 手动，展示顺序稳定
        order = {FieldMode.SILENT: 0, FieldMode.SUGGEST: 1, FieldMode.CALC: 2, FieldMode.MANUAL: 3}
        return sorted(picked.values(), key=lambda f: (order[f.mode], f.spec.name))

    def describe(self, node: str) -> list[str]:
        return [f"{r.id} · {r.name}" for r in self.rules if r.matches(node)]
