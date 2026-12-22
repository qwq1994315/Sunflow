"""角色冷启动看板数据：与内部销售经理相关的项目（演示项目）。

「相关」口径：从录入线索起即由该 ISM 录入，或线索转商机时转该 ISM 为负责人。
真实旅程（live 项目·华威科技）由 server 从 LangGraph 引擎状态实时构建，不在此处。

时间线不再手写字段：节点序列取自 `sops.meta.TASK_ORDER`，每个节点的字段由
`data.project_forms` 按真实 SOP 规格展开（录入线索 12 项、初步沟通 6 项、踏勘 4 项…），
值按项目画像解析，所以点开任意节点都能看到当年这张表单填了什么。
"""
from __future__ import annotations

import re
import zlib
from datetime import datetime
from typing import Any

from sunflow.agents.registry import task_owner_agent
from sunflow.data.approvals import task_approval
from sunflow.data.form_templates import NODE_SKILL_FORMS, node_form_meta
from sunflow.data.project_forms import (
    build_groups, build_node_fields, build_template, build_template_groups,
)
from sunflow.data.records import build_records
from sunflow.sops.meta import NODE_LABELS, TASK_LABELS, TASK_NODE, TASK_ORDER

PRE = ("lead", "convert")
STAGE_IDX = {n: i for i, n in enumerate(
    ("initial_communication", "quote", "survey", "assessment", "contract_intent", "closing")
)}

# 项目地址是「派生数据的源头」：日照 / 电价 / 面积 / 许可 / 报价基准全部由它推出来。
# 前端页签上的 📍 图钉点开就是这张卡（原型 ADDR 结构）。
GEO = {
    "Torino": "45.0703°N · 7.6869°E",
    "Padova": "45.4064°N · 11.8768°E",
    "Brescia": "45.5416°N · 10.2118°E",
    "Bologna": "44.4949°N · 11.3426°E",
    "Verona": "45.4384°N · 10.9916°E",
    "Bergamo": "45.6983°N · 9.6773°E",
    "Milano": "45.4642°N · 9.1900°E",
    "Roma": "41.8955°N · 12.4823°E",
}


def _site_of(profile: dict[str, Any], period: str = "") -> dict[str, Any]:
    """按项目画像拼「项目地址卡」：地址 + 坐标 + 卫星测绘结论 + 派生数据。"""
    city = str(profile.get("region", "")).split("·")[-1].strip()
    station = profile.get("station", "屋顶")
    area = profile.get("area", 0)
    return {
        "scope": f"{profile.get('customer', '客户')} · {station}光伏",
        "addr": profile.get("address", "地址待收集"),
        "geo": profile.get("geo") or GEO.get(city, "—"),
        "survey": f"🛰 卫星已测绘 · {period or profile.get('period', '')}".strip(" ·"),
        "chips": [
            {"i": "☀️", "k": "当地日照辐照", "v": f"{profile.get('irradiance', 0):,} kWh/m²·年"},
            {"i": "⚡", "k": "当地电网电价", "v": f"€{profile.get('grid_price', 0.13):.2f}/kWh"},
            {"i": "📐", "k": "卫星可布置面积", "v": f"{area:,} m²"},
            {"i": "⚖️", "k": "许可类型",
             "v": "Edilizia Libera 简化" if station == "车棚" else "Permesso di Costruire"},
            {"i": "💶", "k": "报价基准单价", "v": "€520/kWp"},
        ],
    }


CUSTOMER_TYPE = "终端客户 · 工商业"


def _vat_of(name: str) -> str:
    """客户工商号（演示值）：按客户名派生一个稳定的意大利 Partita IVA 形状编号。

    真实系统里这一项直接读客户主数据，取不到就显示「未维护」；演示数据没有客户档案库，
    所以用名字派生——同一客户每次刷新拿到的号一致，不会跳。
    """
    h = zlib.crc32(name.encode("utf-8"))
    return f"IT{h % 900_000_000 + 10_000_000_000:011d}"


def _customer_of(profile: dict[str, Any], project: dict[str, Any]) -> dict[str, Any]:
    """「客户信息」页签的数据：客户 5 项（类型/名称/工商号/潜客来源/地区）+ 地址 3 项（详址/纬度/经度）。

    取数口径：客户主数据（演示里由项目画像承担）优先，其次回落到时间线里已经填过的字段——
    潜客来源就是线索节点的「渠道来源」，地区/地址就是线索节点填的，不去另编一套。
    每项都带 source，前端直接当「来源」列显示，与汇总复核表同一套读法。
    """
    nodes = {t.get("key"): t for t in project.get("timeline", [])}

    def pick(key: str, field: str) -> tuple[str, str]:
        for f in nodes.get(key, {}).get("fields") or []:
            if f.get("field") == field and f.get("value") not in (None, "", []):
                title = str((f.get("provenance") or {}).get("title") or "")
                # 「人工录入（无数据源）」这类不算单据，来源列只留基础来源，别把噪声写上去
                return str(f["value"]), ("" if "无数据源" in title else title)
        return "", ""

    name = str(profile.get("customer") or project.get("customer") or "")
    legal_raw, _ = pick("convert", "customer")
    legal = ""
    if legal_raw:
        if "（" in legal_raw and "）" in legal_raw:
            legal = legal_raw.split("（", 1)[1].rsplit("）", 1)[0]
        elif legal_raw != name:
            legal = legal_raw

    channel, channel_src = pick("lead", "channel")
    region, region_src = pick("lead", "region")
    addr, addr_src = pick("lead", "address")
    region = region or str(profile.get("region") or "")
    addr = addr or str(profile.get("address") or "")
    channel = channel or str(profile.get("channel") or "")

    city = str(profile.get("region") or "").split("·")[-1].strip()
    geo = str(profile.get("geo") or GEO.get(city, "") or "")
    m = re.match(r"\s*([\d.]+)\s*°?\s*[NS]\s*·\s*([\d.]+)\s*°?\s*[EW]", geo)
    lat, lng = (m.group(1), m.group(2)) if m else ("", "")

    def with_src(base: str, raw: str) -> str:
        """来源列：基础来源 + 具体单据（有就带上，没有就只写基础来源）。"""
        return base + (" · " + raw if raw else "")

    return {
        "ctype": CUSTOMER_TYPE,
        "name": name,
        "legal": legal,
        "vat": _vat_of(name) if name else "",
        "source": channel,              # 潜客来源
        "region": region,
        "address": addr,
        "lat": lat,
        "lng": lng,
        "geo": geo,
        "survey": (project.get("site") or {}).get("survey", ""),
        "src": {
            "ctype": "CRM 客户主数据",
            "name": "线索转商机 · 客户档案" if legal_raw else "CRM 客户主数据",
            "vat": "CRM 客户主数据 · 工商登记（演示值）",
            "source": with_src("录入线索 · 渠道来源", channel_src),
            "region": with_src("录入线索 · 地区", region_src),
            "address": with_src("录入线索 · 项目地址", addr_src),
            "geo": "卫星测绘 · 地址解析",
        },
    }


def _stage_label(key: str) -> str:
    if key in PRE:
        return "前置 · 线索流转"
    node = TASK_NODE.get(key)
    return f"{STAGE_IDX[node] + 1:02d} {NODE_LABELS[node]}" if node else "—"


def _retain_fields(snap: dict[str, Any] | None, fields: list[dict[str, Any]]) -> None:
    """把回退时留存的快照叠回字段：只补空值，不覆盖模板算出来的现值。

    upload 字段的 value 是文件名列表（项目详情按「、」拼接展示），
    文本 / 日期 / 下拉则原样回填，和办理页里人看到的一致。
    """
    if not snap:
        return
    vals = snap.get("fields") or {}
    files = snap.get("files") or {}
    for f in fields or []:
        lab = f.get("label")
        if lab in files and not f.get("value"):
            f["value"] = list(files[lab])
            f["retained"] = True
        elif lab in vals and f.get("value") in (None, "", [], {}):
            f["value"] = vals[lab]
            f["retained"] = True


def _apply_design_seed(seed: dict[str, Any], fields: list[dict[str, Any]],
                       groups: list[dict[str, Any]] | None,
                       form: dict[str, Any] | None) -> None:
    """把「已提交的设计成果」叠到空白设计单上（演示数据用）。

    4.2 的模板本身是空白单（design_output 不给任何初始值，用户 2026-11-20 口径），
    但盛丰 / 中弘 / 瑞海这三条商机的 4.2 已经出完图、正等解决方案负责人审批。
    如果这里不给值，项目详情和审批收件箱都只剩 17 个空格子，审批人看不出在审什么。
    所以这三条商机在项目数据里各带一份 _design 成果，字段 / 物料清单 / 服务项
    与办理单同构：项目详情 4.2 读它，审批弹窗也读同一份，两处不会打架。
    """
    vals = seed.get("fields") or {}
    files = seed.get("files") or {}

    def put(f: dict[str, Any]) -> None:
        lab = f.get("label")
        if lab in files and not f.get("value"):
            f["value"] = list(files[lab])
        elif lab in vals and f.get("value") in (None, "", [], {}):
            f["value"] = vals[lab]

    for f in fields or []:
        put(f)
    for g in groups or []:
        for f in g.get("fields") or []:
            put(f)
    if form is not None:
        if seed.get("materials"):
            form["materials"] = seed["materials"]
        if seed.get("services"):
            form["services"] = seed["services"]
        if seed.get("bom"):
            form["bom"] = seed["bom"]


