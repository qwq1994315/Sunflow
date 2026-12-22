"""WiseGlow Preventivo · 第 6/7 节：8 页 A4 横版固定文案与版式。

「」里的意大利语逐字照抄，只替换 {花括号}；不新增第 6 节以外的句子、数字或承诺。
没给标志/地图/照片时按第 7 节用文字 WiseGlow 代替、不画图形、不留空框。
"""
from __future__ import annotations

import html as _html
import re
from typing import Any

from .rules import (
    DA, COMPANY_LINES, Cliente, QuoteInput, Calc, disp, it_fmt,
)


def esc(v: Any) -> str:
    return _html.escape(str(v if v is not None else ""), quote=True)


def nowrap(v: Any) -> str:
    return f'<span class="nw">{v}</span>'


# ---------------------------------------------------------------- 文件名
def file_stem(q: QuoteInput) -> str:
    """PREV_WG_{NNN}_{YY}_{客户名}_{kW}kW_{TIPO}（Chrome 另存 PDF 时默认用它）。"""
    num = re.sub(r"[^0-9A-Za-z_]", "", str(q.numero or ""))
    m = re.match(r"(\d+)_(\d{2})", num)
    nnn = m.group(1) if m else (re.findall(r"\d+", num) or ["000"])[0]
    yy = m.group(2) if m else "26"
    customer = re.sub(
        r"\b(S\.r\.l\.|S\.p\.A\.|S\.n\.c\.|S\.a\.s\.|S\.r\.l|S\.p\.A)\b", "",
        str(q.cliente.ragione_sociale or "Cliente"), flags=re.I)
    customer = re.sub(r"[\s.,;]+$", "", customer.strip())
    customer = re.sub(r"\s+", " ", customer).strip().replace(" ", "_") or "Cliente"
    kw = int(round(float(q.kwp or 0)))
    tipo = (f"PPA{q.anni}" if q.kind == "C"
            else (f"DDS{q.anni}_UNA_TANTUM" if q.kind == "B" else f"DDS{q.anni}"))
    return f"PREV_WG_{nnn}_{yy}_{customer}_{kw}kW_{tipo}"


# ---------------------------------------------------------------- 标志 / 图片
def _logo(q: QuoteInput, light: bool = False) -> str:
    b64 = str(getattr(q, "logo_b64", "") or "")
    if b64:
        f = "brightness(0) invert(1)" if light else "brightness(0)"
        return f'<img class="logo-img" style="filter:{f}" src="data:image/png;base64,{b64}" alt="WiseGlow">'
    cls = "logo-txt light" if light else "logo-txt"
    return f'<span class="{cls}">WiseGlow</span>'


def _optional_img(q: QuoteInput, attr: str, cls: str) -> str:
    b64 = str(getattr(q, attr, "") or "")
    return f'<img class="{cls}" src="data:image/png;base64,{b64}" alt="">' if b64 else ""


# ---------------------------------------------------------------- 表格 helper
def _kv(label: str, value: str) -> str:
    return (f'<tr><td class="lbl">{label}</td>'
            f'<td class="val">{value}</td></tr>')


def _row3(label: str, value: str, unit: str = "") -> str:
    return (f'<tr><td class="lbl">{label}</td>'
            f'<td class="val">{value}</td>'
            f'<td class="unit">{unit}</td></tr>')


def _client_table(q: QuoteInput, c: Cliente) -> str:
    piva_label = "C.F." if c.tipo_cf else "P.IVA"
    rows = [
        _kv("Ragione Sociale", esc(c.ragione_sociale) or DA),
        _kv(piva_label, nowrap(esc(c.piva)) if c.piva else DA),
        _kv("Telefono", nowrap(esc(c.telefono)) if c.telefono else DA),
        _kv("E-mail", esc(c.email) or DA),
        _kv("Indirizzo", esc(c.indirizzo) or DA),
        _kv("Regione", esc(c.regione) or DA),
        _kv("Coordinate", nowrap(esc(c.coordinate)) if c.coordinate else DA),
    ]
    return '<table class="tb kv">' + "".join(rows) + "</table>"


