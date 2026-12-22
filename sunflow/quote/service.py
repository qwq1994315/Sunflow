"""报价方案服务编排：上传 → 解析 → 补字段 → 生成 HTML/PDF → 中文说明。

按业务 Prompt 第 10 节交付：一个完整 HTML（可预览/另存 PDF）+ 本机打印的 PDF + 中文说明。
第 3 节硬阻断命中或第 2 节「这类报价要 Lin 定」时不生成 PDF，只回待定清单。
"""
from __future__ import annotations

import base64
import re
import shutil
import subprocess
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from . import extract, pages
from .rules import DA, Cliente, QuoteInput, Calc, compute, self_check, it_fmt

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
TMP_ROOT = Path("/tmp/sunflow_quote")
ALLOWED_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".heic"}
_LOCK = threading.Lock()
_JOBS: dict[str, "Job"] = {}

# 工程内预置的两份「报价员交付文件」：作为「报价单文件」字段和「生成演示版报价方案」的输入。
# 与 web/samples/ 下的真实 PDF 一一对应；解析一次后缓存 doc_id，用户点按钮时不必重跑 OCR。
SAMPLE_DIR = Path(__file__).resolve().parents[2] / "web" / "samples"
SAMPLE_META = [
    {
        "key": "dds",
        "file": "WG_532_26_DT-Costruzioni-E-Servizi_2474kWp_DDS_Contratto-DDS_rev01.pdf",
        "label": "532 · DDS 期权合同", "kind": "A",
        "hint": "DT Costruzioni e Servizi · 2.474 kWp · 30 年 · €30.000/anno",
    },
    {
        "key": "ppa",
        "file": "WG_529_26_Philogen_389kWp_PPA-Light_Contratto-PPA_rev01.pdf",
        "label": "529 · PPA Light 期权合同", "kind": "C",
        "hint": "Philogen · 388,8 kWp · 25 年 · 160 €/MWh",
    },
]
_SAMPLE_CACHE: dict[str, dict[str, Any]] = {}


@dataclass
class Job:
    id: str
    dir: Path
    filename: str
    text: str = ""
    q: QuoteInput = field(default_factory=QuoteInput)
    c: Calc = field(default_factory=Calc)
    html: str = ""
    pdf: Path | None = None
    stem: str = ""
    check: dict[str, Any] = field(default_factory=dict)
    note: str = ""


def _safe_id(doc_id: str) -> Job:
    if not re.fullmatch(r"[0-9a-f]{32}", doc_id or ""):
        raise ValueError("无效的文档 id")
    with _LOCK:
        job = _JOBS.get(doc_id)
    if not job:
        raise ValueError("文档已过期，请重新上传")
    return job


# ---------------------------------------------------------------- 序列化
def to_dict(q: QuoteInput) -> dict[str, Any]:
    d = asdict(q)
    return d


def from_dict(d: dict[str, Any]) -> QuoteInput:
    """前端回传的字段覆盖（只认 dataclass 已有字段，防注入）。"""
    base = QuoteInput()
    allowed = set(base.__dataclass_fields__)
    clean = {k: v for k, v in (d or {}).items() if k in allowed}
    cli = clean.pop("cliente", None) or {}
    q = QuoteInput(**clean)
    if isinstance(cli, dict):
        q.cliente = Cliente(**{k: v for k, v in cli.items()
                               if k in Cliente.__dataclass_fields__})
    return q


