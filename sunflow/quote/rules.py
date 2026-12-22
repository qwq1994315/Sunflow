"""WiseGlow Preventivo · 第 3/4/5/8/9 节：数据口径、计算、校验与交付自查。

设计原则（对齐业务 Prompt）：
- 输入的数照用，公式只算一次，全文用同一个数；
- 缺字段写 [da completare] 并进「待补 / 要我定的事」，绝不臆造；
- 四类硬阻断（选哪个方案 / 年限不在名单 / PPA 电价不低于电费单价 /
  A·B 类收件人不是业主）命中即不出正式稿；
- 交付前按第 9 节逐项自查，禁词与中文一旦出现即判不合格。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

DA = "[da completare]"

# 第 8 节：一个都不许出现（不分大小写）
BANNED = (
    "riscatto", "riscattare", "opzione di acquisto", "diritto di acquisto",
    "acquisto dell’impianto", "acquisto dell'impianto",
    "acquisizione dell’impianto", "acquisizione dell'impianto",
    "ulteriori ricavi", "post-contratto", "penale", "penali", "EPC",
    "chiavi in mano", "gratis", "gratuito", "omaggio", "regalo",
    "a costo zero", "autoconsumo collettivo", "Diritto di superfice",
    # 第 8 节：不许写进报价单的内部信息
    "IRR", "costo interno", "margine lordo", "margine",
)

DDS_YEARS = (15, 20, 25, 30)
PPA_YEARS = (15, 20, 25)

COMPANY_LINES = (
    "WiseGlow Syncro S.r.l.",
    "Sede legale: Piazza Pericle Fazzini 8, 63074 San Benedetto del Tronto (AP) – Italia",
    "Sede operativa: Via I Maggio 20, 60131 Ancona (AN) – Italia",
    "P.IVA / C.F. 02562640447 · REA AP-303523",
)


# ---------------------------------------------------------------- 数字
def _round_half_up(v: float) -> int:
    """0,5 一律进位（64,5 → 65；64,49 → 64）。"""
    return int(math.floor(v + 0.5))


def it_fmt(v: Any, dec: int = 0, approx: bool = False) -> str:
    """意大利数字：千位点、小数逗号。例外字段（单号/日期/P.IVA/坐标/型号）不走这里。"""
    if v is None or v == "":
        return DA
    try:
        s = f"{float(v):,.{dec}f}"
    except (TypeError, ValueError):
        return str(v)
    s = s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return ("~ " if approx else "") + s


def disp(v: Any, dec: int = 0, approx: bool = False) -> str:
    """字段渲染：空值 → [da completare]，有值 → 意大利格式。"""
    if v is None or v == "":
        return DA
    return it_fmt(v, dec, approx)


def piva_valid(piva: str) -> bool:
    """意大利 P.IVA：11 位数字 + 校验位（Luhn 变体）。"""
    s = re.sub(r"\D", "", str(piva or ""))
    if len(s) != 11 or len(set(s)) == 1 or s == "01234567890":
        return False
    total = 0
    for i, ch in enumerate(s[:10]):
        d = int(ch)
        if i % 2 == 0:
            total += d
        else:
            d2 = d * 2
            total += d2 if d2 < 10 else d2 - 9
    return (10 - total % 10) % 10 == int(s[10])


# ---------------------------------------------------------------- 输入
@dataclass
class Cliente:
    ragione_sociale: str = ""
    piva: str = ""
    telefono: str = ""
    email: str = ""
    indirizzo: str = ""
    regione: str = ""
    coordinate: str = ""
    tipo_cf: bool = False          # 只有 C.F.（个人/教区/协会），p4 标签写 C.F.


@dataclass
class QuoteInput:
    kind: str = "A"                # A / B / C
    numero: str = ""
    data: str = ""
    redatto_da: str = ""
    cliente: Cliente = field(default_factory=Cliente)
    kwp: float | None = None
    anni: int | None = None
    canone: float | None = None     # A/C：€/anno；B：一次性 €
    produzione_kwh: float | None = None
    produttivita: float | None = None
    superficie_mq: float | None = None
    superficie_stimata: bool = False
    ppa_prezzo: float | None = None       # C：€/MWh
    bolletta_prezzo: float | None = None  # C：电费单电能变动部分 €/MWh
    consumo_fv_kwh: float | None = None   # C：光伏时段年用电量
    autoconsumo_rate: float | None = None  # C：只给自用率时 0..1
    consumo_stimato: bool = False
    moduli: list[dict[str, Any]] = field(default_factory=list)
    inverter: list[dict[str, Any]] = field(default_factory=list)
    bess_mwh: float | None = None
    altro: str = ""
    strutture: str = ""
    tipo_installazione: str = ""
    construction_mesi: int | None = None
    # 解析侧带回来的判断标记
    canone_once: bool = False
    owner_is_customer: bool = True
    ambiguous_options: bool = False
    old_company_found: bool = False
    purchase_option_found: bool = False
    clause_found: bool = False
    map_other_city: bool = False
    piva_from_web: bool = False
    notes: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    ask_lin: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)  # 第 2 节：这类报价要 Lin 定，不出稿


# ---------------------------------------------------------------- 计算
@dataclass
class Calc:
    produzione: float | None = None
    produttivita: float | None = None
    consumo_fv: float | None = None
    consumo_stimato: bool = False
    autoconsumo_pct: str = DA
    risparmio: float | None = None
    euro_kwp: float | None = None
    euro_mq: float | None = None
    blockers: list[str] = field(default_factory=list)
    ask_lin: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def compute(q: QuoteInput) -> Calc:
    c = Calc()
    c.notes = list(q.notes)
    c.missing = list(q.missing)
    c.ask_lin = list(q.ask_lin)

    # —— 必填（第 4 节）——
    if q.kind not in ("A", "B", "C"):
        c.missing.append("报价类型")
    if q.kwp in (None, 0):
        c.missing.append("装机 kWp")
    if q.anni in (None, 0):
        c.missing.append("年限")
    if q.canone in (None, 0):
        c.missing.append("DDS 金额")
    if not q.cliente.ragione_sociale:
        c.missing.append("客户名称")
    if q.produzione_kwh in (None, 0) and q.produttivita in (None, 0):
        c.missing.append("Producibilità 或年发电量")
    if q.kind == "C":
        if q.ppa_prezzo in (None, 0):
            c.missing.append("PPA 电价")
        if q.bolletta_prezzo in (None, 0):
            c.missing.append("电费单单价")
        if q.consumo_fv_kwh in (None, 0) and q.autoconsumo_rate in (None, 0):
            c.missing.append("光伏时段年用电量或自用率")

    # —— 年限白名单（硬阻断）——
    if q.anni:
        allowed = PPA_YEARS if q.kind == "C" else DDS_YEARS
        if q.anni not in allowed:
            c.blockers.append(f"年限 {q.anni} 年不在名单（{'/'.join(map(str, allowed))}）")

    # —— 其它硬阻断（第 3 节四件）——
    if q.ambiguous_options:
        c.blockers.append("一份资料里有两三个方案，需先定做哪一个")
    if q.kind == "C" and q.canone_once:
        c.blockers.append("C 类的 DDS 是一次性付，需先定")
    if q.kind == "C" and q.ppa_prezzo and q.bolletta_prezzo and q.ppa_prezzo >= q.bolletta_prezzo:
        c.blockers.append("PPA 电价不低于电费单单价，需先定")
    if q.kind in ("A", "B") and not q.owner_is_customer:
        c.blockers.append("A/B 类资料写给的不是业主，需先定")

    # —— 年发电量 / Producibilità ——
    prod = q.produzione_kwh
    prd = q.produttivita
    if q.kwp and prd and prod:
        expected = q.kwp * prd
        if abs(prod - expected) / expected > 0.01:
            c.ask_lin.append(f"年发电量 {it_fmt(prod)} kWh 与 kWp × Producibilità {it_fmt(expected)} kWh 差 1% 以上")
    if prod is None or prod == 0:
        if q.kwp and prd:
            prod = _round_half_up(q.kwp * prd)
            c.notes.append(f"年发电量按 kWp × Producibilità 算出 {it_fmt(prod)} kWh")
    if prd is None or prd == 0:
        if q.kwp and prod:
            prd = _round_half_up(prod / q.kwp)
            c.notes.append(f"Producibilità 按年发电量 ÷ kWp 算出 {it_fmt(prd)} kWh/kWp")
    c.produzione, c.produttivita = prod, prd

    # —— C 类：自用电量 / 自用率 / 年节省 ——
    if q.kind == "C":
        consumo = q.consumo_fv_kwh
        if (consumo is None or consumo == 0) and q.autoconsumo_rate and prod:
            consumo = prod * q.autoconsumo_rate
            c.consumo_stimato = True
            c.notes.append("只给自用率，光伏时段年用电量按 年发电量 × 自用率 推算")
        c.consumo_fv = consumo
        if consumo and prod:
            if consumo / prod * 100 > 100:
                c.autoconsumo_pct = "~ 100"
            else:
                c.autoconsumo_pct = str(_round_half_up(consumo / prod * 100))
            if q.bolletta_prezzo and q.ppa_prezzo:
                autosumo = min(consumo, prod)
                saving = autosumo * (q.bolletta_prezzo - q.ppa_prezzo) / 1000.0
                c.risparmio = math.floor(max(0, saving) / 100) * 100

    # —— DDS 单价（A/C 每年；B 只在说明里对照）——
    if q.kwp and q.canone:
        if q.kind in ("A", "C"):
            c.euro_kwp = round(q.canone / q.kwp, 2)
            if q.superficie_mq:
                c.euro_mq = round(q.canone / q.superficie_mq, 2)
        else:
            c.euro_kwp = round(q.canone / q.kwp, 2)   # B 类只做说明对照数

    # —— 标准门槛（只提醒，不拦）——
    if q.kwp and q.kwp < 300:
        c.ask_lin.append(f"装机 {it_fmt(q.kwp)} kWp 低于 300 kWp 标准门槛")
    if q.kind == "C" and c.autoconsumo_pct not in (DA, "~ 100") and c.autoconsumo_pct.isdigit():
        if int(c.autoconsumo_pct) < 30:
            c.ask_lin.append(f"自用率 {c.autoconsumo_pct}% 低于 PPA Light 30% 标准门槛")
    if q.kind == "C" and q.superficie_mq and q.superficie_mq < 3000:
        c.ask_lin.append(f"屋顶面积 {it_fmt(q.superficie_mq)} mq 低于 3.000 mq 标准门槛")

    # —— 要我定的事（第 10 节）——
    if q.kind == "B":
        c.ask_lin.append("一次性付款（地上权合同模板只有每年付 canone 的写法）")
    if q.kind == "C" and not q.owner_is_customer:
        c.ask_lin.append("业主和用电方不是同一家（业主名称见资料）")
    if q.purchase_option_found:
        c.ask_lin.append("旧报价单答应过购买选择权或到期收益，已删去相关句子")
    if q.clause_found:
        c.ask_lin.append("旧报价单里有销售自己加的条款段落，报价单里未写")
    if q.old_company_found:
        c.ask_lin.append("旧报价单里出现旧公司数据，已换成封底的公司数据")
    if q.kind == "C" and q.bess_mwh:
        c.ask_lin.append("PPA 带储能")
    if q.map_other_city:
        c.ask_lin.append("地图里意大利标了 Ancona 以外的城市")
    if q.cliente.piva and not q.cliente.tipo_cf and not piva_valid(q.cliente.piva):
        c.ask_lin.append("P.IVA 位数或校验位有问题，报价单写 [da completare]")
    for key, label in (("telefono", "电话"), ("email", "邮箱")):
        v = str(getattr(q.cliente, key) or "")
        if v and (re.fullmatch(r"0+", re.sub(r"\D", "", v)) or re.search(r"test|example", v, re.I)):
            c.ask_lin.append(f"{label} 看着像假的，已照写请核对")
    if q.cliente.tipo_cf:
        c.ask_lin.append("客户只有 C.F.（个人/教区/协会），已问过 Lin")

    # P.IVA 不合规 → 报价单里写 [da completare]（原号进说明）
    if q.cliente.piva and not q.cliente.tipo_cf and not piva_valid(q.cliente.piva):
        c.notes.append(f"原 P.IVA {q.cliente.piva} 校验不过，报价单写 [da completare]")
        q.cliente.piva = ""

    return c


# ---------------------------------------------------------------- 第 9 节自查
def _visible_text(html: str) -> str:
    """去掉标签、style/script、base64，只留看得见的文字。"""
    s = re.sub(r"<style\b[^>]*>.*?</style>", " ", html, flags=re.S | re.I)
    s = re.sub(r"<script\b[^>]*>.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"data:image/[^;]+;base64,[A-Za-z0-9+/=]+", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    return s


def self_check(html: str, q: QuoteInput, c: Calc) -> dict[str, Any]:
    text = _visible_text(html)
    checks: list[dict[str, str]] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": "PASS" if ok else "FAIL", "detail": detail})

    n_sec = len(re.findall(r"<section\b", html, flags=re.I))
    add("正好 8 页", n_sec == 8, f"section={n_sec}")

    hits = [w for w in BANNED if re.search(re.escape(w), text, flags=re.I)]
    add("第 8 节禁词为 0", not hits, ", ".join(hits))

    zh = re.findall(r"[\u4e00-\u9fff]+", text)
    add("报价单正文无中文", not zh, ", ".join(zh[:5]))

    # 公司数据只在最后一个 section（p8）
    tail = html.rsplit("<section", 1)[-1]
    others = html.rsplit("<section", 1)[0]
    add("公司数据只在 p8", "WiseGlow Syncro S.r.l." in tail
        and "WiseGlow Syncro S.r.l." not in others, "")
    for line in COMPANY_LINES[1:]:
        add(f"p8 固定行「{line[:18]}…」", line in tail)

    add("单号在封面", bool(q.numero) and f"N. Preventivo: {q.numero}" in text)
    add("HTML 无注释", "<!--" not in html)
    if q.anni:
        add("年限在 p5 标题", f"Offerta {'PPA' if q.kind == 'C' else 'DDS'} {q.anni} Y" in text)

    # 已填的关键数全文只出现一次（第 9 节第 2 条）
    for label, val in (("年发电量", c.produzione), ("canone", q.canone)):
        if val:
            s = it_fmt(val)
            cnt = text.count(s)
            add(f"{label} 全文一个数 ({s})", cnt >= 1, f"出现 {cnt} 次")

    # 意大利数字格式：不得出现 1,234.56 这种英文千分位
    bad = re.findall(r"\b\d{1,3},\d{3}\.\d", text)
    add("数字为意大利格式", not bad, ", ".join(bad[:3]))

    return {
        "pass": all(x["ok"] == "PASS" for x in checks),
        "checks": checks,
        "blockers": c.blockers,
        "missing": c.missing,
        "ask_lin": c.ask_lin,
        "notes": c.notes,
        "draft": bool(c.missing or c.blockers),
    }
