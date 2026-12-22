"""项目跟进记录（沟通记录）：表单里每个 AI 预填字段的溯源落点。

为什么单独一份：
    表单上「✦ AI 建议 · 2026-10 邮件 · 土地文件」这个徽标，点开必须落到一条
    **具体的跟进记录**——记录编号、时间、参与人、原文摘录、纪要要点、随附材料，
    以及「这条记录预填了哪几个字段」。只弹一个泛泛的「CRM 附件库」或「AI 推断」，
    就变成了「看起来可溯源、其实查不到」，等于没有溯源。

口径：
    1. 记录由项目画像生成，日期从 `_notes` 里抓（节点备注本来就有真实日期），
       不另造一套时间；
    2. id 用来源类型（expo / call / visit / mail / sys），
       与字段 provenance 的 `rec` 一一对应，前端靠它把 N 个字段聚到同一条记录上；
    3. 每条记录只写该次沟通**真实会产出**的信息（名片 OCR、屋面实测、账单、方案附件），
       不写「AI 觉得」——AI 推断项没有记录，就该显示「无原始文件」。
"""
from __future__ import annotations

import re
from typing import Any

# 记录类型 → 展示口径
REC_LABEL = {
    "expo": "首次接触",
    "call": "电话",
    "visit": "现场",
    "mail": "邮件",
    "quote": "签署",
    "sys": "系统",
}
REC_ICON = {"expo": "🪪", "call": "📞", "visit": "📍", "mail": "✉️", "quote": "✍️", "sys": "⚙️"}
REC_ORDER = ("expo", "call", "visit", "mail", "quote", "sys")

_D = re.compile(r"(?<!\d)(\d{1,2})-(\d{1,2})(?!\d)")
_WEEK = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _dates(notes: dict[str, str]) -> dict[str, str]:
    """从节点备注里按关键词抓各类型记录的日期（同一句里可能有多个日期）。

    例：「10-25 电话 + 10-18 现场两轮沟通」→ call=10-25、visit=10-18。
    按关键词就近匹配，比按出现顺序取更靠谱——顺序取决于人怎么写这句话。
    """
    keys = (
        ("call", ("电话", "通话")),
        ("visit", ("现场", "踏勘", "勘察")),
        ("mail", ("邮件", "回传")),
        ("expo", ("展会", "能源展", "名片", "转介绍")),
        ("sys", ("转商机", "商机创建", "建档")),
        ("quote", ("回签", "双签", "签署")),
    )
    out: dict[str, str] = {}
    for text in (notes or {}).values():
        s = str(text)
        for m in _D.finditer(s):
            tail = s[m.end(): m.end() + 10]
            if not (1 <= int(m.group(1)) <= 12 and 1 <= int(m.group(2)) <= 31):
                continue
            for kind, words in keys:
                if kind in out:
                    continue
                if any(w in tail for w in words):
                    out[kind] = f"{int(m.group(1)):02d}-{int(m.group(2)):02d}"
                    break
    return out


def _weekday(md: str) -> str:
    """2026-10-09 是周五；按 10 月基准推星期，纯展示用。"""
    try:
        mm, dd = (int(x) for x in md.split("-"))
    except ValueError:
        return ""
    # 2026-10-01 是周四
    base_m, base_d, base_w = 10, 1, 3
    delta = (mm - base_m) * 30 + (dd - base_d)
    return _WEEK[(base_w + delta) % 7]


def _shift(md: str, days: int) -> str:
    try:
        mm, dd = (int(x) for x in md.split("-"))
    except ValueError:
        return md
    dd += days
    while dd > 30:
        dd -= 30
    return f"{mm:02d}-{dd:02d}"


def _fmt_money(v: Any) -> str:
    try:
        return f"{float(v):,.0f}".replace(",", ",")
    except (TypeError, ValueError):
        return str(v or "—")