# ---------------------------------------------------------------- 中文说明
def note_text(q: QuoteInput, c: Calc, chk: dict[str, Any]) -> str:
    """第 10 节：中文，短，只写结果。注意规则第 9 节要求说明里没有顿号。"""
    lines: list[str] = []
    n_da = sum(1 for _ in re.finditer(r"\[da completare\]", chk.get("html", "")))
    if q.unsupported:
        return "这类报价要 Lin 定：" + ", ".join(q.unsupported) + ". 未出稿."
    if c.blockers:
        lines.append("未出稿: " + ", ".join(c.blockers) + ". 请先确认后再生成.")
    elif chk.get("draft"):
        lines.append(f"草稿: 还有 {n_da} 处空项, 补齐前不能发客户.")
    kind_cn = {"A": "A 类 DDS 每年付", "B": "B 类 DDS 一次性付", "C": "C 类 PPA Light 加 DDS"}.get(q.kind, q.kind)
    key = (f"报价类型 {kind_cn}, 装机 {it_fmt(q.kwp)} kWp, 年限 {q.anni or '[da completare]'} 年, "
           f"canone {it_fmt(q.canone)} {'€/anno' if q.kind in ('A', 'C') else '€'}, "
           f"年发电量 {it_fmt(c.produzione)} kWh")
    if q.kind == "C":
        key += (f", PPA 电价 {it_fmt(q.ppa_prezzo)} €/MWh, 电费单价 {it_fmt(q.bolletta_prezzo)} €/MWh"
                f", 年节省 ~ {it_fmt(c.risparmio)} €/anno")
    lines.append(key + ".")
    pairs = [f"canone {it_fmt(q.canone)}", f"年限 {q.anni or '[da completare]'}",
             f"kWp {it_fmt(q.kwp)}"]
    if c.euro_mq is not None:
        pairs.append(f"€/mq {it_fmt(c.euro_mq, 2, q.superficie_stimata)}")
    if c.euro_kwp is not None:
        pairs.append(f"€/kWp {it_fmt(c.euro_kwp, 2)}")
    if q.kind == "C":
        pairs.append(f"PPA 电价 {it_fmt(q.ppa_prezzo)} €/MWh")
    lines.append("对照数: " + ", ".join(pairs) + ".")
    if c.missing:
        lines.append("缺的资料: " + ", ".join(c.missing) + ".")
    if c.ask_lin:
        lines.append("要我定的事: " + ", ".join(dict.fromkeys(c.ask_lin)) + ".")
    if c.notes:
        lines.append("说明: " + ", ".join(dict.fromkeys(c.notes)) + ".")
    lines.append("版面请打印成 PDF 后看一遍." if not chk.get("pdf_pages_ok") else "PDF 已打印为 8 页, 顺序已核对.")
    return "\n".join(lines)


# ---------------------------------------------------------------- 上传
def create_job(filename: str, b64: str) -> dict[str, Any]:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ValueError("只支持 PDF 或图片（PPT / Word 请先另存为 PDF）")
    raw = base64.b64decode((b64 or "").split(",", 1)[-1], validate=False)
    if not raw or len(raw) > 30 * 1024 * 1024:
        raise ValueError("文件为空或超过 30 MB")
    doc_id = uuid.uuid4().hex
    d = TMP_ROOT / doc_id
    d.mkdir(parents=True, exist_ok=True)
    path = d / ("source" + ext)
    path.write_bytes(raw)
    text = extract.read_document(path)
    q, _ = extract.parse_text(text)
    c = compute(q)
    job = Job(id=doc_id, dir=d, filename=filename, text=text, q=q, c=c)
    with _LOCK:
        _JOBS[doc_id] = job
    chk = {"draft": bool(c.missing or c.blockers), "html": "", "pdf_pages_ok": False}
    return {
        "doc_id": doc_id,
        "filename": filename,
        "text_preview": text[:2500],
        "fields": to_dict(q),
        "summary": {
            "kind": q.kind,
            "unsupported": q.unsupported,
            "missing": c.missing,
            "blockers": c.blockers,
            "ask_lin": c.ask_lin,
            "notes": c.notes,
        },
        "note": note_text(q, c, chk),
    }


# ---------------------------------------------------------------- 预置样本
def samples() -> list[dict[str, Any]]:
    """列出工程内预置的「报价员交付文件」，各解析一次并缓存 doc_id。

    返回的每一项结构对齐 create_job() 的上传结果（doc_id / fields / summary / note），
    前端可直接把它当上传结果用，点「生成报价方案」时把 doc_id 传给 generate()。
    """
    out: list[dict[str, Any]] = []
    for m in SAMPLE_META:
        p = SAMPLE_DIR / m["file"]
        if not p.exists():
            continue
        ck = f'{m["key"]}:{p.stat().st_mtime_ns}'
        hit = _SAMPLE_CACHE.get(ck)
        if not hit:
            b64 = "data:application/pdf;base64," + base64.b64encode(p.read_bytes()).decode()
            up = create_job(m["file"], b64)
            hit = {
                "key": m["key"], "label": m["label"], "kind": m["kind"], "hint": m["hint"],
                "filename": m["file"], "size": p.stat().st_size,
                "source_url": f'/api/preventivo/sample/{m["key"]}',
                "doc_id": up["doc_id"], "fields": up["fields"],
                "summary": up["summary"], "note": up["note"],
                "text_preview": up["text_preview"],
            }
            _SAMPLE_CACHE[ck] = hit
        out.append(hit)
    return out


def sample_file(key: str) -> Path:
    """按 key 返回预置原始 PDF 的路径（下载用）。"""
    m = next((x for x in SAMPLE_META if x["key"] == key), None)
    if not m:
        raise ValueError("没有这份预置文件")
    p = SAMPLE_DIR / m["file"]
    if not p.exists():
        raise ValueError("预置文件不存在")
    return p


