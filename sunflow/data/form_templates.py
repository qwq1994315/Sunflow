"""节点完整表单规格（人工维护，与原型 SOP 表单同源）。

为什么单独一份：
    规则引擎只负责「能自动推出来的字段」（AI 带入 / 规则计算），它是数据管道，
    不是表单定义。真实业务表单的项数远多于能自动推的项——厂房产权归属、屋顶材质、
    消防 CPI、石棉瓦是否清除、屋顶结构分层、正射影像、电费单……必须由人核对或补录。
    如果办理页只渲染引擎产出，一张 29 项的表单就会被缩成 6 项，用户看到的
    「表单」和真实业务表单对不上（2026-11-04 反馈）。

口径：
    字段集、分组、选项直接对齐原型 `SOP_FORMS`（intake / quote / survey / assess），
    只是把「宏发机械」的样例值换成当前项目画像的值；
    有数据源的标 AI 带入并给可点开的来源摘录，没有数据源的标「仅手动录入」。
"""
from __future__ import annotations

from typing import Any


def _f(
    field: str,
    label: str,
    type: str = "text",
    *,
    required: bool = True,
    value: Any = None,
    unit: str = "",
    options: list[str] | None = None,
    mode: str = "silent",
    src: str = "",
    excerpt: list[str] | None = None,
    meta: list[list[str]] | None = None,
    kind: str = "attachment",
    note: str = "",
    ask: str = "",
    variants: dict[str, Any] | None = None,
    link: dict[str, str] | None = None,
    locked: bool = False,
    ph: str = "",
    hide_empty: bool = False,
    lock_tag: str = "",
    open_files: bool = False,
) -> dict[str, Any]:
    """一个字段规格。`src` 为空 = 无数据源（人工录入）。

    `variants`：下拉选项的「同族数据」——选了哪一项，就把同族数据代入别的字段
    （报价单签署的 v1 / v2 就是这种：选版本 → 换签署件、换双签日期、换签署草稿）。
    每一项自带 `src`（这一版的原件与页眉）与 `skill`（这一版能生成的办理草稿），
    `link` 说明要代入哪些字段，前端只按配置执行，不再写死字段名。
    """
    prov = None
    if src:
        prov = {
            "ref_id": "SRC-" + field,
            "kind": kind,
            "title": src,
            "verdict": "real" if mode != "calc" else "infer",
            "excerpt": excerpt or [],
            "meta": meta or [],
        }
    return {
        "field": field,
        "label": label,
        "type": type,
        "required": required,
        "value": value if mode != "manual" or value is not None else None,
        "unit": unit,
        "options": options or [],
        "mode": "manual" if not src else mode,
        "note": note or ask,
        "ask": ask,
        "provenance": prov,
        "rule_id": "",
        "rule_name": src or "人工录入",
        "kind": (prov or {}).get("kind", "manual"),
        "variants": variants or {},
        "link": link or {},
        "locked": locked,
        # 空值占位提示（如「采纳方案后自动代入」）：字段还没有值时给一句为什么空
        "ph": ph,
        # 生成后才出现的字段（报价单文件）：没生成前整行不渲染，不留空行占位
        "hide_empty": hide_empty,
        # 只读项的徽标文案（默认「🔒 代入」；生成的报价单是「📄 已生成」）
        "lock_tag": lock_tag,
        # 只读文件也允许点开：报价单文件这一行要能像其他字段一样展开，展开后直接下载
        "open_files": open_files,
    }


# ---------------------------------------------------------------- 01 初步沟通
def ic_submit(p: dict[str, Any]) -> list[dict[str, Any]]:
    """完成初步沟通（收资、资信初筛）：29 项 / 4 组，对齐原型 intake 表单。"""
    c = p.get("customer", "客户")
    st = p.get("station", "屋顶")
    area = p.get("area", 1112)
    per = p.get("period", "2026-10")
    site = f"{per} 现场勘察纪要"
    land = f"{per} 邮件 · 土地文件"
    bills = f"{c} 电费账单 {per}（近 12 个月）"
    archive = f"{c} · CRM 附件库"
    lead_form = "线索表单 · 商机创建"
    existing = p.get("existing_capacity", 222)
    install_at = p.get("existing_install", "2023-10-12")
    panel = p.get("panel_brand", "华威")
    roof_material = p.get("roof_material", "沥青防水层" if st == "车棚" else "彩钢瓦")
    needs = p.get("needs", ["离网用电", "参与激励政策", "投资", "省电费"])

    return [
        {
            "t": "建筑 / 屋面信息",
            "fields": [
                _f("property_ownership", "厂房产权归属", "select", value="自有产权",
                   options=["自有产权", "租赁", "未知"], src=land,
                   excerpt=[f"{c} 土地登记摘录 · 地块归属 {c}（自有）",
                            "用地性质：农业用地 · 可建车棚/屋顶光伏"],
                   meta=[["文件", "土地文件.pdf"], ["归档", per]]),
                _f("roof_material", "屋顶材质", "select", value=roof_material,
                   options=["彩钢瓦", "沥青防水层", "混凝土", "瓦"], src=site,
                   excerpt=[f"现场记录：{st}面为{roof_material}，整体完好",
                            "局部固定件轻微锈蚀，不影响安装"],
                   meta=[["记录方式", "现场勘察"], ["记录人", p.get("contact", "—")]]),
                _f("roof_life_left", "剩余屋顶使用年限（年）", "number", value=18, unit="年",
                   src=site, excerpt=["主体结构 2012 年建成，设计使用年限 50 年", "剩余可覆盖 PPA 期限 20 年"],
                   meta=[["依据", "结构设计说明"]]),
                _f("roof_structure", "屋面结构类型", "select", value="钢结构",
                   options=["钢结构", "混凝土结构", "桁架结构"], src=site,
                   excerpt=["钢结构门式刚架，柱距 6m", "檩条间距 1.5m，可直铺导轨"],
                   meta=[["记录方式", "现场勘察"]]),
                _f("roof_built", "屋顶竣工年限（年）", "number", value=2019,
                   src=site, excerpt=["防水层 2019 年翻修，验收记录齐全"],
                   meta=[["依据", "翻修验收记录"]]),
                _f("asbestos_removed", "石棉瓦屋面是否清除", "select", value="否",
                   options=["否", "是"], src=site,
                   excerpt=["现场未见石棉瓦，屋面为金属板"], meta=[["记录方式", "现场勘察"]]),
                _f("site_right_years", "场地权限年限（年）", "number", value=20, unit="年",
                   src=land, excerpt=["土地租赁合同：20 年，可续签"],
                   meta=[["合同", "土地租赁合同.pdf"]]),
                _f("roof_area", "屋顶面积(m²)", "number", value=area, unit="m²",
                   src=f"卫星测绘 · {per}", excerpt=[f"卫星影像量算可布置面积 {area:,} m²",
                                                 "与 CRM 录入值偏差 < 5%，采用卫星值"],
                   meta=[["测绘方式", "卫星影像 + 正射"], ["偏差", "< 5%"]]),
                _f("factory_built", "厂房建成年份", "number", value=2012,
                   src=site, excerpt=["厂房 2012 年建成投产"], meta=[["依据", "现场确认"]]),
                _f("fire_cpi", "消防合规状态（CPI）", "select", value="已取得",
                   options=["已取得", "待办理", "不适用"], src=archive,
                   excerpt=["消防合规证明-CPI.pdf · 有效期至 2027-06"],
                   meta=[["附件", "消防合规证明-CPI.pdf"]]),
                _f("fire_cpi_file", "消防合规文件（CPI）", "upload",
                   value="消防合规证明-CPI.pdf", src=archive,
                   excerpt=["CPI 证书扫描件 · 已在 CRM 附件库归档"],
                   meta=[["归档位置", "商机附件库 / 收资与资信"]]),
                _f("roof_photo_up", "屋顶上方照片", "upload", value="屋顶上方照片-4张.zip",
                   src=site, excerpt=["无人机正上方 4 张 · 含全景与局部"],
                   meta=[["拍摄", "现场勘察"]]),
                _f("roof_photo_down", "屋顶下方照片", "upload", value="屋顶下方照片-3张.zip",
                   src=site, excerpt=["室内仰拍 3 张 · 观察檩条与渗漏"],
                   meta=[["拍摄", "现场勘察"]]),
                _f("ortofoto", "光伏设备安装区域 / 正射影像图（Ortofoto）", "upload",
                   value="Ortofoto-正射影像图.tif", src="卫星测绘 · 正射影像",
                   excerpt=["正射影像已生成，可量算可布置区域"],
                   meta=[["来源", "卫星测绘"]]),
                _f("floor_plan", "建筑平面图", "upload", value="平面图.pdf", src=archive,
                   excerpt=["建筑平面图 · 含柱网与设备间位置"],
                   meta=[["归档位置", "商机附件库"]]),
                _f("roof_layers", "屋顶结构分层说明（Stratigrafia）", "text",
                   value="沥青防水层 4cm / 保温层 8cm / 钢承板", src=site,
                   excerpt=["分层：防水层 4cm、保温 8cm、钢承板 1.2mm"],
                   meta=[["记录方式", "现场勘察"]]),
                _f("extra_note", "厂房情况补充说明", "text", required=False, mode="manual",
                   ask="选填 · 无则留空"),
                _f("extra_file", "厂房情况补充附件", "upload", required=False, mode="manual"),
                _f("privacy_consent", "隐私声明及同意书", "upload",
                   value="隐私声明及同意书-签署版.pdf", src=lead_form,
                   excerpt=["商机创建时已由客户签署并归档"],
                   meta=[["签署", "商机创建时"]]),
            ],
        },
        {
            "t": "电气信息",
            "fields": [
                _f("has_station", "客户是否已有电站", "select", value="是",
                   options=["是", "否"], src=site,
                   excerpt=[f"厂区已有 {existing} kW 电站（{install_at[:4]} 年投运）"],
                   meta=[["记录方式", "现场勘察"]]),
                _f("existing_capacity", "已安装电站容量", "number", value=existing, unit="KW",
                   src=site, excerpt=[f"铭牌：{existing} kW，{panel} 组件"],
                   meta=[["依据", "现场铭牌"]]),
                _f("existing_install_at", "安装时间", "text", value=install_at,
                   src=site, excerpt=["并网验收单日期即安装完成时间"],
                   meta=[["依据", "并网验收单"]]),
                _f("panel_brand", "光伏板品牌", "text", value=panel, src=site,
                   excerpt=[f"组件铭牌：{panel}"], meta=[["依据", "现场铭牌"]]),
                _f("inverter_brand", "逆变器品牌", "text", mode="manual",
                   ask="CRM 与历史纪要都没有记录，现场铭牌照片识别失败，无法从上下文推断"),
            ],
        },
        {
            "t": "用电信息",
            "fields": [
                _f("needs", "客户需求", "multi", value="、".join(needs),
                   options=["离网用电", "参与激励政策", "投资", "省电费", "降低碳排"],
                   src=f"{per} 电话沟通纪要",
                   excerpt=["客户口径：希望自发自用、参与激励政策；对投资回报敏感",
                            f"年用电约 {p.get('usage', 0):,} kWh"],
                   meta=[["沟通方式", "电话"], ["记录人", p.get("contact", "—")]]),
                _f("bill", "电费单", "upload", value="电费账单.pdf", src=bills,
                   excerpt=[f"POD IT001E{p.get('pod', '12345678')}",
                            f"年用电量合计 {p.get('usage', 0):,} kWh",
                            f"合同功率 {p.get('capacity', 0)} kW · 三相 400V"],
                   meta=[["账期", f"{per} 前 12 个月"], ["页数", "12"]]),
            ],
        },
        {
            "t": "资信初筛结论",
            "fields": [
                _f("business_model", "商业模式", "select", value="PPA PRO",
                   options=["PPA PRO", "PPA", "EPC", "储能配套"], src=lead_form,
                   excerpt=["商机创建时已确认商业模式：PPA PRO（客户零初投）"],
                   meta=[["来源", "线索转商机表单"]]),
                _f("solution_type", "解决方案类型", "select", value=st,
                   options=["屋顶", "车棚", "地面站", "电站升级", "产品", "储能"],
                   src=f"{per} 展会初识纪要",
                   excerpt=[f"客户端明确：{st}光伏，自发自用"],
                   meta=[["来源", "展会沟通"]]),
                _f("intent_level", "客户意向", "select", value="一般",
                   options=["强烈", "一般", "观望"], src="AI 判断 · 综合近 2 次沟通",
                   excerpt=["近两次沟通客户均表示『再评估』，未给出决策时间"],
                   meta=[["依据", "通话记录 + 邮件"], ["置信", "0.72"]], kind="rule"),
            ],
        },
    ]


# ---------------------------------------------------------------- 02 测算与报价
# 表单里的字段名（也是「采纳方案 → 代入方案值」的键）：报价单上一格一格抄下来的口径
Q_AREA = "屋顶面积(m²)"
Q_CAP = "装机容量 (kWp)"
Q_GEN = "首年总发电量 (kWh)"
Q_CAPEX = "CAPEX 项目开发费用 (EUR)"
Q_PPA = "PPA 售电电价 (EUR/MWh)"
# 合同期限不再是本页字段：它属于方案值（三套分别是 15 / 12 / 10 年），跟着采纳的那套走
Q_SAVE = "客户首年节省电费 (EUR)"
Q_IRR = "公司项目 IRR (%)"
Q_BILL = "电费账单"
Q_FILE = "报价单文件"


def _quote_number(p: dict[str, Any]) -> dict[str, Any]:
    """这一单的测算底数：面积 → 容量 → 发电量 → 投资。

    真实系统里这些数字由既有测算工具算，CRM 只展示与复算；演示里按当地基准单价 /
    辐照 / 0.25 kWp·m⁻² 布置密度推出来，同一项目每次刷新都稳定。
    """
    area = int(p.get("area") or 0) or 1_420
    cap = int(p.get("capacity") or round(area * 0.25))
    rad = int(p.get("irradiance") or 1_300)
    gen = int(cap * rad * 0.8)
    capex = int(cap * 520)
    grid = int(round(float(p.get("grid_price") or 0.13) * 1000))     # €/MWh（当地电网电价）
    base = int(round(float(p.get("ppa") or 0.104) * 1000))           # 平衡方案的 PPA 电价
    irr = float(p.get("irr") or 9.0)
    return {"area": area, "cap": cap, "rad": rad, "gen": gen, "capex": capex,
            "grid": grid, "base": base, "irr": irr}


def _quote_common_basis(grid: int) -> list[list[str]]:
    """三套方案共用的口径（只在卡片顶部说一次）。

    容量 / 发电量 / 投资已经是表单里的输入项，不必再贴三遍公式；
    这里留的是「三套在同一套假设下比较」这件事本身 —— 比价基准、发电口径、投资口径。
    """
    return [
        ["比价基准", f"当地电网 €{grid}/MWh，PPA 电价在此之下降价"],
        ["发电口径", "自发自用为主，不计首年衰减与积灰损失"],
        ["投资口径", "CAPEX 含支架与并网，不含 VAT 与并网费"],
    ]