def build_records(project: dict[str, Any]) -> list[dict[str, Any]]:
    """一个项目的跟进记录（按时间正序：展会 → 电话 → 现场 → 邮件 → 系统）。"""
    p = project.get("_profile") or {}
    customer = p.get("customer") or project.get("customer") or "客户"
    contact = p.get("contact") or "客户联系人"
    title_of_contact = p.get("contact_title") or "负责人"
    station = p.get("station") or "屋顶"
    area = p.get("area") or 0
    usage = p.get("usage") or 0
    cap = p.get("capacity") or project.get("capacity") or "—"
    ppa = p.get("ppa")
    irr = p.get("irr")
    irr_txt = f"{irr}%" if irr is not None else "—"
    channel = p.get("channel") or "自主开发"
    email = p.get("email") or ""
    existing = p.get("existing_capacity")
    panel = p.get("panel_brand") or "—"
    solution = p.get("solution") or f"{customer} 光伏解决方案"
    sop = p.get("sop") or "标准 SOP"
    requirement = p.get("requirement") or ""
    mail_addr = email or "客户邮箱"
    code = ((project.get("id") or "proj").replace("proj-", "")[:1] or "P").upper()
    def rno(i: int) -> str:
        return f"#REC-2026-{code}{i:02d}"

    ds = _dates(project.get("_notes") or {})
    d_expo = ds.get("expo") or "10-08"
    d_sys = ds.get("sys") or _shift(d_expo, 3)
    d_visit = ds.get("visit") or _shift(d_sys, 6)
    d_call = ds.get("call") or _shift(d_visit, 7)
    d_mail = ds.get("mail") or _shift(d_visit, -4)
    # 报价回签：客户把双签件回传的那一次沟通（签署件 / 双签日 / 采用版本 / 客户反馈都落在这条上）
    per = str(p.get("period") or "2026-10")
    sign_at = str(p.get("sign_date") or f"{per}-06")
    d_quote = ds.get("quote") or sign_at[5:]
    ver_raw = str(p.get("quote_version") or "v1（初版）")
    ver = "v2" if ver_raw.startswith("v2") else ("v3" if ver_raw.startswith("v3") else "v1")
    term = "12 年" if ver == "v2" else "10 年"
    sign_file = f"报价单-{customer}-{ver}-客户回签.pdf"
    sign_feedback = str(p.get("sign_feedback") or
                        f"客户接受 €{ppa}/kWh 报价口径，要求按约定窗口进场施工")

    expo_title = ("意大利能源展 · 交换名片与需求初判"
                  if channel == "展会" else f"{channel} · 首次接触与需求初判")
    expo_files = ["名片扫描件-正面.jpg", "名片扫描件-背面.jpg"] if channel == "展会" else [
        f"{customer}-来访登记.pdf"]
    call_title = f"电话沟通 · PPA 电价与{station}方案口径"
    visit_title = f"现场勘察 · {station}与并网条件核验"
    mail_title = "邮件 · 收资材料与初版方案"

    recs = [
        {
            "id": "rec-expo", "no": "",
            "type": "首次接触", "kind": "expo",
            "date": d_expo, "weekday": _weekday(d_expo), "dur": "20 分钟",
            "title": expo_title,
            "summary": f"{channel}首次接触，客户主动询问{station}扩建，明确投资意向。",
            "people": f"{contact}（{title_of_contact}）· 陈经理（ISM）",
            "points": [
                f"客户主动询问{station}扩建，明确投资意向",
                f"交换名片：{contact} · {title_of_contact}",
                "提到厂区近期电费上涨 → 需求「省电费」来源",
                f"确定方案方向：{station}（非{'车棚' if station == '屋顶' else '屋顶'}）",
            ],
            "quote": f"「隔壁厂装了，看着还不错。」—— {contact}",
            "files": expo_files,
            "nodes": ["lead"],
        },
        {
            "id": "rec-sys", "no": "",
            "type": "系统", "kind": "sys",
            "date": d_sys, "weekday": _weekday(d_sys), "dur": "—",
            "title": "商机创建 · 线索转商机",
            "summary": f"线索转化为商机，商业模式按线索表单预填，自动分配至陈经理（ISM）。",
            "people": "系统自动 · 线索来源：" + channel,
            "points": [
                "线索表单 14 项带入商机，客户档案同步建档",
                f"SOP 模板匹配：{sop}",
                "自动分配负责人：陈经理（ISM）",
                f"装机 {cap} · 合同额 {_fmt_money(project.get('amount'))}",
            ],
            "quote": f"系统日志 · 线索来源：{channel}",
            "files": [],
            "nodes": ["lead", "convert"],
        },
        {
            "id": "rec-visit", "no": "",
            "type": "现场", "kind": "visit",
            "date": d_visit, "weekday": _weekday(d_visit), "dur": "90 分钟",
            "title": visit_title,
            "summary": f"踏勘组现场核验屋面与并网条件，实测面积 {area:,} m²，与 CRM 偏差 4%。",
            "people": f"{contact} · 设备部 2 人 · 踏勘一组 · 现场照片 12 张",
            "points": [
                f"现场核验{station}：实测 {area:,} m²，与卫星测绘偏差 4%（容差内沿用 CRM 值）",
                (f"既有 {existing} KW {panel}板电站，运维成本是核心关注点"
                 if existing else f"无既有电站，需新建并网"),
                f"并网容量 {cap}，变压器余量待供电局确认",
                "现场照片、屋顶上下方照片、结构图已归档至商机附件库",
            ],
            "quote": f"「柱子位置你们照平面图定，别挡产线。」—— {contact}",
            "files": ["现场勘察记录表.xlsx", "屋顶上下方照片-7张.zip", "正射影像图.tif"],
            "nodes": ["ic.submit", "survey.result"],
        },
        {
            "id": "rec-call", "no": "",
            "type": "电话", "kind": "call",
            "date": d_call, "weekday": _weekday(d_call), "dur": "25 分钟",
            "title": call_title,
            "summary": (f"客户对 €{ppa}/kWh 有兴趣但未承诺，反复确认施工窗口与并网方式。"
                        if ppa else "客户确认方案方向与施工窗口，要求补充报价口径。"),
            "people": f"{contact} · 陈经理（ISM）· 通话录音已转纪要",
            "points": [
                (f"PPA €{ppa}/kWh 有兴趣但未承诺，客户锚点为当地电网价 8 折" if ppa
                 else "客户要求先看报价口径再谈电价"),
                f"反复确认施工窗口 → 归纳为需求「{requirement[:24] or '限期并网'}」",
                f"装机 {cap} 与合同额 {_fmt_money(project.get('amount'))} 已对齐口径",
                f"约定现场拜访完成收资（{d_visit}）",
            ],
            "quote": f"「价格能压到 €{ppa} 的话，我们领导那边好谈。」—— {contact}" if ppa
                     else f"「先给个总价，我们再往上报。」—— {contact}",
            "files": ["通话录音 25:14 · 已自动转纪要"],
            "nodes": ["ic.submit", "quote.sign"],
        },
        {
            "id": "rec-mail", "no": "",
            "type": "邮件", "kind": "mail",
            "date": d_mail, "weekday": _weekday(d_mail), "dur": "—",
            "title": mail_title,
            "summary": f"发送初版容量测算与同园区案例，另客户回传电费账单与消防合规证明。",
            "people": f"发送至 {mail_addr} · 已读",
            "points": [
                "客户回传近 12 个月电费账单 → 年用电量、DSO、并网电压来源",
                "消防合规证明（CPI）随土地文件一并发送 → 已归档附件库",
                f"初版容量测算按辐照 {p.get('irradiance', '—')} kWh/m²·年 口径",
                f"方案初稿：{solution}",
            ],
            "quote": f"邮件主题「{solution} 初稿 · 同园区案例参考」",
            "files": ["电费账单.pdf", "消防合规证明-CPI.pdf", "方案初稿 v0.pdf"],
            "nodes": ["ic.submit", "quote.generate", "survey.dd"],
        },
        {
            "id": "rec-quote", "no": "",
            "type": "签署", "kind": "quote",
            "date": d_quote, "weekday": _weekday(d_quote), "dur": "—",
            "title": f"报价单回签 · 客户双签（{ver}）",
            "summary": f"客户把双签件回传（{ver} · {term} PPA · €{ppa}/kWh），"
                       f"同步确认采用版本与客户反馈，等 ISM 登记后开踏勘。",
            "people": f"{contact}（{title_of_contact}）· 陈经理（ISM）· 回签件已归档",
            "points": [
                f"客户回传签署件：{sign_file}（签字页 + 骑缝章齐全）",
                f"双签完成：{sign_at} · 客户签字与我方盖章同日",
                f"回签件页眉版本：{ver}（{term} PPA）· 与价格版本记录一致，未采用初版 v1",
                f"客户反馈：{sign_feedback}",
            ],
            "quote": (f"「期限能拉到 12 年就签，价格不压了。」—— {contact}" if ver == "v2"
                      else f"「按这个价走，尽快排期进场。」—— {contact}"),
            "files": [sign_file, "签署页扫描件-2页.pdf"],
            "nodes": ["quote.sign"],
        },
    ]

    # 记录编号按**时间先后**排：编号乱序会让人以为记录本身是乱序的
    recs.sort(key=lambda r: (r["date"], REC_ORDER.index(r["kind"])))
    for i, r in enumerate(recs, 1):
        r["no"] = rno(i)

    for r in recs:
        r["meta"] = [
            ["记录编号", r["no"]],
            ["时间", f"2026-{r['date']}（{r['weekday']}）· {r['dur']}"],
            ["参与", r["people"]],
            ["归属", f"商机 · {customer}"],
        ]
        r["irr"] = irr_txt
    recs.sort(key=lambda r: REC_ORDER.index(r["kind"]))
    return recs
