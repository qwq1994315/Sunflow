"""本体枚举：角色、字段填充模式、溯源类型、节点状态。"""
from enum import Enum


class Role(str, Enum):
    """SOP 参与角色（按真实 SOP 全景图 2026-11-03 再修订版，共 10 个）。

    前置：销管 / 内部销售经理录入线索；内部销售经理转商机（锁定 SOP）。
    正式 6 阶段内各子任务由不同角色接力（见 sops.meta.SOP_TASKS）。
    注：内部销售经理与销售为同一角色，统称内部销售经理（ISM）。
    """

    ISM = "ISM"    # 内部销售经理：录入线索、转商机、初步沟通、报价单签署、尽调收资、意向合同签署、签约完成
    SM = "SM"      # 销管：录入线索（与 ISM 共同）、初步沟通审核
    IQ = "IQ"      # 内部报价员：报价任务认领、生成报价单、分配踏勘
    SST = "SST"    # 踏勘技术员：踏勘接单、维护踏勘结果
    SOL = "SOL"    # 解决方案负责人：分配解决方案人员（固定）、解决方案输出（指定人员）
    PMO = "PMO"    # PMO：完善项目资料、线下投决
    FL = "FL"      # 法务：法务合规评估
    FIN = "FIN"    # 财务：财务合规评估
    DES = "DES"    # 设计人员：技经评估
    PM = "PM"      # PM：立项


class FieldMode(str, Enum):
    """AI 执行规则对字段的四种介入方式（对应原型的四类徽标）。

    - SILENT  AI 静默填充：高置信、有原始记录，直接写入无需人工确认
    - SUGGEST AI 建议：有据可查但需人工确认/可改选
    - CALC    AI 计算：由已确认字段推导（可复算），属推断
    - MANUAL  无数据源：CRM 与纪要中都没有，AI 不预填，仅手动录入
    """

    SILENT = "silent"
    SUGGEST = "suggest"
    CALC = "calc"
    MANUAL = "manual"


class ProvenanceKind(str, Enum):
    """字段值溯源的来源类型。"""

    OCR = "ocr"                     # 名片/文件 OCR 识别
    RECORD = "record"               # 沟通记录（电话/邮件/展会纪要）
    ATTACHMENT = "attachment"       # CRM 附件库已归档原件
    RULE = "rule"                   # 规则引擎（如 SOP 模板匹配）
    LLM = "llm_inference"           # 模型推断（无原始文件）
    MANUAL = "manual"               # 人工录入


class NodeStatus(str, Enum):
    """SOP 节点执行状态。"""

    PENDING = "pending"
    ACTIVE = "active"
    DONE = "done"
