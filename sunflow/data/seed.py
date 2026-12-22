"""种子数据：华威科技线索（对齐产品原型的演示剧本）。

world      = 本体实体的初始投影（未确认状态）
sources    = 来源库（卡片 OCR / 沟通记录 / 账单 / 卫星测绘 / 规则日志…）
"""
from __future__ import annotations

from sunflow.ontology.enums import ProvenanceKind
from sunflow.ontology.provenance import SourceLibrary, SourceRef

_CACHE: tuple[dict, SourceLibrary] | None = None


def _build_sources() -> SourceLibrary:
    lib = SourceLibrary()
    add = lib.add

    add(SourceRef(
        ref_id="CARD-001", kind=ProvenanceKind.OCR,
        title="L. Ferrari · 华威科技 名片（正面）", verdict="real", confidence=0.97,
        excerpt=("HUAWEI TECH S.R.L.", "L. Ferrari · Responsabile Acquisti",
                 "+39 335 123 4567", "l.ferrari@huawei-tech.it", "Via Torino 21, 20123 Milano"),
        meta=(("采集", "2026-10-27 · 意大利能源展（Milano）"), ("录入", "陈晨（ISM）· 现场扫码 14:32"),
              ("归属", "线索 #L-2026-118")),
    ))
    add(SourceRef(
        ref_id="CARD-002", kind=ProvenanceKind.OCR,
        title="L. Ferrari 名片背面 · 手写备注", verdict="real", confidence=0.89,
        excerpt=("nuova pensilina ~1.000 m²", "autoconsumo + incentivi",
                 "~850.000 kWh/anno", "budget da definire"),
        meta=(("采集", "2026-10-27 · 与正面同批扫描"), ("说明", "手写估算，报价前需以账单复核")),
    ))
    add(SourceRef(
        ref_id="LEAD-118", kind=ProvenanceKind.RECORD,
        title="线索 #L-2026-118 · 录入存档", verdict="real",
        excerpt=("线索名称：华威科技 · 车棚光伏意向项目", "渠道来源：展会（10-27 意大利能源展）",
                 "状态：已确认 · 待转商机"),
        meta=(("录入时间", "2026-10-27 14:36"), ("录入人", "陈晨（ISM）")),
    ))
    add(SourceRef(
        ref_id="RULE-SOP-MATCH", kind=ProvenanceKind.RULE,
        title="SOP 模板自动匹配日志", verdict="infer",
        excerpt=("解决方案类型 = 车棚", "地区 = 意大利（Lombardia）",
                 "→ 匹配：商机-意大利_车棚_SOP V18",
                 "→ 节点流：初步沟通 ⇢ 测算与报价 ⇢ 踏勘和尽调 ⇢ 综合评估 ⇢ 意向合同签署 ⇢ 签约完成"),
        meta=(("规则", "SOP-MATCH-ITALY-V18"), ("触发", "线索转商机")),
    ))
    add(SourceRef(
        ref_id="BILL-001", kind=ProvenanceKind.ATTACHMENT,
        title="电费账单 · 2026-10", verdict="real",
        excerpt=("Intestatario: HONGFA MACCHINE S.R.L.", "Potenza impegnata: 400 V / 三相",
                 "Consumo annuo: ~1.42 GWh", "DSO: e-Distribuzione"),
        meta=(("归档", "CRM 附件库"), ("周期", "近 12 个月")),
    ))
    add(SourceRef(
        ref_id="SUR-AREA", kind=ProvenanceKind.ATTACHMENT,
        title="屋顶面积复核 · 卫星测绘报告", verdict="real",
        excerpt=("CRM 录入屋顶面积：1,112 m²", "卫星正射影像复核：1,068 m²", "偏差 4%（±5% 容差内，沿用 CRM 值）"),
        meta=(("测绘", "2026-10-18"), ("文件", "Ortofoto-正射影像图.tif")),
    ))
    add(SourceRef(
        ref_id="ATT-LIB", kind=ProvenanceKind.ATTACHMENT,
        title="CRM 附件库 · 收资与资信材料", verdict="real",
        excerpt=("消防合规证明-CPI.pdf", "屋顶上方照片-4张.zip", "屋顶下方照片-3张.zip",
                 "平面图.pdf", "电费账单.pdf"),
        meta=(("归档", "2026-10-08 ~ 10-18"), ("份数", "7 份必填附件全部已归档")),
    ))
    add(SourceRef(
        ref_id="RULE-PPA-CALC", kind=ProvenanceKind.RULE,
        title="PPA 电价双目标配比 · 计算规则", verdict="infer",
        excerpt=("目标函数：客户收益 × 公司 IRR 双目标", "锚点：当地电网 €0.13/kWh", "输出：€0.11/kWh"),
        meta=(("可复算", "是"), ("依赖", "面积 / 年用电量 / 辐照")),
    ))
    add(SourceRef(
        ref_id="QUOTE-CASE", kind=ProvenanceKind.RECORD,
        title="报价测算底稿 · 同园区案例", verdict="real",
        excerpt=("同园区成交案例：恒力纺织", "Milano 日照 1,248 kWh/m²·年"),
        meta=(("来源", "10-14 邮件初版方案 + CRM 收资记录"),),
    ))
    add(SourceRef(
        ref_id="SURVEY-DRAFT-001", kind=ProvenanceKind.ATTACHMENT,
        title="踏勘一组 · 现场草稿回填", verdict="real",
        excerpt=("建筑高度 6.5 m（激光测距）", "屋顶朝向 180°（正南）",
                 "坡度 5° · 彩钢瓦", "现场照片 12 张 · 结构图 1 份"),
        meta=(("回填", "踏勘一组 · 2026-10-31"), ("状态", "草稿 · 现场待确认")),
    ))
    add(SourceRef(
        ref_id="SOL-DOC", kind=ProvenanceKind.ATTACHMENT,
        title="意大利车棚解决方案 v2", verdict="infer",
        excerpt=("标准 PPA 模板 · 无条款修改", "IRR 8.6%（红线 8%）", "付款与开票条款合规"),
        meta=(("上传", "解决方案组 S"), ("版本", "v2")),
    ))
    add(SourceRef(
        ref_id="RULE-IRR", kind=ProvenanceKind.RULE,
        title="技经 IRR 红线比对规则", verdict="infer",
        excerpt=("IRR = 8.6%", "公司红线 = 8%", "8.6% > 8% → 通过"),
        meta=(("可复算", "是"),),
    ))
    add(SourceRef(
        ref_id="RULE-ARCHIVE", kind=ProvenanceKind.RULE,
        title="签约归档系统动作", verdict="real",
        excerpt=("正式合同编号生成 CT-2026-0421", "商机状态 → 已成单归档"),
        meta=(("执行", "系统自动"),),
    ))
    add(SourceRef(
        ref_id="RULE-IC-REVIEW", kind=ProvenanceKind.RULE,
        title="初步沟通提交 · 销管审核日志", verdict="infer",
        excerpt=("收资 6 项齐全（账单/面积/附件…）", "资信初筛无异常",
                 "→ 建议：审核通过（审核通过才开启测算与报价）"),
        meta=(("审核人", "吴销管（SM）"), ("规则", "IC-REVIEW-CHECKLIST")),
    ))
    add(SourceRef(
        ref_id="RULE-QUOTE-SIGN", kind=ProvenanceKind.RULE,
        title="报价单签署 · 任务日志", verdict="infer",
        excerpt=("报价单 v1 已发送客户", "客户回签确认 · 装机 245 kWp · PPA €0.11/kWh",
                 "→ 签署完成自动开启踏勘和尽调"),
        meta=(("签署人", "李工（IQ · 认领人）"),),
    ))
    add(SourceRef(
        ref_id="RULE-PROJECT-APPROVE", kind=ProvenanceKind.RULE,
        title="立项 · 系统动作日志", verdict="infer",
        excerpt=("投决结论：通过", "→ 立项完成 · 自动开启意向合同签署"),
        meta=(("立项人", "PMO"),),
    ))
    add(SourceRef(
        ref_id="SRC-NONE", kind=ProvenanceKind.MANUAL,
        title="无数据源", verdict="infer",
        excerpt=("CRM 与历史纪要中均无该值，AI 无法推断，不做预填"),
        meta=(("结论", "请手动录入"),),
    ))
    return lib


