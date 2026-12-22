"""本体定义层（Ontology）。

AI Native 产品的第一块地基：先定义「世界里有什么」，再谈 Agent 与 SOP。
本模块回答三个问题：
1. 有哪些实体（Lead / Opportunity / Contact / 附件…）
2. 实体上有哪些字段（FieldSpec：类型、必填、归属节点）
3. 每个字段值的来源是什么（Provenance：溯源，AI Native 的信任基础）
"""
from sunflow.ontology.enums import FieldMode, NodeStatus, ProvenanceKind, Role
from sunflow.ontology.provenance import SourceRef, SourceLibrary
from sunflow.ontology.fields import FieldFill, FieldSpec
from sunflow.ontology.entities import Attachment, Contact, Lead, Opportunity

__all__ = [
    "FieldMode", "NodeStatus", "ProvenanceKind", "Role",
    "SourceRef", "SourceLibrary", "FieldSpec", "FieldFill",
    "Lead", "Opportunity", "Contact", "Attachment",
]
