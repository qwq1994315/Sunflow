"""内置规则集：把产品原型里的 AI 预填行为固化为可测试的规则。

规则挂接在 SOP 子任务上（applies_to = 子任务 key），由该子任务的负责角色确认。

规则 ID 汇总（按子任务归属）：
- 前置 lead（销管/ISM）：
  R-CARD-FRONT 名片正面 OCR 带入（静默） · R-CARD-BACK 名片背面手写备注（建议）
  R-LEAD-INPUT 线索无源字段（手动）
- 前置 convert（ISM）：R-LEAD-CARRY 线索带入（静默） · R-SOP-MATCH SOP 模板匹配
- ic.submit（ISM · 完成初步沟通）：
  R-BILL 电费账单提取 · R-AREA 卫星测绘面积复核 · R-ARCHIVE CRM 附件库归档带入
- ic.review（SM · 销管审核）：R-IC-REVIEW 初步沟通审核预判
- quote.generate（IQ · 生成报价单）：R-QUOTE-CALC 装机测算与 PPA 双目标配比
- quote.sign（IQ · 报价单签署）：R-QUOTE-SIGN 报价单签署登记
- survey.result（SST · 维护踏勘结果）：R-SURVEY 踏勘草稿回填
- survey.dd（IQ · 尽调收资）：R-DD 尽调收资清单带入（与 SST 的踏勘链并行）
- assess.assign（SOL · 分配解决方案人员）：auto 系统动作（固定人员），无规则
- assess.solution（DES · 解决方案输出）：R-SOL-OUT 解决方案版本带入
- assess.material（PMO · 完善项目资料）：R-MATERIAL 项目资料缺项登记（手动）
- assess.legal（FL · 法务合规评估）：R-LEGAL 法务合规预判
- assess.finance（FIN · 财务合规评估）：R-FINANCE 财务合规预判
- assess.tech（DES · 技经评估）：R-IRR 技经 IRR 红线复核
- assess.decision（PMO · 线下投决）：R-DECISION 投决结论预填
- assess.approve（PM · 立项）：R-APPROVE 立项登记
- contract.sign（ISM · 意向合同签署）：R-CONTRACT 意向合同（模板 + 报价带入）
- closing.sign（ISM · 完成正式签约）：R-CLOSING 签约归档（系统生成）
"""
from __future__ import annotations

from sunflow.ontology.enums import FieldMode
from sunflow.ontology.fields import FieldSpec
from sunflow.ontology.provenance import SourceLibrary
from sunflow.rules.base import Fill, Rule, RuleContext, RuleEngine

SPEC = FieldSpec  # 简写


# ---------------- 前置：录入线索（销管 / ISM） ----------------