def _plant_table(q: QuoteInput, c: Calc) -> str:
    rows: list[str] = []
    rows.append(_kv("Potenza installata", nowrap(disp(q.kwp) + " kWp")))

    def device_rows(label: str, items: list[dict[str, Any]]) -> None:
        if not items:
            rows.append(_kv(label, DA))
            return
        cells = []
        for it in items:
            modello = str(it.get("modello") or "").strip()
            n = it.get("n")
            if modello:
                cells.append(f"{esc(modello)} o similari ({esc(n) if n else DA})")
            else:
                cells.append(DA)
        rows.append('<tr><td class="lbl" rowspan="' + str(len(cells)) + '">' + label
                    + "</td><td class=\"val\">" + cells[0] + "</td></tr>")
        for extra in cells[1:]:
            rows.append(f'<tr><td class="val">{extra}</td></tr>')

    device_rows("Moduli fotovoltaici", q.moduli)
    device_rows("Inverter", q.inverter)
    if q.bess_mwh:
        rows.append(_kv("Bess", nowrap(f"Batterie di accumulo per un totale di {disp(q.bess_mwh, 1)} MWh")))
    rows.append(_kv("Strutture di supporto", esc(q.strutture) or DA))
    if q.altro:
        rows.append(_kv("Altro", esc(q.altro)))
    rows.append(_kv("Tipo di installazione", esc(q.tipo_installazione) or DA))
    rows.append(_kv("Producibilità annua", nowrap(disp(c.produttivita) + " kWh/kWp")))
    rows.append(_kv("Construction time", nowrap(disp(q.construction_mesi) + " mesi")))
    return '<table class="tb kv">' + "".join(rows) + "</table>"


def _unit_table(q: QuoteInput, c: Calc) -> str:
    """CORRISPETTIVI UNITARI DEL DIRITTO DI SUPERFICIE：只在给了面积时放。"""
    if not (q.superficie_mq and c.euro_mq is not None and q.kind in ("A", "C")):
        return ""
    approx = q.superficie_stimata
    rows = [
        _row3("Superficie concessa", disp(q.superficie_mq, 0, approx), "mq"),
        _row3("Corrispettivo unitario sulla superficie concessa",
              disp(c.euro_mq, 2, approx), "€/mq"),
        _row3("Corrispettivo unitario per potenza installata", disp(c.euro_kwp, 2), "€/kWp"),
    ]
    return ('<div class="unit-title">CORRISPETTIVI UNITARI DEL DIRITTO DI SUPERFICIE</div>'
            '<table class="tb three">' + "".join(rows) + "</table>")


# ---------------------------------------------------------------- 固定文案
P2_LEAD = ("WiseGlow è un partner full-service per il settore fotovoltaico, che offre soluzioni DDS "
           "e gestisce operazioni PPA. Con oltre 12 anni di esperienza, progettiamo, forniamo, "
           "realizziamo e manteniamo impianti di medie e grandi dimensioni, garantendo la piena "
           "operatività su tutto il territorio nazionale. Grazie a un team interno di esperti, "
           "completiamo il servizio con attività di sicurezza dell’impianto, gestione delle polizze "
           "assicurative per danni diretti e indiretti e cura delle pratiche amministrative presso "
           "enti pubblici e privati.")