def _quote_plans_nums(cap: int, gen: int, capex: int, grid: int, base: int,
                      irr: float, c: str = "客户") -> list[dict[str, Any]]:
    """按一组测算底数出三套方案：平衡 / 客户友好 / 公司友好。

    为什么是三套而不是一套数：报价不是一个「算出来的数」，而是客户省钱与公司收益之间
    的一次取舍。AI 的活是把三套口径的**方案值、计算依据、待确认项**一起摊开，
    报价员选哪套，就把哪套的数代入表单 —— 选完仍可手改。

    底数由调用方给：进页时用项目画像算出来的容量 / 发电量 / 投资，人改完参数点
    「重新测算」时用表单当前值 —— 前后端共用这一份公式，不会算出两套结果。
    """

    def saving(price: int) -> int:
        """客户首年省的电费：按自发自用量 ×（当地电网 − PPA）算，取整到百。"""
        return int(round(gen * (grid - price) / 1000 / 100.0)) * 100

    def payback(price: int) -> float:
        """静态回收期：投资 ÷ 年售电收入 × 1.2（含运维与保险）。"""
        return round(capex / max(1, gen * price / 1000) * 1.2, 1)

    def plan(pid: str, name: str, price: int, term: int, irr_pct: float,
             score: int, risk: str, tag: str = "", rec: bool = False,
             extra_basis: str = "", extra_issue: str = "") -> dict[str, Any]:
        save = saving(price)
        share = int(round((grid - price) * 100.0 / grid))
        rows: list[list[str]] = [
            ["PPA 电价", f"€{price}/MWh"],
            ["合同期限", f"{term} 年"],
            ["客户首年省电费", f"€{save:,}"],
            ["公司 IRR", f"{irr_pct}%"],
            ["静态回收期", f"{payback(price)} 年"],
            ["丢单风险", risk] + (["bad"] if "中" in risk or "高" in risk else []),
        ]
        basis = [
            f"电价：当地电网 €{grid}/MWh − 让利 {share}% → €{price}/MWh；"
            f"公司 IRR {irr_pct}%（红线 8%）",
            f"期限：{term} 年" + ("（贷款 8 年 + 2 年缓冲）" if term == 12 else
                                 ("（长于融资期限，靠长期限摊薄电价）" if term > 12 else
                                  "（与贷款期限同步，公司回款更快）")),
        ]
        # 取舍那句要跟着方案值走（让利比例 / IRR / 电价都会随参数变），否则改完参数文案还是旧的
        if extra_basis:
            basis.append(extra_basis.format(share=share, irr=irr_pct, price=price))
        issues = [
            "电价 / 期限为不含税口径，VAT 与并网费需在正式报价单确认",
        ]
        if extra_issue:
            issues.insert(0, extra_issue.format(share=share, irr=irr_pct, price=price))
        if irr_pct < 8:
            issues.insert(0, f"本套 IRR {irr_pct}% 已低于 8% 红线，落单前需走特批")
        return {
            "id": pid, "name": name, "tag": tag, "rec": rec, "score": score,
            "price": price, "term": term, "irr": irr_pct, "save": save,
            "rows": rows, "basis": basis, "issues": issues,
            "file": f"报价单-{c}-{name}-v1.pdf",
            # 采纳 = 把这一套的方案值代入「报价方案」4 项。
            # 进页这 4 项是空的，方案值就是它们的来源；代入后仍可手改、可重新测算。
            "fills": {Q_CAP: cap, Q_GEN: gen, Q_CAPEX: capex, Q_PPA: price},
        }

    return [
        plan("balance", "平衡方案", base, 12, irr, 92, "低", tag="推荐", rec=True,
             extra_basis="取舍：客户省 {share}% 电费、公司 IRR {irr}% 高于 8% 红线，两边都不紧绷",
             extra_issue="客户口径「电价低于电网 {share}%」正好是本方案，签约前建议再确认一次预算上限"),
        plan("customer", "客户友好方案", max(60, base - 8), 15, round(irr - 0.9, 1),
             86, "低",
             extra_basis="取舍：再让 8 欧元电价、期限拉到 15 年，IRR {irr}% 贴近 8% 红线",
             extra_issue="15 年超出标准 PPA 模板的 12 年上限，需法务确认条款可签"),
        plan("company", "公司友好方案", base + 8, 10, round(irr + 1.6, 1),
             78, "中高", extra_basis="取舍：期限压到 10 年、电价上浮到 €{price}/MWh，公司回款最快",
             extra_issue="电价高于同业均值，客户已比价两家，丢单风险需销售先确认"),
    ]


def _quote_plans(p: dict[str, Any]) -> list[dict[str, Any]]:
    """项目画像 → 三套方案（与前端「重新测算」共用 `_quote_plans_nums` 的公式）。"""
    n = _quote_number(p)
    return _quote_plans_nums(n["cap"], n["gen"], n["capex"], n["grid"], n["base"],
                             n["irr"], p.get("customer", "客户"))


def _quote_scheme_out(pl: dict[str, Any], c: str) -> dict[str, Any]:
    """一套方案给前端的样子（卡片渲染 + 采纳回填都用这一份）。"""
    return {
        "id": pl["id"], "name": pl["name"], "tag": pl["tag"], "rec": pl["rec"],
        "score": pl["score"], "rows": pl["rows"], "basis": pl["basis"],
        "issues": pl["issues"], "file": pl["file"], "fills": pl["fills"],
        # 方案值单列一份：前端「重新测算」要判断表单里的电价是不是某套方案的值（锚点不变）
        "price": pl["price"], "term": pl["term"], "save": pl["save"], "irr": pl["irr"],
        "srcTitle": f"{c} · {pl['name']}（€{pl['price']}/MWh · {pl['term']} 年）",
    }


def quote_generate(p: dict[str, Any]) -> list[dict[str, Any]]:
    """生成报价单：一张「报价方案」卡 = 4 项测算参数（非必填）+「报价单文件」上传（必填）。

    2026-11-20 改版：
      - 测算搬出本页 —— 点卡片下方「发起测算」外嵌 WiseGlow 收益测算工具，
        测算与出单都在工具里完成，本页不再内置 AI 测算、不再自动出 PDF；
      - 4 项参数全部非必填：工具测算完可带回来，也可以手填，甚至不填；
      - 「报价单文件」进页就露出、必填、可上传：从工具下载报价单后传回本页归档，
        它是本节点唯一硬性交付物。
    """
    c = p.get("customer", "客户")
    n = _quote_number(p)
    return [
        {
            "t": "报价方案",
            "q": "测算在 WiseGlow 收益测算工具中完成 · 4 项可带回可手填，报价单文件必传",
            "fields": [
                _f(Q_CAP, Q_CAP, "number", required=False, value=None, unit="kWp",
                   src="WiseGlow 收益测算工具 · 测算结果带入",
                   ph="请输入",
                   excerpt=["容量 = 屋顶可布置面积 × 0.25 kWp/m²（双排布局，间距 2.2 m）",
                            f"本单屋顶 {n['area']:,} m² → 参考容量 {n['cap']} kWp（采纳后代入）"],
                   meta=[["口径", "R-QUOTE-CALC"], ["代入方式", "S02 方案值"]], kind="rule"),
                _f(Q_GEN, Q_GEN, "number", required=False, value=None, unit="kWh",
                   src="WiseGlow 收益测算工具 · 测算结果带入",
                   ph="请输入",
                   excerpt=["发电量 = 容量 × 当地实测辐照 × 80% 系统效率",
                            f"本单参考 {n['rad']:,} kWh/m²·年 → 首年约 {n['gen']:,} kWh（采纳后代入）"],
                   meta=[["口径", "R-QUOTE-CALC"], ["代入方式", "S02 方案值"]], kind="rule"),
                _f(Q_PPA, Q_PPA, "number", required=False, value=None, unit="EUR/MWh",
                   src="WiseGlow 收益测算工具 · 测算结果带入",
                   ph="请输入",
                   excerpt=["电价 = 当地电网价 − 让利比例（按平衡口径）",
                            f"当地电网 €{n['grid']}/MWh；平衡方案参考 €{n['base']}/MWh"],
                   meta=[["方式", "双目标求解"], ["代入方式", "S02 方案值"]], kind="rule"),
                _f(Q_CAPEX, Q_CAPEX, "number", required=False, value=None, unit="EUR",
                   src="WiseGlow 收益测算工具 · 测算结果带入",
                   ph="请输入",
                   excerpt=["开发费用 = 容量 × 当地基准单价（含支架结构与并网）",
                            f"按 €520/kWp → 本单参考 €{n['capex']:,}（采纳后代入）"],
                   meta=[["口径", "R-QUOTE-CALC"], ["代入方式", "S02 方案值"]], kind="rule"),
                _f(Q_FILE, Q_FILE, "upload", required=True, value=None,
                   ph="添加附件",
                   excerpt=["在 WiseGlow 收益测算工具中测算完成后下载报价单，回到本页上传",
                            "也可上传客户或内部已有的报价单；提交时必须有这一份"],
                   meta=[["格式", "PDF / Excel / Word"], ["必填", "是"]]),
            ],
        },
    ]


def quote_form_meta(p: dict[str, Any]) -> dict[str, Any]:
    """本页多出来的动作：字段最下方那条「在 WiseGlow 收益测算工具 中测算并生成报价单」。

    2026-11-20 改版：页面内不再生成报价单。点「发起测算」外嵌测算工具，
    测算与出单都在工具里完成；下载后回到本页上传「报价单文件」。
    为什么由后端给：对外工具的名字、按钮文案、返回口径都是业务口径，
    不该散在前端 if 里。
    """
    c = p.get("customer", "客户")
    return {
        "calc": {
            "label": "在 WiseGlow 收益测算工具 中测算并生成报价单",
            "action": "发起测算",
            "tool": "WiseGlow 收益测算工具",
            "back": "生成报价单",
            "customer": c,
        },
    }


def quote_skill(p: dict[str, Any]) -> dict[str, Any]:
    """S02 测算与报价准备：出一套平衡方案（方案值 / 计算依据 / 待确认项）→ 启用即代入。

    对业务方给的技能说明逐项落成一张卡：
      - 用途：依据已确认资料和既有测算工具，辅助形成报价草稿及计算依据
      - 触发：需要核对测算输入、整理假设、比较测算结果或生成报价草稿时启用（点了才出）
      - 输入：已确认收资、参数、计算规则和报价模板（都在系统里，不用上传）
      - 流程：校验输入 → 调用既有测算 → 整理结果及假设 → 生成报价草稿
      - 输出：报价草稿、计算依据和待确认项 → 这里落成「一套方案 + 方案值 + 依据 + 待确认」
      - 边界：正式数值来自测算工具；价格及商务条件由报价员确认（AI 不替人定价）
    """
    c = p.get("customer", "客户")
    n = _quote_number(p)
    # 2026-11-19：本页从「三套并排、人挑一套」改成「只出一套、启用即代入」。
    # 报价员不再做横向比价，AI 直接给平衡方案（客户省电与公司 IRR 两头都留了余量）。
    plans = _quote_plans(p)[:1]
    cap, gen, capex = n["cap"], n["gen"], n["capex"]
    grid = n["grid"]

    sources: dict[str, Any] = {}
    for pl in plans:
        sources["SCH:" + pl["id"]] = {
            "ico": "🧮", "tag": f"测算方案 · {pl['name']}",
            "title": f"{c} · {pl['name']}（PPA €{pl['price']}/MWh · {pl['term']} 年）",
            "meta": [["方案", f"{pl['name']} · 得分 {pl['score']}/100"],
                     ["装机 / 发电", f"{cap} kWp · {gen:,} kWh"],
                     ["投资", f"€{capex:,}"],
                     ["测算工具", "既有测算 · 可复算"]],
            "quote": pl["basis"] + ["待确认：" + x for x in pl["issues"][:2]],
            "pts": pl["basis"][:3],
            "files": [{"name": pl["file"], "meta": f"PDF · {pl['name']} 报价单（草稿）",
                       "info": "采纳本方案后，这份报价单会作为本节点的定版文件写入。"}],
            "verdict": "infer",
            "verdictText": "方案值由既有测算工具算出，公式逐条列在本卡「计算依据」里，可复算；"
                           "价格与商务条件是否成立由报价员确认，AI 不替人定价。",
        }

    return {
        "icon": "🧮",
        "title": "S02 测算与报价准备",
        "who": "校验输入 · 调用既有测算 → 出一套方案并代入「报价方案」",
        "src": "✦ 测算与出单在 WiseGlow 收益测算工具中完成 · 本页留存报价单文件",
        "chat": ("已打开<b>生成报价单</b> · 这张「报价方案」卡有两件事："
                 "4 项测算参数（非必填，可由工具带回或手填），和必传的<b>「报价单文件」</b>。"
                 "点卡片最下方的<b>「发起测算」</b>会打开 <b>WiseGlow 收益测算工具</b>："
                 "在工具里完成测算、生成并下载报价单，再回到本页把文件传进「报价单文件」。"
                 "传好后按「核对无误 · 提交报价单并流转签署」流转。"),
        "toast": "AI 已完成测算 · 1 套方案值已代入「报价方案」",
        # 容量 / 投资与电价相互牵制：各组同时展开，代入后一次确认，不做逐组往返
        "parallel": True,
        "parallelWhy": "启用 → 方案值自动代入「报价方案」→ 生成报价单 → 提交",
        # 单方案模式：前端据此把技能入口移到卡头、启用后自动代入，不再让人挑
        "single": True,
        # 复核用的底数：前端「重新测算」把表单当前值发回 /api/quote/plans，
        # 服务端用同一份公式算，避免前后端各算一套数
        "baseline": {"cap": cap, "gen": gen, "capex": capex, "grid": grid,
                     "ppa": n["base"], "irr": n["irr"], "customer": c},
        "dormant": {
            "tag": "AI 技能",
            "who": "待启用 · 启用后由 AI 完成测算并代入 4 项",
            "body": ("点<b>启用</b>后，AI 会按本单已确认的收资与测算规则调用既有测算工具，"
                     "给出<b>一套报价方案</b>并直接代入「报价方案」，同时列出计算依据与待确认项："),
            "chips": ["🧮 一套报价方案", "📐 计算依据", "⚠️ 待确认项"],
            "foot": "代入后仍可手改；4 项齐了才能生成报价单。",
            "cta": "启用",
            "busy": "⏳ 正在校验输入、调用测算工具求解…",
        },
        "order": ["schemes", "issues"],
        "schemesLabel": "测算结果 · 已代入上方「报价方案」",
        "schemeCommon": _quote_common_basis(grid),
        "schemes": [_quote_scheme_out(pl, c) for pl in plans],
        "issuesLabel": "公共待确认项",
        "issues": [
            f"电费账单 12 个月缺 2026-08（客户补传中），年用电量按 11 个月外推 "
            f"—— 会影响自发自用比例与客户省电费测算",
            f"卫星量算 {n['area']:,} m² 与图纸 {int(n['area'] * 0.98):,} m² 差 2%，"
            f"踏勘结果出来前按卫星值计容量",
            f"报价单模板为意大利版 v18；客户若要求英文版需重出一版（数值不变）",
        ],
        "sources": sources,
        "foot": "正式数值来自测算工具，价格与商务条件由报价员确认；AI 不替人定价、不代签",
    }


def _quote_versions(p: dict[str, Any]) -> list[dict[str, Any]]:
    """上一个节点「生成报价单」产出的版本清单（v1 初版 → v2 客户议价版 → …）。

    真实系统里报价员每提交一版就落一条版本记录（版本号 / 出具日 / 期限 / 电价 / 文件）。
    这里优先用项目画像里的 `quote_versions`，没有就按画像凑出当前采用的那一版，
    保证任何项目点开签署页都能选到「上一个任务真正产出的版本」，而不是写死三个选项。
    """
    raw = p.get("quote_versions")
    if raw:
        out = [dict(v) for v in raw]
    else:
        c = p.get("customer", "客户")
        ppa = p.get("ppa", 0.101)
        per = p.get("period", "2026-10")
        ver = str(p.get("quote_version") or "v1（初版）")
        short = "v2" if ver.startswith("v2") else ("v3" if ver.startswith("v3") else "v1")
        out = [{
            "id": short, "label": ver, "gen": f"{per}-26", "term": "10 年", "ppa": ppa,
            "file": f"报价单-{c}-{short}.pdf", "signed": True,
            "sign_date": str(p.get("sign_date") or f"{per}-06"),
            "feedback": str(p.get("sign_feedback") or ""),
            "note": f"{per} 报价员出具 · 客户已回签",
        }]
    # 任务回退后重新出具的版本：真实系统由「生成报价单」节点写入，这里按同一结构追加，
    # 保证签署页的版本表 / 差异表能自动多出一行，不用改前端。
    out.extend(dict(v) for v in (p.get("quote_versions_extra") or []))
    return out


def _ver_diff(prev: dict[str, Any] | None, v: dict[str, Any]) -> str:
    """两个版本之间的差异（版本对应关系要能一句话说清改了什么）。"""
    if not prev:
        return f"首个提交版（{v['term']} PPA · €{v['ppa']}/kWh）"
    parts: list[str] = []
    if str(prev.get("term")) != str(v.get("term")):
        parts.append(f"PPA 期限 {prev.get('term')} → {v.get('term')}")
    if float(prev.get("ppa", 0) or 0) != float(v.get("ppa", 0) or 0):
        parts.append(f"电价 €{prev.get('ppa')} → €{v.get('ppa')}")
    if str(prev.get("capacity", "")) != str(v.get("capacity", "")):
        parts.append(f"装机 {prev.get('capacity', '—')} → {v.get('capacity', '—')} kWp")
    return "；".join(parts) if parts else "条款未变，仅重新出具"


