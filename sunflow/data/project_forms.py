"""项目节点表单回显：把真实 SOP 的字段规格展开成每个项目的「节点表单」。

为什么需要：
    项目详情里点开一个节点，应该看到当年这张表单**填了什么**——字段项数应与真实 SOP 一致
    （录入线索 12 项、完成初步沟通 6 项、踏勘结果 4 项…），而不是几行摘要。

做法：
    1. 字段规格（标签/类型/必填/预填模式/来源类型/规则归属）直接取自规则引擎的产出，
       保证和引擎、和 SOP 定义永远同源，不会两套口径；
    2. 值按项目画像（客户、容量、电价、面积、地址…）解析，来源改成该项目自己的单据标题；
    3. 未流转到的节点也返回字段（`preview=True`），前端可展示「这张表单会收哪些信息」。
"""
from __future__ import annotations

from typing import Any

from sunflow.data.form_templates import NODE_FORMS
from sunflow.data.seed import get_seed
from sunflow.rules.base import RuleContext
from sunflow.rules.builtin import build_default_engine

_ENGINE = build_default_engine()

# 节点顺序（前置 + 6 阶段内子任务），与 sops.meta 一致
NODE_ORDER: tuple[str, ...] = (
    "lead", "convert",
    "ic.submit", "ic.review",
    "quote.generate", "quote.sign",
    "survey.result", "survey.dd",
    "assess.solution", "assess.material", "assess.legal", "assess.finance",
    "assess.tech", "assess.decision", "assess.approve",
    "contract.sign", "closing.sign",
)

# 数值字段单位（展示用；引擎里 value 是纯数值）
UNITS: dict[str, str] = {
    "annual_usage": "kWh/年",
    "area": "m²",
    "capacity": "kWp",
    "ppa_price": "€/kWh",
    "irradiance": "kWh/m²·年",
    "building_height": "m",
    "roof_slope": "°",
    "irr": "%",
    "intent_ppa_price": "€/kWh",
    "intent_amount": "€",
    "sign_amount": "€",
}

# 来源类型的展示分组（同一规则下的字段归一组）
_MODE_ORDER = {"silent": 0, "suggest": 1, "calc": 2, "manual": 3}


def _base_specs() -> dict[str, list[dict[str, Any]]]:
    """从规则引擎取每个节点的字段规格（不关心值，只要标签/类型/模式/来源种类）。"""
    world, sources = get_seed()
    out: dict[str, list[dict[str, Any]]] = {}
    for node in NODE_ORDER:
        fills = _ENGINE.execute(node, RuleContext(node, world, sources))
        out[node] = [f.to_dict() for f in fills]
    return out


BASE: dict[str, list[dict[str, Any]]] = _base_specs()


# ---------------------------------------------------------------- 值解析
def _num(v: Any, digits: int = 0) -> str:
    if isinstance(v, (int, float)):
        if digits:
            return f"{v:,.{digits}f}"
        return f"{int(v):,}"
    return str(v)


def _english(customer: str) -> str:
    return {
        "宏发机械": "HONGFA MACHINERY S.R.L.",
        "威盛包装": "WEISHENG PACKAGING S.R.L.",
        "盛丰电子": "SHENGFENG ELECTRONICS S.R.L.",
        "恒力纺织": "HENGLI TEXTILE S.R.L.",
        "天马精工": "TIANMA PRECISION S.R.L.",
        "联盛家居": "LIANSHENG HOME S.R.L.",
        "华威科技": "HUAWEI TECH S.R.L.",
    }.get(customer, customer.upper())