P2_BLOCKS = (
    ("Specializzazione / Competenze integrate", (
        "Focus esclusivo su fotovoltaico e tecnologia con un elevato livello di digitalizzazione.",
        "Professionisti qualificati e staff fidelizzato. Concentrazione delle risorse interne sulle attività a maggior valore aggiunto.")),
    ("Know-how / Esperienza", (
        "Esperienza pluriennale e consolidato Track Record in PPA e DDS.",
        "Portfolio di Clienti internazionali.")),
    ("Sicurezza", (
        "Particolare attenzione agli aspetti riguardanti la sicurezza. Ci prefiggiamo di evitare qualsiasi infortunio adottando rigide politiche a riguardo e utilizzando DPI e attrezzature dotate di tutte le possibili certificazioni per rischio elettrico e caduta dall’alto.",)),
    ("Fornitori certificati", (
        "Partnership con fornitori certificati e utilizzo di spedizionieri internazionali di primo livello, assicurando così il miglior rapporto tra qualità, affidabilità e costi.",)),
)
P3_BODY = ("WiseGlow, business unit di ThunderSoft dedicata alla smart energy, fornisce soluzioni "
           "complete per sistemi fotovoltaici C&I e a terra, integrando accumulo e ricarica. Grazie "
           "al know-how tecnologico e all’esperienza globale del gruppo, WiseGlow ha già supportato "
           "oltre 850 MW di asset rinnovabili in Europa, Asia e Nord America.")
P4_SUB = "Progettiamo e realizziamo un impianto fotovoltaico ottimizzato per le Vs. esigenze."
P4_BODY = ("L’installazione viene eseguita direttamente nella proprietà, mediante strutture di "
           "supporto idonee ancorate in modo sicuro e inverter collocati in prossimità dell’impianto "
           "per ridurre le perdite di linea. Il sistema di cablaggio è realizzato con canalizzazioni "
           "protette e percorsi dedicati, integrati con l’infrastruttura esistente. Tutti i componenti "
           "– dai dispositivi di protezione agli accessori di connessione – sono inclusi per assicurare "
           "massima affidabilità, sicurezza e perfetta integrazione con gli impianti già presenti.")
P4_FOOT = ("*Il presente preventivo ha carattere puramente indicativo e potrà essere oggetto di "
           "revisione a seguito del sopralluogo tecnico preliminare, necessario per la verifica delle "
           "condizioni reali di installazione e degli eventuali adeguamenti tecnici e/o normativi.")
P5A_LEAD = ("Il DDS (Diritto di Superficie) è un contratto con cui il proprietario di un tetto o "
            "terreno concede l’uso dello spazio a un investitore che realizza l’impianto "
            "fotovoltaico. Durante la durata del contratto ({anni} anni), il proprietario riceve un "
            "canone fisso annuo. In pratica: tu metti a disposizione lo spazio, l’investitore mette "
            "i soldi e la gestione. Tu incassi senza rischi.")
P5B_LEAD = ("Il DDS (Diritto di Superficie) è un contratto con cui il proprietario di un tetto o "
            "terreno concede l’uso dello spazio a un investitore che realizza l’impianto "
            "fotovoltaico. A fronte del diritto di superficie per {anni} anni, il proprietario "
            "riceve un corrispettivo una tantum.")
VANTAGGI = (
    ("Nessun investimento iniziale", "L’impianto fotovoltaico viene realizzato e finanziato dall’operatore: l’azienda proprietaria del tetto/terreno non sostiene alcun costo di installazione."),
    ("Canone annuo garantito", "Il proprietario riceve un canone fisso per tutta la durata del contratto, indipendentemente dalla produzione dell’impianto."),
    ("Valorizzazione del bene", "Il tetto o il terreno genera una rendita sicura e prevedibile, senza costi di gestione."),
    ("Contributo alla sostenibilità", "L’azienda partecipa alla transizione energetica con un impianto fotovoltaico, migliorando l’immagine green e la responsabilità sociale."),
)
P5C_SUB = "Prezzo delle componenti variabili dell’energia secondo le Vs. bollette pari a {X} €/MWh"
P5C_POINTS = (
    "Energia a prezzo fisso e più conveniente rispetto alla rete",
    "Nessun pensiero per manutenzione e malfunzionamenti",
    "Pianificazione finanziaria semplificata per la voce energia",
)
P5C_BODY = ("Con il contratto di Power Purchase Agreement, l’azienda beneficia di energia pulita a "
            "prezzo fisso e competitivo per tutta la durata dell’accordo. L’impianto fotovoltaico "
            "viene realizzato e gestito da noi, senza alcun costo di investimento a carico del cliente. "
            "Voi pagherete soltanto l’energia realmente consumata, ottenendo un risparmio immediato "
            "sui costi energetici e la possibilità di ridurre concretamente l’impatto ambientale della "
            "vostra attività.")