def _ver_variant(c: str, v: dict[str, Any], prev: dict[str, Any] | None) -> dict[str, Any]:
    """一个版本的全套数据：文件、签署日期、反馈、可点开的原件、可生成的办理草稿。

    前端拿到它就能做「选版本 → 换签署件 / 换双签日期 / 换草稿」，不用再判断业务规则。
    """
    vid, label = v["id"], v["label"]
    file = v.get("file", "")
    signed = bool(v.get("signed"))
    sign_at = str(v.get("sign_date") or "")
    term, ppa_ = v.get("term", "—"), v.get("ppa", 0)
    diff = _ver_diff(prev, v)
    feedback = str(v.get("feedback") or "")

    title = (f"{c} 报价单 {label} · 客户回签件" if signed
             else (f"{c} 报价单 {label} · 客户批注件（未签字）" if file
                   else f"{c} 报价单 {label}（已提交，未回签）"))
    quote = [f"页眉：Quotazione {vid} · PPA {term} · €{ppa_}/kWh",
             f"出具：{v.get('gen', '—')} · 报价员"]
    if signed:
        quote += [f"签字页：客户授权代表 {sign_at}", f"盖章：我方同日 {sign_at}"]
    elif file:
        quote += [f"附件：{file}", "客户在原报价单上批注修改意见（无签字页 / 无盖章）"]
    else:
        quote += ["状态：客户未回签（无签字页 / 无盖章页）"]
    pts = [f"版本关系：{('相比 ' + prev['label'] + '，' + diff) if prev else diff}",
           f"客户反馈：{feedback or '暂无记录'}",
           ("签署材料：回签件含签字页与骑缝章，缺客户授权书" if signed
            else ("签署材料：只有客户批注件，没有签字页，不能当签署件" if file
                  else "签署材料：本版无回签件，采用它无法形成签署记录"))]
    if signed:
        pts.append(f"双签日期：优先取签署件签字页 {sign_at}，取不到才回落到回签邮件时间")

    if signed:
        evidence = [
            ["报价版本", f"{label} · {term} PPA · €{ppa_}/kWh", "客户签回这一版", f"回签件页眉 {vid}", "1 份"],
            ["版本关系", diff, "仅期限变化 · 电价未变" if prev and "电价" not in diff else diff, "报价版本记录", "2 份"],
            ["客户反馈", (feedback[:26] + "…") if len(feedback) > 26 else (feedback or "无"), "与签署版本一致", "回签邮件往来", "1 条"],
            ["签署材料", "签字页 + 骑缝章", "缺客户授权书", file, "2 份"],
            ["双签日期", f"签字页 {sign_at} / 盖章 {sign_at}", "同日双签", "签署栏", "1 处"],
        ]
        issues = [
            "回签件是扫描件，签章图片不能单独证明真实签署完成 → 提审前需核原件或补客户授权书",
            f"双签日期默认取签字页 {sign_at}；若我方盖章日不同，以盖章日为准手动改",
            (f"版本关系：{diff}，电价未变，无需重走报价审批" if prev and "电价" not in diff
             else f"版本关系：{diff}，改动涉及价格口径，建议先让报价员复核"),
        ]
        draft = (f"客户于 {sign_at} 回签报价单 {label}：{term} PPA · €{ppa_}/kWh，"
                 f"我方同日盖章，双签完成；采用版本 {label}，"
                 + (f"{prev['label']} 归档作废。" if prev else "本版为首个签署版本。"))
    else:
        evidence = [
            ["报价版本", f"{label} · {term} PPA · €{ppa_}/kWh", f"{v.get('gen', '—')} 提交，未回签", f"版本记录 {vid}", "1 份"],
            ["版本关系", (f"已被 {v.get('superseded_by', '后续版本')} 取代" if v.get("superseded_by") else diff),
             "客户要求改条款后重出", "报价版本记录", "2 份"],
            ["客户反馈", (feedback[:26] + "…") if len(feedback) > 26 else (feedback or "无"),
             "与本版条款冲突", "电话纪要", "1 条"],
            ["签署材料", "客户批注件，无签字页" if file else "无回签件",
             "缺签署件", file or "回签邮件", "1 份" if file else "0 份"],
        ]
        issues = [
            f"{label} 只有{'客户批注件' if file else '报价记录'}、没有签字页，采用它无法形成签署记录 → 建议改选已回签的版本",
            "客户反馈的期限要求与本版条款冲突，属实质差异，需重新出具报价后再签",
            "签章图片不能单独证明真实签署完成（本版尚无签章）",
        ]
        draft = (f"（不可提交）{v.get('gen', '—')} 提交 {label}：{term} PPA · €{ppa_}/kWh，"
                 + ("客户只回传了批注件，未签字；" if file else "客户未回签；")
                 + "版本关系：本版已被后续版本取代，采用它会与客户反馈冲突。")

    return {
        "id": vid, "label": label, "file": file,
        "quoted_file": file, "sign_date": sign_at if signed else "",
        "signed": signed, "term": term, "ppa": ppa_, "gen": v.get("gen", ""),
        "note": v.get("note", ""), "feedback": feedback,
        "srcTitle": title,
        "src": {
            "ico": "✍️" if signed else "📄",
            "tag": f"报价版本 · {vid} · {'已回签' if signed else ('客户批注件' if file else '未回签')}",
            "title": title,
            "meta": [["版本", f"{label} · {term} PPA"], ["出具", v.get("gen", "—")],
                     ["签署件" if signed else "客户回传", file or "无"],
                     ["签署栏日期", sign_at or "—"]],
            "quote": quote, "pts": pts,
            "files": ([{"name": file, "meta": f"PDF · 客户回签件 · {sign_at}",
                        "info": "客户回签的报价单原件，含签字页与骑缝章。"}] if signed
                      else ([{"name": file, "meta": "PDF · 客户批注件 · 未签字",
                              "info": "客户在原报价单上手写批注，没有签字页与盖章，只能作为条款变更依据。"}]
                            if file else [])),
            "verdict": "real" if signed else "infer",
            "verdictText": ("签署件、页眉版本与签字页日期均已归档，可逐字核对；"
                            "但签章图片不能单独证明真实签署完成，需人工核原件。") if signed else
                           ("这一版只有报价记录（或客户批注件），没有签字页；"
                            "草稿是按版本记录推出来的，不可作为签署依据。"),
        },
        "skill": {
            "title": "S03 签署材料核对与办理辅助",
            "who": "读版本 → 比对反馈与签署材料 → 标记差异 → 生成办理草稿",
            "draftLabel": "签署记录草稿",
            "issuesLabel": "待确认项",
            "evidence": evidence, "issues": issues, "draft": draft,
            "foot": "AI 不代签 · 签章图片不能单独证明真实签署完成，需人工核原件",
        },
    }


def quote_sign(p: dict[str, Any]) -> list[dict[str, Any]]:
    """报价单签署：客户签署报价文件 / 客户单签意向合同 → AI 解析 → 自动填入 3 项 → AI 核对。

    2026-11-19 口径：删掉「采用报价版本」下拉，进页 5 项全空。
    销售传两份附件：客户签回的报价单 + 客户单方签署的意向合同（后者独立归档）。
    报价文件传完后 AI 按这份附件解析，把签字页日期、客户原话、商机业务模式
    写进下面 3 项；再点卡片下方的「AI核对」，由 AI 生成签署记录草稿、
    历史报价单版本对应关系与待确认项。人核对后提交。
    解析 / 核对结果由 quote_sign_meta() 提供，这里只定义空表单骨架。
    """
    ph = "上传客户回签件后，AI 按签字页与回签邮件自动填入"
    return [
        {
            # 5 项的登记表：两份附件是唯一入口，下面 3 项由 AI 解析后代入，人只需核对。
            "t": "签署结果登记",
            "fields": [
                _f("quote_signed_file", "客户签署报价文件", "upload", value=None,
                   src="客户回签件 · 待上传",
                   ph="上传客户签字盖章的报价单 · 上传完成后 AI 自动解析并填入下方 3 项",
                   excerpt=["接收客户签字盖章的报价单 PDF / 图片",
                            "AI 读取签字页日期、客户批注与业务模式条款后自动填入下方 3 项"],
                   meta=[["接收格式", "PDF / 图片"], ["触发", "上传完成即解析"]],
                   kind="attachment"),
                _f("quote_intent_contract", "客户单签意向合同", "upload", value=None,
                   src="客户单方签署的意向合同 · 待上传",
                   ph="上传客户单方签署的意向合同（PDF / 图片）",
                   excerpt=["客户单方签署的意向合同 / 意向书扫描件",
                            "与「客户签署报价文件」分开归档，作为签署阶段的独立凭证"],
                   meta=[["接收格式", "PDF / 图片"], ["归档", "随本节点一并归档"]],
                   kind="attachment"),
                _f("quote_double_sign_at", "双签完成日期", "date", value=None,
                   mode="suggest", src="客户回签件 · 签字页日期（上传后由 AI 读取）",
                   ph=ph,
                   excerpt=["签字页含客户盖章 + 授权代表签字，日期取签字页",
                            "签字页缺日期时回落到回签邮件发送时间"],
                   meta=[["取值优先级", "签字页 > 回签邮件 > 我方盖章日"]],
                   kind="attachment"),
                _f("quote_feedback", "客户反馈备注", "text", required=False, value=None,
                   mode="suggest", src="客户回签件 · 批注与往来邮件（上传后由 AI 摘录）",
                   ph=ph,
                   excerpt=["摘录客户对这一版的原话（期限、价格、开工窗口）"],
                   meta=[["记录类型", "客户回签邮件 / 批注"]],
                   kind="record"),
                _f("quote_coop_mode", "合作模式", "select", value=None,
                   options=["PPA（合同能源管理）", "EMC 合同能源管理", "全额上网", "自发自用余电上网"],
                   mode="suggest", src="客户回签件 · 报价单条款（上传后由 AI 核对）",
                   ph=ph,
                   excerpt=["报价单条款与商机业务模式一致"],
                   meta=[["核对", "报价单 ↔ 商机业务模式"]],
                   kind="attachment"),
            ],
        },
    ]


def quote_sign_meta(p: dict[str, Any]) -> dict[str, Any]:
    """报价单签署的两段 AI 配置（均由项目画像派生，前端只负责展示）：

    ① uploadFill：上传「客户签署报价文件」→ AI 解析附件 → 自动填入 3 项 + 低调依据。
    ② aiCheck：报价文件传完后，卡片下方「AI核对」按钮可点 → AI 生成
       「签署记录草稿 / 历史报价单版本对应关系 / 待确认项」三块产物。

    演示口径：解析 / 核对结果取项目画像里该单真实的签署事实（回签版本签字页日期、
    客户原话、商机业务模式、历史报价版本清单），前端按上传件名标来源；
    真实系统里这一步是 OCR + 条款抽取 + 版本比对。
    """
    c = p.get("customer", "客户")
    versions = _quote_versions(p)
    signed = next((v for v in reversed(versions) if v.get("signed")), None) or {}
    per = str(p.get("period") or "2026-11")
    date = str(signed.get("sign_date") or p.get("sign_date") or f"{per}-16")
    feedback = str(signed.get("feedback") or p.get("sign_feedback")
                   or f"客户已回签报价单（{c}），条款按报价单口径确认，不再议价。")
    coop = str(p.get("business_model") or "PPA（合同能源管理）")
    term = str(signed.get("term") or "")
    ppa = signed.get("ppa") or p.get("ppa") or ""
    ref_file = str(signed.get("file") or f"报价单-{c}-客户回签.pdf")
    cur_label = str(signed.get("label") or signed.get("id") or "当前版本")
    # 除本次采用版之外的全部版本（含早前已回签、后被回退重办取代的），草稿里逐一列作废
    older = ([str(v.get("label") or v.get("id") or "—") for v in versions
              if str(v.get("id") or "") != str(signed.get("id") or "")] if signed else [])

    # ---- AI 核对产物：签署记录草稿 / 历史版本对应关系 / 待确认项 ----
    draft = (
        f"客户于 {date} 回签报价单 {cur_label}：{term or '—'} PPA · €{ppa}/kWh，"
        f"我方同日盖章，双签完成；本次采用 {cur_label}，"
        + (f"{'、'.join(older)} 归档作废。" if older else "本版为首个签署版本。")
        + f"客户反馈已登记：{feedback} 合作模式 {coop}；签署件与意向合同随本节点归档。"
    )
    # ---- 一张表搞定：历史版本 / 最新生成 / 客户签署文件，逐行给 AI 差异总结 ----
    # 口径约束：verRows 前 5 列不能动 —— role.js 用 r[0]/r[2]/r[3] 取本页报价单文件名，
    # 报价方案 PDF 用 r[0..4] 渲染「报价版本沿革」。第 6 列才是 AI 总结出的差异点，
    # 用户明确不要「逐个字段对比矩阵」，这里只给一段自然语言，说清跟上下版本差在哪。
    ver_cols = ["文件 / 版本", "出具日", "期限 / 电价", "状态",
                "与本次签署的关系", "差异点（AI 总结）"]
    latest = versions[-1] if versions else {}
    pick = signed or latest                  # 本页字段显示的那一版（有回签版就取回签版）
    pick_id = str(pick.get("id") or "")
    pick_label = str(pick.get("label") or pick_id or "—")
    sign_v = signed or pick
    hist_list = [v for v in versions if str(v.get("id") or "") != pick_id]
    prev = hist_list[-1] if hist_list else None

    ver_rows: list[list[str]] = []
    for i, v in enumerate(versions):
        is_signed = bool(v.get("signed"))
        sign_day = str(v.get("sign_date") or "")
        # 表格里只写「月-日」：完整年份在「出具日」列已经有了，重复会把这一列挤成三行
        if len(sign_day) == 10:
            sign_day = sign_day[5:]
        status = (f"{sign_day or '—'} 已回签" if is_signed
                  else ("客户批注 · 未签" if v.get("file") else "已提交 · 未回签"))
        later_signed = any(x.get("signed") for x in versions[i + 1:])
        is_pick = str(v.get("id") or "") == pick_id
        if is_signed and not later_signed:
            rel = "本次采用 · 与上传回签件一致"
        elif is_signed:
            # 回退重办后会有多个已签版本：只有最后一个是本次采用，早前的要标成被取代
            rel = "曾被回签 · 已被后续版本取代"
        elif later_signed:
            rel = "已被后续版本取代 · 归档作废"
        else:
            rel = _ver_diff(versions[i - 1] if i > 0 else None, v)

        # AI 差异总结（一段话，不是逐字段表格）：跟相邻版本 / 客户回签件比，差在哪
        if is_pick:
            ai = "本页「报价单文件」即此版（最新生成）；与客户回签件为同一版本，条款一致，未发现差异。"
        elif is_signed:
            # 已签但不是本次采用 = 早前签过、回退重办后被新版取代（不能写「未获签署」）
            ai = (f"曾被客户回签，回退重办后由本页最新版 {pick_label} 取代；"
                  f"相对最新版：{_ver_diff(v, pick)}。")
        elif later_signed:
            ai = (f"相对下一版：{_ver_diff(v, versions[i + 1])}；"
                  "本版未获签署，已归档作废。")
        else:
            ai = f"相对上一版：{_ver_diff(versions[i - 1] if i > 0 else None, v)}；本版尚未回签。"
        ver_rows.append([
            str(v.get("label") or v.get("id") or "—"),
            str(v.get("gen") or "—"),
            f"{v.get('term', '—')} · €{v.get('ppa', '—')}/kWh",
            status, rel, ai,
        ])

    # 客户签署报价文件也是要参与比对的一份文件，并进同一张表。
    # 行数动态：历史版本有几个就几行，不写死「三份」。
    extra_rows = [[
        "客户签署报价文件",
        date,
        f"{term or '—'} PPA · €{ppa}/kWh" if term else "—",
        "客户上传 · 已签章",
        "本次核对的上传件",
        (f"与本页最新生成版（{str(sign_v.get('id') or pick_id)}）为同一版本，条款一致；"
         "签章齐全，未发现手写附加条款，无需重走报价审批。"),
    ]]

    # AI 总括：把相邻版本的差异汇总去重（版本多时也能一句话说全，而不是只报最后一处）
    _diffs: list[str] = []
    for i in range(1, len(versions)):
        _d = _ver_diff(versions[i - 1], versions[i])
        if _d and "未变" not in _d and _d not in _diffs:
            _diffs.append(_d)
    if len(versions) <= 1:
        _summary = ("AI 总结：本单目前只有一个报价版本，无历史版本差异；"
                    "最新生成版与客户回签件一致。")
    elif _diffs:
        _summary = (f"AI 总结：本单共 {len(versions)} 个报价版本，"
                    f"版本间差异为「{'；'.join(_diffs)}」；"
                    "本页最新生成版与客户回签件为同一版本，未发现条款差异。")
    else:
        _summary = (f"AI 总结：本单共 {len(versions)} 个报价版本，各版本条款未变；"
                    "本页最新生成版与客户回签件一致。")
    ver_note = (f"本页「报价单文件」只显示最新采用的一版：{pick_label}。" + _summary +
                " 回退后重新出具的版本会自动追加为新的一行。")

    issues = [
        "回签件为扫描件，签章图片不能单独证明真实签署完成 → 提审前需核原件或补客户授权书",
        f"双签日期默认取签字页 {date}；若我方盖章日不同，以盖章日为准手动改",
        "版本差异已由 AI 总结并与客户回签件核对，无需重走报价审批",
        "客户单签意向合同需与双签报价件一并核对归档",
    ]

    return {
        "uploadFill": {
            "trigger": "客户签署报价文件",
            "wait": "上传客户签署报价文件后，AI 自动解析并填入下方 3 项",
            # 两个上传字段各自的空态提示：第二个附件只是「待上传」，不触发 AI 解析
            "hints": {
                "客户签署报价文件": "上传客户签署报价文件后，AI 自动解析并填入下方 3 项",
                "客户单签意向合同": "上传客户单方签署的意向合同 · 随本节点归档",
            },
            "toast": "AI 已按上传件解析 · 3 项已自动填入",
            "fills": {
                "双签完成日期": {"v": date, "src": f"签字页日期 {date or '—'} · 取自客户回签件"},
                "客户反馈备注": {"v": feedback, "src": "客户回签邮件 / 批注原话摘录"},
                "合作模式": {"v": coop, "src": "报价单条款 ↔ 商机业务模式一致"},
            },
            "basis": [
                f"签字页：{date or '—'}（客户盖章 + 授权代表签字）",
                (f"条款：{term} PPA · €{ppa}/kWh" if term else "条款：报价单与商机口径一致"),
                f"业务模式：{coop}",
                f"参考版本：{ref_file}",
            ],
        },
        "aiCheck": {
            "btn": "AI核对",
            "wait": "上传「客户签署报价文件」后可核对",
            "ready": "报价文件已上传 · 点「AI核对」生成草稿 / 版本对应关系 / 待确认项",
            "busy": "⏳ 正在核对签署材料…",
            "toast": "AI 核对完成 · 已生成签署记录草稿 / 版本对应关系 / 待确认项",
            "regen": "重新核对",
            "draftLabel": "签署记录草稿",
            "versionsLabel": "历史报价单版本对应关系",
            "issuesLabel": "待确认项",
            "draft": draft,
            "verCols": ver_cols,
            "verRows": ver_rows,
            "extraRows": extra_rows,
            "verNote": ver_note,
            "issues": issues,
            "foot": "AI 不代签 · 版本对应关系来自报价版本记录，待确认项需人工核原件",
        },
    }