def _resolve(profile: dict[str, Any], field: str, default: Any, node: str) -> Any:
    """按字段名解析项目自己的值；没有专门规则的沿用引擎默认值。"""
    p = profile
    customer = p.get("customer", "客户")
    station = p.get("station", "车棚")

    explicit = (p.get("values") or {}).get(node, {})
    if field in explicit:
        return explicit[field]

    table: dict[str, Any] = {
        # 前置 · 录入线索
        "lead_name": f"{customer} · {station}光伏意向项目",
        "channel": p.get("channel", "展会"),
        "contact_name": p.get("contact", "L. Ferrari"),
        "contact_title": p.get("contact_title", "采购部经理"),
        "contact_phone": p.get("phone", "+39 335 123 4567"),
        "contact_email": p.get("email", "l.ferrari@customer.it"),
        "requirement": p.get(
            "requirement",
            f"既有 {int(p.get('capacity', 100) * 0.9)} kW 电站，拟新增{station}约 {p.get('area', 1000):,} m²，"
            f"自发自用 + 余电上网，年用电约 {p.get('usage', 1_000_000):,} kWh",
        ),
        "solution_type": station,
        "station_type": station,
        "address": p.get("address", "Via Torino 21, 20123 Milano, Italy"),
        "business_model": p.get("business_model", "PPA（合同能源管理）"),
        "region": p.get("region", "意大利 · Milano"),
        # 前置 · 转商机
        "customer": f"{customer}（{_english(customer)}）",
        "opp_name": f"{customer} · {station}光伏项目",
        "opp_requirement": p.get(
            "requirement",
            f"既有电站扩建 {station}，规划容量 {p.get('capacity', 100)} kWp，PPA 模式",
        ),
        "opp_station": station,
        "sop_template": p.get("sop", f"商机-意大利_{station}_SOP V18"),
        # 01 初步沟通
        "annual_usage": p.get("usage", 1_420_000),
        "area": p.get("area", 1112),
        "dso": p.get("dso", "e-Distribuzione"),
        "grid_voltage": p.get("grid_voltage", "400 V / 三相"),
        "project_address": p.get("address", "Via Torino 21, 20123 Milano, Italy"),
        "attachments": p.get(
            "attachments",
            "消防合规证明-CPI.pdf、屋顶上方照片-4张.zip、屋顶下方照片-3张.zip、"
            "土地权属声明.pdf、隐私声明及同意书-签署版.pdf",
        ),
        "ic_review_result": "通过",
        # 02 测算与报价
        "irradiance": p.get("irradiance", 1248),
        "capacity": p.get("capacity", 245),
        "ppa_price": p.get("ppa", 0.11),
        "quote_sign_status": "已签署",
        # 03 踏勘与尽调
        "building_height": p.get("height", 6.5),
        "roof_orientation": p.get("orientation", "正南"),
        "roof_slope": p.get("slope", 5),
        "survey_photos": p.get("survey_photos", "踏勘现场照片-12张.zip"),
        "dd_checklist": p.get(
            "dd", "踏勘结果已提交 · 尽调资料 7 份齐备（含隐私声明及同意书-签署版）"
        ),
        # 04 综合评估
        "solution_version": p.get("solution", f"{customer}{station}解决方案 v3"),
        "missing_docs": p.get("missing_docs", "缺项 2 项已补全：土地权属证明、并网批复"),
        "legal_result": "通过 · 合同条款无重大风险",
        "finance_result": "通过 · 付款条件可接受",
        "irr": p.get("irr", 8.6),
        "tech_result": "通过 · 提交投决",
        "decision_result": "通过",
        "approve_result": "立项",
        # 05 / 06
        "intent_template": "标准 PPA 意向模板（意大利版）",
        "intent_ppa_price": p.get("ppa", 0.11),
        "intent_amount": p.get("intent_amount", 0),
        "archive_note": "双签完成 · 商机归档成单",
        "contract_no": p.get("contract_no", "—"),
        "sign_amount": p.get("intent_amount", 0),
    }
    return table.get(field, default)


_REC_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    # 签署件优先：同一句话里既有「邮件」又有「回签」时，落点应是回签那次，不是发方案那封
    ("quote", ("回签", "双签", "签字页", "签署栏")),
    ("expo", ("名片", "展会", "能源展", "转介绍")),
    ("call", ("电话", "通话", "沟通纪要")),
    ("mail", ("邮件", "回传", "账单")),
    ("visit", ("现场", "踏勘", "勘察", "附件库", "归档")),
    ("sys", ("线索表单", "商机创建", "报价单", "SOP 模板")),
)


def _rec_of(prov: dict[str, Any], kind: str) -> str:
    """这条预填该落到哪条跟进记录上（call / visit / mail / expo / sys）。

    为什么要有：形式上「有来源」不等于查得到。字段只标「CRM 附件库」时，
    点开只能看到一句泛泛的说明；标上具体记录，才能看到那次沟通的编号、时间、
    参与人、原文摘录和随附材料——这才是用户说的「点进跟进记录里去」。
    """
    if kind in ("rule", "manual", "evidence"):
        return ""                                   # 规则推导 / 人工录入 / 证据包：没有哪一次沟通可指
    text = " ".join(str(x or "") for x in (
        prov.get("title"), prov.get("rule_name"), prov.get("ref_id")))
    for rec, words in _REC_WORDS:
        if any(w in text for w in words):
            return rec
    return {"ocr": "expo", "record": "call", "attachment": "visit"}.get(kind, "")