P6_A = ("Le parti convengono che i contenuti, i documenti, le informazioni, i dati personali - come "
        "definiti dal Regolamento UE 2016/679 e dalla normativa vigente in materia di protezione dei "
        "dati personali - comunque raccolti, elaborati e sviluppati nell’ambito della presente Offerta "
        "Preliminare, oltre a poter essere utilizzati esclusivamente ai fini dell’esecuzione della "
        "stessa, sono da considerarsi come strettamente confidenziali.")
P6_B = ("Il Cliente, letta l’Informativa per il trattamento dei dati personali riportata nei "
        "documenti allegati, dichiara di acconsentire al trattamento dei propri Dati Personali "
        "anagrafici e di contatto, da parte di WiseGlow, per il compimento di ricerche di mercato, "
        "vendite dirette, anche telefoniche, per il collocamento di prodotti o servizi, per "
        "comunicazioni commerciali o attività di marketing.")
P6_AUTH = "Autorizzo WiseGlow a trattare i miei Dati Personali per finalità di marketing (facoltativo):"
P7_BODY = ("ThunderSoft fornisce a WiseGlow l’expertise tecnologica fondamentale per sviluppare "
           "soluzioni avanzate nel settore delle energie rinnovabili. Grazie alle competenze di "
           "ThunderSoft in ingegneria software e intelligenza artificiale, WiseGlow ottimizza "
           "l’efficienza energetica e la manutenzione predittiva. La collaborazione tra le due aziende "
           "consente a WiseGlow di affrontare le sfide del mercato con soluzioni innovative, "
           "restando leader nella transizione verso un futuro energetico sostenibile.")


# ---------------------------------------------------------------- 页
def _head(q: QuoteInput) -> str:
    return ("<!doctype html><html lang=\"it\"><head><meta charset=\"utf-8\">"
            f"<title>{esc(file_stem(q))}</title><style>" + CSS + "</style></head><body>")


def _page_open(n: int, cover: bool = False) -> str:
    cls = "page cover" if cover else "page"
    return f'<section class="{cls}" data-page="{n:02d}">'