def _timeline(profile: dict[str, Any], progress: dict[str, str],
              notes: dict[str, str],
              labels: dict[str, str] | None = None,
              rollbacks: dict[str, Any] | None = None,
              project: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    # labels：单项目对 SOP 任务名的局部改写（同一节点在不同项目里叫法更具体时用，如
    # 宏发的 ic.submit 实际就是「收资、资信初筛」）。只影响这个项目的展示，不动全局 SOP 口径。
    local = labels or {}
    rbs = rollbacks or {}
    items: list[dict[str, Any]] = []
    for key in PRE + TASK_ORDER:
        status = progress.get(key, "pending")
        # 任务回退（2026-11-20）：内部状态记 reverted —— 节点对外恢复「未开始」（pending），
        # 因此不再进任何人的待办；但字段仍按项目画像生成，再叠一层回退时的填写快照，
        # 已填的记录 / 附件名在项目详情里照旧能看到，不会被 pending 清成空模板。
        reverted = status == "reverted"
        shown = "pending" if reverted else status
        # 未流转到的节点：只给字段结构（模板），绝不给值——负责人还没填，数据无从谈起
        pending = shown == "pending" and not reverted
        fields = build_template(key) if pending else build_node_fields(profile, key)
        groups = build_template_groups(key) if pending else build_groups(profile, key)
        rb = (rbs.get(key) or None) if reverted else None
        if rb:
            _retain_fields(rb.get("snapshot"), fields)
            for g in groups or []:
                _retain_fields(rb.get("snapshot"), g.get("fields") or [])
        # 表单外的动作配置（生成报价单按钮：哪 4 项齐了才出现、产物落在哪个字段）
        form = (node_form_meta(key, profile) or None) if not pending else None
        # 设计方案输出：已提交的那几条商机叠一份真实出图成果（空白单 + 成果，见函数注释）
        if key == "assess.design" and not pending:
            _apply_design_seed((project or {}).get("_design") or {}, fields, groups, form)
        items.append({
            "key": key,
            "stage": _stage_label(key),
            "label": local.get(key) or ("录入线索" if key == "lead" else ("线索转商机" if key == "convert" else TASK_LABELS[key])),
            "owner": task_owner_agent(key).brief() if key not in PRE else
                     ("销管（SM）/ 内部销售经理（ISM）" if key == "lead" else "内部销售经理（ISM）"),
            "status": shown,
            "note": notes.get(key, ""),
            "fields": fields,
            "groups": groups,
            # 回退留痕（原因 / 所缺条目 / 期望收到报价时间 / 时间）：项目详情据此显示「已回退」，
            # 活动日志里也能看到这一次回退。正常节点为 None。
            "rollback": rb,
            # 节点自带 AI 技能卡（S12 合同准备与签署归档辅助）：未流转到的节点不挂，
            # 避免「还没轮到你，AI 已经替你准备了合同」这种凭空出现的输出
            "skill": (NODE_SKILL_FORMS[key](profile)
                      if (key in NODE_SKILL_FORMS and not pending) else None),
            # 表单外的动作配置（生成报价单按钮：哪 4 项齐了才出现、产物落在哪个字段）
            "form": form,
            # 需要走审批的子任务才带审批流（收资 / 设计方案输出）；其余为 None，
            # 项目详情点「审批」显示空态。状态跟节点走：done=通过、active=审批中。
            "approval": task_approval(project or {}, key, shown),
            "preview": pending,
        })
    return items


# 演示项目（均为 ISM 陈经理录入/转入，故 ISM 都能在「项目查看」里看到）：
# - 宏发机械：卡在初步沟通（ISM 自己的活）→ 待办
# - 天马精工：报价单已出，卡在「报价单签署」——客户回签件已到，等 ISM 登记双签 → 待办
#   （2026-11-17 口径：报价员只出单，拿客户双签、记客户反馈是销售对外的事）
# - 威盛包装：踏勘和尽调由报价员（尽调收资）∥ 踏勘技术员（踏勘回填）共同推进 → ISM 只能催办
# - 盛丰电子：已进入综合评估（法务 ∥ 财务），ISM 办结
# - 恒力纺织：后链路又流转回 ISM（意向合同签署）→ 等待我处理
# - 联盛家居：签约完成，正式合同等客户回签 → 收口场景
CANNED_PROJECTS: list[dict[str, Any]] = [
    {
        "id": "proj-hongfa",
        "name": "宏发机械 · 厂房屋顶光伏",
        "customer": "宏发机械",
        "capacity": "92 kWp",
        "amount": "€42,000",
        "region": "意大利 · Torino",
        "stage_idx": 0,
        "stage": "初步沟通",
        "current_task": "收资、资信初筛",
        "current_owner": "内部销售经理（ISM）",
        "waiting_role": "ISM",
        "waiting_me": True,
        "related": "你录入的线索（10-09 能源展）· 你转的商机",
        "summary": "两轮沟通已收资 5/6 项 · 只缺变压器容量，今天 10:30 现场确认后即可提交销管审核",
        "updated": "今天 08:40",
        # 列表行口径（与 workspace 项目列表对齐）：编号 / 销售经理 / 跟进条数 / 约访 / 状态 / 创建时间
        "code": "SALES-2610-IT-0092",
        "sales_owner": "陈经理",
        "followups": 5,
        "visit_at": "今天 10:30",
        "status": "进行中",
        "created_at": "2026-10-09",
        "source": "绿地", "task_days": 2,
        "_profile": {
            "customer": "宏发机械", "station": "屋顶", "channel": "展会",
            "contact": "M. Rossi", "contact_title": "设备部经理",
            "phone": "+39 011 445 8899", "email": "m.rossi@hongfa-machinery.it",
            "address": "Corso Vercelli 88, 10155 Torino, Italy",
            "region": "意大利 · Torino", "period": "2026-10",
            "usage": 980_000, "area": 1_860, "capacity": 92, "ppa": 0.108,
            "irradiance": 1_320, "sop": "商机-意大利_屋顶_SOP V15",
            "solution": "宏发机械屋顶解决方案 v2", "irr": 8.9,
            "intent_amount": 42_800, "contract_no": "—",
            "requirement": "厂房屋顶彩钢瓦 1,860 m² 可布置，拟建 92 kWp 自发自用，"
                           "年用电 98 万 kWh，需避开生产高峰施工",
        },
        "_progress": {"lead": "done", "convert": "done", "ic.submit": "active"},
        # 这个项目的「初步沟通」落到具体活上就是收资 + 资信初筛，列表/待办都按这个叫法
        "_labels": {"ic.submit": "收资、资信初筛"},
        "_notes": {
            "lead": "10-09 意大利能源展交换名片 · 陈经理现场扫码录入，名片 OCR 自动带入 6 项",
            "convert": "10-12 陈经理确认转商机 · 锁定「商机-意大利_屋顶_SOP V15」",
            "ic.submit": "10-25 电话 + 10-18 现场两轮沟通 · 客户档案/电费账单/并网资料已静默带入 5 项，"
                         "变压器容量待今天 10:30 现场确认后提交",
        },
        # 待办语义（只描述「为什么现在轮到你了」）：不给的话待办就只剩一个任务名，没人看得懂在等什么
        "_todos": {
            "ic.submit": {
                "days": 2, "flag": "📞", "action": "去沟通",
                "meta": "已停留 2 天 · 今天 10:30 现场",
                "hint": "6 项里 5 项已静默带入 · 只缺变压器容量，拜访补传后提交审核",
            },
        },
    },
    {
        "id": "proj-tianma",
        "name": "天马精工 · 屋顶光伏",
        "customer": "天马精工",
        "capacity": "210 kWp",
        "amount": "€108,900",
        "region": "意大利 · Padova",
        "stage_idx": 1,
        "stage": "测算与报价",
        "current_task": "报价单签署",
        "current_owner": "内部销售经理（ISM）",
        "waiting_role": "ISM",
        "waiting_me": True,
        "related": "你转的商机 · 报价 v2 客户已回签，等你登记双签与采用版本",
        "summary": "报价 v2（€108,900 / PPA €0.101 · 12 年）客户 11-16 已回签 · 等你确认签署件、双签日期与客户反馈后开踏勘",
        "updated": "今天 09:40",
        "code": "SALES-2610-IT-0210",
        "sales_owner": "陈经理",
        "followups": 8,
        "visit_at": "",
        "status": "停滞",
        "created_at": "2026-10-11",
        "source": "CRM", "task_days": 2,
        "_profile": {
            "customer": "天马精工", "station": "屋顶", "channel": "转介绍",
            "contact": "F. Marino", "contact_title": "采购总监",
            "phone": "+39 049 771 2266", "email": "f.marino@tianma-precision.it",
            "address": "Via Vigonovese 51, 35127 Padova, Italy",
            "region": "意大利 · Padova", "period": "2026-10",
            "usage": 1_640_000, "area": 2_150, "capacity": 210, "ppa": 0.101,
            "irradiance": 1_340, "sop": "商机-意大利_屋顶_SOP V15",
            "solution": "天马精工屋顶解决方案 v2", "irr": 9.2,
            "intent_amount": 108_900, "contract_no": "—",
            # 报价签署办理技能的原料：客户回签件版本、双签日期、客户原话
            "quote_version": "v2（客户议价版）", "sign_date": "2026-11-16",
            "business_model": "PPA（合同能源管理）",
            # 上一个节点「生成报价单」的真正产出：报价员每提交一版落一条版本记录，
            # 签署页的版本下拉就是这张清单，选哪版就代入哪版的签署件与签署日期。
            "quote_versions": [
                {"id": "v1", "label": "v1（初版）", "gen": "2026-10-26", "term": "10 年",
                 "ppa": 0.101, "capacity": 210, "signed": False, "sign_date": "",
                 "file": "报价单-天马精工-v1-客户批注.pdf",
                 "superseded_by": "v2（客户议价版）",
                 "feedback": "客户：€0.101/kWh 可以接受，但 10 年太短，期限拉到 12 年就签。",
                 "note": "10-26 提交 · 客户批注要求 12 年（未签字）· 已由 v2 取代"},
                {"id": "v2", "label": "v2（客户议价版）", "gen": "2026-11-14", "term": "12 年",
                 "ppa": 0.101, "capacity": 210, "signed": True, "sign_date": "2026-11-16",
                 "file": "报价单-天马精工-v2-客户回签.pdf",
                 "feedback": "客户要求 PPA 期延到 12 年（v1 只给 10 年），电价接受 €0.101/kWh 不压价；要求 11 月底前开工。",
                 "note": "11-14 重出（电价不变）· 客户 11-16 回签"},
            ],
            "sign_feedback": "客户要求 PPA 期延到 12 年（v1 只给 10 年），电价接受 €0.101/kWh 不压价；要求 11 月底前开工。",
            "requirement": "精密加工车间屋顶 2,150 m²，需避开产线停机窗口施工，"
                           "年用电 164 万 kWh，要求 PPA 不超过 €0.105/kWh",
        },
        "_progress": {
            "lead": "done", "convert": "done", "ic.submit": "done", "ic.review": "done",
            "quote.claim": "done", "quote.generate": "done", "quote.sign": "active",
        },
        "_notes": {
            "lead": "10-11 客户转介绍 · 陈经理录入",
            "convert": "10-13 转商机 · 锁定「商机-意大利_屋顶_SOP V15」",
            "ic.submit": "10-18 收资完成 · 12 个月电费账单 + 屋顶结构图",
            "ic.review": "10-19 吴销管审核通过",
            "quote.claim": "系统自动认领给内部报价员李工",
            "quote.generate": "李工出具报价单 v1：210 kWp，PPA €0.101/kWh，10 年 · 10-26 已提交",
            "quote.sign": "客户 11-13 反馈希望期限拉到 12 年 → 11-14 重出 v2（电价不变）· "
                          "11-16 客户回签 v2，等你登记双签与客户反馈",
        },
        "_todos": {
            "quote.sign": {
                "days": 2, "flag": "✍️", "action": "去签署",
                "meta": "已停留 2 天 · 客户 11-16 已回签",
                "hint": "回签件是 v2（12 年）不是 v1 · 双签日期/客户反馈已带出，确认即开踏勘",
            },
        },
    },
    {
        # 报价员视角的主场景：收资已审、任务已认领，卡在「生成报价单」——
        # 这一步的产出不是填几个数，而是「选哪套报价口径」（平衡 / 客户友好 / 公司友好）
        "id": "proj-xinyuan",
        "name": "新元精密 · 屋顶光伏",
        "customer": "新元精密",
        "capacity": "355 kWp",
        "amount": "€184,600",
        "region": "意大利 · Milano",
        "stage_idx": 1,
        "stage": "测算与报价",
        "current_task": "生成报价单",
        "current_owner": "内部报价员（IQ）",
        "waiting_role": "IQ",
        "waiting_me": False,
        "related": "陈经理转的商机 · 10-20 报价任务已认领给你",
        "summary": "收资 10-19 已审核通过、测算输入齐备（355 kWp / 36.9 万 kWh / CAPEX €184,600）· "
                   "等你定 PPA 口径后出报价单",
        "updated": "今天 08:20",
        "code": "SALES-2610-IT-0355",
        "sales_owner": "陈经理",
        "followups": 6,
        "visit_at": "",
        "status": "进行中",
        "created_at": "2026-10-12",
        "source": "官网", "task_days": 1,
        "_profile": {
            "customer": "新元精密", "station": "屋顶", "channel": "官网",
            "contact": "S. Moretti", "contact_title": "厂务经理",
            "phone": "+39 02 555 7788", "email": "s.moretti@xinyuan-precision.it",
            "address": "Via Ludovico il Moro 21, 20143 Milano, Italy",
            "region": "意大利 · Milano", "period": "2026-10",
            "usage": 1_850_000, "area": 1_420, "capacity": 355, "ppa": 0.104,
            "irradiance": 1_300, "grid_price": 0.13,
            "sop": "商机-意大利_屋顶_SOP V15",
            "solution": "新元精密屋顶解决方案 v1", "irr": 9.0,
            "intent_amount": 184_600, "contract_no": "—",
            "requirement": "单层厂房平屋顶 1,420 m² 可布置，拟建 355 kWp 自发自用，"
                           "年用电 185 万 kWh，希望 PPA 电价低于电网 20%",
        },
        "_progress": {
            "lead": "done", "convert": "done", "ic.submit": "done", "ic.review": "done",
            "quote.claim": "done", "quote.generate": "active",
        },
        "_notes": {
            "lead": "10-12 官网表单提交 · 陈经理认领录入",
            "convert": "10-14 转商机 · 锁定「商机-意大利_屋顶_SOP V15」",
            "ic.submit": "10-17 收资完成 · 12 个月电费账单 + 屋面结构图",
            "ic.review": "10-19 吴销管审核通过，开启测算与报价",
            "quote.claim": "10-20 报价任务认领给你（李工）· 你是这条商机的任务负责人",
            "quote.generate": "测算输入已就绪：屋顶 1,420 m²、辐照 1,300 kWh/m²·年、"
                              "CAPEX €184,600 · 等你定 PPA 口径后出报价单",
        },
        "_todos": {
            "quote.generate": {
                "days": 1, "flag": "🧮", "action": "去出报价",
                "meta": "已停留 1 天 · 收资已审核通过",
                "hint": "测算输入齐备 · 三套 PPA 方案待你定（平衡 / 客户友好 / 公司友好），"
                        "采纳哪套就代入哪套的方案值",
            },
        },
    },
    {
        "id": "proj-weisheng",
        "name": "威盛包装 · 车棚光伏",
        "customer": "威盛包装",
        "capacity": "131 kWp",
        "amount": "€68,100",
        "region": "意大利 · Brescia",
        "stage_idx": 2,
        "stage": "踏勘和尽调",
        "current_task": "分配踏勘人员",
        "current_owner": "内部报价员（IQ）",
        "waiting_role": "IQ",
        "waiting_me": False,
        "related": "你转的商机 · 报价单已双签，踏勘派单在报价员手上",
        "summary": "报价单已双签 · 等派单给踏勘人员（接单前这条任务一直挂在报价员手上，可随时改派）",
        "updated": "昨天 17:20",
        "code": "SALES-2609-IT-0131",
        "sales_owner": "陈经理",
        "followups": 7,
        "visit_at": "10-16 现场",
        "status": "进行中",
        "created_at": "2026-09-28",
        "source": "RTB", "task_days": 1,
        "_profile": {
            "customer": "威盛包装", "station": "车棚", "channel": "转介绍",
            "contact": "G. Bianchi", "contact_title": "总经理",
            "phone": "+39 030 221 4477", "email": "g.bianchi@weisheng-pack.it",
            "address": "Via Industriale 12, 25126 Brescia, Italy",
            "region": "意大利 · Brescia", "period": "2026-09",
            "usage": 1_120_000, "area": 1_520, "capacity": 131, "ppa": 0.105,
            "irradiance": 1_265, "sop": "商机-意大利_车棚_SOP V18",
            "solution": "威盛包装车棚解决方案 v1", "irr": 9.0,
            "intent_amount": 69_300, "contract_no": "—",
            "requirement": "厂区停车场新建车棚 1,520 m²，兼顾车辆遮阳与发电，"
                           "要求不占消防通道，年用电 112 万 kWh",
        },
        # 03 踏勘和尽调：报价员先「分配踏勘人员」派单，踏勘员接单前这条任务一直挂在他手上；
        # 接单后才轮到踏勘员办（维护踏勘结果）。尽调材料随报价收资一并归档，不再单独成一条待办。
        "_progress": {
            "lead": "done", "convert": "done", "ic.submit": "done", "ic.review": "done",
            "quote.claim": "done", "quote.generate": "done", "quote.sign": "done",
            "survey.assign": "active", "survey.accept": "pending",
            "survey.dd": "done", "survey.result": "pending",
        },
        "_notes": {
            "lead": "09-28 客户转介绍 · 陈经理录入",
            "convert": "09-30 转商机 · 锁定「商机-意大利_车棚_SOP V18」",
            "ic.submit": "10-08 收资完成 · 电费账单 + 卫星面积复核",
            "ic.review": "10-08 吴销管审核通过，开启测算与报价",
            "quote.claim": "系统自动认领给内部报价员李工",
            "quote.generate": "李工出具报价单：131 kWp，PPA €0.105/kWh",
            "quote.sign": "陈经理完成报价单签署，客户回签",
            "survey.assign": "报价签署完成 · 等李工派单给踏勘人员（接单前任务一直挂在他手上）",
            "survey.dd": "尽调资料 7 份随报价收资一并归档 · 土地权属证明已在 11-05 补齐",
            "survey.accept": "尚未接单 · 派单后由踏勘人员接单或拒单",
            "survey.result": "接单后进场踏勘 · 结果回填即开综合评估",
        },
        "_todos": {
            "survey.assign": {
                "days": 1, "flag": "🧭", "action": "去派单",
                "meta": "已停留 1 天 · 报价单已双签",
                "hint": "选踏勘执行方式与踏勘人员后派单 · 接单前可随时改派，接单后本任务自动完成",
            },
            "survey.accept": {
                "days": 1, "flag": "🧰", "action": "去接单",
                "meta": "已派单 · 等你接单",
                "hint": "内部报价员把踏勘派给你 · 确认排期后接单，有冲突可拒单并写明原因",
            },
        },
    },
    {
        "id": "proj-shengfeng",
        "name": "盛丰电子 · 屋顶光伏",
        "customer": "盛丰电子",
        "capacity": "188 kWp",
        "amount": "€97,600",
        "region": "意大利 · Bologna",
        "stage_idx": 3,
        "stage": "综合评估",
        # 2026-11-18 口径：法务试点新的「法务合规评估」办理单（选合同模版 → AI 自动评估）。
        # 该节点回到 active，法务视角的「等待我处理 / 4.6 处理中 / 点击直达表单」走通用口径；
        # 技经评估仍待启动（pending），不挂到设计人员手上。
        "current_task": "法务合规评估",
        "current_owner": "法务（FL）",
        "waiting_role": "FL",
        "waiting_me": False,
        "related": "你转的商机 · 报价签署你已办结",
        "summary": "解决方案 v3 已输出 · 法务合规评估进行中（AI 自动评估试点）· 技经评估待启动",
        "updated": "11-17 20:50",
        "code": "SALES-2609-IT-0188",
        "sales_owner": "陈经理",
        "followups": 4,
        "visit_at": "",
        "status": "进行中",
        "created_at": "2026-09-15",
        "source": "联合开发", "task_days": 4,
        "_profile": {
            "customer": "盛丰电子", "station": "屋顶", "channel": "官网",
            "contact": "L. Conti", "contact_title": "厂务总监",
            "phone": "+39 051 338 2211", "email": "l.conti@shengfeng-elec.it",
            "address": "Via del Lavoro 46, 40127 Bologna, Italy",
            "region": "意大利 · Bologna", "period": "2026-09",
            "usage": 2_050_000, "area": 2_640, "capacity": 188, "ppa": 0.098,
            "irradiance": 1_290, "sop": "商机-意大利_屋顶_SOP V15",
            "solution": "盛丰电子屋顶解决方案 v3", "irr": 8.9,
            "intent_amount": 99_500, "contract_no": "—",
            "requirement": "两栋厂房屋顶合计 2,640 m²，需分两期并网，"
                           "年用电 205 万 kWh，要求 IRR ≥ 8%",
        },
        "_progress": {
            "lead": "done", "convert": "done", "ic.submit": "done", "ic.review": "done",
            "quote.claim": "done", "quote.generate": "done", "quote.sign": "done",
            "survey.assign": "done", "survey.accept": "done", "survey.result": "done",
            "survey.dd": "done", "assess.assign": "done", "assess.design": "done",
            "assess.solution": "done",
            "assess.material": "done",
            # 法务合规评估回到处理中：新办理单（合同模版 + AI 自动评估）正在法务手上
            "assess.legal": "active", "assess.finance": "done",
            # assess.tech 保持缺省（pending）：待启动，不挂到设计人员手上
        },
        "_notes": {
            "lead": "09-15 官网表单提交 · 陈经理认领录入",
            "convert": "09-18 转商机 · 锁定「商机-意大利_屋顶_SOP V15」",
            "ic.submit": "09-22 收资完成 · 两期并网条件确认",
            "ic.review": "09-24 审核通过",
            "quote.claim": "系统自动认领给李工",
            "quote.generate": "188 kWp · PPA €0.098/kWh",
            "quote.sign": "陈经理完成报价签署",
            "survey.assign": "自动分配踏勘",
            "survey.accept": "赵工接单",
            "survey.result": "10-12 踏勘结果回填：建筑高度 7.2 m，正南朝向",
            "survey.dd": "尽调资料 7 份齐备，双支线 10-12 汇合",
            "assess.assign": "系统按固定人员分配解决方案负责人周方案",
            "assess.solution": "周方案输出《盛丰电子屋顶解决方案 v3》",
            "assess.material": "冯PMO 补全缺项 2 项（土地权属、并网批复）",
            "assess.legal": "法务合规评估进行中 · 待选定合同模版并跑 AI 自动评估",
            "assess.finance": "钱会计已出具财务评估结论 · 通过",
        },
    },
    {
        # 2026-11-20 新增：设计人员（DES）视角的「解决方案输出」办理现场。
        # 前置链路全部办结（报价双签 → 踏勘回填 → 尽调收资汇合 → 分配解决方案人员），
        # 此刻正好停在 4.2：等设计人员按方案模板 + 勘测数据编制方案。
        "id": "proj-zhonghong",
        "name": "中弘新材 · 厂房屋顶光伏",
        "customer": "中弘新材",
        "capacity": "168 kWp",
        "amount": "€87,300",
        "region": "意大利 · Verona",
        "stage_idx": 3,
        "stage": "综合评估",
        "current_task": "解决方案输出",
        "current_owner": "设计人员（DES）",
        "waiting_role": "DES",
        "waiting_me": False,
        "related": "你转的商机 · 踏勘与尽调已汇合，方案等你出稿",
        "summary": "踏勘与尽调 11-14 汇合 · 解决方案 v1 待设计人员按模板编制",
        "updated": "11-19 09:20",
        "code": "SALES-2609-IT-0201",
        "sales_owner": "陈经理",
        "followups": 6,
        "visit_at": "11-12 现场",
        "status": "进行中",
        "created_at": "2026-09-21",
        "source": "转介绍", "task_days": 1,
        "_profile": {
            "customer": "中弘新材", "station": "屋顶", "channel": "转介绍",
            "contact": "S. Ferri", "contact_title": "厂务经理",
            "phone": "+39 045 812 6644", "email": "s.ferri@zhonghong-materials.it",
            "address": "Via dell'Artigianato 21, 37135 Verona, Italy",
            "region": "意大利 · Verona", "period": "2026-11",
            "usage": 1_450_000, "area": 2_180, "capacity": 168, "ppa": 0.102,
            "irradiance": 1_310, "sop": "商机-意大利_屋顶_SOP V15",
            "solution": "中弘新材屋顶解决方案 v1", "irr": 9.1,
            "intent_amount": 88_600, "contract_no": "—",
            "requirement": "两跨彩钢瓦厂房 2,180 m²，一期 100 kWp、二期 68 kWp 分期并网；"
                           "年用电 145 万 kWh，要求 P90 口径 IRR ≥ 8%",
        },
        "_progress": {
            "lead": "done", "convert": "done", "ic.submit": "done", "ic.review": "done",
            "quote.claim": "done", "quote.generate": "done", "quote.sign": "done",
            "survey.assign": "done", "survey.accept": "done", "survey.result": "done",
            "survey.dd": "done", "assess.assign": "done", "assess.design": "done",
            "assess.solution": "active",
        },
        "_notes": {
            "lead": "09-21 老客户转介绍 · 陈经理录入（同一园区第二家）",
            "convert": "09-23 转商机 · 锁定「商机-意大利_屋顶_SOP V15」",
            "ic.submit": "09-29 收资完成 · 电费账单 12 期 + 卫星面积复核 2,180 m²",
            "ic.review": "09-30 吴销管审核通过，开启测算与报价",
            "quote.claim": "系统自动认领给内部报价员李工",
            "quote.generate": "李工出具报价单：168 kWp，PPA €0.102/kWh",
            "quote.sign": "10-21 客户回签报价单 v2 · 陈经理登记双签",
            "survey.assign": "报价签署完成 · 自动派单给踏勘组赵工",
            "survey.accept": "10-28 赵工接单 · 约定 11-12 进场",
            "survey.result": "11-12 现场实测回填：屋面坡度 5°、无遮挡、可用面积 2,180 m²",
            "survey.dd": "尽调资料 7 份齐备 · 11-14 踏勘与尽调双支线汇合，开综合评估",
            "assess.assign": "11-17 系统按固定人员分配解决方案负责人周方案 · 本单指定设计人员（林设计）编制",
            "assess.solution": "11-19 转入设计人员 · 先选方案模板与专业附件，再用 AI 编制辅助出稿",
        },
        "_todos": {
            "assess.solution": {
                "days": 1, "flag": "🧩", "action": "去处理",
                "meta": "踏勘与尽调 11-14 汇合 · 解决方案 v1 待编制",
                "hint": "先传方案模板 / 专业附件（选填）→ 点「AI 编制辅助」出方案文稿并代入 9 项测算字段 → "
                        "核对引用版本与待确认项后提交",
            },
        },
    },
    # 成本复核（PM · 2026-11-20）：方案 + 资料齐备后，按 BOM / 工程量 / 价格依据逐项核对商机成本预算
    {
        "id": "proj-ruihai",
        "name": "瑞海新材 · 园区屋顶光伏",
        "customer": "瑞海新材",
        "capacity": "320 kWp",
        "amount": "€161,500",
        "region": "意大利 · Brescia",
        "stage_idx": 3,
        "stage": "综合评估",
        "current_task": "成本复核",
        "current_owner": "项目经理（马PM）",
        "waiting_role": "PM",
        "waiting_me": False,
        "related": "你转的商机 · 方案与资料齐备，成本等你复核",
        "summary": "商机成本预算 v1 已出：15 项服务项 · 合计 €191,600，4 项单价为 0 待补价格依据",
        "updated": "11-20 09:05",
        "code": "SALES-2608-IT-0312",
        "sales_owner": "陈经理",
        "followups": 8,
        "visit_at": "11-06 现场",
        "status": "进行中",
        "created_at": "2026-08-19",
        "source": "老客户", "task_days": 1,
        "_profile": {
            "customer": "瑞海新材", "station": "屋顶", "channel": "老客户",
            "contact": "L. Bianchi", "contact_title": "运营总监",
            "phone": "+39 030 445 2211", "email": "l.bianchi@ruihai-materials.it",
            "address": "Via Industriale 46, 25126 Brescia, Italy",
            "region": "意大利 · Brescia", "period": "2026-11",
            "usage": 2_600_000, "area": 3_900, "capacity": 320, "ppa": 0.096,
            "irradiance": 1_285, "sop": "商机-意大利_屋顶_SOP V15",
            "solution": "瑞海新材园区屋顶解决方案 v2", "irr": 8.7,
            "intent_amount": 168_000, "contract_no": "—",
            "requirement": "园区三栋厂房连片屋面 3,900 m²，320 kWp 一次并网；"
                           "客户要求 PPA €0.096/kWh 锁 12 年，成本需按 2026-Q4 价格依据复核",
        },
        "_progress": {
            "lead": "done", "convert": "done", "ic.submit": "done", "ic.review": "done",
            "quote.claim": "done", "quote.generate": "done", "quote.sign": "done",
            "survey.assign": "done", "survey.accept": "done", "survey.result": "done",
            "survey.dd": "done", "assess.assign": "done", "assess.design": "done",
            "assess.solution": "done",
            "assess.material": "done", "assess.cost": "active",
        },
        "_notes": {
            "lead": "08-19 老客户复购 · 陈经理录入（2024 年一期 180 kWp 同一园区）",
            "convert": "08-22 转商机 · 锁定「商机-意大利_屋顶_SOP V15」",
            "ic.submit": "08-28 收资完成 · 电费账单 12 期 + 屋面图纸 3 份",
            "ic.review": "08-30 吴销管审核通过，开启测算与报价",
            "quote.claim": "系统自动认领给内部报价员李工",
            "quote.generate": "李工出具报价单：320 kWp，PPA €0.096/kWh",
            "quote.sign": "09-25 客户回签报价单 v3 · 陈经理登记双签",
            "survey.assign": "报价签署完成 · 自动派单给踏勘组赵工",
            "survey.accept": "10-30 赵工接单 · 约定 11-06 进场",
            "survey.result": "11-06 现场实测回填：三栋连片屋面、无遮挡、可用面积 3,900 m²",
            "survey.dd": "尽调资料 9 份齐备 · 11-09 踏勘与尽调汇合，开综合评估",
            "assess.assign": "11-11 系统分配解决方案负责人周方案 · 指定郑设计编制",
            "assess.solution": "11-16 解决方案 v2 出稿并提交技经（IRR 8.7%，达红线）",
            "assess.material": "11-18 PMO 补齐并网批复与屋面结构复核报告",
            "assess.cost": "11-20 商机成本预算 v1 推送 PM · 15 项服务项待逐项复核",
        },
        "_todos": {
            "assess.cost": {
                "days": 1, "flag": "🧮", "action": "去复核",
                "meta": "商机成本预算 v1 · 15 项服务项待逐项核对（4 项单价为 0）",
                "hint": "服务项已按 BOM / 工程量 / 价格依据预填，逐项核对并由 AI 复核辅助出检查结果；"
                        "预算成本文件需上传后提交",
            },
        },
    },
    # 设计方案输出（DES · 2026-11-20）：设计人员按三专业出图（设备选型 / 阵列布局 / 电气系统），
    # 提交后由解决方案负责人审批，通过才进入「解决方案输出」编制方案文稿。
    # 这张单不做 AI 预填：字段是设计人员自己的选型与排布结论，值只是本项目的一套初始口径。
    {
        "id": "proj-jiahe",
        "name": "嘉禾重工 · 厂房屋顶光伏",
        "customer": "嘉禾重工",
        "capacity": "460 kWp",
        "amount": "€232,800",
        "region": "意大利 · Padova",
        "stage_idx": 3,
        "stage": "综合评估",
        "current_task": "设计方案输出",
        "current_owner": "设计人员（DES）",
        "waiting_role": "DES",
        "waiting_me": False,
        "related": "你转的商机 · 设计人员正在出图，设计方案待审批",
        "summary": "踏勘与尽调 11-15 汇合 · 设计人员按设备选型 / 阵列布局 / 电气系统三专业出图",
        "updated": "11-20 10:40",
        "code": "SALES-2609-IT-0164",
        "sales_owner": "陈经理",
        "followups": 5,
        "visit_at": "11-05 现场",
        "status": "进行中",
        "created_at": "2026-09-08",
        "source": "展会", "task_days": 1,
        "_profile": {
            "customer": "嘉禾重工", "station": "屋顶", "channel": "展会",
            "contact": "M. Rossi", "contact_title": "设备总监",
            "phone": "+39 049 870 5522", "email": "m.rossi@jiahe-heavy.it",
            "address": "Via del Progresso 18, 35129 Padova, Italy",
            "region": "意大利 · Padova", "period": "2026-11",
            "usage": 3_400_000, "area": 5_200, "capacity": 460, "ppa": 0.094,
            "irradiance": 1_320, "sop": "商机-意大利_屋顶_SOP V15",
            "solution": "嘉禾重工屋顶解决方案 v1", "irr": 9.3,
            "intent_amount": 236_500, "contract_no": "—",
            "requirement": "三栋连跨彩钢瓦厂房 5,200 m²，460 kWp 一次并网；"
                           "客户要求 10 kV 中压并网、组件与逆变器按集采短名单选型",
        },
        "_progress": {
            "lead": "done", "convert": "done", "ic.submit": "done", "ic.review": "done",
            "quote.claim": "done", "quote.generate": "done", "quote.sign": "done",
            "survey.assign": "done", "survey.accept": "done", "survey.result": "done",
            "survey.dd": "done", "assess.assign": "done",
            # 设计方案输出：设计人员出图中（提交后发起「解决方案负责人」审批）
            "assess.design": "active",
        },
        "_notes": {
            "lead": "09-08 米兰光伏展展位登记 · 陈经理录入",
            "convert": "09-11 转商机 · 锁定「商机-意大利_屋顶_SOP V15」",
            "ic.submit": "09-18 收资完成 · 电费账单 12 期 + 屋面结构图纸 3 份",
            "ic.review": "09-20 吴销管审核通过，开启测算与报价",
            "quote.claim": "系统自动认领给内部报价员李工",
            "quote.generate": "李工出具报价单：460 kWp，PPA €0.094/kWh",
            "quote.sign": "10-14 客户回签报价单 v2 · 陈经理登记双签",
            "survey.assign": "报价签署完成 · 自动派单给踏勘组赵工",
            "survey.accept": "10-28 赵工接单 · 约定 11-05 进场",
            "survey.result": "11-05 现场实测回填：三栋连跨屋面、坡度 4°、可用面积 5,200 m²",
            "survey.dd": "尽调资料 8 份齐备 · 11-15 踏勘与尽调汇合，开综合评估",
            "assess.assign": "11-18 系统分配解决方案负责人周方案 · 指定林设计出图",
            "assess.design": "11-20 设计人员出图中：设备选型 / 阵列布局 / 电气系统三专业",
        },
        "_todos": {
            "assess.design": {
                "days": 1, "flag": "📐", "action": "去处理",
                "meta": "设备选型 / 阵列布局 / 电气系统三专业 · 物料清单与服务项待核",
                "hint": "三个专业页签逐项核对选型与排布参数，物料清单可增删 / 导入；"
                        "提交后自动发起「解决方案负责人」审批",
            },
        },
    },
    {
        "id": "proj-hengli",
        "name": "恒力纺织 · 车棚光伏",
        "customer": "恒力纺织",
        "capacity": "156 kWp",
        "amount": "€81,100",
        "region": "意大利 · Verona",
        "stage_idx": 4,
        "stage": "意向合同签署",
        "current_task": "意向合同签署",
        "current_owner": "内部销售经理（ISM）",
        "waiting_role": "ISM",
        "waiting_me": True,
        "related": "你录入的线索 · 你转的商机 · 立项后流转回你手上",
        "summary": "PM 已立项，意向合同模板待你确认签署 —— 后链路环节流转回你手上",
        "updated": "30 分钟前",
        "code": "SALES-2608-IT-0156",
        "sales_owner": "陈经理",
        "followups": 9,
        "visit_at": "10-22 客户会议室",
        "status": "停滞",
        "created_at": "2026-08-30",
        "source": "CRM", "task_days": 3,
        "_profile": {
            "customer": "恒力纺织", "station": "车棚", "channel": "官网",
            "contact": "A. Greco", "contact_title": "总经理",
            "phone": "+39 045 812 3344", "email": "a.greco@hengli-textile.it",
            "address": "Via dell'Artigianato 9, 37135 Verona, Italy",
            "region": "意大利 · Verona", "period": "2026-08",
            "usage": 1_760_000, "area": 1_980, "capacity": 156, "ppa": 0.102,
            "irradiance": 1_275, "sop": "商机-意大利_车棚_SOP V18",
            "solution": "恒力纺织车棚解决方案 v4", "irr": 9.1,
            "intent_amount": 82_400, "amount_value": 81_100,
            # 合同在飞书合同里发起：编号/名称/状态由系统回读，CRM 只做人这 3 项的核对
            "contract_no": "CTR-2026-1021-0156",
            "contract_name": "恒力纺织 · 车棚光伏 PPA 意向合同（12 年 · €0.102/kWh）",
            "contract_state": "待签署", "contract_term": 12,
            "requirement": "员工停车场车棚 1,980 m²，需配 4 个充电桩，"
                           "年用电 176 万 kWh，接受 12 年 PPA",
        },
        "_progress": {
            "lead": "done", "convert": "done", "ic.submit": "done", "ic.review": "done",
            "quote.claim": "done", "quote.generate": "done", "quote.sign": "done",
            "survey.assign": "done", "survey.accept": "done", "survey.result": "done",
            "survey.dd": "done", "assess.assign": "done", "assess.design": "done",
            "assess.solution": "done",
            "assess.material": "done", "assess.legal": "done", "assess.finance": "done",
            "assess.tech": "done", "assess.decision": "done", "assess.approve": "done",
            "contract.sign": "active",
        },
        "_notes": {
            "lead": "08-30 客户主动来电 · 陈经理录入",
            "convert": "09-01 转商机 · 锁定「商机-意大利_车棚_SOP V18」",
            "ic.submit": "09-04 收资完成",
            "ic.review": "09-05 审核通过",
            "quote.claim": "系统自动认领",
            "quote.generate": "156 kWp · PPA €0.102/kWh",
            "quote.sign": "陈经理完成报价签署，客户回签",
            "survey.assign": "自动分配踏勘",
            "survey.accept": "赵工接单",
            "survey.result": "09-16 踏勘回填完成",
            "survey.dd": "09-19 尽调收资完成，双支线汇合",
            "assess.assign": "固定人员周方案",
            "assess.solution": "《恒力纺织车棚解决方案 v4》",
            "assess.material": "资料齐备，无缺项",
            "assess.legal": "法务通过 · 含充电桩条款",
            "assess.finance": "财务通过 · 付款条件 3:4:3",
            "assess.tech": "技经 IRR 9.1% > 红线 8%，通过",
            "assess.decision": "10-20 线下投决通过",
            "assess.approve": "马PM 立项，转入意向合同签署",
            "contract.sign": "10-21 飞书合同已发起 · CTR-2026-1021-0156 · 审批通过，待客户电子签",
        },
        "_todos": {
            "contract.sign": {
                "days": 3, "flag": "📜", "action": "去签署",
                "meta": "已停留 3 天 · PM 已立项",
                "hint": "飞书合同已发起 · 待客户电子签 · 3 项信息已带入",
            },
        },
    },
    {
        "id": "proj-liansheng",
        "name": "联盛家居 · 车棚光伏",
        "customer": "联盛家居",
        "capacity": "265 kWp",
        "amount": "€138,200",
        "region": "意大利 · Bergamo",
        "stage_idx": 5,
        "stage": "签约完成",
        "current_task": "完成正式签约",
        "current_owner": "内部销售经理（ISM）",
        "waiting_role": "ISM",
        "waiting_me": True,
        "related": "你录入的线索 · 你转的商机 · 意向合同你已双签，正式合同已双方电子签",
        "summary": "正式合同 11-16 双方电子签完成 · 合同/审批记录/授权书已归档，核对收尾后点办结成单",
        "updated": "今天 07:50",
        "code": "SALES-2608-IT-0265",
        "sales_owner": "陈经理",
        "followups": 3,
        "visit_at": "",
        "status": "进行中",
        "created_at": "2026-08-14",
        "source": "RTB", "task_days": 1,
        "_profile": {
            "customer": "联盛家居", "station": "车棚", "channel": "官网",
            "contact": "R. Sala", "contact_title": "董事长",
            "phone": "+39 035 445 7788", "email": "r.sala@liansheng-home.it",
            "address": "Via Autostrada 14, 24126 Bergamo, Italy",
            "region": "意大利 · Bergamo", "period": "2026-08",
            "usage": 2_300_000, "area": 2_480, "capacity": 265, "ppa": 0.099,
            "irradiance": 1_210, "sop": "商机-意大利_车棚_SOP V18",
            "solution": "联盛家居车棚解决方案 v3", "irr": 9.3,
            "intent_amount": 138_200, "contract_no": "CT-2026-0871",
            # 签约收尾核对（S13）用到的正式状态：合同/签署/归档都已在系统里，人不填任何东西
            "contract_term": 12, "amount_value": 138_200,
            "closing_at": "11-16", "feishu_flow": "FC-2026-1116-0031",
            "open_items": [
                {"t": "履约保函纸质原件未到（现有银行电子回执）", "who": "财务 · 王会计",
                 "due": "成单后 5 个工作日", "tag": "不阻塞成单"},
                {"t": "客户侧并网备案受理号待回填（GSE）", "who": "陈经理（ISM）",
                 "due": "成单后 10 个工作日", "tag": "不阻塞成单"},
                {"t": "首期款开票信息未确认（客户财务对接人待定）", "who": "财务 · 王会计",
                 "due": "首期款到账前", "tag": "不阻塞成单"},
            ],
            "requirement": "展厅停车场车棚 2,480 m²，兼顾品牌形象与发电，"
                           "年用电 230 万 kWh，接受 12 年 PPA",
        },
        "_progress": {
            "lead": "done", "convert": "done", "ic.submit": "done", "ic.review": "done",
            "quote.claim": "done", "quote.generate": "done", "quote.sign": "done",
            "survey.assign": "done", "survey.accept": "done", "survey.result": "done",
            "survey.dd": "done", "assess.assign": "done", "assess.design": "done",
            "assess.solution": "done",
            "assess.material": "done", "assess.legal": "done", "assess.finance": "done",
            "assess.tech": "done", "assess.decision": "done", "assess.approve": "done",
            "contract.sign": "done", "closing.sign": "active",
        },
        "_notes": {
            "lead": "08-14 官网表单提交 · 陈经理认领录入",
            "convert": "08-16 转商机 · 锁定「商机-意大利_车棚_SOP V18」",
            "ic.submit": "08-20 收资完成",
            "ic.review": "08-21 审核通过",
            "quote.claim": "系统自动认领",
            "quote.generate": "265 kWp · PPA €0.099/kWh",
            "quote.sign": "陈经理完成报价签署，客户回签",
            "survey.assign": "自动分配踏勘",
            "survey.accept": "赵工接单",
            "survey.result": "09-02 踏勘回填完成",
            "survey.dd": "09-05 尽调 8 份齐备，双支线汇合",
            "assess.assign": "固定人员周方案",
            "assess.solution": "《联盛家居车棚解决方案 v3》",
            "assess.material": "无缺项",
            "assess.legal": "法务通过 · 含 12 年期限条款",
            "assess.finance": "财务通过 · 付款条件 2:5:3",
            "assess.tech": "技经 IRR 9.3% > 红线 8%，通过",
            "assess.decision": "10-18 线下投决通过",
            "assess.approve": "马PM 立项，转入意向合同签署",
            "contract.sign": "10-31 意向合同双签完成 · 陈经理签署",
            "closing.sign": "11-16 正式合同双方电子签完成 · 合同/审批记录/授权书已归档，等你点办结成单",
        },
        "_todos": {
            "closing.sign": {
                "days": 1, "flag": "🏁", "action": "去办结",
                "meta": "已停留 1 天 · 正式合同已双签",
                "hint": "正式合同 CT-2026-0871 已签署（11-16）· 核对收尾事项后办结成单",
            },
        },
    },
]

# ---------------------------------------------------------------- 任务池项目
# 「报价任务 / 踏勘任务」在 SOP 里本来是节点，但节点只有流转到某个人头上才会变成待办。
# 审批刚通过、或报价刚签完的那一刻，这条活对「适用范围内的所有内部报价员 / 踏勘技术员」
# 开放，谁都还没接——所以它先进任务池：谁认领归谁，认领人即任务负责人（见 data/pool.py）。
# 这些项目此刻没有任何 active 节点，因此既不在谁的待办里，也不算「卡在别人手上」。
POOL_APPLY: dict[str, dict[str, str]] = {
    "quote": {"apply": "生成报价单（报价测算）", "owner_label": "报价员",
              "task": "报价任务待认领", "time_label": "审批通过时间"},
    "survey": {"apply": "现场踏勘（踏勘回填）", "owner_label": "踏勘技术员",
               "task": "踏勘任务待认领", "time_label": "分配时间"},
}

_POOL_SEED: list[dict[str, Any]] = [
    # —— 内部报价员看到的池：收资审批通过，等报价员认领后出报价单 ——
    {"id": "proj-yuheng", "customer": "裕恒电子", "station": "车棚", "kind": "quote",
     "capacity": 640, "area": 5_600, "usage": 4_800_000, "ppa": 0.099, "irradiance": 1_290,
     "irr": 9.1, "region": "意大利 · Brescia",
     "address": "Via del Lavoro 8, 25010 Brescia, Italy",
     "contact": "G. Bianchi", "contact_title": "设备总监",
     "phone": "+39 030 998 1201", "email": "g.bianchi@yuheng-elec.it",
     "channel": "展会", "sales": "chengyanyun",
     "created": "2026-10-28", "approved": "2026-11-13 19:39",
     "requirement": "园区停车棚 5,600 m² 新建光伏车棚，兼顾车辆遮阳与发电，年用电 480 万 kWh"},
    {"id": "proj-ruisheng", "customer": "瑞盛新材料", "station": "屋顶", "kind": "quote",
     "capacity": 480, "area": 3_900, "usage": 3_600_000, "ppa": 0.102, "irradiance": 1_310,
     "irr": 9.3, "region": "意大利 · Bergamo",
     "address": "Via Autostrada 33, 24126 Bergamo, Italy",
     "contact": "L. Conti", "contact_title": "厂长",
     "phone": "+39 035 441 2288", "email": "l.conti@ruisheng-mat.it",
     "channel": "转介绍", "sales": "chengyanyun",
     "created": "2026-10-30", "approved": "2026-11-13 19:30",
     "requirement": "彩钢瓦厂房 3,900 m²，拟建 480 kWp 自发自用，需避开生产高峰施工"},
    {"id": "proj-guanglian", "customer": "广联物流", "station": "车棚", "kind": "quote",
     "capacity": 1_200, "area": 9_600, "usage": 8_400_000, "ppa": 0.097, "irradiance": 1_350,
     "irr": 9.5, "region": "意大利 · Bologna",
     "address": "Via del Frullo 14, 40138 Bologna, Italy",
     "contact": "M. Serra", "contact_title": "运营副总",
     "phone": "+39 051 337 6600", "email": "m.serra@guanglian-log.it",
     "channel": "广告投放", "sales": "xueling ma",
     "created": "2026-10-05", "approved": "2026-10-23 14:24",
     "requirement": "物流园停车场 9,600 m² 车棚光伏，重卡充电负荷叠加，年用电 840 万 kWh"},
    {"id": "proj-dechang", "customer": "德昌食品", "station": "冷库", "kind": "quote",
     "capacity": 260, "area": 2_100, "usage": 2_600_000, "ppa": 0.104, "irradiance": 1_240,
     "irr": 8.8, "region": "意大利 · Verona",
     "address": "Via dell'Industria 5, 37135 Verona, Italy",
     "contact": "A. Ferrari", "contact_title": "供应链总监",
     "phone": "+39 045 882 3311", "email": "a.ferrari@dechang-food.it",
     "channel": "呼叫中心", "sales": "xueling ma",
     "created": "2026-09-18", "approved": "2026-10-10 16:59",
     "requirement": "冷库屋顶 2,100 m²，制冷负荷全天候，希望 PPA 电价低于电网 25%"},
]


# ---------------------------------------------------------------- 踏勘技术员（SST）演示待办：单一数据源
# 一条 = 一个真实项目 + 一条派单记录。SST 待办数 = 这里 active 节点的数量，改这张表即可增减。
# 为什么表驱动：以前项目画像写在 _POOL_SEED、派单写在 dispatch.py 的 _SEED、复位写在
# INITIAL_PROGRESS / _INITIAL_CARD，三处必须手工对齐，加一条演示待办很容易漏一处导致
# 「待办列表有、项目详情没有」或「接单/复位后状态错乱」。现在三处全部由这张表派生。
#
# dispatch.status = 已接单 → survey.result active（处理中，可点进「维护踏勘结果」表单）
#                 = 待接单 → survey.accept active（只接单 / 拒单，点不进表单）
# 多样性是为了演示：自有人员 / 本地合作伙伴、不同踏勘人员、不同进场排期、不同停留天数。
SURVEY_DEMO: dict[str, dict[str, Any]] = {
    "proj-huarui": {
        "customer": "华瑞精密", "station": "屋顶", "capacity": 320, "area": 2_600,
        "usage": 2_400_000, "ppa": 0.101, "irradiance": 1_320, "irr": 9.2,
        "region": "意大利 · Milano", "address": "Via Mecenate 76, 20138 Milano, Italy",
        "contact": "R. Galli", "contact_title": "设施经理",
        "phone": "+39 02 771 5566", "email": "r.galli@huarui-precision.it",
        "channel": "官网", "sales": "chengyanyun",
        "created": "2026-10-16", "approved": "2026-11-11 15:20", "assigned": "2026-11-14 10:12",
        "requirement": "两层厂房平屋顶 2,600 m²，坡度 3°，需核算既有钢结构承载余量",
        "days": 3,
        "dispatch": {"mode": "自有人员", "person": "赵工", "person_id": "sst-zhao",
                     "plan_start": "2026-11-18", "plan_end": "2026-11-19",
                     "resource": "高空作业车 1 台 · 屋面测厚仪", "contact": "R. Galli（设施经理）",
                     "drone": "需要", "status": "已接单", "reject_reason": "",
                     "at": "11-14 10:12", "by": "李工", "revisions": 1,
                     "accepted_at": "11-14 11:03", "accepted_by": "赵工", "route": "none"},
    },
    "proj-yongtai": {
        "customer": "永泰纺织", "station": "车棚", "capacity": 210, "area": 1_700,
        "usage": 1_500_000, "ppa": 0.103, "irradiance": 1_270, "irr": 8.9,
        "region": "意大利 · Padova", "address": "Via Uruguay 21, 35127 Padova, Italy",
        "contact": "T. Basso", "contact_title": "行政主管",
        "phone": "+39 049 884 2200", "email": "t.basso@yongtai-tex.it",
        "channel": "当地名人", "sales": "qi wenqian",
        "created": "2026-10-02", "approved": "2026-11-04 09:40", "assigned": "2026-11-07 09:05",
        "requirement": "厂前区停车棚 1,700 m²，需保留消防通道，屋面下方为员工班车停靠点",
        "days": 1,
        "dispatch": {"mode": "自有人员", "person": "赵工", "person_id": "sst-zhao",
                     "plan_start": "2026-11-20", "plan_end": "2026-11-21",
                     "resource": "保留消防通道作业面 · 无人机航拍", "contact": "T. Basso（行政主管）",
                     "drone": "需要", "status": "待接单", "reject_reason": "",
                     "at": "11-14 10:12", "by": "李工", "revisions": 1,
                     "accepted_at": "", "accepted_by": "", "route": "none"},
    },
    "proj-jingyi": {
        "customer": "精逸电子", "station": "屋顶", "capacity": 460, "area": 3_800,
        "usage": 3_400_000, "ppa": 0.100, "irradiance": 1_315, "irr": 9.2,
        "region": "意大利 · Brescia", "address": "Via Orzinuovi 45, 25125 Brescia, Italy",
        "contact": "P. Rinaldi", "contact_title": "厂务经理",
        "phone": "+39 030 353 1199", "email": "p.rinaldi@jingyi-elec.it",
        "channel": "展会", "sales": "chengyanyun",
        "created": "2026-10-19", "approved": "2026-11-12 09:35", "assigned": "2026-11-14 14:20",
        "requirement": "彩钢瓦屋顶 3,800 m²，局部有采光带，需无人机航拍补测阴影遮挡",
        "days": 4,
        "dispatch": {"mode": "自有人员", "person": "钱工", "person_id": "sst-qian",
                     "plan_start": "2026-11-19", "plan_end": "2026-11-20",
                     "resource": "屋面测厚仪 · 无人机 1 架", "contact": "P. Rinaldi（厂务经理）",
                     "drone": "需要", "status": "已接单", "reject_reason": "",
                     "at": "11-14 14:20", "by": "李工", "revisions": 1,
                     "accepted_at": "11-14 16:02", "accepted_by": "钱工", "route": "none"},
    },
    "proj-oulu": {
        "customer": "欧陆冷链", "station": "冷库", "capacity": 280, "area": 2_200,
        "usage": 2_800_000, "ppa": 0.104, "irradiance": 1_255, "irr": 8.9,
        "region": "意大利 · Verona", "address": "Via delle Nazioni 12, 37135 Verona, Italy",
        "contact": "G. Ferri", "contact_title": "运营总监",
        "phone": "+39 045 829 4410", "email": "g.ferri@oulu-cold.it",
        "channel": "转介绍", "sales": "xueling ma",
        "created": "2026-09-30", "approved": "2026-11-09 11:10", "assigned": "2026-11-16 10:05",
        "requirement": "冷库屋顶 2,200 m²，保温层不可打孔，需现场复核配重式支架方案",
        "days": 2,
        "dispatch": {"mode": "本地合作伙伴", "person": "Verona 本地勘查（Luca F.）",
                     "person_id": "loc-verona",
                     "plan_start": "2026-11-21", "plan_end": "2026-11-22",
                     "resource": "72h 内进场 · 意语现场沟通", "contact": "G. Ferri（运营总监）",
                     "drone": "需要", "status": "已接单", "reject_reason": "",
                     "at": "11-16 10:05", "by": "李工", "revisions": 1,
                     "accepted_at": "11-16 15:40", "accepted_by": "Luca F.", "route": "none"},
    },
    "proj-fenghe": {
        "customer": "丰和纺织", "station": "车棚", "capacity": 340, "area": 2_700,
        "usage": 2_200_000, "ppa": 0.102, "irradiance": 1_290, "irr": 9.0,
        "region": "意大利 · Vicenza", "address": "Strada Statale 11, 36100 Vicenza, Italy",
        "contact": "S. Lorenzi", "contact_title": "行政经理",
        "phone": "+39 0444 962 310", "email": "s.lorenzi@fenghe-tex.it",
        "channel": "呼叫中心", "sales": "qi wenqian",
        "created": "2026-10-11", "approved": "2026-11-13 16:48", "assigned": "2026-11-17 09:30",
        "requirement": "员工停车棚 2,700 m²，需保留班车回转半径，进场避开交接班时段",
        "days": 3,
        "dispatch": {"mode": "自有人员", "person": "孙工", "person_id": "sst-sun",
                     "plan_start": "2026-11-23", "plan_end": "2026-11-24",
                     "resource": "消防通道作业面 · 激光测距仪", "contact": "S. Lorenzi（行政经理）",
                     "drone": "不需要", "status": "待接单", "reject_reason": "",
                     "at": "11-17 09:30", "by": "李工", "revisions": 1,
                     "accepted_at": "", "accepted_by": "", "route": "none"},
    },
    "proj-shengda": {
        "customer": "盛达精工", "station": "屋顶", "capacity": 620, "area": 5_100,
        "usage": 4_600_000, "ppa": 0.099, "irradiance": 1_340, "irr": 9.4,
        "region": "意大利 · Bergamo", "address": "Via Stezzano 8, 24126 Bergamo, Italy",
        "contact": "D. Colombo", "contact_title": "设备总监",
        "phone": "+39 035 210 7744", "email": "d.colombo@shengda-prec.it",
        "channel": "广告投放", "sales": "chengyanyun",
        "created": "2026-10-06", "approved": "2026-11-14 08:20", "assigned": "2026-11-18 08:40",
        "requirement": "联合厂房 5,100 m² 多跨屋面，需分跨复核承载与并网点位置",
        "days": 1,
        "dispatch": {"mode": "本地合作伙伴", "person": "Brescia 本地勘查（Marco B.）",
                     "person_id": "loc-brescia",
                     "plan_start": "2026-11-20", "plan_end": "2026-11-21",
                     "resource": "48h 内进场 · 结构初评", "contact": "D. Colombo（设备总监）",
                     "drone": "需要", "status": "待接单", "reject_reason": "",
                     "at": "11-18 08:40", "by": "李工", "revisions": 1,
                     "accepted_at": "", "accepted_by": "", "route": "none"},
    },
}


def _survey_pool_seed(pid: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """项目画像（_POOL_SEED 的字段）从 SURVEY_DEMO 派生：派单配置不进项目画像。"""
    s = {k: v for k, v in cfg.items() if k not in ("dispatch", "days")}
    return {**s, "id": pid, "kind": "survey"}


_POOL_SEED.extend(_survey_pool_seed(pid, cfg) for pid, cfg in SURVEY_DEMO.items())


def _days_since(ts: str) -> int:
    """「已用时长」：从审批通过 / 踏勘分配那一刻起算的整天数（不足一天算 1 天）。"""
    try:
        d = datetime.strptime(str(ts)[:10], "%Y-%m-%d")
    except ValueError:
        return 1
    return max(1, (datetime.now() - d).days)


def _pool_project(s: dict[str, Any]) -> dict[str, Any]:
    """池里的一个项目：进池时没人接手，所以不给 active 节点，只带「进池时刻」。"""
    kind = s.get("kind", "quote")
    meta = POOL_APPLY[kind]
    station = s.get("station", "屋顶")
    cap, area = int(s["capacity"]), int(s["area"])
    created = s.get("created", "2026-10-28")
    approved = s.get("approved", "2026-11-10 10:00")
    assigned = s.get("assigned", approved)
    sales = s.get("sales", "chengyanyun")
    intent = cap * 520
    ppa = float(s.get("ppa", 0.101))
    progress: dict[str, str] = {
        "lead": "done", "convert": "done", "ic.submit": "done", "ic.review": "done",
    }
    notes = {
        "lead": f"{created[5:]} 名片扫码录入 · 销售经理 {sales} 建档",
        "convert": f"{created[5:]} 线索转商机 · 锁定「商机-意大利_{station}_SOP V15」",
        "ic.submit": "收资完成 · 12 个月电费账单 + 屋面结构图 + 并网资料",
        "ic.review": f"{approved[:10]} 销管审批通过（资质 / 收资 / 用电 三项齐全）",
    }
    if kind == "quote":
        summary = (f"收资审批 {approved[:10]} 已通过 · {cap:,} kWp / 年用电 {s['usage']:,} kWh · "
                   f"等适用范围内的内部报价员认领后出具报价单")
        todos = {"quote.generate": {
            "days": 1, "flag": "🧮", "action": "去出报价",
            "meta": "刚认领 · 收资已审核通过",
            "hint": "认领人即任务负责人 · 测算输入齐备，启用 S02 出三套 PPA 方案，采纳后生成报价单",
        }}
    else:
        progress.update({"quote.claim": "done", "quote.generate": "done",
                         "quote.sign": "done", "survey.assign": "done"})
        notes.update({
            "quote.claim": "报价任务由李工认领并办结",
            "quote.generate": f"报价单 v1：{cap} kWp · PPA €{ppa:.3f}/kWh · 12 年",
            "quote.sign": "客户回签报价单 v1 · 双签完成",
            "survey.assign": f"{assigned[:10]} 踏勘任务释放到【踏勘任务池】"
                             "（不指定人，等适用范围内的踏勘技术员认领）",
        })
        summary = (f"报价单 v1 已双签 · {assigned[:10]} 踏勘任务释放到池 · "
                   f"{cap:,} kWp / 屋顶 {area:,} m² · 等踏勘技术员认领后约定现场时间")
        todos = {"survey.result": {
            "days": 1, "flag": "📐", "action": "去踏勘",
            "meta": "刚认领 · 待约定现场时间",
            "hint": "认领人即任务负责人 · 现场实测后回填踏勘结果，与尽调支线汇合后开启综合评估",
        }}
    return {
        "id": s["id"],
        "name": f"{s['customer']} · {station}光伏",
        "customer": s["customer"],
        "capacity": f"{cap:,} kWp",
        "amount": f"€{intent:,}",
        "region": s.get("region", "意大利"),
        "stage_idx": 1 if kind == "quote" else 2,
        "stage": "测算与报价" if kind == "quote" else "踏勘和尽调",
        "current_task": meta["task"],
        "current_owner": "任务池 · 未分配",
        "waiting_role": "",
        "waiting_me": False,
        "related": f"{meta['apply']} · 销售经理 {sales} 提交",
        "summary": summary,
        "updated": approved,
        "code": f"SALES-{created[2:4]}{created[5:7]}-IT-{cap:04d}",
        "sales_owner": sales,
        "followups": 4,
        "visit_at": "",
        "status": "进行中",
        "created_at": created,
        "source": s.get("channel", "CRM"),
        "task_days": _days_since(approved),
        # 任务池元信息：池子列表要的 5 列（类型 / 申请类型 / 销售经理 / 进池时间 / 认领人）
        "_pool": {
            "kind": kind, "type": station,
            "apply": meta["apply"], "owner_label": meta["owner_label"],
            "time_label": meta["time_label"],
            "pool_at": assigned if kind == "survey" else approved,
            "approved_at": approved, "assigned_at": assigned,
            "sales": sales,
        },
        "_profile": {
            "customer": s["customer"], "station": station,
            "channel": s.get("channel", "CRM"),
            "contact": s.get("contact", "—"), "contact_title": s.get("contact_title", "—"),
            "phone": s.get("phone", "—"), "email": s.get("email", "—"),
            "address": s.get("address", "地址待收集"),
            "region": s.get("region", "意大利"), "period": created[:7],
            "usage": s["usage"], "area": area, "capacity": cap, "ppa": ppa,
            "irradiance": s.get("irradiance", 1_300), "grid_price": 0.13,
            "sop": (f"商机-意大利_{station}_SOP V18" if station == "车棚"
                    else f"商机-意大利_{station}_SOP V15"),
            "solution": f"{s['customer']}{station}解决方案 v1",
            "irr": s.get("irr", 9.0), "intent_amount": intent, "contract_no": "—",
            "requirement": s.get("requirement", ""),
        },
        "_progress": progress,
        "_notes": notes,
        "_todos": todos,
    }


CANNED_PROJECTS.extend(_pool_project(s) for s in _POOL_SEED)


# ---------------------------------------------------------------- 踏勘技术员：派给你的多条待办
# 2026-11-17 口径：SST 首页不再有「任务认领/分配池」页签，踏勘任务一律以「派单 → 接单」的方式
# 落到具体的人头上。所以每个踏勘种子项目进池后立刻被派给具体踏勘人员，状态由 SURVEY_DEMO 决定：
#   已接单 → survey.result active → 待办「处理中」，可直接进「维护踏勘结果」表单；
#   待接单 → survey.accept active → 待办「待接单」，只能接单 / 拒单，接单后才可进表单。
# 为什么改数据而不是新增项目：池子对 SST 已经没有入口了，留在池里等于这条活谁都看不见。
# 2026-11-18：演示数据从 2 条扩到 6 条（自有人员 / 本地合作伙伴、不同排期与停留天数），
# 全部改由 SURVEY_DEMO 一张表派生，避免项目画像 / 节点状态 / 派单记录三处对不上。


def _as_dispatched_survey(p: dict[str, Any], cfg: dict[str, Any]) -> None:
    """把一个「在池里等认领」的踏勘项目，按 SURVEY_DEMO 的派单配置落到具体人头上。"""
    d = cfg["dispatch"]
    accepted = d["status"] == "已接单"
    person = d["person"]
    at = d["at"]
    start = d["plan_start"]
    days = cfg.get("days", 1)
    partner = d["mode"] == "本地合作伙伴"
    p["_pool_state"] = {"by": person, "at": at}     # 池子按「有人接手」把它过滤掉
    p["_pool"] = {**(p.get("_pool") or {}), "claimed_by": person, "claimed_at": at}
    p["_progress"]["survey.assign"] = "done"
    p["_progress"]["survey.accept"] = "done" if accepted else "active"
    p["_progress"]["survey.result"] = "active" if accepted else "pending"
    p["_progress"]["survey.dd"] = "done"      # 尽调材料随报价收资一并归档，不单独挂待办
    p["current_task"] = "维护踏勘结果"
    p["current_owner"] = "踏勘技术员（SST）"
    p["waiting_role"] = "SST"
    p["status"] = "进行中"
    p["updated"] = at
    p["task_days"] = days                      # 列表「已用时长」按派单日起算
    p["_notes"]["survey.assign"] = f"{at} 内部报价员{d['by']}派单给{person}（{d['mode']}）"
    p["_notes"]["survey.accept"] = (f"{d['accepted_at']} {person}接单 · 约定 {start[5:]} 进场"
                                    if accepted else f"{at} 已派单 · 等{person}接单（接单前不进入办理）")
    p["_notes"]["survey.result"] = (f"{start[5:]} 进场踏勘 · 结果回填即开综合评估" if accepted
                                    else "接单后进场踏勘 · 回填踏勘结果")
    p["_todos"] = {
        "survey.accept": {
            "days": days, "flag": "📨", "action": "接单 / 拒单",
            "meta": f"{at} 派给你 · 等你接单",
            "hint": "接单前不能填表单 · 接单后转为「处理中」即可进表单维护踏勘结果；排期有冲突可拒单并写明原因",
        },
        "survey.result": {
            "days": days, "flag": "📐", "action": "去填踏勘结果",
            "meta": f"{person}{'（本地合作伙伴）' if partner else ''}已接单 · {start[5:]} 进场",
            "hint": "现场实测数据与地块附件回填 · 提交后与尽调材料一起开综合评估",
        },
    }


for _p in CANNED_PROJECTS:
    _cfg = SURVEY_DEMO.get(_p["id"])
    if _cfg:
        _as_dispatched_survey(_p, _cfg)


def refresh_project(p: dict[str, Any]) -> dict[str, Any]:
    """按 _progress / _profile 重算一个项目的派生数据（时间线 / 站点卡 / 记录 / 客户档案）。

    认领会改 _progress（节点 from pending → active），改完必须重算时间线，
    否则新负责人点开项目看到的还是「未流转」的空模板。
    """
    prof = {**p["_profile"], "customer": p["customer"]}
    p["timeline"] = _timeline(prof, p["_progress"], p["_notes"], p.get("_labels"),
                              p.get("_rollback"), p)
    p["site"] = _site_of(prof)
    # 跟进记录：表单里每个 AI 预填字段点开溯源，落点就是这里的某一条（不是泛泛的「附件库」）
    p["records"] = build_records(p)
    # 列表行的「地址」直接取项目画像里的项目地址（与 📍 定位卡同源，不另存一份）
    p["address"] = prof.get("address") or "地址待收集"
    # 客户信息页签：客户 5 项 + 地址 3 项（时间线建好之后再算，潜客来源/地区直接取线索节点填的值）
    p["customer_profile"] = _customer_of(prof, {"timeline": p["timeline"], "site": p["site"]})
    return p


# ---------------------------------------------------------------- 已提交的设计成果（4.2）
# 只给「4.2 已办结、方案负责人正在审」的三条商机挂成果：字段名与 design_output 完全一致，
# 物料清单 8 列 / 服务项 4 列与办理单同一张表。项目详情 4.2 与待审批弹窗读同一份，
# 不做第二份副本。其余项目（含嘉禾重工那条还在设计人员手上的）保持空白单。
DESIGN_SEEDS: dict[str, dict[str, Any]] = {
    "proj-shengfeng": {
        "fields": {
            "组件功率(Wp)": "580",
            "组件尺寸(mm)": "2278×1134×30",
            "组件块数每串（块）": "26",
            "逆变器台数": "2",
            "MPPT路数/路MPPT输入": "8 路 / 2 路 MPPT",
            "组件总块数（块）": "324",
            "直流装机量(kWp)": "187.92",
            "交流装机量(kW)": "180",
            "容配比": "1.04",
            "检修通道宽度（m）": "0.8",
            "隔离带宽度（m）": "1.2",
            "并网电压等级": "0.4KV低压",
            "箱变/并网柜容量/台数": "CV 1000KVA/0.4kV · 1 台",
            "并网柜容量": "1000KVA/0.4kV",
            "敷设方式": "桥架",
        },
        "files": {
            "布置图": ["盛丰电子-屋面布置图-v2.pdf"],
            "单线图": ["盛丰电子-电气单线图-v2.pdf"],
        },
        "materials": [
            ["单晶硅光伏组件", "MAT-PV-580", "块", "324", "屋面 A/B 区", "580Wp 2278×1134×30",
             "JKM580N-72HL4", "N 型 TOPCon 双面组件"],
            ["组串式逆变器", "MAT-INV-100", "台", "2", "1# 并网点", "100kW 800V",
             "SG100CX", "三相组串式，含通讯棒"],
            ["光伏支架", "MAT-MTG-01", "套", "1", "彩钢瓦夹具", "铝合金 6005-T5",
             "SF-RF-01", "含导轨、夹具、压块"],
            ["直流线缆", "MAT-CAB-PV", "m", "2,600", "红 / 黑各半", "PV1-F 1×4mm²",
             "PV4-1500", "耐候 1500V DC"],
        ],
        "services": [
            ["组件与支架安装", "项", "1", "含屋面防水恢复"],
            ["电气安装与并网调试", "项", "1", "含并网柜接线与保护定值整定"],
            ["屋面结构复核", "项", "1", "出图前完成附加荷载校核"],
        ],
    },
    "proj-zhonghong": {
        "fields": {
            "组件功率(Wp)": "580",
            "组件尺寸(mm)": "2278×1134×30",
            "组件块数每串（块）": "24",
            "逆变器台数": "2",
            "MPPT路数/路MPPT输入": "6 路 / 2 路 MPPT",
            "组件总块数（块）": "290",
            "直流装机量(kWp)": "168.2",
            "交流装机量(kW)": "160",
            "容配比": "1.05",
            "检修通道宽度（m）": "0.8",
            "隔离带宽度（m）": "1.0",
            "并网电压等级": "0.4KV低压",
            "箱变/并网柜容量/台数": "CV 1000KVA/0.4kV · 1 台",
            "并网柜容量": "1000KVA/0.4kV",
            "敷设方式": "桥架",
        },
        "files": {
            "布置图": ["中弘新材-厂房屋面布置图-v1.pdf"],
            "单线图": ["中弘新材-电气单线图-v1.pdf"],
        },
        "materials": [
            ["单晶硅光伏组件", "MAT-PV-580", "块", "290", "厂房 1# 屋面", "580Wp 2278×1134×30",
             "JKM580N-72HL4", "N 型 TOPCon 双面组件"],
            ["组串式逆变器", "MAT-INV-80", "台", "2", "屋面西侧", "80kW 800V",
             "SG80CX", "三相组串式，含通讯棒"],
            ["光伏支架", "MAT-MTG-02", "套", "1", "直立锁边夹具", "铝合金 6005-T5",
             "ZH-RF-02", "含导轨、夹具、压块"],
            ["交流线缆", "MAT-CAB-AC", "m", "320", "桥架敷设", "YJV 4×70mm²",
             "YJV-70", "0.6/1kV 铜芯"],
        ],
        "services": [
            ["组件与支架安装", "项", "1", "含屋面防水恢复"],
            ["电气安装与并网调试", "项", "1", "含并网柜接线与保护定值整定"],
            ["屋面结构复核", "项", "1", "出图前完成附加荷载校核"],
        ],
    },
    "proj-ruihai": {
        "fields": {
            "组件功率(Wp)": "580",
            "组件尺寸(mm)": "2278×1134×30",
            "组件块数每串（块）": "26",
            "逆变器台数": "3",
            "MPPT路数/路MPPT输入": "12 路 / 3 路 MPPT",
            "组件总块数（块）": "552",
            "直流装机量(kWp)": "320.16",
            "交流装机量(kW)": "300",
            "容配比": "1.07",
            "检修通道宽度（m）": "1.0",
            "隔离带宽度（m）": "1.2",
            "并网电压等级": "10KV中压",
            "箱变/并网柜容量/台数": "CV 1250KVA/0.4kV · 1 台",
            "并网柜容量": "1250KVA/0.4kV",
            "敷设方式": "桥架",
        },
        "files": {
            "布置图": ["瑞海新材-园区屋面布置图-v3.pdf"],
            "单线图": ["瑞海新材-10kV单线图-v3.pdf"],
        },
        "materials": [
            ["单晶硅光伏组件", "MAT-PV-580", "块", "552", "1#–4# 厂房屋面", "580Wp 2278×1134×30",
             "JKM580N-72HL4", "N 型 TOPCon 双面组件"],
            ["组串式逆变器", "MAT-INV-110", "台", "3", "分区并网", "110kW 800V",
             "SG110CX", "三相组串式，含通讯棒"],
            ["光伏支架", "MAT-MTG-03", "套", "1", "彩钢瓦 + 混凝土屋面", "铝合金 6005-T5 / 热镀锌",
             "RH-RF-03", "含导轨、夹具、配重块"],
            ["箱式变电站", "MAT-TR-1250", "台", "1", "10kV 并网", "1250kVA 10/0.4kV",
             "YBM-1250", "含高压环网柜与低压出线"],
            ["直流线缆", "MAT-CAB-PV", "m", "4,400", "红 / 黑各半", "PV1-F 1×4mm²",
             "PV4-1500", "耐候 1500V DC"],
        ],
        "services": [
            ["组件与支架安装", "项", "1", "四个屋面分区流水施工"],
            ["电气安装与并网调试", "项", "1", "含箱变、并网柜与调度通信联调"],
            ["屋面结构复核", "项", "1", "出图前完成附加荷载校核"],
            ["并网验收配合", "项", "1", "配合供电公司验收与送电"],
        ],
    },
}

for _p in CANNED_PROJECTS:
    _seed = DESIGN_SEEDS.get(_p["id"])
    if _seed:
        _p["_design"] = _seed


for _p in CANNED_PROJECTS:
    refresh_project(_p)


# ---------------------------------------------------------------- 办结一个节点（演示项目）
def complete_task(p: dict[str, Any], key: str, note: str = "", *,
                  status: str = "done") -> dict[str, Any]:
    """把某个节点置为 done，并按 SOP 拓扑把「前驱都已完成」的后继节点开出来。

    为什么要有这个：演示项目的节点办结以前只在前端内存里打个勾，回到首页（另一个页面）
    待办又回来了。踏勘结果提交必须真的落库（进程内），否则「提交后待办消失」是假的。

    status="review"（2026-11-20，设计方案输出在用）：提交 ≠ 办结。节点停在「审批中」，
      · 不进任何人的今日待办（待办只认 active），也不会开后继节点；
      · 项目卡改指审批人（解决方案负责人），项目详情 4.2 显示「审批中」+ 审批流；
      · 记下真实提交时间，审批抽屉不再用演示固定时间。
    """
    from datetime import datetime as _dt

    from sunflow.sops.meta import NEXT_TASKS, PRED_TASKS, TASK_LABELS

    p.setdefault("_progress", {})[key] = status
    stamp = _dt.now().strftime("%m-%d %H:%M")
    p.setdefault("_notes", {})[key] = note or f"{stamp} 「{TASK_LABELS.get(key, key)}」已提交"

    if status == "review":
        p.setdefault("_approval_at", {})[key] = _dt.now().strftime("%Y-%m-%d %H:%M:%S")
        p["current_task"] = TASK_LABELS.get(key, key) + "（审批中）"
        p["current_owner"] = "解决方案负责人（SOL）"
        p["waiting_role"] = "SOL"
        p["waiting_me"] = False
        p["updated"] = stamp
        refresh_project(p)
        return p

    for nxt in NEXT_TASKS.get(key, ()):
        if all(p["_progress"].get(x) == "done" for x in PRED_TASKS.get(nxt, ())):
            p["_progress"][nxt] = "active"

    # 项目卡上的「当前任务 / 负责人」跟着第一个 active 节点走
    nxt_key = next((k for k, v in p["_progress"].items() if v == "active"), "")
    if nxt_key:
        role = (task_roles(nxt_key) or ("",))[0]
        try:
            from sunflow.agents.registry import task_owner_agent
            owner = f"{task_owner_agent(nxt_key).display_name}（{role}）"
        except KeyError:
            owner = role
        p["current_task"] = TASK_LABELS.get(nxt_key, p.get("current_task", ""))
        p["current_owner"] = owner
        p["waiting_role"] = role
        p["updated"] = stamp
    else:
        p["current_task"] = "全流程办结"
        p["waiting_role"] = ""
    refresh_project(p)
    return p


# ---------------------------------------------------------------- 任务回退（演示项目）
def rollback_task(p: dict[str, Any], key: str, *, reason: str = "", missing: str = "",
                  expect_date: str = "", role: str = "",
                  snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    """把某个节点退回「未开始」，但把已填的记录留住。

    为什么要单独一个状态：pending 在 _timeline 里意味着「还没轮到、只给空模板」，
    直接写回 pending 会把办理页上填过的值 / 附件一并清空。这里记内部状态 reverted：
      · 对外 status 仍是 pending → 项目详情显示「未开始」，也不再进任何人的今日待办；
      · 字段按项目画像照常生成，再叠一层回退时的填写快照（snapshot）→ 记录留存；
      · _rollback 记住原因 / 所缺条目 / 期望收到报价时间，供项目详情与活动日志回看。
    """
    from datetime import datetime as _dt

    from sunflow.sops.meta import TASK_LABELS

    label = TASK_LABELS.get(key, key)
    p.setdefault("_progress", {})[key] = "reverted"
    stamp = _dt.now().strftime("%m-%d %H:%M")
    p.setdefault("_rollback", {})[key] = {
        "at": stamp, "role": role, "reason": reason, "missing": missing,
        "expect_date": expect_date, "snapshot": snapshot or {},
    }
    bits = [f"{stamp} 「{label}」任务回退"]
    if reason:
        bits.append("原因：" + reason)
    if missing:
        bits.append("所缺条目：" + missing)
    if expect_date:
        bits.append("期望收到报价：" + expect_date)
    bits.append("已填记录与附件留存，节点恢复「未开始」")
    p.setdefault("_notes", {})[key] = " · ".join(bits)

    # 项目卡回到这个节点（未开始 = 没有人在等它，因此 waiting_role / 待办都清空）
    p["current_task"] = label
    try:
        r = (task_roles(key) or ("",))[0]
        from sunflow.agents.registry import task_owner_agent
        p["current_owner"] = f"{task_owner_agent(key).display_name}（{r}）" if r else task_owner_agent(key).display_name
        p["waiting_role"] = ""
    except KeyError:
        p["waiting_role"] = ""
    p["waiting_me"] = False
    p["updated"] = stamp
    refresh_project(p)
    return p


# ---------------------------------------------------------------- 「轮到谁」判定
# 前置两个节点不归 agents.registry 管（它们是线索流转，不是 SOP 子任务），单独给归属。
PRE_ROLES: dict[str, tuple[str, ...]] = {"lead": ("SM", "ISM"), "convert": ("ISM",)}


def task_roles(key: str) -> tuple[str, ...]:
    """节点/子任务 → 负责角色集合（前置节点单独判，SOP 子任务取 agent 归属）。"""
    if key in PRE_ROLES:
        return PRE_ROLES[key]
    try:
        return (task_owner_agent(key).role.value,)
    except KeyError:
        return ()


def waiting_for(project: dict[str, Any], role: str) -> list[dict[str, Any]]:
    """该项目里「正停在谁手上」的节点；返回属于该角色的那些。

    节点 status=active 就是「已流转到负责人、还没办结」。所以待办不用另外维护一张表：
    项目推进到哪、卡在谁手上，待办就跟着变。

    2026-11-18：盛丰电子的「法务合规评估」已回到 active（法务试点新办理单），
    因此法务视角的「等待我处理」直接由通用口径算出，不再按项目/角色单独补一条。
    """
    r = (role or "").upper()
    return [
        t for t in project.get("timeline", [])
        if t.get("status") == "active" and r in task_roles(t.get("key", ""))
    ]
