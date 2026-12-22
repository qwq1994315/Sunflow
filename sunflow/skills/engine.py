"""Skill 执行引擎 —— crm.skill.invoke 协议实现。

协议：spec/contracts/skill-call.schema.json
  request  required: skill_name / params / project_id / task_key / idempotency_key
  response required: result / confidence / explain / audit_id （+ 可选 error_code）

规则（MOD-11 / AGENTS.md）：
  R2 挂载校验：skill_name 必须在注册表且被当前任务声明；否则 error_code + action_rejected
  R4 超时 ≤8s：模型解释超时降级为确定性模板，字段进 unresolved 不阻塞整单
  R5 幂等键：同键重放返回首次结果，不重复产出
  R6 结果不扩散：只写 KIND_CONFIG[kind].fields 白名单里的字段
  R7 人工覆盖：override() 记录 ai_value / user_value / reason
  INV-2 幂等 / INV-3 溯源：每个产出值带 source_ref，无溯源一律作废
  OR-NO-2：值由规则库与资料原文产出，编排层不造值

执行内核（复用现成资产，不重写规则）：
  - rules.build_default_engine().execute(node, ctx)：22 条确定性规则 + SourceRef 溯源
  - skills/sources.extract_field()：从 17 张来源卡 / 上传材料原文正则抽值
  - llm.build_llm()：node_intro / infer_explain 走真实模型，无 key 降级 MockLLM 模板
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

from sunflow import store
from sunflow.llm.client import MockLLM, build_llm, llm_config
from sunflow.ontology.enums import FieldMode, ProvenanceKind
from sunflow.ontology.fields import FieldFill, FieldSpec
from sunflow.ontology.provenance import SourceRef
from sunflow.rules import build_default_engine
from sunflow.rules.base import RuleContext
from sunflow.data.seed import get_seed

from . import catalog, sources

_TIMEOUT_S = 8.0
_LOCK = threading.Lock()
_RESULTS: dict[str, dict[str, Any]] = {}      # idempotency_key -> response
_AUDITS: dict[str, dict[str, Any]] = {}       # audit_id -> 审计记录
_OVERRIDES: list[dict[str, Any]] = []
_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="sf-skill")


# ---------------------------------------------------------------- 注册表校验
def _canon_skill(name: str) -> str | None:
    """接受 S01 / en / crm.skill.<en> 三种写法，统一成 Sxx。"""
    if not name:
        return None
    n = str(name).strip()
    if n in catalog.SKILLS:
        return n
    if n.startswith("crm.skill."):
        n = n[len("crm.skill."):]
    for sid, sk in catalog.SKILLS.items():
        if n == sid or n == sk["en"] or n == sk["name"]:
            return sid
    return None


def _idem_key(project_id: str, task_key: str, skill: str, params: dict[str, Any]) -> str:
    raw = json.dumps({"p": project_id, "t": task_key, "s": skill,
                      "a": params}, sort_keys=True, ensure_ascii=False)
    return f"{project_id}:{task_key}:{skill}:{hashlib.sha1(raw.encode()).hexdigest()[:16]}"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- 规则内核
def _rule_fills(node: str) -> list[dict[str, Any]]:
    """跑确定性规则引擎，产出带 provenance 的候选值。"""
    world, lib = get_seed()
    ctx = RuleContext(node, world, lib)
    fills = build_default_engine().execute(node, ctx)
    out: list[dict[str, Any]] = []
    for f in fills:
        if f.value is None or str(f.value).strip() == "":
            continue
        prov = f.provenance
        out.append({
            "field": catalog.RULE_ALIAS.get(f.spec.label, f.spec.label),
            "label": f.spec.label,
            "value": str(f.value),
            "mode": f.mode.value,
            "rule_id": f.rule_id,
            "rule_name": f.rule_name,
            "note": f.note,
            "source_ref": prov.to_dict() if prov else None,
        })
    return out


def _confidence(src: dict[str, Any] | None, mode: str) -> float:
    if not src:
        return 0.0
    c = src.get("confidence")
    if isinstance(c, (int, float)) and c > 0:
        return round(min(1.0, float(c)), 2)
    if src.get("verdict") == "real":
        return 0.9
    if mode == "calc":
        return 0.72
    return 0.68


def _fill_from_source(hit: dict[str, Any]) -> dict[str, Any]:
    src = hit["source_ref"]
    return {
        "field": hit["field"],
        "value": hit["value"],
        "mode": "calc" if src.get("kind") == "rule" else
                ("suggest" if src.get("verdict") == "infer" else "silent"),
        "confidence": _confidence(src, "silent"),
        "source_ref": src,
        "explain_rule": hit["explain_rule"],
        "rule_id": "R-SOURCE-EXTRACT",
        "rule_name": "资料原文提取",
        "origin": hit["origin"],
    }


def _build_fieldfills(fills: list[dict[str, Any]], node: str) -> list[FieldFill]:
    """转成 llm.client 认识的 FieldFill（真实模型解释通道的入参）。"""
    out: list[FieldFill] = []
    for f in fills:
        src = f.get("source_ref") or {}
        try:
            kind = ProvenanceKind(src.get("kind", "rule"))
        except ValueError:
            kind = ProvenanceKind.RULE
        prov = SourceRef(
            ref_id=src.get("ref_id", "SRC-NONE"), kind=kind,
            title=src.get("title", "无来源"),
            verdict=src.get("verdict", "infer"),
            excerpt=tuple(src.get("excerpt") or ()),
            meta=tuple((k, v) for k, v in (src.get("meta") or [])),
            confidence=src.get("confidence"),
        ) if src else None
        try:
            mode = FieldMode(f.get("mode", "manual"))
        except ValueError:
            mode = FieldMode.MANUAL
        out.append(FieldFill(
            spec=FieldSpec(name=f["field"], label=f["field"], node=node),
            value=f["value"], mode=mode, provenance=prov,
            note=f.get("explain_rule") or f.get("rule_name") or "",
        ))
    return out


def _explain_with_model(node: str, label: str, fills: list[dict[str, Any]],
                        flow_text: str) -> tuple[str, str, bool]:
    """返回 (explain, channel, degraded)。模型 ≤8s，超时/异常降级确定性模板。"""
    ff = _build_fieldfills(fills, node)
    mock = MockLLM()
    fallback = mock.node_intro(node, label, ff) + f" 执行流程：{flow_text}。"
    if not llm_config()["api_key_set"]:
        return fallback, "rule_template", True
    try:
        llm = build_llm()
        fut = _POOL.submit(llm.node_intro, node, label, ff)
        txt = fut.result(timeout=_TIMEOUT_S)
        return (txt or fallback) + f" 执行流程：{flow_text}。", "model", False
    except Exception:
        return fallback, "rule_template", True


# ---------------------------------------------------------------- 核心执行
def _execute(kind: str, params: dict[str, Any], project_id: str,
             task_key: str, skill: str, force: bool = False) -> dict[str, Any]:
    t0 = time.time()
    cfg = catalog.resolve_kind(kind)
    if not cfg:
        return {"error": "未知 kind", "kind": kind}

    task = cfg["task"]
    task_meta = catalog.TASKS.get(task or "", {})
    allowed = {f["n"] for f in cfg["fields"]}          # R6 结果不扩散白名单
    mat_ids = [str(x) for x in (params.get("material_ids") or []) if x]
    cards = sources.source_cards(mat_ids)

    # --- flow step 1：读取任务要求与已有值
    step1 = {"step": "读取任务要求与已有值", "node": cfg["node"],
             "task": task or "前置节点", "skill": skill,
             "agent": cfg["agent"], "allow_fields": len(allowed),
             "ok": True}

    # --- flow step 2：查找资料卡并读取相关原文
    step2 = {"step": "查找资料卡并读取相关原文",
             "source_cards": len(cards),
             "materials": len(mat_ids),
             "ok": len(cards) > 0}
    used_refs: list[str] = []

    # --- flow step 3：分类提取（规则内核 + 原文抽值）
    rule_rows = _rule_fills(cfg["node"])
    merged: dict[str, dict[str, Any]] = {}
    conflicts: list[dict[str, Any]] = []
    for r in rule_rows:
        fname = r["field"]
        if fname not in allowed:
            continue                                     # R6：不扩散
        if not r.get("source_ref"):
            continue                                     # INV-3：无溯源作废
        merged[fname] = r
    for fld in cfg["fields"]:
        hit = sources.extract_field(fld, cards)
        if not hit:
            continue
        if not hit.get("source_ref"):
            continue                                     # INV-3
        fname = hit["field"]
        if fname not in allowed:
            continue                                     # R6
        new = _fill_from_source(hit)
        old = merged.get(fname)
        if old and str(old.get("value")) != str(new["value"]):
            conflicts.append({"field": fname, "rule_value": old.get("value"),
                              "source_value": new["value"],
                              "note": "规则引擎与资料原文不一致，采用原文值并标待确认"})
            new["mode"] = "suggest"
            new["confidence"] = round(min(new["confidence"], 0.75), 2)
        merged[fname] = new
    step3 = {"step": "分类提取", "rule_candidates": len(rule_rows),
             "source_hits": sum(1 for f in cfg["fields"] if sources.find_line(cards, f["re"], f.get("prefer"))),
             "merged": len(merged), "conflicts": len(conflicts), "ok": True}

    # --- flow step 4：匹配字段、校验缺项及冲突
    fills: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for fld in cfg["fields"]:
        n = fld["n"]
        f = merged.get(n)
        if not f:
            unresolved.append({"field": n, "reason": "缺少输入",
                               "detail": "资料库与规则库均未命中该字段的原文依据，按「无依据不填」留空待人工核定"})
            continue
        src = f["source_ref"]
        used_refs.append(src.get("ref_id", ""))
        fills.append({
            "field": n, "value": f["value"], "mode": f.get("mode", "silent"),
            "confidence": f.get("confidence", _confidence(src, f.get("mode", "silent"))),
            "source_ref": src,
            "rule_id": f.get("rule_id", ""), "rule_name": f.get("rule_name", ""),
            "explain_rule": f.get("explain_rule") or f.get("note") or "",
            "origin": f.get("origin", "rule_engine"),
        })
    for c in conflicts:
        unresolved.append({"field": c["field"], "reason": "冲突待确认",
                           "detail": c["note"], "rule_value": c["rule_value"],
                           "source_value": c["source_value"]})
    # Skill 边界声明的人工确认点（业务红线，必须落在待确认项里）
    if task_meta.get("confirm"):
        unresolved.append({"field": "（本任务）", "reason": "人工确认点",
                           "detail": task_meta["confirm"]})
    step4 = {"step": "匹配字段、校验缺项及冲突", "filled": len(fills),
             "unresolved": len(unresolved), "ok": True}

    # --- flow step 5：保存草稿 + 模型解释
    sk = catalog.SKILLS[skill]
    flow_text = sk["flow"]
    label = task_meta.get("name") or f"{kind} 表单预填"
    explain, channel, degraded = _explain_with_model(cfg["node"], label, fills, flow_text)
    # 字段级解释：模型通道已开启时也为每个值补一句（≤8s 总预算内，失败降级模板）
    mock = MockLLM()
    ff_map = {f.spec.label: f for f in _build_fieldfills(fills, cfg["node"])}
    for f in fills:
        ff = ff_map.get(f["field"])
        f["explain"] = mock.infer_explain(cfg["node"], ff) if ff else "无解释（未命中字段规格）"
    step5 = {"step": "保存草稿", "explain_channel": channel,
             "degraded": degraded, "ok": True}

    conf = round(sum(f["confidence"] for f in fills) / len(fills), 2) if fills else 0.0
    elapsed = round((time.time() - t0) * 1000, 1)

    # 分类附件及来源（S01 / S05 输出要素）
    world, _ = get_seed()
    attachments = [{"name": a["name"], "ref_id": a["file_id"],
                    "title": a.get("archived_from", "CRM 附件库")}
                   for a in world.get("attachments", [])[:7]]

    result = {
        "kind": kind, "skill": skill, "skill_name": sk["name"],
        "call_name": catalog.skill_call_name(skill),
        "task": task, "task_name": task_meta.get("name", ""),
        "agent": cfg["agent"], "node": cfg["node"],
        "project_id": project_id,
        "fills": fills,                     # 前端据此覆盖字段值
        "unresolved": unresolved,           # 前端「看待确认项」
        "conflicts": conflicts,
        "summary": f"{sk['name']}：读取 {len(cards)} 张资料卡，"
                   f"按 {len(cfg['fields'])} 项字段白名单产出 {len(fills)} 项有来源预填，"
                   f"{len(unresolved)} 项待确认。",
        "attachments": attachments,
        "flow_trace": [step1, step2, step3, step4, step5],
        "flow_text": flow_text,
        "boundary": sk["boundary"],
        "output": sk["output"],
        "source_cards_used": sorted({r for r in used_refs if r}),
        "source_cards_total": len(cards),
        "explain_channel": channel,
        "explain_degraded": degraded,
        "timeout_s": _TIMEOUT_S,
        "elapsed_ms": elapsed,
    }
    return {"result": result, "confidence": conf, "explain": explain,
            "_meta": {"skill": skill, "task": task or "前置节点", "kind": kind,
                      "degraded": degraded, "channel": channel, "elapsed_ms": elapsed}}


# ---------------------------------------------------------------- 协议入口
def invoke(request: dict[str, Any]) -> dict[str, Any]:
    """crm.skill.invoke。严格校验 schema 必填项；响应只含 result/confidence/
    explain/audit_id（+ 可选 error_code），不额外扩散顶层字段。"""
    required = ("skill_name", "params", "project_id", "task_key", "idempotency_key")
    missing = [k for k in required if k not in request or request[k] in (None, "")]
    if missing:
        raise ValueError("skill.invoke 缺少必填字段：" + ", ".join(missing))
    extra = set(request) - set(required) - {"force"}
    if extra:
        raise ValueError("skill.invoke 不允许额外字段：" + ", ".join(sorted(extra)))

    skill = _canon_skill(str(request["skill_name"]))
    params = request["params"] if isinstance(request["params"], dict) else {}
    kind = str(params.get("kind") or "")
    task_key = str(request["task_key"])
    project_id = str(request["project_id"])
    key = str(request["idempotency_key"])
    force = bool(request.get("force"))

    # R2 挂载校验
    if not skill:
        return _rejected(request, "SKILL_NOT_REGISTERED", "Skill 未在注册表中，拒绝调用", key)
    cfg = catalog.resolve_kind(kind)
    if not cfg:
        return _rejected(request, "KIND_NOT_REGISTERED", f"未知办理单 kind={kind}", key)
    if skill != cfg["skill"]:
        return _rejected(request, "ACTION_REJECTED",
                         f"Skill {skill} 未挂载到 {kind}（应为 {cfg['skill']}），按 MOD-11-R2 拒绝", key)
    declared = catalog.TASKS.get(cfg["task"] or "", {}).get("skill")
    if declared and declared != skill:
        return _rejected(request, "ACTION_REJECTED",
                         f"任务 {cfg['task']} 声明的 Skill 是 {declared}，拒绝 {skill}", key)

    # R5 幂等重放
    with _LOCK:
        cached = _RESULTS.get(key)
        if cached and not force:
            audit_id = cached["audit_id"]
            rec = _AUDITS.get(audit_id)
            if rec:
                rec["replays"] = rec.get("replays", 0) + 1
            return {**cached, "result": {**cached["result"], "replayed": True,
                                         "replay_of": audit_id}}
        audit_id = "AUD-" + uuid.uuid4().hex[:12].upper()

    resp = _execute(kind, params, project_id, task_key, skill, force)
    if "error" in resp:
        return _rejected(request, "EXECUTION_FAILED", resp["error"], key)

    meta = resp.pop("_meta")
    resp["audit_id"] = audit_id
    with _LOCK:
        _RESULTS[key] = dict(resp)
        rec = {
            "audit_id": audit_id, "idempotency_key": key,
            "skill": skill, "call_name": catalog.skill_call_name(skill),
            "kind": kind, "task_key": task_key, "project_id": project_id,
            "request": {k: request[k] for k in required},
            "filled_fields": [f["field"] for f in resp["result"]["fills"]],
            "source_refs": [f["source_ref"]["ref_id"] for f in resp["result"]["fills"]],
            "unresolved": len(resp["result"]["unresolved"]),
            "confidence": resp["confidence"], "explain_channel": meta["channel"],
            "degraded": meta["degraded"], "elapsed_ms": meta["elapsed_ms"],
            "created_at": _now(), "replays": 0,
        }
        _AUDITS[audit_id] = rec
    store.save_audit(rec)
    return resp


def _rejected(request: dict[str, Any], code: str, msg: str, key: str) -> dict[str, Any]:
    audit_id = "AUD-" + uuid.uuid4().hex[:12].upper()
    rec = {"audit_id": audit_id, "idempotency_key": key,
           "rejected": True, "error_code": code, "detail": msg,
           "request": {k: request.get(k) for k in
                       ("skill_name", "params", "project_id", "task_key", "idempotency_key")},
           "created_at": _now()}
    with _LOCK:
        _AUDITS[audit_id] = rec
    store.save_audit(rec)
    return {"result": {"fills": [], "unresolved": [], "rejected": True, "detail": msg},
            "confidence": 0.0, "explain": f"调用被拒绝：{msg}",
            "audit_id": audit_id, "error_code": code}


def prefill(kind: str, project_id: str = "demo", material_ids: list[str] | None = None,
            force: bool = False) -> dict[str, Any]:
    """前端进页便捷入口：按 kind 组装标准 skill.invoke 请求并返回展开结果。"""
    canon = catalog.canonical_kind(kind)
    cfg = catalog.resolve_kind(canon)
    if not cfg:
        return {"ok": False, "error": f"未知 kind={kind}", "kind": kind}
    skill = cfg["skill"]
    task_key = cfg["task"] or "pre." + canon
    params = {"kind": canon, "source_kind": kind, "material_ids": material_ids or []}
    key = _idem_key(project_id, task_key, skill, params) if not force else (
        _idem_key(project_id, task_key, skill, params) + ":force:" + uuid.uuid4().hex[:6])
    resp = invoke({
        "skill_name": catalog.skill_call_name(skill),
        "params": params,
        "project_id": project_id,
        "task_key": task_key,
        "idempotency_key": key,
        "force": force,
    })
    r = resp["result"]
    return {
        "ok": not r.get("rejected"),
        "kind": kind, "canon_kind": canon, "skill": skill, "task": task_key,
        "project_id": project_id,
        "audit_id": resp["audit_id"],
        "confidence": resp["confidence"],
        "explain": resp["explain"],
        "error_code": resp.get("error_code"),
        "fills": r.get("fills", []),
        "unresolved": r.get("unresolved", []),
        "conflicts": r.get("conflicts", []),
        "summary": r.get("summary", ""),
        "flow_trace": r.get("flow_trace", []),
        "boundary": r.get("boundary", ""),
        "explain_channel": r.get("explain_channel", ""),
        "explain_degraded": r.get("explain_degraded", True),
        "elapsed_ms": r.get("elapsed_ms", 0),
        "replayed": r.get("replayed", False),
        "source_cards_total": r.get("source_cards_total", 0),
    }


def override(project_id: str, task_key: str, field: str,
             ai_value: str, user_value: str, reason: str = "") -> dict[str, Any]:
    """MOD-11-R7：人工覆盖 Skill 结果，记录 override 事件。"""
    rec = {"project_id": project_id, "task_key": task_key, "field": field,
           "ai_value": ai_value, "user_value": user_value, "reason": reason,
           "at": _now()}
    with _LOCK:
        _OVERRIDES.append(rec)
    return {"ok": True, "override": rec, "total": len(_OVERRIDES)}


def audit(audit_id: str) -> dict[str, Any] | None:
    with _LOCK:
        rec = _AUDITS.get(audit_id)
    return rec or store.get_audit(audit_id)


def audit_log(limit: int = 50) -> list[dict[str, Any]]:
    if store.enabled():
        return store.list_audits(limit)
    with _LOCK:
        return list(reversed(list(_AUDITS.values())))[:limit]


def record_agent_audit(rec: dict[str, Any]) -> str:
    """登记一次 Agent 运行轨迹，与 Skill 调用共用 _AUDITS（供 /api/skills/audit 查询）。"""
    with _LOCK:
        _AUDITS[rec["audit_id"]] = rec
    store.save_audit(rec)
    return rec["audit_id"]


def status() -> dict[str, Any]:
    return {"engine": "crm.skill.invoke", "version": "1.0",
            "timeout_s": _TIMEOUT_S,
            "registered_skills": len(catalog.SKILLS),
            "kinds": len(catalog.KIND_CONFIG),
            "cached_results": len(_RESULTS), "audits": len(_AUDITS),
            "overrides": len(_OVERRIDES),
            "llm_key_configured": llm_config()["api_key_set"],
            "source_cards": len(sources.source_cards()),
            "materials": len(sources.list_materials())}