CSS = """
@page { size: A4 landscape; margin: 0 }
* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
html, body { margin: 0; padding: 0; }
.page { position: relative; width: 297mm; height: 210mm; overflow: hidden;
  page-break-after: always; break-after: page; background: #fff; color: #343841;
  font-family: Montserrat, Arial, Helvetica, sans-serif; font-size: 10pt; hyphens: none; }
.page:last-child { page-break-after: auto; break-after: auto; }
.cover { background: linear-gradient(135deg, #8A8F96, #B9BDC2); color: #fff; }
.pg-title { position: absolute; top: 12mm; left: 14mm; font-size: 26pt; font-weight: 700;
  color: #50555E; margin: 0; line-height: 1.05; }
.pg-logo { position: absolute; top: 11mm; right: 14mm; font-size: 15pt; font-weight: 600;
  color: #1A1D22; letter-spacing: .02em; }
.pg-logo .logo-txt.light { color: #fff; }
.pg-no { position: absolute; right: 14mm; bottom: 8mm; font-size: 8pt; color: #8A8F96; }
.logo-txt { font-weight: 600; color: #1A1D22; letter-spacing: .02em; }
.logo-txt.light { color: #fff; }
.logo-img { height: 12mm; max-width: 46mm; }
.cover .logo-box { position: absolute; top: 14mm; left: 14mm; font-size: 22pt; }
.cover .cover-meta { position: absolute; left: 14mm; bottom: 16mm; font-size: 11pt;
  line-height: 1.9; color: #fff; }
.cover .back-box { position: absolute; left: 14mm; top: 62mm; font-size: 13pt; line-height: 2.1; }
.nw { white-space: nowrap; }
.body-in { position: absolute; top: 30mm; left: 14mm; right: 14mm; bottom: 16mm; }
.sub { font-size: 10.5pt; color: #50555E; margin: 0 0 5mm; }
.para { font-size: 9.6pt; line-height: 1.55; margin: 0 0 6mm; }
.para.big { font-size: 16pt; line-height: 1.6; }
.band { background: #F5F5F5; padding: 6mm 7mm; }
.grid4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 5mm; }
.blk-t { font-weight: 700; font-size: 10pt; color: #343841; margin: 0 0 3mm; }
.blk-p { font-size: 8.6pt; line-height: 1.45; margin: 0 0 2.5mm; }
.tb { width: 100%; border-collapse: collapse; margin: 0 0 6mm; }
.tb td { border-bottom: 1px solid #D7DADC; padding: 2.1mm 2mm; font-size: 9.5pt;
  vertical-align: top; }
.tb .lbl { text-align: left; width: 46%; color: #343841; }
.tb .val { text-align: right; color: #343841; }
.tb.three .lbl { width: 62%; }
.tb.three .val { width: 22%; }
.tb.three .unit { width: 16%; text-align: right; color: #50555E; }
.tb.kv .val { width: 54%; }
.unit-title { font-size: 8.6pt; font-weight: 700; color: #343841;
  letter-spacing: .06em; margin: 5mm 0 2mm; }
.badge { display: inline-block; background: #1A1D22; color: #fff; border-radius: 2mm;
  padding: 1.5mm 4mm; font-size: 8.6pt; font-weight: 700; letter-spacing: .06em; }
.cards { display: grid; grid-template-columns: repeat(4, 1fr); gap: 3.5mm; margin-top: 4mm; }
.cards.two { grid-template-columns: repeat(2, 1fr); }
.card { border: 1px solid #D7DADC; padding: 3mm; }
.card-t { font-weight: 700; font-size: 9pt; margin: 0 0 2mm; }
.card-p { font-size: 8.1pt; line-height: 1.4; margin: 0; }
.note { font-size: 8.4pt; color: #50555E; margin: 3mm 0 0; }
.points { margin: 4mm 0 0; padding-left: 5mm; font-size: 9.4pt; line-height: 1.7; }
.boxline { display: flex; align-items: center; gap: 4mm; font-size: 9.2pt; margin: 3mm 0; }
.box { display: inline-block; width: 4mm; height: 4mm; border: 1px solid #1A1D22; }
.sign { margin-top: 8mm; font-size: 9.2pt; line-height: 2.2; }
.signline { display: inline-block; width: 50mm; border-bottom: 1px solid #1A1D22; }
.foot { position: absolute; left: 14mm; right: 14mm; bottom: 10mm;
  font-size: 7.6pt; color: #50555E; line-height: 1.4; }
.p4-wrap { display: grid; grid-template-columns: 1fr 1fr; gap: 9mm; }
.p4-img { max-width: 100%; max-height: 46mm; }
.map { max-width: 100%; max-height: 92mm; }
.partners { display: flex; gap: 6mm; align-items: center; }
.partners img { height: 16mm; max-width: 40mm; }
"""