def _prov(profile: dict[str, Any], spec: dict[str, Any], node: str) -> dict[str, Any] | None:
    d = _prov_body(profile, spec, node)
    if d:
        d.setdefault("rec", _rec_of(d, str(d.get("kind") or "")))
    return d


def _prov_body(profile: dict[str, Any], spec: dict[str, Any], node: str) -> dict[str, Any] | None:
    """把溯源改写成这个项目自己的单据：标题用人话，摘录用真实单据片段。"""
    base = spec.get("provenance") or {}
    if not base:
        return None
    kind = base.get("kind")
    customer = profile.get("customer", "客户")
    date = profile.get("period", "2026-10")
    contact = profile.get("contact", "L. Ferrari")
    field = spec.get("field")

    if kind == "ocr":
        back = "背面" in (spec.get("rule_name") or "")
        return {
            "ref_id": base.get("ref_id", "CARD-001"),
            "kind": "ocr",
            "title": f"{contact} · {customer} 名片（{'背面手写备注' if back else '正面 OCR'}）",
            "verdict": "real",
            "excerpt": (
                ["手写：厂房屋顶可上人，变压器 400 kVA",
                 "手写：想走 PPA，12 年",
                 f"手写：年用电约 {profile.get('usage', 0) // 10000} 万 kWh"]
                if back else
                [f"{_english(customer)}",
                 f"{contact} · {profile.get('contact_title', '采购部经理')}",
                 profile.get("phone", "+39 335 123 4567"),
                 profile.get("email", "l.ferrari@customer.it"),
                 profile.get("address", "Via Torino 21, 20123 Milano, Italy")]
            ),
            "meta": [["识别方式", "OCR 置信 0.97" if not back else "手写识别 置信 0.86"],
                     ["采集渠道", profile.get("channel", "展会")], ["录入人", "陈经理"]],
        }
    if kind == "record":
        back = "背面" in (spec.get("rule_name") or "")
        return {
            "ref_id": base.get("ref_id", "CARD-002"),
            "kind": "record",
            "title": f"{customer} 名片（{'背面手写备注' if back else '沟通记录'}）",
            "verdict": "real",
            "excerpt": (
                ["手写：厂房屋顶可上人，变压器 400 kVA", "手写：想走 PPA，12 年",
                 f"手写：年用电约 {profile.get('usage', 0) // 10000} 万 kWh"]
                if back else
                [f"{date} 电话：确认{profile.get('station', '车棚')}方案与并网方式",
                 f"客户口径：年用电 {profile.get('usage', 0):,} kWh，"
                 f"可布置 {profile.get('area', 0):,} m²",
                 "下一步：出报价前完成现场踏勘"]
            ),
            "meta": [["记录人", "陈经理"], ["方式", "名片背面 / 电话"]],
        }
    if kind == "attachment":
        if field in ("annual_usage", "dso", "grid_voltage") or "BILL" in str(base.get("ref_id", "")):
            return {
                "ref_id": "BILL-002",
                "kind": "attachment",
                "title": f"{customer} · 电费账单 {date}（近 12 个月）",
                "verdict": "real",
                "excerpt": [
                    f"POD IT001E{profile.get('pod', '12345678')}",
                    f"Potenza impegnata 400 kW · 三相 400 V",
                    f"年用电量合计 {profile.get('usage', 0):,} kWh",
                    f"DSO：{profile.get('dso', 'e-Distribuzione')}",
                ],
                "meta": [["账期", f"{date} 前 12 个月"], ["页数", "12"], ["上传人", "陈经理"]],
            }
        return {
            "ref_id": base.get("ref_id", "ATT-001"),
            "kind": "attachment",
            "title": f"{customer} · CRM 附件库（{profile.get('attachments', '收资材料')}）",
            "verdict": "real",
            "excerpt": [
                "消防合规证明-CPI.pdf",
                "屋顶上方照片-4张.zip / 屋顶下方照片-3张.zip",
                "土地权属声明.pdf · 隐私声明及同意书-签署版.pdf",
            ],
            "meta": [["份数", "5"], ["归档位置", "商机附件库 / 收资与资信"], ["归档人", "陈经理"]],
        }
    if kind == "rule":
        name = spec.get("rule_name") or base.get("title", "规则引擎")
        return {
            "ref_id": base.get("ref_id", "RULE-001"),
            "kind": "rule",
            "title": f"规则引擎 · {name}",
            "verdict": "infer",
            "excerpt": [spec.get("note") or "规则推导，无原始文件，可复算"],
            "meta": [["规则编号", spec.get("rule_id", "—")], ["可复算", "是"]],
        }
    if kind == "manual":
        return {
            "ref_id": base.get("ref_id", "SRC-NONE"),
            "kind": "manual",
            "title": "人工录入（无数据源）",
            "verdict": "none",
            "excerpt": ["该字段无系统数据源，需人工确认后录入"],
            "meta": [["录入人", "陈经理"]],
        }
    return base