# ---------------------------------------------------------------- 03 踏勘与尽调
def survey_assign(p: dict[str, Any]) -> list[dict[str, Any]]:
    """分配踏勘人员（内部报价员）：选人 + 排期 + 派单，派完这条任务仍挂在报价员手上，
    直到踏勘人员接单。接单状态 / 拒单原因由接单侧回写，派单时只读且为空。"""
    per = p.get("period", "2026-11")
    c = p.get("customer", "客户")
    area = p.get("area", 1_520)
    st = p.get("station", "车棚")
    return [
        {
            "t": "踏勘方式与人员",
            "fields": [
                _f("dispatch_mode", "踏勘执行方式", "select", value="自有人员",
                   options=["自有人员", "本地合作伙伴"],
                   src="规则引擎 · 按场地类型与档期匹配",
                   excerpt=[f"{st}项目优先内部踏勘组 · 跨大区可派本地合作伙伴"],
                   meta=[["规则", "R-DISPATCH-MODE"]], kind="rule"),
                _f("dispatch_person", "踏勘人员", "text", value="赵工（内部踏勘组 · 一组）",
                   src="按技能与档期匹配 · 内部踏勘组",
                   excerpt=["车棚 / 结构复核经验 · 本周可派", "近 3 个月 4 个车棚项目一次通过"],
                   meta=[["匹配", "技能 3/3"], ["档期", "本周可派"]]),
                _f("plan_start", "计划进场日期", "date", value=f"{per}-21",
                   src="按天气窗口自动排期", excerpt=["未来 10 天 3 个无雨窗口，取最早一个"],
                   meta=[["依据", "天气窗口"]]),
                _f("plan_end", "计划完成日期", "date", value=f"{per}-22",
                   src="按工作量预估", excerpt=[f"{area:,} m² 车棚 · 1 个作业日 + 1 个复核日"],
                   meta=[["工期", "2 天"]]),
                _f("dispatch_resource", "进场安排与资源说明", "text", required=False,
                   value="高空作业车 1 台 · 无人机航拍", mode="manual",
                   ask="选填：写明进场车辆、设备与配合需求"),
                _f("dispatch_contact", "现场对接人", "text",
                   value=f"{p.get('contact', 'G. Bianchi')}（{p.get('contact_title', '总经理')}）",
                   src="同步自收资记录 · 联系人",
                   excerpt=["客户联系人已确认可陪同进场"], meta=[["来源", "初步沟通 · 收资记录"]]),
                _f("dispatch_drone", "是否需无人机航拍", "select", value="需要",
                   options=["需要", "不需要"], src="按阵列规模与遮挡情况推荐",
                   excerpt=[f"{area:,} m² 车棚阵列 · 正射影像复核遮挡与排布"],
                   meta=[["规则", "R-DISPATCH-DRONE"]], kind="rule"),
                _f("accept_status", "接单状态", "select", value="",
                   options=["待接单", "已接单", "已拒单"], required=False, mode="manual",
                   locked=True, lock_tag="接单侧回写", ph="派单后由踏勘人员接单时回写"),
                _f("reject_reason", "拒单原因", "text", required=False, value="",
                   mode="manual", locked=True, lock_tag="接单侧回写",
                   ask="踏勘人员拒单时填写"),
            ],
        },
    ]


def survey_result(p: dict[str, Any]) -> list[dict[str, Any]]:
    """维护踏勘结果：项目级信息（基础信息 + 共用电气与并网）+ 地块信息（结构化字段 + 附件）。

    口径对齐 2026-11-17 的办理页（`/role/sst` 的「项目级信息 / 地块信息」两个页签）：
    踏勘员提交的就是这几组，项目档案里回看的必须是同一张单，不再另留一套屋面实测字段。
    """
    per = p.get("period", "2026-10")
    c = p.get("customer", "客户")
    st = p.get("station", "屋顶")
    site = f"踏勘一组 · {per} 现场记录"
    plot = "P1 " + ("停车场车棚区" if st == "车棚" else "主厂房屋顶")
    return [
        {
            "t": "基础信息",
            "fields": [
                _f("survey_date", "踏勘日期", "text", value=f"{per}-21", src="同步自派单排期",
                   excerpt=["派单排期：计划进场日即踏勘日期"], meta=[["来源", "踏勘派单"]]),
                _f("survey_conclusion", "踏勘初步结论", "select", value="具备安装条件",
                   options=["具备安装条件", "需整改后复勘", "不具备条件"],
                   src="AI 初判 · 现场照片 + 结构复核",
                   excerpt=["屋面结构完好、遮挡可控、并网条件满足"], meta=[["置信", "0.88"]], kind="rule"),
                _f("survey_report", "踏勘结论报告", "upload", value=f"{c}-踏勘结论报告-v1.pdf",
                   src=site, excerpt=["含结论、问题清单与整改建议"], meta=[["版本", "v1"]]),
            ],
        },
        {
            "t": "共用电气与并网信息",
            "fields": [
                _f("grid_voltage_s", "并网电压", "select", value="400V",
                   options=["400V", "10kV", "20kV"], src="同步自电费账单",
                   excerpt=["账单：三相 400V · 合同功率 400 kW"], meta=[["来源", "电费账单"]]),
                _f("distribution_room", "配电室位置", "select", value="室内",
                   options=["室内", "室外", "厂区外", "待确认"], src=site,
                   excerpt=["室内配电室，预留并网柜位置"], meta=[["方式", "现场确认"]]),
                _f("roof_guardrail", "屋面护栏", "select", value="局部缺失",
                   options=["完整", "局部缺失", "无"], src=site,
                   excerpt=["女儿墙内侧护栏局部缺失，需作业时补设安全绳"], meta=[["方式", "现场确认"]]),
                _f("lifting_condition", "施工吊装条件", "select", value="一般",
                   options=["良好", "一般", "受限（需协调）"], src=site,
                   excerpt=["吊装窗口需与生产错峰"], meta=[["方式", "现场确认"]]),
                _f("transport_channel", "材料运输通道", "select", value="通畅",
                   options=["通畅", "受限", "需临时开辟"], src=site,
                   excerpt=["东侧货运门 4.2m 净宽，可直接进场"], meta=[["方式", "现场确认"]]),
                _f("shift_pattern", "用电班次", "select", value="两班",
                   options=["单班", "两班", "三班连续"], src="同步自电费账单负荷曲线",
                   excerpt=["负荷曲线双峰，白/晚两班"], meta=[["来源", "电费账单"]]),
                _f("weekend_prod", "周末生产", "select", value="是", options=["是", "否"],
                   src="同步自电费账单", excerpt=["周六负荷率 78%"], meta=[["来源", "电费账单"]]),
                _f("holiday_prod", "节假日生产", "select", value="否", options=["是", "否"],
                   src="同步自电费账单", excerpt=["节假日负荷率 12%"], meta=[["来源", "电费账单"]]),
            ],
        },
        {
            "t": "地块 1 · 结构化字段",
            "fields": [
                _f("plot_name", "地块名称", "text", value=plot, src="按项目地址与屋面分区命名",
                   excerpt=["卫星测绘 · 屋面分区 P1"], meta=[["来源", "卫星测绘"]]),
                _f("plot_station_type", "电站类型", "select",
                   value="车棚光伏" if st == "车棚" else "屋顶光伏",
                   options=["屋顶光伏", "车棚光伏", "地面光伏", "光储一体"],
                   src="同步自商机 · 解决方案类型", excerpt=[f"解决方案类型：{st}"],
                   meta=[["来源", "商机"]]),
                _f("plot_shading", "周边遮挡", "select", value="邻近建筑",
                   options=["无", "树木", "邻近建筑", "设备"], src="现场照片阴影分析",
                   excerpt=["西侧 3 层办公楼，早晚投影覆盖边缘阵列"], meta=[["方式", "照片研判"]]),
                _f("plot_shading_impact", "遮挡影响程度", "select", value="轻微",
                   options=["无", "轻微", "中等", "严重"], src="按阴影仿真估算",
                   excerpt=["年发电量损失约 1.8%"], meta=[["依据", "阴影仿真"]]),
            ],
        },
        {
            "t": "地块 1 · 附件上传",
            "fields": [
                _f("plot_docs", "踏勘随附文档（账单 / 图纸 / 结构报告等）", "upload",
                   value=f"{c}-结构图纸+电费账单.zip", src="CRM 附件库 + 现场补拍",
                   excerpt=["6 个文件：结构图纸 2 / 电费账单 3 / CPI 1"], meta=[["份数", "6"]]),
                _f("plot_photos", "踏勘现场照片（必拍 / 选拍）", "upload", value="现场照片-12张.zip",
                   src=site, excerpt=["必拍点位 8 项已齐 + 选拍 4 张"], meta=[["份数", "12"]]),
                _f("plot_aerial", "鸟瞰图", "upload", value="鸟瞰图-DJI-01.jpg",
                   src="无人机航拍 · " + per, excerpt=["正射鸟瞰，用于阵列排布复核"],
                   meta=[["设备", "DJI Mavic 3E"]]),
            ],
        },
    ]


# ---------------------------------------------------------------- 01 初步沟通审核（销管）
def ic_review(p: dict[str, Any]) -> list[dict[str, Any]]:
    """销管审核：看的就是销售交上来的那张收资表（29 项）+ 审核结论。

    为什么直接复用 ic_submit：审核的对象是收资表单本身。之前这个节点只有 1 项
    「初步沟通审核结论」，销管在项目档案里点开看不到任何被审核的内容，
    与办理页的汇总复核（29 项）对不上（2026-11-05 反馈）。
    """
    per = p.get("period", "2026-10")
    groups = [
        {"t": g["t"], "fields": [dict(f) for f in g["fields"]]}
        for g in ic_submit(p)
    ]
    groups.append({
        "t": "销管审核结论",
        "fields": [
            _f("ic_review_result", "初步沟通审核结论", "select", value="通过",
               options=["通过", "退回补正"], mode="suggest",
               src="规则引擎 · 初步沟通审核预判（销管）",
               excerpt=["机器预判：收资 29 项齐备、屋面与用电口径一致、CPI 在有效期",
                        "仅「逆变器品牌」无数据源，已由销售现场铭牌回填"],
               meta=[["规则", "R-IC-REVIEW"], ["可复算", "是"]], kind="rule"),
            _f("ic_review_note", "审核意见", "text",
               value="资料齐备，屋面条件与用电口径一致，同意进入测算与报价。"),
            _f("ic_review_by", "审核人", "text", value="销管 · 王敏（SM）"),
            _f("ic_review_at", "审核时间", "text", value=f"{per}-28 15:20"),
        ],
    })
    return groups


# ---------------------------------------------------------------- 03 尽调收资
def survey_dd(p: dict[str, Any]) -> list[dict[str, Any]]:
    """尽调收资（内部报价员 ∥ 踏勘技术员）：逐份材料核对 + 齐套结论。"""
    per = p.get("period", "2026-10")
    c = p.get("customer", "客户")
    site = f"{per} 现场勘察纪要"
    land = f"{per} 邮件 · 土地文件"
    archive = f"{c} · CRM 附件库"
    bills = f"{c} 电费账单 {per}（近 12 个月）"
    return [
        {
            "t": "权属与合规材料",
            "fields": [
                _f("dd_land_title", "土地权属证明", "upload", value="土地权属声明.pdf",
                   src=land, excerpt=["土地登记摘录：产权人 = 用电户名"],
                   meta=[["文件", "土地权属声明.pdf"], ["归档", per]]),
                _f("dd_lease", "场地租赁合同 / 使用授权", "upload",
                   value="土地租赁合同-20年.pdf", src=land,
                   excerpt=["租期 20 年，可续签，含转租条款"], meta=[["期限", "20 年"]]),
                _f("dd_cpi", "消防合规证明（CPI）", "upload", value="消防合规证明-CPI.pdf",
                   src=archive, excerpt=["CPI 有效期至 2027-06"], meta=[["有效期", "2027-06"]]),
                _f("dd_privacy", "隐私声明及同意书", "upload",
                   value="隐私声明及同意书-签署版.pdf", src="线索表单 · 商机创建",
                   excerpt=["商机创建时已由客户签署归档"], meta=[["签署时点", "商机创建"]]),
                _f("dd_planning", "规划 / 建设许可（Edilizia Libera 或 PdC）", "select",
                   value="Edilizia Libera 简化", options=["Edilizia Libera 简化", "Permesso di Costruire", "待确认"],
                   src="规则引擎 · 当地报建口径", excerpt=["车棚/屋顶光伏适用简化备案"],
                   meta=[["规则", "R-PERMIT"], ["可复算", "是"]], kind="rule"),
            ],
        },
        {
            "t": "用电与并网材料",
            "fields": [
                _f("dd_bills", "近 12 个月电费账单", "upload", value="电费账单-12个月.pdf",
                   src=bills, excerpt=["POD IT001E12345678 · 年用电量已核对"],
                   meta=[["页数", "12"], ["账期", f"{per} 前"] ]),
                _f("dd_grid_apply", "并网申请 / 批复", "upload", value="并网申请回执.pdf",
                   src=f"{c} · 电网公司回执", excerpt=["DSO 受理回执，排队编号已生成"],
                   meta=[["受理方", p.get("dso", "e-Distribuzione")]]),
                _f("dd_structure", "结构承载评估报告", "upload", value="结构承载初评.pdf",
                   src=site, excerpt=["钢结构承载余量满足新增荷载"], meta=[["结论", "无需加固"]]),
                _f("dd_dso", "配电运营商（DSO）与接入点", "text",
                   value=f"{p.get('dso', 'e-Distribuzione')} · 400V 三相",
                   src=bills, excerpt=["账单抬头与接入电压"], meta=[["来源", "电费账单"]]),
            ],
        },
        {
            "t": "资信与商务材料",
            "fields": [
                _f("dd_fin_report", "企业资信 / 财务报表（近 2 年）", "upload",
                   value="资信报告-2025.pdf", src=f"{c} · 供应商资信平台",
                   excerpt=["评级 B+，无重大诉讼与欠税记录"], meta=[["评级", "B+"]]),
                _f("dd_insurance", "财产 / 第三者责任险保单", "upload", value="保单-2026.pdf",
                   src=archive, excerpt=["保额覆盖电站资产价值"], meta=[["到期", "2027-03"]]),
                _f("dd_contract_draft", "PPA 主协议草稿（已发客户）", "upload",
                   value="PPA-主协议-v3-草稿.pdf", src="法务模板库 · 意大利版",
                   excerpt=["条款版本 v3，待法务与客户法务对签"], meta=[["版本", "v3"]]),
                _f("dd_missing", "缺项与补正清单", "text", required=False, mode="manual",
                   value="无缺项", ask="有缺项时逐条列明，并写明补齐责任人"),
            ],
        },
        {
            "t": "齐套结论",
            "fields": [
                _f("dd_check_result", "尽调收资核对结果", "select", value="齐备",
                   options=["齐备", "缺项待补", "不满足"], mode="calc",
                   src="规则引擎 · 尽调清单比对",
                   excerpt=["11 类材料全部归档，缺项 0"], meta=[["规则", "R-DD-CHECK"]], kind="rule"),
                _f("dd_check_by", "核对人", "text", value="内部报价员（IQ）∥ 踏勘技术员（SST）"),
                _f("dd_check_at", "核对时间", "text", value=f"{per}-30 18:10"),
            ],
        },
    ]