def render(q: QuoteInput, c: Calc) -> str:
    """返回完整独立 HTML（8 个 section，无注释）。"""
    anni = q.anni or ""
    out = [_head(q)]

    # ---- p1 封面 ----
    out.append(_page_open(1, True))
    out.append(f'<div class="logo-box">{_logo(q, True)}</div>')
    out.append('<div class="cover-meta">'
               f'<div>N. Preventivo: {esc(q.numero) or DA}</div>'
               f'<div>Data: {esc(q.data) or DA}</div>')
    if q.redatto_da:
        out.append(f'<div>Redatto da: {esc(q.redatto_da)}</div>')
    out.append("</div></section>")

    # ---- p2 Il Modello ----
    out.append(_page_open(2))
    out.append('<h1 class="pg-title">Il Modello</h1>')
    out.append(f'<div class="pg-logo">{_logo(q)}</div>')
    out.append('<div class="body-in">')
    out.append(f'<p class="para">{P2_LEAD}</p>')
    out.append('<div class="band"><div class="grid4">')
    for title, paras in P2_BLOCKS:
        out.append(f'<div><div class="blk-t">{title}</div>')
        out.extend(f'<p class="blk-p">{p}</p>' for p in paras)
        out.append("</div>")
    out.append("</div></div></div>")
    out.append(f'<div class="pg-no">02 / 08</div></section>')

    # ---- p3 Chi Siamo ----
    out.append(_page_open(3))
    out.append('<h1 class="pg-title">WiseGlow - Chi Siamo</h1>')
    out.append(f'<div class="pg-logo">{_logo(q)}</div>')
    out.append('<div class="body-in">')
    mappa = _optional_img(q, "mappa_b64", "map")
    if mappa:
        out.append(f'<p class="para">{P3_BODY}</p><div>{mappa}</div>')
    else:
        out.append('<div style="display:flex;align-items:center;height:100%">'
                   f'<p class="para big">{P3_BODY}</p></div>')
    out.append("</div>")
    out.append(f'<div class="pg-no">03 / 08</div></section>')

    # ---- p4 Dati e dimensionamento ----
    out.append(_page_open(4))
    out.append('<h1 class="pg-title">Dati e dimensionamento</h1>')
    out.append(f'<div class="pg-logo">{_logo(q)}</div>')
    out.append('<div class="body-in">')
    out.append(f'<p class="sub">{P4_SUB}</p>')
    out.append(f'<p class="para">{P4_BODY}</p>')
    sat = _optional_img(q, "satellite_b64", "p4-img")
    out.append('<div class="p4-wrap"><div>' + _client_table(q, q.cliente)
               + "</div><div>" + _plant_table(q, c)
               + (f'<div style="margin-top:4mm">{sat}</div>' if sat else "")
               + "</div></div>")
    out.append("</div>")
    out.append(f'<div class="foot">{P4_FOOT}</div>')
    out.append(f'<div class="pg-no">04 / 08</div></section>')

    # ---- p5 报价页 ----
    out.append(_page_open(5))
    title5 = f"Offerta {'PPA' if q.kind == 'C' else 'DDS'} {anni} Y"
    out.append(f'<h1 class="pg-title">{title5}</h1>')
    out.append(f'<div class="pg-logo">{_logo(q)}</div>')
    out.append('<div class="body-in">')
    if q.kind in ("A", "B"):
        tbl = [
            _row3("Produzione annua stimata FV", disp(c.produzione), "kWh"),
            _row3("Durata del contratto", disp(anni), "anni"),
        ]
        if q.kind == "A":
            tbl.append(_row3("Diritto di superficie a Voi riservato", disp(q.canone), "€/anno"))
        else:
            tbl.append(_row3("Diritto di superficie a Voi riservato in versione UNA TANTUM",
                             disp(q.canone), "€"))
        out.append('<table class="tb three">' + "".join(tbl) + "</table>")
        if q.kind == "A":
            out.append(_unit_table(q, c))
        lead = P5A_LEAD if q.kind == "A" else P5B_LEAD
        out.append(f'<p class="para">{lead.format(anni=anni)}</p>')
        out.append('<div class="badge">I TUOI VANTAGGI</div>')
        picked = VANTAGGI if q.kind == "A" else (VANTAGGI[0], VANTAGGI[3])
        out.append('<div class="cards' + ("" if q.kind == "A" else " two") + '">')
        for t, p in picked:
            out.append(f'<div class="card"><div class="card-t">{t}</div>'
                       f'<p class="card-p">{p}</p></div>')
        out.append("</div>")
    else:
        out.append(f'<p class="sub">{P5C_SUB.format(X=disp(q.bolletta_prezzo))}</p>')
        consumo_label = ("Consumo annuo stimato in fascia FV" if c.consumo_stimato
                         else "Consumo annuo in fascia FV")
        consumo_val = disp(c.consumo_fv, 0, c.consumo_stimato)
        dds_label = (f"Diritto di superficie (DDS) alla proprietà x {anni} anni"
                     if not q.owner_is_customer else f"Diritto di superficie (DDS) x {anni} anni")
        tbl = [
            _row3("Produzione annua stimata FV", disp(c.produzione), "kWh"),
            _row3(consumo_label, consumo_val, "kWh"),
            _row3("Autoconsumo", c.autoconsumo_pct, "%"),
            _row3("Costo attuale dell’energia", disp(q.bolletta_prezzo), "€/MWh"),
            _row3("Costo energia con PPA", disp(q.ppa_prezzo), "€/MWh"),
            _row3("Durata del contratto", disp(anni), "anni"),
            _row3("Risparmio annuo atteso", "~ " + disp(c.risparmio) if c.risparmio is not None else DA, "€/anno"),
            _row3(dds_label, disp(q.canone), "€/anno"),
        ]
        out.append('<table class="tb three">' + "".join(tbl) + "</table>")
        out.append('<p class="note">Il prezzo PPA si intende + accise e IVA.</p>')
        out.append(_unit_table(q, c))
        out.append('<ul class="points">' + "".join(f"<li>{p}</li>" for p in P5C_POINTS) + "</ul>")
        out.append('<div class="badge" style="margin-top:4mm">I TUOI VANTAGGI</div>')
        out.append('<div class="blk-t" style="margin-top:3mm">Il PPA: energia rinnovabile a lungo termine senza investimento iniziale</div>')
        out.append(f'<p class="para" style="margin-top:2mm">{P5C_BODY}</p>')
    out.append("</div>")
    out.append(f'<div class="pg-no">05 / 08</div></section>')

    # ---- p6 Informativa ----
    out.append(_page_open(6))
    out.append('<h1 class="pg-title">Informativa</h1>')
    out.append(f'<div class="pg-logo">{_logo(q)}</div>')
    out.append('<div class="body-in">')
    out.append(f'<p class="para">{P6_A}</p>')
    out.append(f'<p class="para">{P6_B}</p>')
    out.append(f'<div class="boxline">{P6_AUTH}'
               '<span class="box"></span>SÌ<span class="box"></span>NO</div>')
    out.append('<div class="sign"><div>Per Accettazione</div><div>(Il Cliente)</div>'
               '<div>Nome <span class="signline"></span> Cognome <span class="signline"></span> '
               'Carica <span class="signline"></span></div>'
               '<div>(Data, timbro e firma)</div></div>')
    out.append("</div>")
    out.append(f'<div class="pg-no">06 / 08</div></section>')

    # ---- p7 Partners ----
    out.append(_page_open(7))
    out.append('<h1 class="pg-title">Partners</h1>')
    out.append(f'<div class="pg-logo">{_logo(q)}</div>')
    out.append('<div class="body-in">')
    partners = _optional_img(q, "partners_b64", "")
    if partners:
        out.append(f'<p class="para">{P7_BODY}</p><div class="partners">{partners}</div>')
    else:
        out.append('<div style="display:flex;align-items:center;height:100%">'
                   f'<p class="para big">{P7_BODY}</p></div>')
    out.append("</div>")
    out.append(f'<div class="pg-no">07 / 08</div></section>')

    # ---- p8 封底 ----
    out.append(_page_open(8, True))
    out.append(f'<div class="logo-box">{_logo(q, True)}</div>')
    out.append('<div class="back-box">')
    for line in COMPANY_LINES:
        out.append(f'<div>{nowrap(line)}</div>')
    out.append("</div></section>")

    out.append("</body></html>")
    return "".join(out)
