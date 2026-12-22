"""SOP 任务处理 Agent：按登录角色 + 任务表单自助预填，并解释预填逻辑与来源。

与 Work Agent 的边界：只产预填值，不确认、不推进流程；每个值都带 source_ref。
溯源回答分两层：logic（为什么这么填）+ source（依据哪份原始材料）。
"""
from __future__ import annotations

from typing import Any

from sunflow.agents.registry import AGENTS, TASK_OWNER
from sunflow.llm.client import build_llm, llm_config
from sunflow.ontology.enums import Role
from sunflow.skills import catalog, engine

MODE_CN = {"silent": "静默带入", "suggest": "AI 建议待确认",
           "calc": "规则计算（可复算）", "manual": "无数据源需人工录入"}


def role_spec(role: str):
    try:
        return AGENTS[Role(str(role).upper())]
    except (ValueError, KeyError):
        return AGENTS[Role.ISM]


def kind_for_task(task_key: str) -> str:
    for name, cfg in catalog.KIND_CONFIG.items():
        if cfg.get("node") == task_key:
            return name
    return ""


def task_for_kind(kind: str) -> str:
    cfg = catalog.resolve_kind(catalog.canonical_kind(kind))
    return str(cfg["node"]) if cfg else ""


def check_permission(role: str, task_key: str) -> str | None:
    """角色是否有权处理这张 SOP 表单；lead 由 SM/ISM 共同办理，按 owns_tasks 放行。"""
    if not task_key:
        return None
    spec = role_spec(role)
    owner = TASK_OWNER.get(task_key)
    if owner and owner != spec.role and task_key not in spec.owns_tasks:
        return (f"当前角色 {spec.display_name} 不负责子任务 {task_key}"
                f"（归 {AGENTS[owner].display_name}）")
    return None


def prefill(role: str = "ism", task_key: str = "", kind: str = "",
            project_id: str = "demo",
            material_ids: list[str] | None = None) -> dict[str, Any]:
    """自助预填：只需角色 + 任务（或办理单 kind），选 Skill 与字段白名单由契约层决定。"""
    kind = kind or kind_for_task(task_key)
    if not kind:
        return {"ok": False, "agent": "sop", "error": f"无法由 task_key={task_key} 推导办理单 kind"}
    task_key = task_key or task_for_kind(kind)
    err = check_permission(role, task_key)
    if err:
        return {"ok": False, "agent": "sop", "error": err}
    out = engine.prefill(kind, project_id=project_id, material_ids=material_ids)
    out.update({
        "agent": "sop", "role": role_spec(role).role.value.lower(),
        "display_name": role_spec(role).display_name, "task_key": task_key,
        "hint": "这些是待确认的预填值；确认与办结只能由人在 HITL 环节执行。",
    })
    return out


def _fallback_narrative(field: str, hit: dict[str, Any], logic: dict[str, Any]) -> str:
    rule = logic.get("rule_name") or logic.get("rule_id") or "确定性规则"
    ref = (hit.get("source_ref") or {}).get("ref_id") or "无外部来源"
    return (f"「{field}」由{rule}按{logic['mode_cn']}方式产出，"
            f"依据 {ref}；该值为待确认预填，不代表流程已推进。")


def _model_narrative(field: str, hit: dict[str, Any], logic: dict[str, Any],
                     out: dict[str, Any]) -> tuple[str, str]:
    fallback = _fallback_narrative(field, hit, logic)
    if not llm_config()["api_key_set"]:
        return fallback, "rule_template"
    src = hit.get("source_ref") or {}
    user = (f"字段「{field}」取值 {hit.get('value')!r}。"
            f"预填方式：{logic['mode_cn']}；命中规则：{logic.get('rule_name') or logic.get('rule_id')}；"
            f"规则说明：{logic.get('explain_rule') or '无'}；"
            f"执行流程：{' → '.join(logic.get('flow_trace') or [])}。"
            f"来源：{src.get('ref_id')} / {src.get('title')} / 判定 {src.get('verdict')}；"
            f"原文摘录：{'；'.join(src.get('excerpt') or [])[:400]}。")
    try:
        r = build_llm().chat([
            {"role": "system", "content":
             "你是 SunFlow CRM 的 SOP 任务 Agent，用 2-3 句中文向经办人解释某个字段"
             "「为什么这么填」以及「依据来自哪里」。先说预填逻辑（哪条规则、哪种模式），"
             "再说来源（材料编号与原文要点）。只依据给定事实，不编造，不声称已确认。"},
            {"role": "user", "content": user}])
        if r.get("mock"):
            return fallback, "rule_template"
        return ((r.get("content") or "").strip() or fallback), "model"
    except Exception:  # noqa: BLE001
        return fallback, "rule_template"


def explain(field: str, role: str = "ism", task_key: str = "", kind: str = "",
            audit_id: str = "", project_id: str = "demo") -> dict[str, Any]:
    """点「溯源」时回答两层：预填逻辑 + 来源。"""
    kind = kind or kind_for_task(task_key)
    if not kind:
        return {"ok": False, "agent": "sop", "error": f"无法由 task_key={task_key} 推导办理单 kind"}
    task_key = task_key or task_for_kind(kind)
    err = check_permission(role, task_key)
    if err:
        return {"ok": False, "agent": "sop", "error": err}
    # prefill 幂等且带缓存，重复解释不重复烧 token
    out = engine.prefill(kind, project_id=project_id)
    hit = next((f for f in out.get("fills", [])
                if f.get("field") == field or f.get("label") == field), None)
    if not hit:
        return {"ok": False, "agent": "sop", "field": field,
                "error": f"字段 {field} 不在 {kind} 的预填结果中",
                "known_fields": [f.get("field") for f in out.get("fills", [])]}
    mode = str(hit.get("mode") or "manual")
    logic = {
        "mode": mode, "mode_cn": MODE_CN.get(mode, mode),
        "rule_id": hit.get("rule_id") or "",
        "rule_name": hit.get("rule_name") or "",
        "explain_rule": hit.get("explain_rule") or hit.get("note") or "",
        "confidence": hit.get("confidence"),
        "flow_trace": [s.get("step") or s.get("name") or str(s)
                       for s in (out.get("flow_trace") or []) if isinstance(s, dict)]
                      or list(out.get("flow_trace") or []),
        "skill": out.get("skill"), "kind": out.get("canon_kind"),
    }
    narrative, channel = _model_narrative(field, hit, logic, out)
    return {
        "ok": True, "agent": "sop", "field": field, "value": hit.get("value"),
        "role": role_spec(role).role.value.lower(), "task_key": task_key,
        "logic": logic, "source": hit.get("source_ref") or {},
        "narrative": narrative, "channel": channel,
        "audit_id": audit_id or out.get("audit_id"),
        "explain_channel": out.get("explain_channel"),
    }


def status() -> dict[str, Any]:
    return {"agent": "sop", "purpose": "SOP 任务表单预填 + 溯源（逻辑/来源两层）",
            "kinds": sorted(catalog.KIND_CONFIG),
            "boundary": "只产预填值；不确认、不推进流程；每个值带 source_ref"}