def _build_world() -> dict:
    return {
        "lead": {
            "lead_id": "L-2026-118",
            "name": "", "channel": "",
            "contact": {"name": "", "title": "", "phone": "", "email": ""},
            "requirement": "", "station_type": "", "solution_type": "",
            "address": "", "region": "", "status": "录入中",
        },
        "opportunity": {},
        "attachments": [
            {"file_id": "ATT-01", "name": "消防合规证明-CPI.pdf", "kind": "pdf", "archived_from": "10-14 邮件附件"},
            {"file_id": "ATT-02", "name": "屋顶上方照片-4张.zip", "kind": "zip", "archived_from": "10-18 现场勘察"},
            {"file_id": "ATT-03", "name": "屋顶下方照片-3张.zip", "kind": "zip", "archived_from": "10-18 现场勘察"},
            {"file_id": "ATT-04", "name": "Ortofoto-正射影像图.tif", "kind": "tif", "archived_from": "卫星测绘"},
            {"file_id": "ATT-05", "name": "平面图.pdf", "kind": "pdf", "archived_from": "CRM 附件库"},
            {"file_id": "ATT-06", "name": "电费账单.pdf", "kind": "pdf", "archived_from": "客户提供 · 同步自收资"},
            {"file_id": "ATT-07", "name": "隐私声明及同意书-签署版.pdf", "kind": "pdf", "archived_from": "10-08 商机创建"},
        ],
    }


def get_seed() -> tuple[dict, SourceLibrary]:
    """获取（缓存的）种子世界与来源库。"""
    global _CACHE
    if _CACHE is None:
        _CACHE = (_build_world(), _build_sources())
    return _CACHE


def reset_seed() -> None:
    """重置缓存（测试用）。"""
    global _CACHE
    _CACHE = None