# ---------------------------------------------------------------- 04 综合评估（各专业结论）
def _assess_groups(kind: str, p: dict[str, Any]) -> list[dict[str, Any]]:
    """综合评估各专业节点的「依据 + 结论」：结论不是凭空一句，材料与口径要能回看。"""
    per = p.get("period", "2026-10")
    c = p.get("customer", "客户")
    cap = p.get("capacity", 245)
    irr = p.get("irr", 8.6)
    ppa = p.get("ppa", 0.11)
    table: dict[str, list[dict[str, Any]]] = {
        # 法务 / 财务：对齐传统 CRM「法务（财务）合规评估」表单的必填结论项 ——
        # 主体是否匹配、法定代表人权限、产权与权属、剩余 DD 是否识别实质障碍，
        # 再加一份尽调报告。AI 只提供证据包与评估草稿，结论仍由法务 / 财务各自确认。
        "legal": [
            _f("legal_subject", "现有签约主体与交易结构是否匹配", "select", value="匹配",
               options=["匹配", "存在偏差，可补正", "不匹配，需调整交易结构"],
               src="法务证据包 · 主体 2 份（工商登记 + PPA 签署页）",
               excerpt=["工商登记：SHENGFENG ELECTRONICS S.R.L.",
                        "PPA 签署页同名同税号 · 与登记一致"],
               meta=[["证据包", "7 份"], ["AI 只做比对", "是"]], kind="evidence"),
            _f("legal_authority", "法定代表人 / 授权人权限【是否存在实质障碍】", "select",
               value="无实质障碍", options=["无实质障碍", "存在瑕疵，需补授权", "构成实质障碍"],
               src="法务证据包 · 签署 2 份（授权委托书 + 身份证明）",
               excerpt=["签署人非法定代表人，授权委托书有效期至 2027-03",
                        "授权范围覆盖本项目签约"],
               meta=[["证据包", "7 份"], ["AI 只做比对", "是"]], kind="evidence"),
            _f("legal_title", "产权人及权属情况【是否存在实质障碍】", "select",
               value="无实质障碍", options=["无实质障碍", "存在瑕疵，需补证明", "构成实质障碍"],
               src="法务证据包 · 产权 3 份（地籍证明 / 屋顶所有权 / 场地租赁）",
               excerpt=["地籍与屋顶所有权都指向同一产权人",
                        "缺「屋顶使用权证明」1 份 → 瑕疵，可在签约前补齐"],
               meta=[["证据包", "7 份"], ["AI 只做比对", "是"]], kind="evidence"),
            _f("legal_dd_left", "剩余 DD【是否识别实质障碍】", "select",
               value="未识别实质障碍",
               options=["未识别实质障碍", "识别障碍，已列问题清单", "需延长 DD"],
               src="法务证据包 · DD 清单比对",
               excerpt=["尽调清单 11 类已闭环", "未发现新增实质障碍"],
               meta=[["证据包", "7 份"], ["AI 只做比对", "是"]], kind="evidence"),
            _f("legal_dd_report", "法务尽调报告", "upload",
               value="法务尽调报告-盛丰电子-v3.pdf",
               src="法务证据包 · 报告定稿",
               excerpt=["含证据清单、问题清单与本轮结论"],
               meta=[["版本", "v3"], ["定稿", "法务复核后"]], kind="evidence"),
            _f("legal_result", "法务合规评估结论", "select",
               value="通过", options=["通过", "有条件通过", "不通过"], mode="suggest",
               src="规则引擎 · 法务合规预判",
               excerpt=["四项结论均为无实质障碍 / 未识别障碍（瑕疵 1 项，附补正）"],
               meta=[["规则", "R-LEGAL"]], kind="rule"),
            _f("legal_by", "结论确认人", "text", value="法务 · 唐律师（FL）",
               src="节点提交日志", excerpt=["四项结论由法务逐项选定后提交"],
               meta=[["确认方式", "逐项确认"]], kind="evidence"),
        ],
        "finance": [
            _f("fin_payee", "收付款主体与银行账户是否一致", "select", value="一致",
               options=["一致", "不一致，需走第三方代付", "不一致，暂缓执行"],
               src="财务证据包 · 现金流 2 份（报价底稿 + 测算表）",
               excerpt=["IBAN 账户主体 = 工商登记主体", "12 年 PPA 现金流复算一致"],
               meta=[["证据包", "6 份"], ["AI 只做复算", "是"]], kind="evidence"),
            _f("fin_credit", "客户资信与付款能力【是否存在实质障碍】", "select",
               value="无实质障碍", options=["无实质障碍", "需追加担保", "构成实质障碍"],
               src="财务证据包 · 资信 2 份（资信报告 + 电费账单 12 期）",
               excerpt=["资信评级 B+，无欠税与重大诉讼", "建议保留母公司担保条款"],
               meta=[["证据包", "6 份"], ["AI 只做复算", "是"]], kind="evidence"),
            _f("fin_tax", "收入确认与税务口径【是否存在风险】", "select", value="无风险",
               options=["无风险", "存在口径差异，需调整", "存在税务风险"],
               src="财务证据包 · 税务 2 份（PPA 主协议 v3 + 开票条款）",
               excerpt=["按月开票，完工百分比确认收入", "与合同开票条款一致，无差异"],
               meta=[["证据包", "6 份"], ["AI 只做复算", "是"]], kind="evidence"),
            _f("fin_subsidy", "补贴 / 电价政策依赖【是否识别实质障碍】", "select",
               value="未识别实质障碍",
               options=["未识别实质障碍", "高度依赖，需做敏感性", "构成实质障碍"],
               src="财务证据包 · 敏感性分析",
               excerpt=["退坡 3 年递减：IRR 8.6%", "若补贴取消：IRR 7.9%，跌破 8% 红线"],
               meta=[["证据包", "6 份"], ["AI 只做复算", "是"]], kind="evidence"),
            _f("fin_dd_report", "财务尽调报告", "upload",
               value="财务尽调报告-盛丰电子-v2.pdf",
               src="财务证据包 · 报告定稿",
               excerpt=["含现金流复核、敏感性与本轮结论"],
               meta=[["版本", "v2"], ["定稿", "财务复核后"]], kind="evidence"),
            _f("fin_result", "财务合规评估结论", "select", value="通过",
               options=["通过", "有条件通过", "不通过"], mode="calc",
               src="规则引擎 · IRR 红线比对",
               excerpt=[f"IRR {irr}% > 8% 红线", "四项结论均为无实质障碍 / 未识别障碍"],
               meta=[["规则", "R-FIN-IRR"]], kind="rule"),
            _f("fin_by", "结论确认人", "text", value="财务 · 周会计（FIN）",
               src="节点提交日志", excerpt=["四项结论由财务逐项选定后提交"],
               meta=[["确认方式", "逐项确认"]], kind="evidence"),
        ],
    }
    return [{"t": "评估依据与结论", "fields": table[kind]}]


def assess_legal(p: dict[str, Any]) -> list[dict[str, Any]]:
    return _assess_groups("legal", p)


def assess_finance(p: dict[str, Any]) -> list[dict[str, Any]]:
    return _assess_groups("finance", p)


def assess_tech(p: dict[str, Any]) -> list[dict[str, Any]]:
    """技经评估（2026-11-20 按业务方给的技经表重做，替代原先的「发电量与方案复核」四项）。

    业务方这张表是一张**技经测算表**：期初 CAPEX / 设备更换 / OPEX / 首年收入 /
    发电小时数 / 生命周期收入与利润 → 收益率（项目·资本金，税前税后）→ 回收期（同上）
    → NPV（同上）→ 财务尽调报告。全部必填，且**进页一律为空**：
    这些数字是技经按模型算出来的结论，系统预填等于替技经下结论。
    """
    num = dict(type="number", value=None, mode="", required=True, ph="请输入")
    return [
        {
            "t": "投资与运营测算",
            "q": "钱怎么花、怎么收：CAPEX / 维保 / OPEX / 收入 / 发电小时数",
            "fields": [
                _f("tech_capex", "期初CAPEX（千欧元）", **num),
                _f("tech_replace", "设备更换总成本（千欧元）", **num),
                _f("tech_opex", "OPEX合计（千欧元）", **num),
                _f("tech_rev1", "首年收入（千欧元）", **num),
                _f("tech_hours", "首年发电小时数（小时）", **num),
                _f("tech_rev_life", "生命周期总收入（千欧元）", **num),
                _f("tech_profit_pre", "生命周期总利润（税前，千欧元）", **num),
                _f("tech_profit_post", "生命周期总利润（税后，千欧元）", **num),
                _f("tech_lcoe", "LCOE（欧元/kWh）", **num),
            ],
        },
        {
            "t": "收益率与回收期",
            "q": "项目口径与资本金口径各一套，税前税后分开填",
            "fields": [
                _f("tech_irr_pre", "项目IRR（税前，%）", **num),
                _f("tech_irr_post", "项目IRR（税后，%）", **num),
                _f("tech_eq_irr_pre", "资本金IRR（税前，%）", **num),
                _f("tech_eq_irr_post", "资本金IRR（税后，%）", **num),
                _f("tech_pay_pre", "项目回收期（税前，年）", **num),
                _f("tech_pay_post", "项目回收期（税后，年）", **num),
                _f("tech_eq_pay_pre", "资本金回收期（税前，年）", **num),
                _f("tech_eq_pay_post", "资本金回收期（税后，年）", **num),
            ],
        },
        {
            "t": "NPV 与财务尽调",
            "q": "净现值两套口径 + 财务尽调报告（技经结论的支撑材料）",
            "fields": [
                _f("tech_npv_pre", "项目NPV（税前，千欧元）", **num),
                _f("tech_npv_post", "项目NPV（税后，千欧元）", **num),
                _f("tech_eq_npv_pre", "资本金NPV（税前，千欧元）", **num),
                _f("tech_eq_npv_post", "资本金NPV（税后，千欧元）", **num),
                _f("tech_dd", "财务尽调报告", "upload", required=True, value=None, mode="",
                   ph="添加附件",
                   excerpt=["技经测算的支撑材料：成本、电价、融资与税务假设",
                            "支持 PDF / XLSX，单个 ≤ 20MB"]),
            ],
        },
    ]


def assess_decision(p: dict[str, Any]) -> list[dict[str, Any]]:
    """线下投决（2026-11-20 按业务方给的表单重做）：投决结果 / 结论附件 / 说明。

    投决是线下会议做完再回填，所以只有三项；结论不预选，由 PMO 按会议纪要选。
    """
    return [
        {
            "t": "投决结果",
            "q": "线下投决会的结论回填 · 附件放会议纪要或签字页",
            "fields": [
                _f("dec_result", "投决结果", "select", required=True, value=None, mode="",
                   options=["通过", "有条件通过", "不通过"], ph="请选择"),
                _f("dec_file", "投决结论附件", "upload", required=True, value=None, mode="",
                   ph="添加附件",
                   excerpt=["投决会纪要 / 签字页 / 附加条件清单",
                            "支持 PDF / DOCX / 图片，单个 ≤ 20MB"]),
                _f("dec_note", "说明", "text", required=True, value=None, mode="", ph="请输入"),
            ],
        },
    ]


def assess_approve(p: dict[str, Any]) -> list[dict[str, Any]]:
    """立项（2026-11-20 按业务方给的表单重做）。

    这张单是**审批结果回填**，不是申请单：单号 / 项目名称 / 审批状态 / 审批时间 / 备注，
    业务方的表单上都没有必填星号，所以这里全部非必填。
    """
    return [
        {
            "t": "立项审批",
            "q": "立项申请的审批结果回填",
            "fields": [
                _f("appr_no", "立项申请单号", "text", required=False, value=None, mode="", ph="请输入"),
                _f("appr_name", "立项项目名称", "text", required=False, value=None, mode="", ph="请输入"),
                _f("appr_status", "审批状态", "select", required=False, value=None, mode="",
                   options=["审批中", "已通过", "已驳回"], ph="请选择"),
                _f("appr_at", "审批时间", "date", required=False, value=None, mode="", ph="请选择"),
                _f("appr_note", "审批结果备注", "text", required=False, value=None, mode="", ph="请输入"),
            ],
        },
    ]


# ---------------------------------------------------------------- 05 意向合同签署
def contract_sign(p: dict[str, Any]) -> list[dict[str, Any]]:
    """意向合同签署：真实系统里人只需要填 3 项——合同编号 / 合同名称 / 合同状态。

    为什么只有 3 项：合同在**飞书合同**里发起，编号由系统生成、名称取模板 + 项目、
    状态取签署流程，CRM 这边不再重复录一遍商务条件（那些在报价单和立项结论里）。
    人要做的是核对这三项是否与飞书合同一致；准备草稿、比对条款与审核意见、
    核对签署归档依据，交给 S12 合同准备与签署归档辅助（见 contract_skill）。
    """
    c = p.get("customer", "客户")
    ppa = p.get("ppa", 0.102)
    term = int(p.get("contract_term", 12) or 12)
    station = p.get("station", "车棚")
    no = str(p.get("contract_no") or "")
    if no in ("", "—"):
        no = "CTR-" + str(p.get("period", "2026-10")).replace("-", "") + "-IT-" + \
             str(p.get("capacity", 100)).zfill(3)
    name = str(p.get("contract_name") or f"{c} · {station}光伏 PPA 意向合同（{term} 年 · €{ppa}/kWh）")
    state = str(p.get("contract_state") or "待签署")
    amount = p.get("intent_amount") or 0

    feishu_excerpt = [
        f"合同编号：{no}",
        f"合同名称：{name}",
        "发起人：陈经理 · 发起时间 2026-10-21 09:12",
        "签署方式：电子签（双方电子签）· 我方已盖章，待客户签署",
        f"审批流：法务 → 财务 → 总经理（2026-10-21 16:40 全部通过）",
        "关联商机：SALES-2608-IT-0156（恒力纺织 · 车棚光伏）",
    ]
    feishu_meta = [["系统", "飞书合同（已打通）"], ["读取方式", "读取合同时实时取"],
                   ["审批单", "FC-2026-1021-0087"]]

    return [
        {
            "t": "合同登记",
            "fields": [
                _f("contract_no", "合同编号", "text", value=no, mode="silent",
                   src="飞书合同 · 合同详情（发起时生成）",
                   excerpt=feishu_excerpt,
                   meta=feishu_meta, kind="feishu"),
                _f("contract_name", "合同名称", "text", value=name, mode="silent",
                   src="飞书合同 · 合同详情（模板 + 项目名生成）",
                   excerpt=feishu_excerpt[:2] + [
                       f"模板：标准 PPA 意向模板（意大利版）v18",
                       f"期限 {term} 年 · 电价 €{ppa}/kWh · 合同额 €{amount:,}"],
                   meta=feishu_meta, kind="feishu"),
                _f("contract_state", "合同状态", "select", value=state, mode="silent",
                   options=["草稿", "审批中", "待签署", "已签署", "已归档"],
                   src="飞书合同 · 签署流程记录",
                   excerpt=[
                       "流程：合同起草 10-21 09:12 → 法务审批 10-21 11:05 → 财务审批 10-21 14:20",
                       "→ 总经理审批 10-21 16:40 → 我方盖章 10-21 17:30 → 待客户签署",
                       f"当前状态：{state}（飞书合同与 CRM 一致）",
                       "客户签署完成后，飞书合同回写状态并回传签署版 PDF",
                   ],
                   meta=[["状态来源", "飞书合同 · 签署流程"], ["回写", "签署完成后自动回写 CRM"],
                         ["可改", "是 · 与飞书合同不一致时以飞书为准"]],
                   kind="feishu"),
            ],
        },
    ]


