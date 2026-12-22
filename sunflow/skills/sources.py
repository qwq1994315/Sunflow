"""Skill 输入适配层：把业务资料变成可溯源的结构化输入。

输入源（对用户选择的「来源库 + 表单上传」）：
  1. 结构化来源库 —— data/seed.py 的 17 张来源卡，每张带 ref_id / title /
     verdict(real|infer) / excerpt 原文行 / confidence / meta。
  2. 表单上传材料 —— 办理单上传的 PDF / 图片，走 quote/extract.read_document()
     （macOS PDFKit 文本层 + Vision OCR），落成本次会话的临时来源卡。

关键约束（AGENTS.md INV-3）：任何产出值都必须能追到一条原始记录或文件，
无 source_ref 的值一律作废。因此 extract_field() 命中某条原文行时，
同时返回该行的 SourceRef 与原文摘录，供引擎写入 result。
"""
from __future__ import annotations

import base64
import re
import threading
import uuid
from pathlib import Path
from typing import Any

from sunflow.data.seed import get_seed
from sunflow.ontology.enums import ProvenanceKind
from sunflow.ontology.provenance import SourceRef

_LOCK = threading.Lock()
_MATERIALS: dict[str, dict[str, Any]] = {}   # material_id -> {id, name, text, lines, ref}
_TMP_DIR = Path("/tmp/sunflow_skills")

ALLOWED_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".txt"}


def source_cards(material_ids: list[str] | None = None) -> list[SourceRef]:
    """来源库全部来源卡 + 本次会话指定的上传材料卡。

    上传材料排在最前：它是本单最新提交的资料，按「最新资料优先」应先于
    归档来源库命中；否则上传同一字段的新值永远被旧卡片抢先，改输入改不了输出。
    """
    _, lib = get_seed()
    fresh: list[SourceRef] = []
    for mid in material_ids or []:
        m = _MATERIALS.get(mid)
        if m and m.get("ref"):
            fresh.append(m["ref"])
    return fresh + list(lib.all())


def card_dict(ref: SourceRef) -> dict[str, Any]:
    return ref.to_dict()


def find_line(cards: list[SourceRef], pattern: str, prefer: str | None = None) -> dict[str, Any] | None:
    """在来源卡原文行里找第一条命中，返回 {value, ref, excerpt_line, card}。

    prefer 指定优先 ref_id：先只在该卡里找，找不到再全局找（仍标注真实命中卡）。
    """
    try:
        rx = re.compile(pattern, re.I)
    except re.error:
        return None

    def scan(pool: list[SourceRef]) -> dict[str, Any] | None:
        for ref in pool:
            for line in ref.excerpt:
                m = rx.search(str(line))
                if not m:
                    continue
                val = m.group(1) if m.lastindex else m.group(0)
                return {
                    "value": str(val).strip(),
                    "ref": ref,
                    "excerpt_line": str(line).strip(),
                    "matched": m.group(0).strip(),
                }
        return None

    # 最新上传材料优先（不指定 prefer 时也应压过归档卡片）
    fresh = scan([c for c in cards if c.ref_id.startswith("MAT-")])
    if fresh:
        return fresh
    if prefer:
        hit = scan([c for c in cards if c.ref_id == prefer])
        if hit:
            return hit
    return scan(cards)


def extract_field(field: dict[str, Any], cards: list[SourceRef]) -> dict[str, Any] | None:
    """按 catalog.KIND_CONFIG 的字段规则抽一个值。

    - re 必须命中某条原文行（无依据不填，S01/S08 边界）
    - val 存在时用定值（规则定值），但命中原文仍是前提
    - 返回带 source_ref 的完整溯源包；未命中返回 None → 引擎进 unresolved
    """
    hit = find_line(cards, field["re"], field.get("prefer"))
    if not hit:
        return None
    ref: SourceRef = hit["ref"]
    value = field.get("val") or hit["value"]
    return {
        "field": field["n"],
        "value": value,
        "source_ref": {
            "ref_id": ref.ref_id,
            "kind": ref.kind.value,
            "title": ref.title,
            "verdict": ref.verdict,
            "excerpt": [hit["excerpt_line"]],
            "matched": hit["matched"],
            "confidence": ref.confidence,
            "meta": [[k, v] for k, v in ref.meta],
        },
        "explain_rule": field["hint"],
        "origin": "material" if ref.ref_id.startswith("MAT-") else "source_library",
    }


# ---------------------------------------------------------------- 上传材料
def add_material(filename: str, b64: str) -> dict[str, Any]:
    """表单上传 PDF/图片 → 本地 OCR → 生成会话级来源卡。"""
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ValueError(f"不支持的文件类型：{ext or '未知'}（支持 PDF / 图片 / TXT）")
    raw = base64.b64decode(b64, validate=False)
    if not raw:
        raise ValueError("文件内容为空")
    if len(raw) > 20 * 1024 * 1024:
        raise ValueError("文件超过 20MB 上限")

    _TMP_DIR.mkdir(parents=True, exist_ok=True)
    mid = uuid.uuid4().hex[:12]
    path = _TMP_DIR / f"{mid}{ext}"

    if ext == ".txt":
        text = raw.decode("utf-8", "ignore")
    else:
        path.write_bytes(raw)
        from sunflow.quote.extract import read_document
        text = read_document(str(path), timeout=90)

    lines = [ln.strip() for ln in str(text).splitlines() if ln.strip()]
    ref_id = "MAT-" + mid.upper()
    ref = SourceRef(
        ref_id=ref_id,
        kind=ProvenanceKind.OCR,
        title=f"表单上传 · {filename}",
        verdict="real",
        excerpt=tuple(lines[:400]),
        meta=(("来源", "本单上传材料"), ("文件", filename),
              ("行数", str(len(lines)))),
        confidence=0.92,
    )
    with _LOCK:
        _MATERIALS[mid] = {"id": mid, "name": filename, "text": str(text), "lines": lines, "ref": ref}
    return {
        "material_id": mid,
        "ref_id": ref_id,
        "filename": filename,
        "lines": len(lines),
        "text_preview": "\n".join(lines[:12]),
    }


def list_materials() -> list[dict[str, Any]]:
    with _LOCK:
        return [{"material_id": m["id"], "ref_id": m["ref"].ref_id,
                 "filename": m["name"], "lines": len(m["lines"])} for m in _MATERIALS.values()]


def library_payload() -> dict[str, Any]:
    """来源库清单（供 UI 展示「本次 Skill 读到了哪些资料」）。"""
    cards = source_cards()
    return {
        "count": len(cards),
        "cards": [{"ref_id": c.ref_id, "kind": c.kind.value, "title": c.title,
                   "verdict": c.verdict, "confidence": c.confidence,
                   "excerpt_lines": len(c.excerpt)} for c in cards],
        "materials": list_materials(),
    }