def build_template(node: str) -> list[dict[str, Any]]:
    """未流转节点的「表单模板」：只有字段结构，没有任何值。

    为什么必须有这道分界：
        节点还没流转到负责人手上时，这张表单一格都还没填。此时展示任何「值」
        都是凭空捏造的（值是按项目画像推出来的，不是负责人填的）。所以这里
        一律 value=None、provenance=None，前端显示为「待填写」。
    """
    groups = NODE_FORMS.get(node)
    if groups:
        out: list[dict[str, Any]] = []
        for g in groups({}):
            for spec in g["fields"]:
                out.append({
                    "field": spec["field"],
                    "label": spec["label"],
                    "type": spec.get("type"),
                    "required": spec.get("required", True),
                    "value": None,
                    "unit": spec.get("unit", ""),
                    "options": spec.get("options", []),
                    "mode": spec.get("mode"),
                    "note": "",
                    "provenance": None,
                    "rule_id": "",
                    "rule_name": "待填写",
                    "kind": "manual",
                })
        return out

    out = []
    for spec in BASE.get(node, []):
        base = spec.get("provenance") or {}
        out.append({
            "field": spec["field"],
            "label": spec["label"],
            "type": spec.get("type"),
            "required": spec.get("required", True),
            "value": None,
            "unit": UNITS.get(spec["field"], ""),
            "options": list(spec.get("options") or []),
            "mode": spec.get("mode"),
            "note": spec.get("note", ""),
            "provenance": None,
            "rule_id": spec.get("rule_id", ""),
            "rule_name": spec.get("rule_name", "") or "人工录入",
            "kind": base.get("kind", "manual"),
        })
    out.sort(key=lambda f: (_MODE_ORDER.get(f["mode"], 9), f["label"]))
    return out


def build_template_groups(node: str) -> list[dict[str, Any]]:
    """模板字段按「预计来源类型」分组（只标类型，不指向任何单据）。"""
    fields = build_template(node)
    if node in NODE_FORMS:
        # 未流转节点也保留业务表单的分组名（建筑/屋面 · 电气 · 用电 · 资信初筛），
        # 只读档案里点开「还没到」的节点，看到的是「这张表会收什么」，不是一坨「待填写」
        by_label = {f["label"]: f for f in fields}
        out: list[dict[str, Any]] = []
        for g in NODE_FORMS[node]({}):
            fs = [by_label[s["label"]] for s in g["fields"] if s["label"] in by_label]
            if fs:
                out.append({"rule": g["t"], "rule_id": "", "src": "",
                            "kind": "manual", "template": True, "fields": fs})
        return out

    groups: list[dict[str, Any]] = []
    index: dict[str, dict[str, Any]] = {}
    for f in fields:
        key = f["rule_name"] or "其他"
        if key not in index:
            index[key] = {"rule": key, "rule_id": f["rule_id"], "src": "",
                          "kind": f.get("kind", "manual"), "template": True, "fields": []}
            groups.append(index[key])
        index[key]["fields"].append(f)
    return groups


def _template_fields(profile: dict[str, Any], node: str) -> list[dict[str, Any]]:
    """模板节点的字段（保持原型表单的组内顺序，不按模式重排）。"""
    out: list[dict[str, Any]] = []
    for g in NODE_FORMS[node](profile):
        for spec in g["fields"]:
            base = spec.get("provenance")
            if base:
                base = {**base, "rec": _rec_of(base, str(base.get("kind") or "attachment"))}
            out.append({
                "field": spec["field"],
                "label": spec["label"],
                "type": spec.get("type"),
                "required": spec.get("required", True),
                "value": spec.get("value"),
                "unit": spec.get("unit", ""),
                "options": spec.get("options", []),
                "mode": spec.get("mode"),
                "note": spec.get("note", ""),
                "provenance": base,
                "rule_id": spec.get("rule_id", ""),
                "rule_name": spec.get("rule_name", "") or "人工录入",
                # 同族数据（报价版本）：下拉选哪项就代入哪些字段，前端按配置执行
                "variants": spec.get("variants") or {},
                "link": spec.get("link") or {},
                # 只读代入项：上游阶段已填 / 测算工具产出，本节点只展示不给改
                "locked": bool(spec.get("locked")),
                # 空值占位提示：字段还没有值时告诉人「为什么空、值会从哪来」
                "ph": spec.get("ph", ""),
                # 生成后才出现的项（报价单文件）：没生成前整行不渲染
                "hide_empty": bool(spec.get("hide_empty")),
                # 只读项徽标文案（默认「🔒 代入」）
                "lock_tag": spec.get("lock_tag", ""),
                # 只读文件也允许点开（报价单文件：展开后直接下载）
                "open_files": bool(spec.get("open_files")),
            })
    return out