# ---------------------------------------------------------------- 生成
def _print_pdf(html_path: Path, pdf_path: Path) -> int:
    if not Path(CHROME).exists():
        raise RuntimeError("未找到 Google Chrome，无法打印 PDF")
    udd = pdf_path.parent / "chrome-profile"
    cmd = [
        CHROME, "--headless=new", "--no-sandbox", "--disable-gpu",
        "--no-pdf-header-footer",
        f"--user-data-dir={udd}",
        f"--print-to-pdf={pdf_path}",
        "file://" + str(html_path),
    ]
    subprocess.run(cmd, capture_output=True, timeout=120, check=False)
    if not pdf_path.exists():
        raise RuntimeError("Chrome 未产出 PDF")
    data = pdf_path.read_bytes()
    return len(re.findall(rb"/Type\s*/Page[^s]", data))


def _prune_notes(q: QuoteInput) -> None:
    """用户在弹窗补齐字段后，解析期写的「合同没给 X」说明会与结果矛盾，按当前值剔除。

    只清「缺 X」这类可补的说明；合同条款、Regione 来源等事实说明一律保留。
    """
    keep: list[str] = []
    for n in q.notes or []:
        if "不含 Producibilità" in n and (q.produzione_kwh or q.produttivita):
            continue
        if "不含 DDS canone" in n and q.canone:
            continue
        if "电费单单价和光伏时段年用电量合同里没给" in n and (q.bolletta_prezzo and q.consumo_fv_kwh):
            continue
        if "没取到日期" in n and q.data:
            continue
        if "没取到单号" in n and q.numero:
            continue
        if "电站地址合同只写了市镇" in n and q.cliente.indirizzo and DA not in q.cliente.indirizzo:
            continue
        if "推不出 Regione" in n and q.cliente.regione:
            continue
        keep.append(n)
    q.notes = keep


def generate(doc_id: str, fields: dict[str, Any] | None = None) -> dict[str, Any]:
    job = _safe_id(doc_id)
    q = from_dict(fields) if fields else job.q
    if fields:
        _prune_notes(q)
    if not q.data:
        q.data = datetime.now().strftime("%d/%m/%Y")
        q.notes.append("没有日期，按规则用今天的日期并请 Lin 核对")
    c = compute(q)
    html = pages.render(q, c)
    chk = self_check(html, q, c)
    chk["html"] = html

    stem = pages.file_stem(q)
    html_path = job.dir / (stem + ".html")
    html_path.write_text(html, encoding="utf-8")

    pdf_path = job.dir / (stem + ".pdf")
    pages_ok = False
    pdf_pages = 0
    if not q.unsupported and not c.blockers and chk["pass"]:
        pdf_pages = _print_pdf(html_path, pdf_path)
        pages_ok = (pdf_pages == 8)
        if not pages_ok:
            pdf_path.unlink(missing_ok=True)
    chk["pdf_pages_ok"] = pages_ok
    chk["pdf_pages"] = pdf_pages
    note = note_text(q, c, chk)
    note = note.replace("版面请打印成 PDF 后看一遍.",
                        f"PDF 已打印为 {pdf_pages} 页, 顺序已核对." if pages_ok else "版面请打印成 PDF 后看一遍.")

    job.q, job.c, job.html, job.stem, job.check, job.note = q, c, html, stem, chk, note
    job.pdf = pdf_path if pdf_path.exists() else None
    return {
        "doc_id": doc_id,
        "stem": stem,
        "filename": stem + ".pdf",
        "html_url": f"/api/preventivo/preview/{doc_id}",
        "pdf_url": (f"/api/preventivo/pdf/{doc_id}" if job.pdf else None),
        "check": {k: v for k, v in chk.items() if k != "html"},
        "note": note,
        "fields": to_dict(q),
    }


def get_html(doc_id: str) -> str:
    return _safe_id(doc_id).html


def get_pdf(doc_id: str) -> Path:
    job = _safe_id(doc_id)
    if not job.pdf or not job.pdf.exists():
        raise ValueError("PDF 未生成")
    return job.pdf


def get_note(doc_id: str) -> str:
    return _safe_id(doc_id).note


def cleanup_older(max_age_h: float = 24) -> None:
    """可选：清理超过 24 小时的临时目录（不主动调用，避免误删用户刚生成的文件）。"""
    import time
    now = time.time()
    with _LOCK:
        for k, job in list(_JOBS.items()):
            if now - job.dir.stat().st_mtime > max_age_h * 3600:
                shutil.rmtree(job.dir, ignore_errors=True)
                _JOBS.pop(k, None)