class CardFrontOCR(Rule):
    id = "R-CARD-FRONT"
    name = "名片正面 OCR 带入"
    priority = 10
    applies_to = ("lead",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("CARD-001")
        if src is None:
            return []
        return [
            Fill(SPEC("lead_name", "线索名称", "text", True, "lead"), "华威科技 · 车棚光伏意向项目",
                 FieldMode.SILENT, src, "名片公司名 + 背面需求合成"),
            Fill(SPEC("channel", "渠道来源", "select", True, "lead",
                      ("展会", "官网", "陌拜", "转介绍")), "展会",
                 FieldMode.SILENT, src, "展会现场采集 → 渠道自动判定"),
            Fill(SPEC("contact_name", "联系人姓名", "text", True, "lead"), "L. Ferrari",
                 FieldMode.SILENT, src, "名片 OCR"),
            Fill(SPEC("contact_title", "联系人职务", "text", True, "lead"), "采购部经理",
                 FieldMode.SILENT, src, "Responsabile Acquisti"),
            Fill(SPEC("contact_phone", "联系电话", "text", True, "lead"), "+39 335 123 4567",
                 FieldMode.SILENT, src, "名片 OCR"),
            Fill(SPEC("contact_email", "联系邮箱", "text", True, "lead"), "l.ferrari@huawei-tech.it",
                 FieldMode.SILENT, src, "名片 OCR"),
        ]


class CardBackNotes(Rule):
    id = "R-CARD-BACK"
    name = "名片背面手写备注带入"
    priority = 20
    applies_to = ("lead",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("CARD-002")
        if src is None:
            return []
        return [
            Fill(SPEC("requirement", "需求详情", "text", True, "lead"),
                 "厂房新建车棚约 1,000 m²，自发自用 + 参与激励政策，年用电约 85 万 kWh",
                 FieldMode.SUGGEST, src, "手写估算，报价前需以电费账单复核"),
            Fill(SPEC("station_type", "电站类型", "select", True, "lead",
                      ("屋顶", "车棚", "地面")), "车棚",
                 FieldMode.SUGGEST, src, "nuova pensilina → 车棚"),
            Fill(SPEC("solution_type", "解决方案类型", "select", True, "lead",
                      ("车棚", "屋顶", "地面")), "车棚",
                 FieldMode.SUGGEST, src, "与电站类型联动"),
        ]


class LeadManualFields(Rule):
    id = "R-LEAD-INPUT"
    name = "线索无源字段（手动）"
    priority = 900
    applies_to = ("lead",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        none = ctx.sources.get("SRC-NONE")
        return [
            Fill(SPEC("business_model", "业务模式", "select", True, "lead",
                      ("PPA PRO", "EPC", "PPA")), "", FieldMode.MANUAL, none,
                 "CRM 与纪要中均无该值，AI 不预填"),
            Fill(SPEC("address", "项目地址", "text", True, "lead"), "", FieldMode.MANUAL, none,
                 "名片地址为公司注册地，非项目地址，不做推断"),
            Fill(SPEC("region", "地区", "text", True, "lead"), "", FieldMode.MANUAL, none,
                 "需人工确认大区"),
        ]


# ---------------- 前置：线索转商机（ISM · 锁定 SOP） ----------------

class LeadCarryOver(Rule):
    id = "R-LEAD-CARRY"
    name = "线索带入（已确认线索复制）"
    priority = 10
    applies_to = ("convert",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("LEAD-118")
        lead = ctx.lead()
        if src is None or not lead:
            return []
        return [
            Fill(SPEC("opp_name", "商机名称", "text", True, "convert"),
                 lead.get("name", ""), FieldMode.SILENT, src, "商机名称 = 线索名称原值"),
            Fill(SPEC("customer", "客户档案", "text", True, "convert"),
                 "华威科技（HUAWEI TECH S.R.L.）", FieldMode.SILENT, src, "线索单建档"),
            Fill(SPEC("opp_requirement", "需求详情", "text", True, "convert"),
                 lead.get("requirement", ""), FieldMode.SILENT, src, "线索带入"),
            Fill(SPEC("opp_station", "电站类型", "select", True, "convert",
                      ("屋顶", "车棚", "地面")), lead.get("station_type", ""),
                 FieldMode.SILENT, src, "线索带入"),
        ]


class SopTemplateMatch(Rule):
    id = "R-SOP-MATCH"
    name = "SOP 模板自动匹配"
    priority = 20
    applies_to = ("convert",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("RULE-SOP-MATCH")
        lead = ctx.lead()
        if src is None or not lead:
            return []
        return [
            Fill(SPEC("sop_template", "SOP 模板", "select", True, "convert",
                      ("商机-意大利_车棚_SOP V18", "商机-意大利_屋顶_SOP V15", "通用_SOP V9")),
                 "商机-意大利_车棚_SOP V18", FieldMode.SUGGEST, src,
                 "规则：解决方案类型=车棚 ∧ 地区=意大利 → 车棚 SOP V18（转商机时锁定）"),
        ]


# ---------------- 01 初步沟通 ----------------

class BillExtraction(Rule):
    id = "R-BILL"
    name = "电费账单提取"
    priority = 10
    applies_to = ("ic.submit",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("BILL-001")
        if src is None:
            return []
        return [
            Fill(SPEC("annual_usage", "年用电量", "number", True, "ic.submit"),
                 1_420_000, FieldMode.SUGGEST, src, "近 12 个月账单合计（kWh/年）"),
            Fill(SPEC("grid_voltage", "并网电压", "select", True, "ic.submit",
                      ("400 V / 三相", "230 V / 单相")), "400 V / 三相",
                 FieldMode.SUGGEST, src, "账单容量栏 Potenza impegnata"),
            Fill(SPEC("dso", "配电运营商", "text", True, "ic.submit"),
                 "e-Distribuzione", FieldMode.SUGGEST, src, "账单抬头 DSO"),
        ]


class SatelliteArea(Rule):
    id = "R-AREA"
    name = "卫星测绘面积复核"
    priority = 20
    applies_to = ("ic.submit",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("SUR-AREA")
        if src is None:
            return []
        return [
            Fill(SPEC("area", "可布置面积", "number", True, "ic.submit"),
                 1112, FieldMode.SUGGEST, src, "卫星正射影像复核，偏差 4% 在容差内，沿用 CRM 值（m²）"),
            Fill(SPEC("project_address", "项目地址", "text", True, "ic.submit"),
                 "Via Torino 21, 20123 Milano, Italy", FieldMode.SUGGEST, src, "收资记录 + 卫星定位"),
        ]


class ArchivePrefill(Rule):
    id = "R-ARCHIVE"
    name = "CRM 附件库已归档带入"
    priority = 30
    applies_to = ("ic.submit",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("ATT-LIB")
        files = ctx.world.get("attachments", [])
        names = "、".join(f.get("name", "") for f in files[:4]) or "（无）"
        return [
            Fill(SPEC("attachments", "资信与场地附件", "upload", True, "ic.submit"),
                 names, FieldMode.SILENT, src, f"CRM 附件库已归档 {len(files)} 份，无需重复上传"),
        ]


class IcReviewPrefill(Rule):
    id = "R-IC-REVIEW"
    name = "初步沟通审核预判（销管）"
    priority = 10
    applies_to = ("ic.review",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("RULE-IC-REVIEW")
        if src is None:
            return []
        return [
            Fill(SPEC("ic_review_result", "初步沟通审核结论", "select", True, "ic.review",
                      ("通过", "退回补充")), "通过",
                 FieldMode.SUGGEST, src, "收资 6 项齐全 · 资信初筛无异常，建议通过（审核通过才开启测算与报价）"),
        ]


# ---------------- 02 测算与报价 ----------------

class QuoteCalc(Rule):
    id = "R-QUOTE-CALC"
    name = "装机测算与 PPA 双目标配比"
    priority = 10
    applies_to = ("quote.generate",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        area = ctx.confirmed.get("area", 1112)
        usage = ctx.confirmed.get("annual_usage", 1_420_000)
        # 简化测算：车棚按 0.22 kWp/m² 布置
        capacity = round(area * 0.22)
        src_calc = ctx.sources.get("RULE-PPA-CALC")
        src_case = ctx.sources.get("QUOTE-CASE")
        fills = [
            Fill(SPEC("capacity", "装机容量", "number", True, "quote.generate"),
                 capacity, FieldMode.CALC, src_calc, f"可复算：{area} m² × 0.22 kWp/m²"),
            Fill(SPEC("irradiance", "当地日照辐照", "number", True, "quote.generate"),
                 1248, FieldMode.SUGGEST, src_case, "Milano 年辐照（kWh/m²·年）"),
        ]
        if src_calc is not None:
            fills.append(
                Fill(SPEC("ppa_price", "PPA 电价", "number", True, "quote.generate"),
                     0.11, FieldMode.CALC, src_calc,
                     "双目标配比：客户收益 × 公司 IRR，锚定当地电网 €0.13/kWh 下浮"),
            )
        return fills


class QuoteSignRegister(Rule):
    id = "R-QUOTE-SIGN"
    name = "报价单签署登记"
    priority = 10
    applies_to = ("quote.sign",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("RULE-QUOTE-SIGN")
        capacity = ctx.confirmed.get("capacity", 245)
        ppa = ctx.confirmed.get("ppa_price", 0.11)
        if src is None:
            return []
        return [
            Fill(SPEC("quote_sign_status", "报价单签署状态", "select", True, "quote.sign",
                      ("已签署", "待客户回签")), "已签署",
                 FieldMode.SUGGEST, src, f"客户已回签 · 装机 {capacity} kWp · PPA €{ppa}/kWh（签署完成自动开启踏勘和尽调）"),
        ]


# ---------------- 03 踏勘和尽调 ----------------

class SurveyDraftImport(Rule):
    id = "R-SURVEY"
    name = "踏勘草稿回填"
    priority = 10
    applies_to = ("survey.result",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("SURVEY-DRAFT-001")
        if src is None:
            return []
        return [
            Fill(SPEC("building_height", "建筑高度", "number", True, "survey.result"),
                 6.5, FieldMode.SUGGEST, src, "激光测距"),
            Fill(SPEC("roof_orientation", "屋顶朝向", "select", True, "survey.result",
                      ("正南", "东南", "正东")), "正南", FieldMode.SUGGEST, src, "罗盘测向 180°"),
            Fill(SPEC("roof_slope", "屋面坡度", "number", True, "survey.result"),
                 5, FieldMode.SUGGEST, src, "坡度仪实测（°）"),
            Fill(SPEC("survey_photos", "现场照片", "upload", True, "survey.result"),
                 "踏勘现场照片-12张.zip", FieldMode.SILENT, src, "踏勘一组随草稿归档"),
        ]


class DueDiligenceCollect(Rule):
    id = "R-DD"
    name = "尽调收资清单带入（踏勘结果提交后开始）"
    priority = 10
    applies_to = ("survey.dd",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("ATT-LIB")
        if src is None:
            return []
        return [
            Fill(SPEC("dd_checklist", "尽调收资核对", "text", True, "survey.dd"),
                 "踏勘结果已提交 · 尽调资料 7 份齐备（含隐私声明及同意书-签署版）",
                 FieldMode.SILENT, src, "踏勘结果提交后自动开始尽调收资 · 完成后开启综合评估"),
        ]


# ---------------- 04 综合评估 ----------------

class SolutionOutput(Rule):
    id = "R-SOL-OUT"
    name = "解决方案版本带入（固定人员）"
    priority = 10
    applies_to = ("assess.solution",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("SOL-DOC")
        if src is None:
            return []
        return [
            Fill(SPEC("solution_version", "解决方案版本", "select", True, "assess.solution",
                      ("意大利车棚解决方案 v2", "意大利车棚解决方案 v1")), "意大利车棚解决方案 v2",
                 FieldMode.SUGGEST, src, "解决方案组最新版本 · 技经评估前置依赖"),
        ]


class MaterialComplete(Rule):
    id = "R-MATERIAL"
    name = "项目资料缺项登记（手动）"
    priority = 900
    applies_to = ("assess.material",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        none = ctx.sources.get("SRC-NONE")
        return [
            Fill(SPEC("missing_docs", "完善项目资料缺项", "text", False, "assess.material"),
                 "", FieldMode.MANUAL, none, "资料缺项无系统来源，仅手动登记"),
        ]


class LegalCompliance(Rule):
    id = "R-LEGAL"
    name = "法务合规预判"
    priority = 10
    applies_to = ("assess.legal",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("SOL-DOC")
        if src is None:
            return []
        return [
            Fill(SPEC("legal_result", "法务合规评估结论", "select", True, "assess.legal",
                      ("通过", "有风险项", "不通过")), "通过",
                 FieldMode.SUGGEST, src, "标准 PPA 模板 · 无条款修改（与财务合规并行）"),
        ]


class FinanceCompliance(Rule):
    id = "R-FINANCE"
    name = "财务合规预判"
    priority = 10
    applies_to = ("assess.finance",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("SOL-DOC")
        if src is None:
            return []
        return [
            Fill(SPEC("finance_result", "财务合规评估结论", "select", True, "assess.finance",
                      ("通过", "有风险项", "不通过")), "通过",
                 FieldMode.SUGGEST, src, "付款与开票条款合规（与法务合规并行）"),
        ]


class IrrCheck(Rule):
    id = "R-IRR"
    name = "技经 IRR 红线复核（设计人员）"
    priority = 10
    applies_to = ("assess.tech",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("RULE-IRR")
        return [
            Fill(SPEC("irr", "项目 IRR", "number", True, "assess.tech"),
                 8.6, FieldMode.CALC, src, "按装机与 PPA 电价复算，高于公司红线 8%"),
            Fill(SPEC("tech_result", "技经评估结论", "select", True, "assess.tech",
                      ("通过 · 提交投决", "需重新报价", "终止商机")), "通过 · 提交投决",
                 FieldMode.CALC, src, "IRR 8.6% > 红线 8% · 法务/财务并行评估已完成"),
        ]


class DecisionPrefill(Rule):
    id = "R-DECISION"
    name = "线下投决结论预填"
    priority = 10
    applies_to = ("assess.decision",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("RULE-IRR")
        return [
            Fill(SPEC("decision_result", "投决结论", "select", True, "assess.decision",
                      ("通过", "否决", "暂缓")), "通过",
                 FieldMode.SUGGEST, src, "技经评估通过（IRR 8.6% > 8%）· 建议投决通过"),
        ]


class ProjectApprove(Rule):
    id = "R-APPROVE"
    name = "立项登记"
    priority = 10
    applies_to = ("assess.approve",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("RULE-PROJECT-APPROVE")
        if src is None:
            return []
        return [
            Fill(SPEC("approve_result", "立项结论", "select", True, "assess.approve",
                      ("立项", "暂缓")), "立项",
                 FieldMode.SUGGEST, src, "投决通过后立项 · 立项完成自动开启意向合同签署"),
        ]


# ---------------- 05 意向合同签署 ----------------

class ContractIntent(Rule):
    id = "R-CONTRACT"
    name = "意向合同（标准模板 + 报价带入）"
    priority = 10
    applies_to = ("contract.sign",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("SOL-DOC")
        capacity = ctx.confirmed.get("capacity", 245)
        ppa = ctx.confirmed.get("ppa_price", 0.11)
        amount = round(capacity * 520)  # €520/kWp 基准单价
        return [
            Fill(SPEC("intent_template", "意向合同模板", "select", True, "contract.sign",
                      ("标准 PPA 意向模板", "定制模板")), "标准 PPA 意向模板",
                 FieldMode.SUGGEST, src, "PPA PRO 模式 → 标准 PPA 模板"),
            Fill(SPEC("intent_amount", "意向合同金额", "number", True, "contract.sign"),
                 amount, FieldMode.CALC, ctx.sources.get("RULE-PPA-CALC"),
                 f"可复算：{capacity} kWp × €520/kWp"),
            Fill(SPEC("intent_ppa_price", "合同 PPA 电价", "number", True, "contract.sign"),
                 ppa, FieldMode.SILENT, ctx.sources.get("RULE-PPA-CALC"), "报价节点已确认值带入"),
        ]


# ---------------- 06 签约完成 ----------------

class ClosingArchive(Rule):
    id = "R-CLOSING"
    name = "签约归档（系统生成）"
    priority = 10
    applies_to = ("closing.sign",)

    def run(self, ctx: RuleContext) -> list[Fill]:
        src = ctx.sources.get("RULE-ARCHIVE")
        amount = ctx.confirmed.get("intent_amount", 127_400)
        return [
            Fill(SPEC("contract_no", "正式合同编号", "text", True, "closing.sign"),
                 "CT-2026-0421", FieldMode.SILENT, src, "签约时系统生成"),
            Fill(SPEC("sign_amount", "签约金额", "number", True, "closing.sign"),
                 amount, FieldMode.SILENT, ctx.sources.get("RULE-PPA-CALC"), "意向合同金额带入（€）"),
            Fill(SPEC("archive_note", "归档备注", "text", False, "closing.sign"),
                 "双签完成 · 商机归档成单", FieldMode.SILENT, src, "系统归档动作"),
        ]


def build_default_engine() -> RuleEngine:
    return RuleEngine([
        CardFrontOCR(), CardBackNotes(), LeadManualFields(),
        LeadCarryOver(), SopTemplateMatch(),
        BillExtraction(), SatelliteArea(), ArchivePrefill(), IcReviewPrefill(),
        QuoteCalc(), QuoteSignRegister(),
        SurveyDraftImport(), DueDiligenceCollect(),
        SolutionOutput(), MaterialComplete(),
        LegalCompliance(), FinanceCompliance(), IrrCheck(),
        DecisionPrefill(), ProjectApprove(),
        ContractIntent(), ClosingArchive(),
    ])