def contract_skill(p: dict[str, Any]) -> dict[str, Any]:
    """S12 合同准备与签署归档辅助：合同草稿 / 差异清单 / 签署与归档记录。

    对业务方给的技能说明（用途·触发条件·输入·流程·输出·边界），逐项落成一张卡：
      - 输入：获准模板、商务条件、主体权限、合同版本及流程记录（飞书合同已打通，直接取）
      - 流程：整理合同草稿 → 比对条款和意见 → 跟踪真实签署 → 核对归档
      - 输出：合同草稿、差异清单（条款 vs 审核意见）、签署 / 归档记录
      - 边界：不擅改商务条件或代签；法律意见和真实签署由有权人员负责
    """
    c = p.get("customer", "客户")
    ppa = p.get("ppa", 0.102)
    term = int(p.get("contract_term", 12) or 12)
    amount = p.get("intent_amount") or 0
    opp_amount = p.get("amount_value") or 0
    no = str(p.get("contract_no") or "—")
    gap = (amount - opp_amount) if (amount and opp_amount) else 0

    src_feishu = {
        "ico": "🔗", "tag": "飞书合同 · 电子合同",
        "title": f"飞书合同 · {no}（{c} 意向合同）",
        "meta": [["合同状态", "待签署 · 我方已盖章"], ["审批单", "FC-2026-1021-0087"],
                 ["签署方式", "电子签（双方）"]],
        "quote": ["合同编号：" + no,
                  f"合同名称：{c} · 车棚光伏 PPA 意向合同（{term} 年 · €{ppa}/kWh）",
                  f"合同金额：€{amount:,}（含充电桩 4 台）",
                  "流程：起草 10-21 → 法务 → 财务 → 总经理 → 我方盖章 → 待客户签署"],
        "pts": [], "files": [],
        "verdict": "real",
        "verdictText": "字段取自飞书合同的合同详情与签署流程记录，可点开核对原文。",
    }
    src_tpl = {
        "ico": "📄", "tag": "立项结论 · 获准模板",
        "title": "立项结论 · 标准 PPA 意向模板（意大利版）v18",
        "meta": [["立项", "2026-10-20 投决通过 · 马PM"], ["模板版本", "v18（当前获准版）"]],
        "quote": ["立项结论：同意按标准 PPA 意向模板推进，条款不得偏离获准模板",
                  "模板要素：12 年 · 电价锁定 · 付款 3:4:3 · 电子签"],
        "pts": [], "files": [], "verdict": "real",
        "verdictText": "合同模板取自立项结论指定的获准版本。",
    }
    src_biz = {
        "ico": "💰", "tag": "商务条件 · 报价单",
        "title": f"报价单 v2 · 客户回签（€{ppa}/kWh · {term} 年）",
        "meta": [["版本", "v2（客户议价版）"], ["回签", "2026-11-14"]],
        "quote": [f"电价 €{ppa}/kWh · 期限 {term} 年 · PPA 模式",
                  f"报价金额 €{opp_amount or amount:,}（不含充电桩）"],
        "pts": [], "files": [], "verdict": "real",
        "verdictText": "商务条件取自客户已回签的报价单版本。",
    }
    src_party = {
        "ico": "🏢", "tag": "客商主数据 · 工商登记",
        "title": f"{c} · 客户主体与签署人",
        "meta": [["主体", "HENGLI TEXTILE S.R.L."], ["签署人", "A. Greco · 总经理"],
                 ["授权文件", "未上传"]],
        "quote": ["VAT / 工商登记与 CRM 主数据一致",
                  "签署人：A. Greco（总经理）· 授权书未随合同上传"],
        "pts": [], "files": [], "verdict": "real",
        "verdictText": "主体信息来自工商登记；签署授权文件尚缺，已在差异清单标出。",
    }
    src_review = {
        "ico": "⚖️", "tag": "综合评估 · 法务 / 财务意见",
        "title": "综合评估审核意见 · 法务 + 财务",
        "meta": [["法务", "通过 · 含充电桩条款"], ["财务", "通过 · 付款 3:4:3"]],
        "quote": ["法务意见：充电桩由我方提供并计入合同价，合同 4.2 条需与之一致",
                  "财务意见：付款 3:4:3，首付款需在开工前到账"],
        "pts": [], "files": [], "verdict": "real",
        "verdictText": "审核意见来自综合评估阶段法务、财务的结论。",
    }

    issues = [
        "合同 4.2 条写「充电桩 4 台由业主自备」，与法务意见「由我方提供并计入合同价」不一致，"
        "需按法务意见改后再对外发起签署",
        (f"合同金额 €{amount:,} 与商机金额 €{opp_amount:,} 差 €{gap:,}（充电桩设备），"
         "需在合同备注列明差异来源，避免归档对账时对不上" if gap else
         "合同金额与商机金额一致，无需补差异说明"),
        "客户签署人 A. Greco（总经理）的董事会授权书未随合同上传，电子签前需补齐",
        "飞书合同回签版尚未回传 CRM 附件库：签署完成后按「合同 + 授权书 + 审批记录」三件套归档",
    ]

    return {
        "icon": "📜",
        "title": "S12 合同准备与签署归档辅助",
        "who": "合同准备 · 条款比对 · 签署归档核对",
        "src": "✦ 合同登记 · 3 项信息来自飞书合同，AI 辅助准备与归档核对",
        "chat": ("已打开<b>意向合同签署</b> · 合同编号、名称、状态已从<b>飞书合同</b>带入（"
                 + no + " · 待签署）。先核对这三项；当你需要准备合同草稿、比对条款与审核意见"
                 "或核对签署归档依据时，下方「S12 合同准备与签署归档辅助」会直接读飞书合同里的"
                 "电子合同与流程记录，输出合同草稿、差异清单与签署 / 归档记录。"),
        "toast": "S12 合同准备与签署归档辅助已启用 · 输出合同草稿 / 差异清单 / 签署与归档记录",
        "evidence": [
            ["合同模板", "标准 PPA 意向模板（意大利版）v18", "已获准 · 条款不得偏离",
             "立项结论 · 马PM 10-20", "1", "CT:TPL"],
            ["商务条件", f"€{ppa}/kWh · {term} 年 · 付款 3:4:3", "与报价单 v2 一致",
             "报价单 v2 · 客户回签", "2", "CT:BIZ"],
            ["合同主体", "HENGLI TEXTILE S.R.L. · A. Greco（总经理）", "主体一致 · 授权书缺",
             "客商主数据 · 工商登记", "1", "CT:PARTY"],
            ["审核意见", "法务通过（含充电桩条款）· 财务通过", "1 条意见未在合同体现",
             "综合评估 · 法务 / 财务意见", "2", "CT:REVIEW"],
            ["电子合同", f"{no} · 待签署", "飞书合同已发起 · 我方已盖章",
             "飞书合同 · 合同详情", "1", "CT:FEISHU"],
        ],
        "sources": {
            "CT:TPL": src_tpl, "CT:BIZ": src_biz, "CT:PARTY": src_party,
            "CT:REVIEW": src_review, "CT:FEISHU": src_feishu,
        },
        "issuesLabel": "差异清单",
        "issues": issues,
        "draftLabel": "合同准备草稿",
        "draft": (f"合同要素已按立项结论对齐：主体 HENGLI TEXTILE S.R.L.、期限 {term} 年、"
                  f"电价 €{ppa}/kWh、金额 €{amount:,}（含充电桩 4 台）、付款 3:4:3、电子签。"
                  "建议按序推进：① 按法务意见修订 4.2 条充电桩归属；② 在飞书合同重新发起审批"
                  "（法务 → 财务 → 总经理）；③ 客户电子签后核对签署页与授权书；"
                  "④ 回签版 PDF 与审批记录一并归档至商机附件库。"
                  "当前状态下合同不宜直接对外发出。"),
        "foot": "AI 不擅改商务条件、不代签；法律意见与真实签署由有权人员负责",
        "dormant": {
            "tag": "AI 技能",
            "who": "待启用 · 3 项合同信息已由飞书合同带入",
            "body": ("当你需要<b>准备合同草稿、比对合同条款与审核意见，或核对合同签署归档依据</b>"
                     "时启用——飞书合同已打通，AI 直接读电子合同与审批记录，输出："),
            "chips": ["📄 合同草稿", "🔍 差异清单", "🗂 签署与归档记录"],
            "foot": "启用后直接取飞书合同的电子合同与流程记录，无需再上传。",
            "cta": "启用 · 让 AI 开始准备",
            "busy": "⏳ 正在读飞书合同、比对条款与审核意见…",
        },
    }


def closing_skill(p: dict[str, Any]) -> dict[str, Any]:
    """S13 签约收尾核对：完成摘要 / 状态依据 / 遗留事项清单。

    签约完成这一步在传统系统里什么都不用填——销售只是点一下触发状态变化。
    本期把「核对签约完成依据、整理签约异常与遗留事项、生成完成摘要」交给 AI：
      - 输入：合同、签署与归档正式记录、节点规则、遗留事项（都在系统里，直接取）
      - 流程：读取正式状态 → 核对依据 → 标记异常 → 形成完成摘要
      - 输出：完成摘要、状态依据（逐条带来源与时间）、遗留事项清单（带归属与期限）
      - 边界：状态以业务系统为准；不新增门槛，也不自行关闭遗留事项

    与 S12 的差别：S12 表单里还有合同状态可改；这一步人连表单都不用动，输入全在系统里。
    技能卡同样按「点了才出」的口径给足待启用说明（dormant）——需要核对签约完成状态、
    整理遗留事项时点「启用」才输出；不点也可以直接办结，输出不替人做决定。
    """
    c = p.get("customer", "客户")
    cap = p.get("capacity", 0)
    ppa = p.get("ppa", 0)
    term = int(p.get("contract_term", 12) or 12)
    amount = int(p.get("intent_amount") or p.get("amount_value") or 0)
    opp_amount = int(p.get("amount_value") or amount)
    no = str(p.get("contract_no") or "—")
    at = str(p.get("closing_at") or "2026-11-16")
    flow = str(p.get("feishu_flow") or "FC-2026-1116-0031")
    station = p.get("station", "车棚")
    same = (not opp_amount) or (amount == opp_amount)

    src_feishu = {
        "ico": "🔗", "tag": "飞书合同 · 正式合同",
        "title": f"飞书合同 · {no}（{c} 正式合同）",
        "meta": [["合同状态", "已签署 · 双方电子签完成"], ["审批单", flow],
                 ["签署完成", f"2026-{at}"], ["归档", "已回传商机附件库"]],
        "quote": [f"合同编号：{no}",
                  f"合同名称：{c} · {station}光伏 PPA 合同（{term} 年 · €{ppa}/kWh）",
                  f"合同金额：€{amount:,}",
                  f"流程：发起 → 法务 → 财务 → 总经理 → 我方盖章 → 客户电子签 → 已签署（{at}）"],
        "pts": [], "files": ["正式合同-CT-2026-0871-已签署版.pdf"], "verdict": "real",
        "verdictText": "正式状态取自飞书合同，不是 CRM 自己标的——状态以业务系统为准。",
    }
    src_sign = {
        "ico": "✍️", "tag": "签署记录 · 电子签",
        "title": f"飞书电子签 · {c} 双方签署记录",
        "meta": [["我方签署", f"2026-{at} · 陈经理（ISM）"], ["客户签署", f"2026-{at} · R. Sala（董事长）"],
                 ["签署页", "2 页 · 骑缝章/时间戳齐全"]],
        "quote": [f"双方签署同一日完成（{at}），与飞书合同状态一致",
                  "客户签署人为 R. Sala（董事长）· 授权书已随合同归档",
                  "签署页含时间戳与文件指纹，可核验未被替换"],
        "pts": [], "files": ["签署页-双方-2页.pdf"], "verdict": "real",
        "verdictText": "签署完成以电子签平台的签署记录为准，不看客户口头确认。",
    }
    src_arch = {
        "ico": "🗂", "tag": "归档记录 · 商机附件库",
        "title": f"签约归档 · {c}（合同 + 审批记录 + 授权书）",
        "meta": [["归档时间", f"2026-{at} · 自动"], ["要件", "3 件套"],
                 ["缺失", "履约保函为电子回执，纸质原件未到"]],
        "quote": ["已归档：正式合同（签署版）、审批流程记录、客户授权书",
                  "未归档：履约保函纸质原件（现有银行电子回执）",
                  "归档目录：商机 / 签约完成 / 合同类"],
        "pts": [], "files": ["正式合同-CT-2026-0871-已签署版.pdf", "审批记录-FC-2026-1116-0031.pdf",
                             "客户授权书-R.Sala.pdf"],
        "verdict": "real",
        "verdictText": "归档口径按三件套核对，缺的原件进遗留事项，不影响本节点结项。",
    }
    src_rule = {
        "ico": "⚙️", "tag": "节点规则 · R-CLOSING",
        "title": "规则引擎 · R-CLOSING 签约归档（系统生成）",
        "meta": [["规则", "R-CLOSING"], ["要件", "正式合同编号 / 签约金额 / 归档备注"],
                 ["判定", "可复算"]],
        "quote": ["要件① 正式合同编号与飞书合同一致",
                  "要件② 签约金额 = 意向合同金额（可复算）",
                  "要件③ 归档备注由系统写入，不接受手填"],
        "pts": [], "files": [], "verdict": "real",
        "verdictText": "这一步的字段全部由规则生成，销售无需录入——只做核对与确认。",
    }
    src_open = {
        "ico": "📌", "tag": "遗留事项 · 前序节点带出",
        "title": f"{c} · 签约收尾遗留事项（成单后跟踪）",
        "meta": [["来源", "合同备注 / 财务 / 客户经理"], ["条数", "3 条"],
                 ["是否阻塞成单", "均不阻塞"]],
        "quote": ["① 履约保函纸质原件未到（现有电子回执）",
                  "② 客户侧并网备案受理号待回填（GSE）",
                  "③ 首期款开票信息未确认（客户财务对接人待定）"],
        "pts": [], "files": [], "verdict": "real",
        "verdictText": "遗留事项只做汇总与转交，AI 不判断「已解决」——关不关由归属人说了算。",
    }

    open_items = p.get("open_items") or [
        {"t": "履约保函纸质原件未到（现有银行电子回执）", "who": "财务 · 王会计",
         "due": "成单后 5 个工作日", "tag": "不阻塞成单"},
        {"t": "客户侧并网备案受理号待回填（GSE）", "who": "陈经理（ISM）",
         "due": "成单后 10 个工作日", "tag": "不阻塞成单"},
        {"t": "首期款开票信息未确认（客户财务对接人待定）", "who": "财务 · 王会计",
         "due": "首期款到账前", "tag": "不阻塞成单"},
    ]

    summary = (
        f"{c} · {station}光伏（{cap} kWp · {term} 年 PPA · €{ppa}/kWh）已具备成单条件："
        f"正式合同 <b>{no}</b> 于 2026-{at} 双方电子签完成，签约金额 €{amount:,} 与商机金额"
        + ("一致" if same else f"差 €{amount - opp_amount:,}（已在合同备注列明）")
        + "；合同、审批记录与客户授权书已归档至商机附件库，节点规则 R-CLOSING 的三项要件全部满足。"
        f"{len(open_items)} 条遗留事项均不阻塞成单，成单后按归属跟进。"
    )

    return {
        "icon": "🏁",
        "title": "S13 签约收尾核对",
        "who": "完成摘要 · 状态依据 · 遗留事项",
        "src": "✦ 3 项签约信息由系统带回 · AI 核对收尾依据后给出结论",
        "chat": ("已打开<b>完成正式签约</b> · 这一步你不用填任何东西——合同编号、签约金额、归档备注"
                 "都由规则从飞书合同带回。需要核对签约完成状态、整理遗留事项或确认归档依据时，"
                 "点下方「签约收尾核对」的<b>启用</b>按钮，AI 会读取合同与签署归档记录，"
                 "输出完成摘要、状态依据与遗留事项清单。核对无误点<b>完成签约并归档</b>即触发状态变化，商机成单。"),
        "toast": "S13 签约收尾核对已完成 · 输出完成摘要 / 状态依据 / 遗留事项清单",
        "dormant": {
            "who": "待启用 · 输入都在系统里，无需上传任何材料",
            "body": "当你需要<b>核对签约完成状态、整理签约异常与遗留事项、或核对归档依据</b>时启用——"
                    "AI 将读取合同、签署与归档正式记录、节点规则与遗留事项，输出：",
            "chips": ["🏁 完成摘要", "📋 状态依据", "📌 遗留事项清单"],
            "foot": "这一步不用填任何东西；不需要核对也可直接点下方按钮办结。",
            "cta": "启用 · 开始签约收尾核对",
            "busy": "⏳ 正在读取合同与签署归档记录…",
        },
        "order": ["summary", "basis", "issues"],
        "summaryLabel": "完成摘要",
        "summary": summary,
        "summaryFacts": [
            ["签约金额", f"€{amount:,}"],
            ["装机容量", f"{cap} kWp" if cap else "—"],
            ["合同期限", f"{term} 年"],
            ["签署完成", f"2026-{at}"],
        ],
        "basisLabel": "状态依据",
        "basis": [
            ["正式合同", f"已签署 · 双方电子签（{no}）", "飞书合同 · 合同详情", "CL:FEISHU",
             f"{at} 同步", "✓ 一致"],
            ["签署完成", "双方签署页齐备 · 时间戳可核验", "飞书电子签 · 签署记录", "CL:SIGN",
             f"{at}", "✓ 齐备"],
            ["归档完整性", "合同 / 审批记录 / 授权书 三件套", "商机附件库 · 归档", "CL:ARCH",
             "3 件", "✓ 已归档"],
            ["节点规则", "R-CLOSING 三项要件满足 → 可结项", "规则引擎 · R-CLOSING", "CL:RULE",
             "实时", "✓ 满足"],
        ],
        "evidence": [
            ["正式合同", f"{no} · 已签署（双方电子签）", "与商机主体、金额一致",
             "飞书合同 · 合同详情", "1", "CL:FEISHU"],
            ["签署与归档记录", f"双方签署 2026-{at} · 归档 3 件套", "2 项齐备 · 1 项原件待补",
             "飞书电子签 + 商机附件库", "3", "CL:SIGN"],
            ["节点规则", "R-CLOSING 签约归档（系统生成）", "三项要件全部满足",
             "规则引擎 · R-CLOSING", "1", "CL:RULE"],
            ["遗留事项", f"{len(open_items)} 条 · 均不阻塞成单", "由合同备注 / 财务 / 客户经理带出",
             "签约收尾遗留清单", str(len(open_items)), "CL:OPEN"],
        ],
        "sources": {
            "CL:FEISHU": src_feishu, "CL:SIGN": src_sign, "CL:ARCH": src_arch,
            "CL:RULE": src_rule, "CL:OPEN": src_open,
        },
        "issuesLabel": "遗留事项清单",
        "issues": open_items,
        "foot": "状态以业务系统为准；AI 不新增门槛、不自行关闭遗留事项",
    }


