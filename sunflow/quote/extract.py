"""旧报价单解析：PDF/照片 → 文本 → 结构化字段。

按业务 Prompt 第 1 节：旧报价单**只当数据来源，不当模板**，只取数据；
第 3 节：缺的字段写 [da completare] 并进「待补 / 要我定的事」，不臆造；
第 2 节：PPA Pro / COD / EPC / Noleggio / 储能单独报价 → 不出稿，只回「这类报价要 Lin 定」。
文本层用 macOS PDFKit；扫描件/照片用 Vision OCR（见 pdf_text.swift），全程本地。
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from .rules import Cliente, QuoteInput, DA

SWIFT = Path(__file__).with_name("pdf_text.swift")


def read_document(path: str | Path, timeout: float = 90) -> str:
    """PDF 文本层 / 图片 OCR，返回全文。失败抛 RuntimeError。"""
    cmd = ["swift", str(SWIFT), str(path)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or "文档解析失败").strip()[:300])
    return r.stdout


# ---------------------------------------------------------------- 值解析
def parse_it(s: str) -> float | None:
    """意大利数字 → float：1.300 → 1300；20.000 → 20000；37,52 → 37.52。"""
    s = str(s or "").strip().replace(" ", "").replace("\u00a0", "")
    if not s:
        return None
    if "." in s and "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _line(label: str, text: str) -> str | None:
    # 注意：这里绝不能用 \s*（会跨行），否则 OCR 的「标签单独成行」会抓到下一行标签。
    m = re.search(rf"^[ \t]*{re.escape(label)}[ \t]*:?[ \t]*(.+?)[ \t]*$", text, re.I | re.M)
    return m.group(1).strip() if m else None


def _num(label: str, unit: str, text: str) -> float | None:
    m = re.search(rf"{re.escape(label)}[ \t]*:?[ \t]*([\d.,]+)[ \t]*{re.escape(unit)}", text, re.I)
    return parse_it(m.group(1)) if m else None


def _first(text: str, *patterns: str) -> str | None:
    for p in patterns:
        m = re.search(p, text, re.I | re.M)
        if m:
            return (m.group(1) if m.lastindex else m.group(0)).strip()
    return None


def normalize_company(name: str) -> str:
    """公司类型写规范形式（S.r.l.，S.p.A.，S.n.c.，S.a.s.）。"""
    s = re.sub(r"S\.?R\.?L\.?(?!\w)", "S.r.l.", name, flags=re.I)
    s = re.sub(r"S\.?P\.?A\.?(?!\w)", "S.p.A.", s, flags=re.I)
    s = re.sub(r"S\.?N\.?C\.?(?!\w)", "S.n.c.", s, flags=re.I)
    s = re.sub(r"S\.?A\.?S\.?(?!\w)", "S.a.s.", s, flags=re.I)
    s = re.sub(r"\.{2,}", ".", s)
    return re.sub(r"\s+", " ", s).strip()


# Vision OCR 对表格常按「左列标签一块、右列值一块」输出，标签和值不在同一行。
# 这时按标签顺序把值补成 "Label Value" 行，后面的正则就能照常工作。
KNOWN_LABELS = (
    "Ragione Sociale", "P.IVA", "C.F.", "Telefono", "E-mail", "Email",
    "Indirizzo", "Regione", "Coordinate",
    "Potenza installata", "Producibilità annua", "Produzione annua stimata FV",
    "Durata del contratto", "Diritto di superficie a Voi riservato",
    "Diritto di superficie a Voi riservato in versione UNA TANTUM",
    "Superficie concessa", "Moduli fotovoltaici", "Inverter", "Bess",
    "Strutture di supporto", "Tipo di installazione", "Construction time", "Altro",
    "Consumo annuo in fascia FV", "Consumo annuo stimato in fascia FV",
    "Autoconsumo", "Costo attuale dell’energia", "Costo attuale dell'energia",
    "Costo energia con PPA", "Prezzo PPA", "Risparmio annuo atteso",
)


def _is_label(line: str) -> str | None:
    for lab in KNOWN_LABELS:
        if re.fullmatch(re.escape(lab), line, re.I):
            return lab
    return None


def augment_columns(text: str) -> str:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    labels = [(i, _is_label(l)) for i, l in enumerate(lines)]
    labels = [(i, lab) for i, lab in labels if lab]
    if len(labels) < 5:
        return text
    last = labels[-1][0]
    vals = [l for l in lines[last + 1:] if not _is_label(l)]
    pairs = [(lab, vals[k]) for k, (_, lab) in enumerate(labels) if k < len(vals)]
    if not pairs:
        return text
    return text + "\n" + "\n".join(f"{lab} {val}" for lab, val in pairs)


def _device(text: str, label: str) -> list[dict[str, Any]]:
    raw = _line(label, text)
    if not raw or DA in raw:
        return []
    m = re.match(r"(.+?)\s+o similari\s*\((\d[\d.,]*)\)", raw, re.I)
    if m:
        return [{"modello": m.group(1).strip(), "n": m.group(2)}]
    return [{"modello": raw, "n": ""}]


# ---------------------------------------------------------------- 主解析
# 第 2 节「这类报价要 Lin 定」必须按**独立词**判断。
# 曾经用 "cod" in low 子串匹配，把合同法的 "Codice Civile" 判成 COD 报价，直接不出稿。
UNSUPPORTED_PATTERNS = (
    (r"\bPPA\s+Pro\b", "PPA Pro（5 年转让）"),
    (r"\bCOD\b", "COD"),
    (r"\bNoleggio\b", "Noleggio"),
    (r"\bchiavi\s+in\s+mano\b", "EPC / 交钥匙"),
    (r"\bEPC\b", "EPC"),
)


def unsupported_types(t: str) -> list[str]:
    out = [label for pat, label in UNSUPPORTED_PATTERNS if re.search(pat, t, re.I)]
    return list(dict.fromkeys(out))


# ---------------------------------------------------------------- 期权合同
# 报价员交付给客户的也可能是 WiseGlow《Contratto di Opzione Onerosa》（DDS 或
# PPA / SEU 期权合同）。它和「旧报价单模板」是两套完全不同的标签：
#   封面 Prev. n. <单号> · 2.473,92 kWp su pensiline · CONCEDENTE / PROPRIETARIO
#   SEZIONE 1 变量表 A/B/C/D · Canone annuo DDS · Durata contratto
#   LE PARTI 里 C.F. / P.IVA（含 WiseGlow 自己的号，要排除）
# 关键：合同里的 "una tantum" 指的是 €600 期权费，**不是** DDS canone，
# 不能据此把 A 类误判成 B 类。合同里没写的数一律留空，不臆造。
CONTRACT_MARK = re.compile(
    r"DOCUMENTAZIONE\s+CONTRATTUALE|CONTRATTO\s+DI\s+OPZIONE\s+ONEROSA|"
    r"SEZIONE\s+1?\s*[•·]\s*QUADRO|DOCUMENTO\s+CONTRATTUALE", re.I)

# WiseGlow 自己的公司数据，出现在 LE PARTI 的 PRODUTTORE 一侧，不能当客户
WG_OWN_ADDRESSES = ("San Benedetto del Tronto", "Ancona", "Piazza Pericle Fazzini",
                    "Via I", "Via 1", "Maggio 20")
WG_OWN_PIVA = "02562640447"

REGIONI = ("Valle d'Aosta", "Friuli-Venezia Giulia", "Trentino-Alto Adige",
           "Emilia-Romagna", "Lombardia", "Piemonte", "Liguria", "Veneto",
           "Toscana", "Umbria", "Marche", "Lazio", "Abruzzo", "Molise",
           "Campania", "Puglia", "Basilicata", "Calabria", "Sicilia", "Sardegna")

# 第 4 节允许「Regione 可以按省份推出来」。只在电站地址行的 (XX) 上推，
# 不用全文搜大区名——合同封底会列 WiseGlow 自己的分支（Marche 等），会串味。
PROV_REGIONE = {
    "BA": "Puglia", "SI": "Toscana", "AP": "Marche", "AN": "Marche",
    "MI": "Lombardia", "TO": "Piemonte", "RM": "Lazio", "NA": "Campania",
    "BO": "Emilia-Romagna", "VE": "Veneto", "PD": "Veneto", "FI": "Toscana",
    "PG": "Umbria", "GE": "Liguria", "PA": "Sicilia", "CA": "Sardegna",
}


def _titlecase(s: str) -> str:
    """OCR 常输出全大写市镇名，规范成首字母大写，其余小写。"""
    return " ".join(w.capitalize() if w.isupper() else w for w in (s or "").split())


def _is_contract(t: str) -> bool:
    return bool(CONTRACT_MARK.search(t))


def _first_group(t: str, *pats: str) -> str:
    for p in pats:
        m = re.search(p, t, re.I | re.M)
        if m:
            return (m.group(1) if m.lastindex else m.group(0)).strip()
    return ""


def _clean_line(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\u00a0", " ")).strip()


def _contract_customer(t: str) -> Cliente:
    """从 LE PARTI 抽客户（业主/最终客户），排除 WiseGlow 自己的资料。"""
    c = Cliente()
    # 客户名：IL PROPRIETARIO • CONCEDENTE / IL CLIENTE FINALE 的下一行
    name = _first_group(
        t,
        r"IL\s+PROPRIETARIO[^\n]*\n[ \t]*([^\n]+)",
        r"IL\s+CLIENTE\s+FINALE[^\n]*\n[ \t]*([^\n]+)",
        r"CONCEDENTE\s*/\s*PROPRIETARIO[^\n]*\n[ \t]*([^\n]+)",
        r"CLIENTE\s+FINALE[^\n]*\n[ \t]*([^\n]+)",
    )
    c.ragione_sociale = normalize_company(_clean_line(name.split("•")[0]))
    if re.search(r"WISEGLOW", c.ragione_sociale, re.I):
        c.ragione_sociale = ""

    # P.IVA / C.F.：C.F. / P.IVA 之后的 11 位数字，排除 WiseGlow 自身
    nums = re.findall(r"C\.F\.?\s*/\s*P\.?IVA[^\n]*\n?[ \t]*(\d{11})", t, re.I)
    if not nums:
        nums = re.findall(r"\b(\d{11})\b", t)
    cand = [n for n in nums if n != WG_OWN_PIVA]
    if cand:
        c.piva = cand[0]
    elif nums and nums[0] != WG_OWN_PIVA:
        c.piva = nums[0]

    # 邮箱：排除 WiseGlow 内部域名
    mails = [m for m in re.findall(r"[\w.+-]+@[\w.-]+\.\w+", t)
             if not re.search(r"@(?:wiseglow\.it|legalmail\.it)$", m, re.I)]
    if mails:
        c.email = mails[0]

    # 坐标：照原样写（规则要求小数点），不推算
    coord = _first_group(t, r"coord\.?[ \t]*(\d{1,2}[.,]\d+\s*,\s*\d{1,2}[.,]\d+)")
    c.coordinate = _clean_line(coord)

    # 电站所在地：优先 AREA CONCESSA 段（不是公司注册地址）
    area = re.search(r"AREA\s+CONCESSA([\s\S]{0,400}?)coord\.", t, re.I)
    site = ""
    if area:
        seg = _clean_line(area.group(1))
        st = re.search(r"\b(Via|Piazza|Viale|Corso|Strada|Località)\b[^•—|]{3,90}?\([A-Z]{2}\)", seg, re.I)
        if st:
            site = _clean_line(st.group(0))
    if not site:
        # 只有市镇和省份时按规则写「[da completare], {Comune} ({Provincia})」
        comuni = []
        for m in re.finditer(r"\b([A-Za-z][A-Za-zà-ù' ]{2,28}?)\s*\(([A-Z]{2})\)", t):
            com, prov = _clean_line(m.group(1)), m.group(2)
            if any(w.lower() in com.lower() for w in WG_OWN_ADDRESSES):
                continue
            if re.search(r"KWP|IMPIANTO|FOTOVOLTAICO|S\.P\.A|S\.R\.L", com, re.I):
                continue
            comuni.append((_titlecase(com), prov))
        if comuni:
            site = f"{DA}, {comuni[0][0]} ({comuni[0][1]})"
    c.indirizzo = site
    # Regione：第 4 节允许「按省份推出来」。只认电站地址行的 (XX)，
    # 不全文搜大区名——封底 WiseGlow 的分支列表（Marche 等）会串味。
    prov_m = re.search(r"\(([A-Z]{2})\)", c.indirizzo or "")
    if prov_m and prov_m.group(1) in PROV_REGIONE:
        c.regione = PROV_REGIONE[prov_m.group(1)]
    return c


def _parse_contract(t: str) -> tuple[QuoteInput, list[str]]:
    """WiseGlow 期权合同 → 结构化字段。合同只当数据来源，不当模板。"""
    notes: list[str] = []
    q = QuoteInput()
    q.notes = notes

    bad = unsupported_types(t)
    if bad:
        q.unsupported = bad
        notes.append("这类报价要 Lin 定：" + "、".join(bad))
        return q, notes

    # 类型：PPA / SEU 合同 → C；DDS（canone 每年付）→ A。
    # 注意 1："una tantum" 在合同里指 €600 期权费，不能据此判成 B 类。
    # 注意 2：不能用泛词 "Autoconsumo" 判类型——封底 WiseGlow Brain 介绍页里
    # 就有 "produzione, consumi e autoconsumo"，会把 DDS 合同误判成 C 类。
    is_ppa = bool(re.search(r"\bPPA\b|\bSEU\b|Prezzo\s+Energia\s+PPA|Contratto\s+PPA", t, re.I))
    q.kind = "C" if is_ppa else "A"

    # 单号：照原文，不改写、不自己编号
    q.numero = _clean_line(_first_group(
        t, r"Prev\.?\s*n\.?\s*([0-9]{3}_[0-9]{2}(?:_[A-Za-z0-9]+|\s+[A-Za-z0-9]+)?)"))
    # 日期：封面 del / • 后的 gg/mm/aaaa
    q.data = _first_group(t, r"\b(\d{2}/\d{2}/\d{4})\b")
    # Redatto da：合同里没有报价单的「Redatto da」字段；LE PARTI 里的
    # RESPONSABILE COMMERCIALE 是合同联系人，不能当销售名填进封面（第 4 节：没有就去掉这一行）。
    q.redatto_da = ""

    q.cliente = _contract_customer(t)

    # 电站：kWp / 年限 / 安装方式
    kwp = _first_group(t, r"([\d.,]+)\s*kWp")
    q.kwp = parse_it(kwp)
    anni = _first_group(t, r"\b(\d{1,3})\s*anni\b")
    if not anni:
        anni = _first_group(t, r"(?:DDS|PPA)\s*(\d{2})\b")
    q.anni = int(anni) if anni and anni.isdigit() else None
    install = _first_group(t, r"(pensiline[^\n•|]{0,40})", r"(su\s+tetto[^\n•|]{0,30})")
    q.tipo_installazione = _clean_line(install)

    # DDS canone：只在「Canone annuo DDS」附近取，绝不把 €600 期权费当 canone
    canone = _first_group(
        t,
        r"Canone\s+annuo\s+DDS[\s\S]{0,120}?€\s*([\d.,]+)",
        r"CANONE\s+ANNUO\s+DDS[^\n]*\n[ \t]*€\s*([\d.,]+)",
    )
    q.canone = parse_it(canone)

    # C 类：PPA 电价 €/MWh（合同里直接写 = 160 €/MWh，不做 kWh→MWh 换算猜测）
    if q.kind == "C":
        ppa = _first_group(t, r"([\d.,]+)\s*€\s*/\s*MWh")
        q.ppa_prezzo = parse_it(ppa)
        # 电费单单价 / 光伏时段用电量：合同里没有就不填
        q.bolletta_prezzo = None
        q.consumo_fv_kwh = None
        if not q.canone:
            notes.append("这份 PPA 合同不含 DDS canone 金额（合同注明已在另一份 DDS 合同里）")
        notes.append("电费单单价和光伏时段年用电量合同里没给，需另附电费单")

    # 合同自带的条款段落（违约金 / 解约 / 罚则）：报价单里不写，说明里转给 Lin
    q.clause_found = bool(re.search(r"diritto di recesso|\bpenale\b|\bpenali\b|recesso", t, re.I))
    if q.clause_found:
        notes.append("合同含违约金 / 解约条款章节，按规则报价单里不写，转给你确认")
    q.ambiguous_options = False     # A/B/C/D 是变量表编号，不是让客户挑的多方案
    q.owner_is_customer = True      # CONCEDENTE / PROPRIETARIO 即客户本身
    q.old_company_found = False
    q.purchase_option_found = bool(re.search(r"riscatt|opzione di acquisto", t, re.I))
    if q.purchase_option_found:
        notes.append("合同提到购买选择权，报价单里已删去相关句子")

    # 坐标范围 / 电站地址核对提示
    cm = re.search(r"(-?\d+[.,]\d+)\s*,\s*(-?\d+[.,]\d+)", q.cliente.coordinate or "")
    if cm:
        lat, lng = parse_it(cm.group(1)), parse_it(cm.group(2))
        if lat is not None and lng is not None and not (35.5 <= lat <= 47.1 and 6.6 <= lng <= 18.5):
            notes.append("坐标不在意大利范围内，已照写请核对")
    if DA in (q.cliente.indirizzo or ""):
        notes.append("电站地址合同只写了市镇和省份，按规则写 [da completare], Comune (Provincia)")
    if not q.cliente.regione:
        notes.append("电站地址没有省份缩写，推不出 Regione，报价单里写 [da completare]")
    else:
        notes.append(f"Regione 按电站地址省份推为 {q.cliente.regione}，请核对")
    if not q.produzione_kwh and not q.produttivita:
        notes.append("合同不含 Producibilità / 年发电量，报价单里写 [da completare]")
    if not q.data:
        notes.append("合同没取到日期，按规则用今天的日期并请 Lin 核对")
    if not q.numero:
        notes.append("没取到单号，按规则绝不自己编号，封面写 [da completare]")
    return q, notes


def parse_text(text: str) -> tuple[QuoteInput, list[str]]:
    """入口分流：WiseGlow 期权合同 / 销售旧报价单 → 各自的结构化解析。
    两者都只取原文数据，不做任何商业推算或臆造。"""
    clean = text.replace("\u00a0", " ")
    if _is_contract(clean):
        return _parse_contract(clean)
    return _parse_quote(augment_columns(clean))


def _parse_quote(t: str) -> tuple[QuoteInput, list[str]]:
    """销售做的旧报价单（标签式模板）。所有数值只取原文，不做商业推算。"""
    notes: list[str] = []
    q = QuoteInput()
    q.notes = notes

    # —— 第 2 节：不支持的报价类型，直接不出稿 ——
    unsupported = unsupported_types(t)
    if unsupported:
        q.unsupported = unsupported
        notes.append("这类报价要 Lin 定：" + "、".join(q.unsupported))
        return q, notes

    # —— 报价类型 ——
    if re.search(r"una\s+tantum|UNA TANTUM", t, re.I) and not re.search(r"offerta\s+ppa|ppa\s+light", t, re.I):
        q.kind = "B"
    elif re.search(r"offerta\s+ppa|ppa\s+light|costo energia con ppa|prezzo\s+ppa", t, re.I):
        q.kind = "C"
    else:
        q.kind = "A"

    # —— 单号 / 日期 / 销售 ——
    q.numero = _first(t, r"N\.\s*Preventivo[ \t]*:?[ \t]*(.+?)[ \t]*$",
                      r"Preventivo\s+n\.?[ \t]*:?[ \t]*(.+?)[ \t]*$") or ""
    q.data = _first(t, r"\bData[ \t]*:?[ \t]*(\d{2}/\d{2}/\d{4})",
                    r"\bData[ \t]*:?[ \t]*([\d/\-.]+)") or ""
    q.redatto_da = _line("Redatto da", t) or ""

    # —— 客户 ——
    cli = Cliente()
    cli.ragione_sociale = normalize_company(
        _line("Ragione Sociale", t) or _line("Cliente", t) or "")
    cli.piva = re.sub(r"\D", "", _line("P.IVA", t) or "") or ""
    cli.telefono = _line("Telefono", t) or ""
    cli.email = _line("E-mail", t) or _line("Email", t) or ""
    cli.indirizzo = _line("Indirizzo", t) or ""
    cli.regione = _line("Regione", t) or ""
    cli.coordinate = _line("Coordinate", t) or ""
    cf = _line("C.F.", t)
    if not cli.piva and cf:
        cli.piva = cf
        cli.tipo_cf = True
    q.cliente = cli

    # —— 电站 ——
    q.kwp = _num("Potenza installata", "kWp", t)
    q.produttivita = _num("Producibilità annua", "kWh/kWp", t)
    q.produzione_kwh = _num("Produzione annua stimata FV", "kWh", t)
    q.anni = int(_num("Durata del contratto", "anni", t) or 0) or None
    if not q.anni:
        my = re.search(r"Offerta\s+(?:PPA|DDS)\s+(\d+)\s*Y", t, re.I)
        if my:
            q.anni = int(my.group(1))
    q.superficie_mq = _num("Superficie concessa", "mq", t)
    if q.superficie_mq and re.search(r"(~|circa|约|circa)\s*[\d.]+\s*mq", t, re.I):
        q.superficie_stimata = True
    q.moduli = _device(t, "Moduli fotovoltaici")
    q.inverter = _device(t, "Inverter")
    bess = _first(t, r"Bess\s*:?\s*([\d.,]+)\s*MWh")
    q.bess_mwh = parse_it(bess) if bess else None
    q.strutture = _line("Strutture di supporto", t) or ""
    q.tipo_installazione = _line("Tipo di installazione", t) or ""
    cm = _num("Construction time", "mesi", t)
    q.construction_mesi = int(cm) if cm else None
    q.altro = _line("Altro", t) or ""

    # —— DDS 金额 ——
    q.canone = (_num("Diritto di superficie a Voi riservato in versione UNA TANTUM", "€", t)
                or _num("Diritto di superficie a Voi riservato", "€/anno", t)
                or _num("Canone annuo", "€/anno", t)
                or _num("Canone", "€", t))
    if q.canone is None:
        mdds = re.search(r"Diritto di superficie\s*\(DDS\).*?([\d.,]+)\s*€/anno", t, re.I)
        if mdds:
            q.canone = parse_it(mdds.group(1))
    if q.kind == "B":
        q.canone_once = False   # B 类本来就是一次性，不算 C 类阻断
    if q.kind == "C" and re.search(r"una\s+tantum", t, re.I):
        q.canone_once = True

    # —— C 类商业数据 ——
    if q.kind == "C":
        q.ppa_prezzo = (_num("Costo energia con PPA", "€/MWh", t)
                        or _num("Prezzo PPA", "€/MWh", t)
                        or _num("PPA", "€/MWh", t))
        q.bolletta_prezzo = (_num("Costo attuale dell’energia", "€/MWh", t)
                             or _num("Costo attuale dell'energia", "€/MWh", t)
                             or _num("Prezzo delle componenti variabili", "€/MWh", t))
        if q.bolletta_prezzo is None:
            mp = re.search(r"pari a\s+([\d.,]+)\s*€/MWh", t, re.I)
            if mp:
                q.bolletta_prezzo = parse_it(mp.group(1))
        q.consumo_fv_kwh = (_num("Consumo annuo stimato in fascia FV", "kWh", t)
                            or _num("Consumo annuo in fascia FV", "kWh", t))
        rate = _first(t, r"Autoconsumo\s*:?\s*([\d.,]+)\s*%", r"tasso di autoconsumo\s*:?\s*([\d.,]+)\s*%")
        if rate:
            q.autoconsumo_rate = (parse_it(rate) or 0) / 100.0
        if q.consumo_fv_kwh and re.search(r"Consumo annuo stimato", t, re.I):
            q.consumo_stimato = True
        # 只有 F1/F2/F3 或月用电量 → 不自己加权，当缺必填
        if not q.consumo_fv_kwh and re.search(r"\bF1\b|\bF2\b|\bF3\b|consumo mensile", t, re.I):
            notes.append("电费单只有分时段价或月用电量，按规则不自行推算光伏时段年用电量")

    # —— 红线 / 待定标记 ——
    q.purchase_option_found = bool(re.search(
        r"riscatt|opzione di acquisto|diritto di acquisto|acquisto dell’impianto|"
        r"acquisizione dell’impianto|ulteriori ricavi|post-contratto", t, re.I))
    q.clause_found = bool(re.search(r"diritto di recesso|\bpenale\b|\bpenali\b|recesso", t, re.I))
    q.old_company_found = bool(
        re.search(r"WiseGlow\s+S\.r\.l\.", t, re.I) and "WiseGlow Syncro" not in t)
    # 不能让 \s+ 跨行：OCR 常把「Opzione」和下一行的表格编号 A/B/C 排在一起，
    # 会用「一份资料里有两三个方案」误触发硬阻断。
    q.ambiguous_options = bool(re.search(
        r"\b(Opzione|Soluzione|Alternativa|Scenario)[ \t]+[1-9A-B]\b|due soluzioni|tre soluzioni", t, re.I))
    q.owner_is_customer = not bool(re.search(
        r"proprietario[ \t]+diverso|owner[ \t]+diverso|immobile[ \t]+di[ \t]+terzi|locatore", t, re.I))

    # —— 坐标范围 / 市镇 / 客户性质 ——
    cm2 = re.search(r"(-?\d+[.,]\d+)\s*[,;]\s*(-?\d+[.,]\d+)", cli.coordinate or "")
    if cm2:
        lat, lng = parse_it(cm2.group(1)), parse_it(cm2.group(2))
        if lat is not None and lng is not None and not (35.5 <= lat <= 47.1 and 6.6 <= lng <= 18.5):
            notes.append("坐标不在意大利范围内，已照写请核对")
    if re.search(r"Area Produttiva|Zona Industriale", cli.indirizzo, re.I) and not re.search(r"\([A-Z]{2}\)", cli.indirizzo):
        notes.append("地址看不出市镇，需向 Lin 确认")
    if cli.tipo_cf:
        notes.append("客户只有 C.F.（个人/教区/协会），按规则 p4 标签写 C.F.")

    # —— 说明：只做数据来源、不当模板 ——
    if q.purchase_option_found:
        notes.append("旧单含购买选择权/到期收益相关句子，已按要求整段删去")
    if q.old_company_found:
        notes.append("旧单出现旧公司数据，已换成封底公司数据")
    if not q.numero:
        notes.append("没有单号，按规则绝不自己编号，封面写 [da completare]")
    if not q.data:
        notes.append("没有日期，按规则用今天的日期并请 Lin 核对")
    return q, notes
