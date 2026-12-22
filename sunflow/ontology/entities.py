"""实体本体：Lead（线索）、Opportunity（商机）、Contact（联系人）、Attachment（附件）。

实体只承载「已确认的事实」，所有待确认的候选值都走 FieldFill 管线。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Contact:
    name: str = ""
    title: str = ""
    phone: str = ""
    email: str = ""
    gender: str = ""


@dataclass
class Lead:
    """线索（SOP 前置环节的载体）。"""

    lead_id: str = ""
    name: str = ""                # 线索名称
    channel: str = ""             # 渠道来源
    contact: Contact = field(default_factory=Contact)
    requirement: str = ""         # 需求详情
    station_type: str = ""        # 电站类型
    solution_type: str = ""       # 解决方案类型
    address: str = ""
    region: str = ""
    status: str = "录入中"        # 录入中 → 已确认（入线索池）→ 已转商机

    def to_dict(self) -> dict[str, Any]:
        return {
            "lead_id": self.lead_id, "name": self.name, "channel": self.channel,
            "contact": vars(self.contact), "requirement": self.requirement,
            "station_type": self.station_type, "solution_type": self.solution_type,
            "address": self.address, "region": self.region, "status": self.status,
        }


@dataclass
class Opportunity:
    """商机（正式 SOP 6 节点的载体）。"""

    opp_id: str = ""
    name: str = ""
    sop_template: str = ""        # 转商机时由规则匹配确定
    business_model: str = ""      # PPA PRO / EPC …
    solution_type: str = ""
    region: str = ""
    customer: str = ""
    stage: str = ""               # 当前 SOP 节点
    signed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return vars(self).copy()


@dataclass
class Attachment:
    """CRM 附件库中的已归档原件。"""

    file_id: str
    name: str
    kind: str = "pdf"             # pdf | jpg | zip | xlsx …
    archived_from: str = ""       # 归档来源（10-14 邮件附件 / 现场勘察 …）
    size: str = ""