# 节点附带 AI 技能卡：与表单同源，由项目画像算出这一单的合同 / 签约事实
# ------------------------------------------------ 04 综合评估 · 解决方案输出
def _sol_numbers(p: dict[str, Any]) -> dict[str, Any]:
    """按项目画像推一套发电量测算口径（演示值，规则可复算）。

    口径写死在这里而不是前端：GHI→GTI 的倾斜增益、PR、P90 保证率、30 年衰减，
    都是业务默认值；换项目只换容量与辐照，算法不变。
    """
    cap = float(p.get("capacity") or 120)
    area = int(p.get("area") or 1800)
    ghi = float(p.get("irradiance") or 1300)
    gain = 1.12 if (p.get("station") or "屋顶") == "车棚" else 1.09   # 倾斜面增益
    gti = round(ghi * gain)
    pr = 81.2
    p50 = cap * gti * pr / 100 / 1000          # MWh
    p90 = p50 * 0.94                            # P90 保证率 90%
    degr = 0.004                                # 年衰减 0.4%
    total30 = sum(p50 * (1 - degr) ** i for i in range(30))
    return {
        "cap": cap, "area": area, "ghi": ghi, "gti": gti, "pr": pr,
        "p50": p50, "p90": p90, "total30": total30,
        "h50": round(p50 * 1000 / cap), "h90": round(p90 * 1000 / cap),
        "mods": int(-(-cap * 1000 // 620)),
    }


def _design_numbers(p: dict[str, Any]) -> dict[str, Any]:
    """设计口径的一套初始值：按装机容量推组件 / 逆变器 / 支架 / 线缆的工程量。

    口径固定（620 Wp 组件、容配比 1.39、110 kW 组串机），换项目只换容量，
    所以同一套算法对每个项目都能给出自洽的一组数，设计人员在此基础上改。
    """
    cap = float(p.get("capacity") or 120)
    mods = int(-(-cap * 1000 // 620))             # 组件块数（向上取整）
    per_str = 26 if mods > 100 else 20            # 每串块数
    strings = int(-(-mods // per_str))            # 组串数
    inv = max(1, int(round(cap / 1.39 / 110)))    # 110 kW 组串机台数（容配比 1.39 反推）
    ac = inv * 110
    return {
        "cap": cap, "mods": mods, "per_str": per_str, "strings": strings,
        "inv": inv, "ac": ac, "ratio": round(cap / ac, 2),
        "mppt": inv * 4,
        "rack": int(round(mods / 2.77)),          # 檩条 / 方钢根数
        "dc_cable": int(round(mods * 4.85 / 10) * 10),
    }


def design_output(p: dict[str, Any]) -> list[dict[str, Any]]:
    """设计方案输出（2026-11-20）：设计人员按三专业出图。

    设备选型及设计方案 / 阵列布局设计 / 电气系统设计 —— 与业务方给的原产品表单同构，
    办理页左侧按这三节切页（`layout:"design"`），每节下面挂同一张「物料清单」。

    **这张单是真正的空白单**（用户口径 2026-11-20 二次确认）：进页时 17 项字段
    全部为空、物料清单与服务项也空，系统不给任何初始值、也不给 AI 预填。组件功率、
    块数每串、容配比、并网电压都是设计人员自己的选型结论，替他们填等于替他们做设计。
    字段一律 `value=None` + `mode=""`（无 ✦、无溯源），placeholder 统一「请输入」。
    """
    return [
        {
            "t": "设备选型及设计方案",
            "q": "组件与逆变器选型 · 决定直流侧口径与组串结构",
            "fields": [
                _f("组件功率(Wp)", "组件功率(Wp)", "number", value=None, mode=""),
                _f("组件尺寸(mm)", "组件尺寸(mm)", value=None, mode=""),
                _f("组件块数每串（块）", "组件块数每串（块）", "number", value=None, mode=""),
                _f("逆变器台数", "逆变器台数", "number", value=None, mode=""),
                _f("MPPT路数/路MPPT输入", "MPPT路数/路MPPT输入", value=None, mode=""),
            ],
        },
        {
            "t": "阵列布局设计",
            "q": "装机规模与排布间距 · 布置图 / 单线图定稿",
            "fields": [
                _f("组件总块数（块）", "组件总块数（块）", "number", value=None, mode=""),
                _f("直流装机量(kWp)", "直流装机量(kWp)", "number", value=None, mode=""),
                _f("交流装机量(kW)", "交流装机量(kW)", "number", value=None, mode=""),
                _f("容配比", "容配比", "number", value=None, mode=""),
                _f("检修通道宽度（m）", "检修通道宽度（m）", "number", value=None, mode=""),
                _f("隔离带宽度（m）", "隔离带宽度（m）", "number", value=None, mode=""),
                _f("布置图", "布置图", "upload", value=None, mode=""),
                _f("单线图", "单线图", "upload", value=None, mode=""),
            ],
        },
        {
            "t": "电气系统设计",
            "q": "并网电压与设备容量 · 决定接入方案",
            "fields": [
                _f("并网电压等级", "并网电压等级", "select", value=None,
                   options=["10KV中压", "0.4KV低压", "35KV高压"], mode=""),
                _f("箱变/并网柜容量/台数", "箱变/并网柜容量/台数", "select", value=None,
                   options=["CV 1000KVA/0.4kV · 1 台", "CV 1250KVA/0.4kV · 1 台",
                            "CV 1600KVA/0.4kV · 1 台"], mode=""),
                _f("并网柜容量", "并网柜容量", "select", value=None,
                   options=["1000KVA/0.4kV", "1250KVA/0.4kV", "2000KVA/0.4kV"], mode=""),
                _f("敷设方式", "敷设方式", "select", value=None,
                   options=["架空", "桥架", "直埋"], mode=""),
            ],
        },
    ]


def design_form_meta(p: dict[str, Any]) -> dict[str, Any]:
    """设计方案输出的版式与两张明细表。

    版式（三节左导航）放后端，前端只按名字把字段分到三节里。
    **明细表给空数组**：物料清单与服务项同样不做预填，由设计人员自己「添加 / 导入」。
    """
    c = p.get("customer") or "客户"
    return {
        "layout": "design",
        "sections": [
            {"t": "设备选型及设计方案",
             "fields": ["组件功率(Wp)", "组件尺寸(mm)", "组件块数每串（块）", "逆变器台数",
                        "MPPT路数/路MPPT输入"]},
            {"t": "阵列布局设计",
             "fields": ["组件总块数（块）", "直流装机量(kWp)", "交流装机量(kW)", "容配比",
                        "检修通道宽度（m）", "隔离带宽度（m）", "布置图", "单线图"],
             "services": True},
            {"t": "电气系统设计",
             "fields": ["并网电压等级", "箱变/并网柜容量/台数", "并网柜容量", "敷设方式"]},
        ],
        "bom": f"PRJ-E-00164-{c}·屋顶光伏 光伏系统",
        "materials": [],
        "services": [],
        "submit": "提交，发起审批 →",
        "foot": "三专业 17 项参数 · 提交后由解决方案负责人审批",
    }


def solution_output(p: dict[str, Any]) -> list[dict[str, Any]]:
    """解决方案输出：一张「发电量测算」卡 = 进页空表单，由 AI 编制辅助代入。

    2026-11-20：设计人员办理。字段对齐业务方给的方案表（数据源 / GHI / GTI / PR /
    P50·P90 发电量与小时数 / 30 年测算 / 逐年数据附件），全部必填但进页为空——
    值由「AI 编制辅助」按模板 + 已归档踏勘 / 收资 / 报价数据算出后代入。
    """
    return [
        {
            "t": "发电量测算",
            "q": "数据源与 9 项测算口径 · 点「AI 编制辅助」按方案模板代入，也可逐项手改",
            "fields": [
                # 顶部选填：方案模板与专业附件（办理页由 briefBar 单独置顶渲染）。
                # 这里也要有，否则商机详情页展开 4.3 时看不到这一项，与办理单对不上。
                _f("SOL_TPL", "方案模板及专业附件", "upload", required=False, value=None, mode="",
                   ph="添加附件",
                   excerpt=["客户方案模板 / 历史方案 / 专业附件（结构图、电气单线图、并网批复）",
                            "选填 · 不上传也能编制，只是套用的章节会更通用"]),
                _f("数据源", "数据源", "select", required=True, value=None,
                   options=["PVGIS 5.3 · SARAH3", "Solargis（客户提供）", "现场气象站实测"],
                   ph="请选择",
                   excerpt=["辐照数据源决定 GHI / GTI 的取值口径，换源需整表重算"],
                   note="请选择辐照数据源"),
                _f("GHI", "GHI水平面等效小时数（h）", "number", required=True, value=None,
                   ph="请输入"),
                _f("GTI", "GTI倾斜面等效小时数（h）", "number", required=True, value=None,
                   ph="请输入"),
                _f("PR", "系统效率(PR)%", "number", required=True, value=None,
                   ph="请输入"),
                _f("P50_MWH", "(P50)年发电量(MWh)", "number", required=True, value=None,
                   ph="请输入"),
                _f("P50_H", "(P50)年发电小时数(h)", "number", required=True, value=None,
                   ph="请输入"),
                _f("P90_MWH", "(P90)年发电量(MWh)", "number", required=True, value=None,
                   ph="请输入"),
                _f("P90_H", "(P90)年发电小时数(h)", "number", required=True, value=None,
                   ph="请输入"),
                _f("Y30", "30年发电量测算", "text", required=True, value=None,
                   ph="请输入"),
                _f("YEARLY", "逐年发电量数据", "upload", required=True, value=None,
                   ph="添加附件",
                   excerpt=["逐年发电量明细（30 年，含衰减与可用率假设）",
                            "由 AI 编制辅助生成，也可上传自有测算表"],
                   meta=[["格式", "CSV / XLSX"], ["必填", "是"]]),
            ],
        },
    ]


def solution_form_meta(p: dict[str, Any]) -> dict[str, Any]:
    """解决方案输出的动作配置：「AI 编制辅助」→ 生成方案文稿 + 代入 9 项测算口径。

    为什么放在后端：每个值引的是哪份文件的哪一版、按哪条规则取（srcMap），
    以及哪些口径待确认，都是这次评审的业务事实，不该写在前端 if 里。
    前端只负责渲染与代入，点字段徽标时按 srcMap 回答「引的是哪一版、按哪条规则」。
    """
    c = p.get("customer", "客户")
    n = _sol_numbers(p)
    cap = int(n["cap"])
    return {
        "aiWrite": {
            "label": "AI编制辅助",
            "tip": "生成方案文稿，并把 9 项测算口径代入下方字段",
            "busy": "⏳ 正在按模板与项目资料编制方案…",
            "toast": "AI 已编制方案文稿 · 9 项测算字段已代入",
            # 2026-11-20 用户口径（第二次收敛）：
            # ① 卡片上不再写「输入 / 流程 / 输出」三行 —— 按钮自己说清干什么就够了；
            # ② 页面上的「引用版本」表格撤掉 —— 引用哪一版、按哪条规则，改成
            #    点每个 AI 预填字段的徽标时在对话里说清（见下方 srcMap）。
            "docName": f"解决方案-{c}-屋顶光伏-v1.html",
            "docMeta": "AI 编制初稿 · 含方案概述 / 发电量测算 / 设备选型 / 引用版本",
            "docKicker": f"{c} · 厂房屋顶光伏 · {cap} kWp · 解决方案 v1（AI 编制初稿）",
            "docIntro": [
                f"本方案依据 {c} 厂房屋顶实测条件编制：可用面积 {n['area']:,} m²，"
                f"装机 {cap} kWp（分期并网：一期 100 kWp / 二期 {cap - 100} kWp），"
                f"采用自发自用余电上网模式。",
                f"发电量以 {int(n['ghi']):,} kWh/m²·年 水平面辐照为基准，按倾斜面增益折算至 "
                f"{n['gti']:,} h，系统效率 {n['pr']}%；首年 P50 {n['p50']:,.1f} MWh、"
                f"P90 {n['p90']:,.1f} MWh，30 年累计 {n['total30']:,.0f} MWh。",
            ],
            "equip": [
                ["组件", "N 型单晶双面 620Wp", f"{n['mods']} 块", f"{cap} kWp"],
                ["逆变器", "组串式 110 kW", "2 台", "220 kW"],
                ["支架", "彩钢瓦夹具 · 配重式", "1 套", "—"],
                ["并网", "0.4 kV 低压并网柜", "2 面", "—"],
            ],
            "fills": {
                "数据源": "PVGIS 5.3 · SARAH3",
                "GHI水平面等效小时数（h）": f"{int(n['ghi']):,}",
                "GTI倾斜面等效小时数（h）": f"{n['gti']:,}",
                "系统效率(PR)%": f"{n['pr']}",
                "(P50)年发电量(MWh)": f"{n['p50']:,.1f}",
                "(P50)年发电小时数(h)": f"{n['h50']:,}",
                "(P90)年发电量(MWh)": f"{n['p90']:,.1f}",
                "(P90)年发电小时数(h)": f"{n['h90']:,}",
                "30年发电量测算": f"{n['total30']:,.0f}",
            },
            "fillSrc": "AI 编制辅助",
            # 引用溯源（按字段）：每个 AI 预填字段都记「引的是哪份文件的哪一版 + 按哪条规则取值」。
            # 页面上不再有「引用版本」表格，点字段徽标时按这份映射回答。
            # 关键：rule / ruleText 是评审口径（模板章节 + 规则编号），不是装饰文案。
            "srcMap": {
                "数据源": {
                    "doc": "集团标准方案模板（屋顶 · PPA）", "ver": "v1.3", "date": "2026-09-30",
                    "rule": "R-GEN-01",
                    "ruleText": "§4.2 表头要求写清数据源与版本；发电量数据只认 PVGIS 5.3 / SARAH3，"
                                "不得用厂商测算表或旧版 PVGIS（SARAH2）出数",
                    "formula": "数据源栏 = 「PVGIS 5.3 · SARAH3」，与下方辐照取值来源一致",
                    "note": "技经评估按这一栏复核数据源；换成厂商测算表会被打回。",
                },
                "GHI水平面等效小时数（h）": {
                    "doc": "PVGIS 5.3 · SARAH3 辐照数据", "ver": "2026-11 版", "date": "2026-11-01",
                    "rule": "R-GEN-02",
                    "ruleText": "取项目坐标 10 年 P50 水平面总辐照（kWh/m²·年），不做折减、不做人工修正",
                    "formula": f"PVGIS（{c} 屋顶坐标）→ H_h = {int(n['ghi']):,} kWh/m²·年",
                    "note": "可在 PVGIS 在线工具按同一坐标复算，偏差 ≤3%；若换回 SARAH2 会低约 2%。",
                },
                "GTI倾斜面等效小时数（h）": {
                    "doc": "PVGIS 5.3 · SARAH3 辐照数据 ＋ 正式设计图（组件排布 · 倾角）",
                    "ver": "2026-11 版 / v1", "date": "2026-11-01",
                    "rule": "R-GEN-03",
                    "ruleText": "按设计图确定的倾角与方位角折算倾斜面辐照；屋顶夹具方案取增益 1.09，"
                                "车棚取 1.12（与设计图坡向一致才生效）",
                    "formula": f"{int(n['ghi']):,} × 1.09 = {n['gti']:,} kWh/m²·年",
                    "note": "增益系数是模板给的经验值；若设计图改倾角，这一项必须重算。",
                },
                "系统效率(PR)%": {
                    "doc": "集团标准方案模板（屋顶 · PPA）＋ 正式设计图（电气单线）",
                    "ver": "v1.3 / v1", "date": "2026-09-30",
                    "rule": "R-GEN-04",
                    "ruleText": "§4.3 默认 PR 81.2% ＝ 逆变器 98.2% × 箱变 98.5% × 线损 98.5% × "
                                "可用率 99% × 其他折减 99%",
                    "formula": "0.982 × 0.985 × 0.985 × 0.99 × 0.99 ≈ 81.2%",
                    "note": "若客户只认 DC→AC 效率（不含箱变与线损），PR 会上调到约 84%，发电量与 IRR 同步变。",
                },
                "(P50)年发电量(MWh)": {
                    "doc": "集团标准方案模板（屋顶 · PPA）", "ver": "v1.3", "date": "2026-09-30",
                    "rule": "R-GEN-05",
                    "ruleText": "§4.3 发电量测算表式：P50 ＝ 装机容量 × GTI 等效小时 × PR ÷ 1000",
                    "formula": f"{cap} kWp × {n['gti']:,} h × {n['pr']}% ÷ 1000 = {n['p50']:,.1f} MWh",
                    "note": "公式与表式都来自模板，可在模板附的计算表里逐格复算。",
                },
                "(P50)年发电小时数(h)": {
                    "doc": "集团标准方案模板（屋顶 · PPA）", "ver": "v1.3", "date": "2026-09-30",
                    "rule": "R-GEN-06",
                    "ruleText": "§4.3 等效小时数 ＝ P50 年发电量 × 1000 ÷ 装机容量",
                    "formula": f"{n['p50']:,.1f} MWh × 1000 ÷ {cap} kWp = {n['h50']:,} h",
                    "note": "用于和同区域项目横向比对（本地屋顶项目 1,050–1,150 h）。",
                },
                "(P90)年发电量(MWh)": {
                    "doc": "PVGIS 5.3 · SARAH3 辐照数据（10 年离散度统计）",
                    "ver": "2026-11 版", "date": "2026-11-01",
                    "rule": "R-GEN-07",
                    "ruleText": "P90 ＝ P50 × 0.94（90% 保证率，按辐照年际离散度取 6% 折减）",
                    "formula": f"{n['p50']:,.1f} MWh × 0.94 = {n['p90']:,.1f} MWh",
                    "note": "客户合同若要求 95% 保证率，折减系数要改 0.91，P90 与 IRR 一起下调。",
                },
                "(P90)年发电小时数(h)": {
                    "doc": "PVGIS 5.3 · SARAH3 辐照数据（10 年离散度统计）",
                    "ver": "2026-11 版", "date": "2026-11-01",
                    "rule": "R-GEN-07",
                    "ruleText": "同 R-GEN-07：P90 等效小时 ＝ P90 发电量 × 1000 ÷ 装机容量",
                    "formula": f"{n['p90']:,.1f} MWh × 1000 ÷ {cap} kWp = {n['h90']:,} h",
                    "note": "与 P90 发电量同源同规则，改一个另一个必须同步。",
                },
                "30年发电量测算": {
                    "doc": "集团标准方案模板（屋顶 · PPA）", "ver": "v1.3", "date": "2026-09-30",
                    "rule": "R-GEN-08",
                    "ruleText": "§4.4 全周期测算：首年按 P50，其后 0.4%/年线性衰减，30 年累加；"
                                "不假设中期更换逆变器",
                    "formula": f"Σ P50 × (1−0.4%)^(y−1)，y = 1…30 → {n['total30']:,.0f} MWh",
                    "note": "若财务要求在役 15 年更换逆变器，需另计一笔 CAPEX，累计发电量不变但收益变。",
                },
                "逐年发电量数据": {
                    "doc": "集团标准方案模板（屋顶 · PPA）§4.4 逐年附表格式",
                    "ver": "v1.3", "date": "2026-09-30",
                    "rule": "R-GEN-08",
                    "ruleText": "按模板附表输出 30 年逐年发电量 / 等效小时 / 累计发电量，"
                                "衰减口径与「30年发电量测算」必须一致",
                    "formula": "逐年 = P50 × (1−0.4%)^(y−1)，第 30 年 ≈ P50 × 89.2%",
                    "note": "这份 CSV 就是模板附表的电子版，可直接贴进方案文稿与投决材料。",
                },
            },
            # 待确认项：只给「AI 总结」的一段摘要 + 逐条确认点，不再写「→ 归谁」。
            "pendSummary": (
                "本次共 5 项待确认：4 项集中在发电量口径（P90 保证率 / PR 边界 / 首年衰减 / "
                "30 年假设），会直接影响 IRR 与报价复核；1 项是二期并网时点，影响交付排期。"
                "口径确认后即可提交技经评估。"
            ),
            "pending": [
                ["P90 置信度口径", "本稿按 P50×94%（90% 保证率）；客户要求 95% 时发电量与 IRR 需同步下调"],
                ["PR 81.2% 的边界", "含逆变器 + 箱变 + 线损；若客户只认 DC→AC 效率，需上调至约 84%"],
                ["首年衰减 2%", "组件质保 1%，本稿保守取 2%，直接影响首年 P50 口径"],
                ["30 年测算假设", "按 0.4%/年衰减、第 15 年不更换逆变器；若更换需补一笔 CAPEX"],
                ["二期并网时点", f"二期 {cap - 100} kWp 按 2027-Q2 排产，需与客户二期投产计划对齐"],
            ],
            "note": "AI 只出初稿：测算口径与商务假设由设计人员确认后才生效，未确认项不会替人签字。",
        },
    }


# ================= 成本复核（PM · assess.cost，2026-11-20） =================
# 服务项表的行 = 业务方给的「商机成本预算 v1」原表（15 行，2026-11-20 截图）。
# 每个格子的值都要能追到「哪份文件、哪一条规则」，所以名称 / 单位 / 数量 / 单价 / 备注
# 各挂一条 R-COST 规则，前端点格子就地溯源，不另外做引用清单页。
_COST_ITEMS: list[tuple[str, str, int, int, str]] = [
    ("并网点改造", "—", 3, 0, ""),
    ("外线施工费（意大利）", "—", 4, 0, ""),
    ("路条费", "—", 5, 0, ""),
    ("尽职调查费", "项", 6, 14000, ""),
    ("保函费用（电站退役拆除保证金）", "MW", 1, 12000, ""),
    ("保函费用（公共道路开挖修复保函/穿越保险）", "项", 1, 10000, ""),
    ("保险费用", "项", 1, 5000, ""),
    ("施工图设计费", "—", 5, 0, ""),
    ("并网工程师费", "MW", 1, 40000, ""),
    ("销售费用", "MW", 3, 4000, ""),
    ("许可及行政手续", "项", 2, 1800, ""),
    ("期权费用", "项", 1, 600, ""),
    ("荷载报告", "项", 2, 1200, ""),
    ("图纸复原费", "项", 1, 2000, ""),
    ("加固设计费", "MW", 2, 10000, ""),
]

# 列 → (规则编号, 引用文件, 版本, 归档日, 规则原文)
_COST_COL_RULE = {
    "name": ("R-COST-01", "商机成本预算 v1", "v1", "2026-11-18",
             "服务项名称按「商机成本预算 v1 · 服务项」原表逐行搬，不合并不改名，行序与原表一致"),
    "unit": ("R-COST-02", "价格依据表 2026-Q4", "2026-Q4", "2026-10-30",
             "计量单位沿用预算行原单位（项 / MW / —），不换算、不统一成项"),
    "qty": ("R-COST-03", "工程量清单 v2", "v2", "2026-11-06",
            "数量取工程量清单对应行；外线类（并网点 / 外线施工 / 路条费）按现场实测点数计，不按容量折算"),
    "price": ("R-COST-04", "价格依据表 2026-Q4", "2026-Q4", "2026-10-30",
              "单价取价格依据表 2026-Q4（EUR 不含税）；无可用价格依据的行置 0 并标待补，不套同类均价"),
    "note": ("R-COST-05", "费用规则（意大利 · 2026 版）", "2026", "2026-09-12",
             "备注写取费口径：是否含税、是否计入合计、与其它费用是否互斥（保函两项不重复计）"),
}


def _cost_src(i: int, name: str, unit: str, qty: int, price: int, note: str,
              col: str, cap: float) -> dict[str, Any]:
    """一个格子的引用溯源：文件 + 版本 + 归档日 + 规则原文 + 代入式。"""
    rule, doc, ver, date, text = _COST_COL_RULE[col]
    sub = qty * price
    formula = {
        "name": f"服务项「{name}」= 预算表第 {i + 1} 行",
        "unit": f"单位 = {unit}（与预算行一致）",
        "qty": f"数量 = {qty} {unit if unit != '—' else '处'}（工程量清单第 {i + 1} 行）",
        "price": (f"单价 = €{price:,}（价格依据表第 {i + 1} 行）· 小计 €{sub:,}"
                  if price else "该行无可用价格依据 → 暂置 0，不计入合计核对"),
        "note": (f"备注 = {note}" if note else "本行无特殊取费口径，按标准计入合计"),
    }[col]
    tail = {
        "name": "名称若与预算文件不一致，以文件为准，AI 不替你改名。",
        "unit": "同一费用若两种单位混用（如保函 MW / 项），按预算文件原样保留并在复核里点名。",
        "qty": f"按 {int(cap)} kWp 与现场实测点数核对；数量改动会同步影响合计，记进活动日志。",
        "price": ("0 值不是漏填，是价格依据里没有这一项 —— 补价后合计才会准。"
                  if not price else "EUR 不含税；含税口径（VAT 22%）在合同要求时整体换算，本表不混用。"),
        "note": "取费口径有争议时以费用规则文档为准，改完会在复核里重新校验。",
    }[col]
    return {"doc": doc, "ver": ver, "date": date, "rule": rule,
            "ruleText": text, "formula": formula, "note": tail}


def _cost_rows(p: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any], int]:
    cap = float(p.get("capacity") or 320)
    rows: list[dict[str, Any]] = []
    srcs: dict[str, Any] = {}
    for i, (name, unit, qty, price, note) in enumerate(_COST_ITEMS):
        rows.append({"n": name, "u": unit, "q": qty, "p": price, "note": note,
                     "amt": qty * price, "miss": price <= 0})
        for col in ("name", "unit", "qty", "price", "note"):
            # 备注为空的行不挂溯源：空格子后面跟一颗 ✦ 会让人以为「这里本来有值」
            if col == "note" and not note.strip():
                continue
            srcs[f"{i}:{col}"] = _cost_src(i, name, unit, qty, price, note, col, cap)
    return rows, srcs, sum(r["amt"] for r in rows)


def cost_review(p: dict[str, Any]) -> list[dict[str, Any]]:
    """成本复核：服务项表由 node.form.cost 提供（可编辑），本节点只收「预算成本」文件。"""
    return [
        {
            "t": "预算成本",
            "q": "上传商机成本预算文件（含服务项与合计）—— AI 复核要拿它跟上方服务项合计比对",
            "fields": [
                _f("COST_BUDGET", "预算成本", "upload", required=True, value=None, ph="添加附件",
                   excerpt=["商机成本预算文件（服务项 + 合计 + 取费说明）",
                            "支持 XLSX / PDF，单个 ≤ 20MB；与上方服务项表逐项比对"],
                   meta=[["格式", "XLSX / PDF"], ["必填", "是"]]),
            ],
        },
    ]


def cost_form_meta(p: dict[str, Any]) -> dict[str, Any]:
    """「成本复核」的服务项表 + 「AI复核辅助」的检查结果，全部按项目画像算。"""
    rows, srcs, total = _cost_rows(p)
    c = p.get("customer") or "客户"
    cap = int(float(p.get("capacity") or 320))
    zero = [r["n"] for r in rows if r["miss"]]
    return {
        "cost": {
            "customer": c,
            "count": len(rows),
            "items": rows,
            "srcs": srcs,
            "total": total,
            "zeroCount": len(zero),
            "aiCheck": {
                "label": "AI复核辅助",
                "tip": f"按 BOM / 工程量 / 价格依据复核这 {len(rows)} 项服务项，并比对「预算成本」文件",
                "busy": "⏳ 正在核对服务项与预算成本…",
                "toast": "AI 已输出「汇总检查结果」",
                "summary": (
                    f"{len(rows)} 项服务项 · 合计 €{total:,}；"
                    f"{len(zero)} 项单价为 0（缺价格依据），保函两项单位混用（MW / 项），"
                    f"预算成本文件尚未上传，暂时只能核表内口径。"
                ),
                "checks": [
                    {"lv": "warn", "t": f"{len(zero)} 项单价为 0，合计被低估",
                     "s": "、".join(zero) + "。前 3 项属外线口径（现场实测点数计价），"
                          "价格依据表 2026-Q4 未收录；若按同区域同类项目均价补价，合计约增加 €21,900。",
                     "w": "预算表 第 1 / 2 / 3 / 8 行"},
                    {"lv": "ok", "t": f"{len(rows) - len(zero)} 项单价与价格依据表 2026-Q4 一致",
                     "s": "逐行比对单价与版本日期，未发现过期价格（价格依据表 2026-10-30 归档）。",
                     "w": "全表 · 单价列"},
                    {"lv": "warn", "t": "保函两项单位混用（MW / 项）",
                     "s": "电站退役拆除保证金按 MW 计（1 × €12,000），公共道路开挖修复按项计（1 × €10,000）；"
                          f"若业主统一要求按 MW 计，第 6 行需按 {cap / 1000:.2f} MW 折算为 €{int(10000 * cap / 1000):,}。",
                     "w": "预算表 第 5 / 6 行"},
                    {"lv": "info", "t": "币种与税费口径：EUR 不含税",
                     "s": "全部单价按 EUR 不含税录入，与报价单 €0.096/kWh 口径一致；"
                          "意大利 VAT 22% 未计入，合同若要求含税需整体 ×1.22 后重算 IRR。",
                     "w": "全表 · 币种列"},
                    {"lv": "warn", "t": "预算成本文件未上传，无法做总额比对",
                     "s": f"上传「商机成本预算 v1」后，AI 会核对本表合计 €{total:,} 与文件内合计的差异"
                          "（阈值 ±2%），并把差异行逐条列出。",
                     "w": "预算成本 · 未上传"},
                    {"lv": "ok", "t": f"与解决方案 v2 的成本分项可对上 {len(rows) - 4}/{len(rows)} 项",
                     "s": "除 4 项 0 价外，服务项名称与方案分项一一对应，未发现方案里有、成本表里没有的漏项。",
                     "w": "解决方案 v2 · 成本分项"},
                ],
                "note": "AI 只做交叉核对：0 价行要不要补、保函按哪种单位计，得 PM 拍板后才进合计，AI 不替你定价。",
            },
        },
    }


NODE_SKILL_FORMS = {
    "quote.generate": quote_skill,
    "contract.sign": contract_skill,
    "closing.sign": closing_skill,
}

# 节点表单之外的动作配置（生成报价单的触发项 / 报价签署上传后 AI 解析的代入值 + AI 核对产物）
NODE_FORM_META = {
    "quote.generate": quote_form_meta,
    "quote.sign": quote_sign_meta,
    # 设计方案输出：三节左导航的版式 + 物料清单 / 服务项（设计人员办理，不做 AI 预填）
    "assess.design": design_form_meta,
    # 解决方案输出：「AI 编制辅助」的代入值 / 引用版本 / 待确认项（设计人员办理）
    "assess.solution": solution_form_meta,
    # 成本复核：服务项表（值 + 逐格溯源）+ 「AI复核辅助」的汇总检查结果（PM 办理）
    "assess.cost": cost_form_meta,
}


def node_form_meta(key: str, profile: dict[str, Any]) -> dict[str, Any] | None:
    """节点表单的附加配置（没有就返回 None）。"""
    fn = NODE_FORM_META.get(key)
    return fn(profile) if fn else None


NODE_FORMS = {
    "contract.sign": contract_sign,
    "ic.submit": ic_submit,
    "ic.review": ic_review,
    "quote.generate": quote_generate,
    "quote.sign": quote_sign,
    "survey.assign": survey_assign,
    "survey.result": survey_result,
    "survey.dd": survey_dd,
    "assess.design": design_output,
    "assess.solution": solution_output,
    "assess.cost": cost_review,
    "assess.legal": assess_legal,
    "assess.finance": assess_finance,
    "assess.tech": assess_tech,
    "assess.decision": assess_decision,
    "assess.approve": assess_approve,
}