def build_node_fields(profile: dict[str, Any], node: str) -> list[dict[str, Any]]:
    """返回某节点在该项目下的完整字段（含未填项），按「规则/来源」分组。"""
    if node in NODE_FORMS:
        return _template_fields(profile, node)
    out: list[dict[str, Any]] = []
    for spec in BASE.get(node, []):
        field = spec["field"]
        value = _resolve(profile, field, spec.get("value"), node)
        out.append({
            "field": field,
            "label": spec["label"],
            "type": spec.get("type"),
            "required": spec.get("required", True),
            "value": value,
            "unit": UNITS.get(field, ""),
            "options": list(spec.get("options") or []),
            "mode": spec.get("mode"),
            "note": spec.get("note", ""),
            "provenance": _prov(profile, spec, node),
            "rule_id": spec.get("rule_id", ""),
            "rule_name": spec.get("rule_name", "") or "人工录入",
        })
    out.sort(key=lambda f: (_MODE_ORDER.get(f["mode"], 9), f["label"]))
    return out


def build_groups(profile: dict[str, Any], node: str,
                 fields: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """按规则（=来源）分组，保持引擎的优先级顺序；模板节点按原型表单的分组。"""
    if node in NODE_FORMS:
        groups: list[dict[str, Any]] = []
        fields = fields or _template_fields(profile, node)
        by_label = {f["label"]: f for f in fields}
        for g in NODE_FORMS[node](profile):
            fs = [by_label[s["label"]] for s in g["fields"] if s["label"] in by_label]
            first = (fs[0]["provenance"] or {}) if fs else {}
            groups.append({
                "rule": g["t"],
                "rule_id": "",
                "src": first.get("title", ""),
                "kind": first.get("kind", "manual"),
                "fields": fs,
            })
        return groups

    fields = fields if fields is not None else build_node_fields(profile, node)
    groups = []
    index: dict[str, dict[str, Any]] = {}
    for f in fields:
        key = f["rule_name"] or "其他"
        if key not in index:
            index[key] = {"rule": key,
                          "rule_id": f["rule_id"],
                          "src": (f["provenance"] or {}).get("title", ""),
                          "kind": (f["provenance"] or {}).get("kind", "manual"),
                          "fields": []}
            groups.append(index[key])
        index[key]["fields"].append(f)
    return groups


def merge_fields(profile: dict[str, Any], node: str,
                 engine_fields: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """引擎实时值 + 完整表单结构：引擎有值就覆盖模板值，模板里多出来的项保留。

    引擎只产出「能推的字段」，实时旅程（live 项目）也是同一张业务表单，
    所以这里以模板为骨架，把引擎算出来的值/溯源盖上去，再按模板分组。
    """
    if node == "quote.sign":
        # 报价单签署（2026-11-19）：进页必须是全空的登记表（两份附件 + AI 解析的 3 项），
        # 值由「上传客户回签件 → AI 解析」写入。引擎的历史预填 / 额外字段（如「报价单签署状态」）
        # 会把空态冲掉，所以这里以模板为唯一来源，不合并引擎值、也不追加引擎字段。
        tpl = build_node_fields(profile, node)
        return tpl, build_groups(profile, node, tpl)
    if node not in NODE_FORMS:
        return engine_fields, build_groups(profile, node, engine_fields)
    tpl = build_node_fields(profile, node)
    by_label = {f["label"]: f for f in engine_fields}
    merged: list[dict[str, Any]] = []
    for t in tpl:
        e = by_label.get(t["label"])
        d = dict(t)
        if e and e.get("value") not in (None, "", []):
            d["value"] = e["value"]
            d["provenance"] = e.get("provenance") or d["provenance"]
            d["mode"] = e.get("mode") or d["mode"]
            d["note"] = e.get("note") or d["note"]
        merged.append(d)
    labels = {t["label"] for t in tpl}
    merged += [f for f in engine_fields if f["label"] not in labels]
    return merged, build_groups(profile, node, merged)
