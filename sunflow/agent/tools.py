"""Agent 工具层：把现有契约暴露成 OpenAI function tools。

设计底线（对应 spec/contracts/skill-call.schema.json 与 MOD-11）：
  - 模型只负责「选工具、编排、解释」，不直接写字段、不推进 SOP
  - 唯一能产出字段值的工具是 skill_invoke，它必须走 crm.skill.invoke 协议，
    由引擎执行 R6 结果不扩散白名单 + INV-3 溯源校验 + R5 幂等
  - confirm / task_done / approve / claim 等推进流程的动作一律不暴露
  - 写工具按 AgentSpec.tools 的能力标签做权限过滤

工具名前缀与 AgentSpec.tools 里的能力标签同名时表示同一件事，便于审计对照。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Callable

from sunflow.agents.registry import AGENTS, task_owner_agent
from sunflow.ontology.enums import Role
from sunflow.skills import catalog, engine, sources
from sunflow.skills.engine import _canon_skill

# ---------------------------------------------------------------- 工具 schema
def _fn(name: str, desc: str, props: dict[str, Any] | None = None,
        required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {"type": "object", "properties": props or {},
                           "required": required or []},
        },
    }


TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "list_source_cards": _fn(
        "list_source_cards",
        "列出当前可读取的资料来源卡（CRM 附件库 / 上传材料），含 ref_id、标题、判定与原文摘录。"
        "需要判断某个字段有没有依据时先调它。",
        {"material_ids": {"type": "array", "items": {"type": "string"},
                          "description": "可选，指定材料 ID；不传则列全部"}}),
    "get_skill_catalog": _fn(
        "get_skill_catalog",
        "列出 13 个已注册 Skill 的编号、名称、用途与边界。选择调用哪个 Skill 前先看它。"),
    "get_skill_detail": _fn(
        "get_skill_detail",
        "查看某个 Skill 的完整定义：flow 执行流程、input 输入、output 输出、boundary 边界、mcp 数据权限。",
        {"skill_id": {"type": "string", "description": "S01–S13，如 S01"}},
        ["skill_id"]),
    "get_form_fields": _fn(
        "get_form_fields",
        "查看某类办理单的字段白名单（R6 结果不扩散约束）：只有名单里的字段才可能被预填。",
        {"kind": {"type": "string", "description": "办理单 kind，如 lead / quote / costReview"}},
        ["kind"]),
    "get_sop_meta": _fn(
        "get_sop_meta",
        "查看 SOP 阶段、子任务、标签与角色归属的整体拓扑，用于回答流程类问题。"),
    "get_audit": _fn(
        "get_audit",
        "按 audit_id 查一次 Skill 调用或 Agent 运行的审计记录（含幂等键、来源引用、降级标记）。",
        {"audit_id": {"type": "string", "description": "审计 ID，如 AUD-XXXX"}},
        ["audit_id"]),
    "skill_invoke": _fn(
        "skill_invoke",
        "【唯一能产出字段值的工具】按 crm.skill.invoke 协议执行一次 Skill，"
        "由规则引擎与资料原文产出带溯源的字段预填。返回值只有 fills/unresolved/audit_id，"
        "不代表已确认，也不推进流程。调用前先用 get_skill_catalog / get_form_fields 选对 Skill 和 kind。",
        {"skill_name": {"type": "string", "description": "Skill 编号 S01–S13"},
         "kind": {"type": "string", "description": "办理单 kind，如 lead / quote / costReview"},
         "project_id": {"type": "string", "description": "项目 ID，默认 demo"},
         "task_key": {"type": "string", "description": "子任务 key，如 lead / quote.generate"},
         "material_ids": {"type": "array", "items": {"type": "string"},
                          "description": "可选，本次要读的材料 ID"}},
        ["skill_name", "kind"]),
    "skill_override": _fn(
        "skill_override",
        "记录人工对某个 AI 预填值的覆盖（MOD-11-R7），必须带覆盖理由。属于人工动作，模型仅在被明确要求时调用。",
        {"field": {"type": "string"}, "ai_value": {"type": "string"},
         "user_value": {"type": "string"}, "reason": {"type": "string"},
         "task_key": {"type": "string"}, "project_id": {"type": "string"}},
        ["field", "ai_value", "user_value", "reason"]),
    "list_projects": _fn(
        "list_projects",
        "查询当前角色可见的项目列表（真实业务数据：名称/客户/阶段/容量/IRR/进度/等待任务）。回答项目类问题前先调它。",
        {"role": {"type": "string", "description": "角色缩写，如 ism / sm / pm"}}),
    "list_todos": _fn(
        "list_todos",
        "查询当前角色的真实待办列表（任务名、所属项目、阶段、状态）。回答「我要办什么」类问题前先调它。",
        {"role": {"type": "string", "description": "角色缩写"}}),
    "list_approvals": _fn(
        "list_approvals",
        "查询当前角色的待审批列表。回答审批类问题前先调它。",
        {"role": {"type": "string", "description": "角色缩写"}}),
}

# 写工具所需的能力标签（来自 AgentSpec.tools）；只读工具对所有角色开放
TOOL_REQUIRES: dict[str, str | None] = {
    "list_source_cards": None,
    "get_skill_catalog": None,
    "get_skill_detail": None,
    "get_form_fields": None,
    "get_sop_meta": None,
    "get_audit": None,
    "skill_invoke": "prefill.confirm",
    "skill_override": "prefill.confirm",
    "list_projects": None,
    "list_todos": None,
    "list_approvals": None,
}

# 一阶段两个 Agent 的工具边界：SOP Agent 能产预填值，Work Agent 只读。
SOP_TOOL_NAMES = ("list_source_cards", "get_skill_catalog", "get_skill_detail",
                  "get_form_fields", "get_sop_meta", "get_audit",
                  "skill_invoke", "skill_override")
WORK_TOOL_NAMES = ("list_source_cards", "get_skill_catalog", "get_skill_detail",
                   "get_form_fields", "get_sop_meta", "get_audit",
                   "list_projects", "list_todos", "list_approvals")


def tools_for(role: str, agent: str | None = None) -> list[dict[str, Any]]:
    """按 Agent 职责 + 角色权限返回工具 schema。agent=None 表示全部（调试用）。"""
    key = role.upper()
    try:
        spec = AGENTS[Role(key)]
    except (ValueError, KeyError):
        spec = AGENTS[Role.ISM]
    caps = set(spec.tools)
    names = (SOP_TOOL_NAMES if agent == "sop" else
             WORK_TOOL_NAMES if agent == "work" else tuple(TOOL_REQUIRES))
    return [TOOL_SCHEMAS[n] for n in names
            if TOOL_REQUIRES[n] is None or TOOL_REQUIRES[n] in caps]


def role_caps(role: str) -> dict[str, Any]:
    key = role.upper()
    try:
        spec = AGENTS[Role(key)]
    except (ValueError, KeyError):
        spec = AGENTS[Role.ISM]
    return {"role": spec.role.value, "display_name": spec.display_name,
            "can_approve": spec.can_approve, "caps": list(spec.tools),
            "owns_tasks": list(spec.owns_tasks),
            "tools": [t["function"]["name"] for t in tools_for(role)]}


# ---------------------------------------------------------------- 工具实现
def _compact_cards(material_ids: list[str] | None) -> dict[str, Any]:
    cards = sources.source_cards(material_ids)
    return {
        "count": len(cards),
        "cards": [{"ref_id": c.ref_id, "title": c.title,
                   "kind": c.kind.value if hasattr(c.kind, "value") else str(c.kind),
                   "verdict": c.verdict,
                   "excerpt": " / ".join(list(c.excerpt)[:3])[:240],
                   "confidence": c.confidence} for c in cards],
    }


def _compact_skills() -> dict[str, Any]:
    return {"count": len(catalog.SKILLS),
            "skills": [{"id": sid, "en": sk["en"], "name": sk["name"],
                        "purpose": sk["purpose"], "boundary": sk["boundary"]}
                       for sid, sk in catalog.SKILLS.items()]}


def _skill_detail(skill_id: str) -> dict[str, Any]:
    sid = skill_id.strip().upper()
    sk = catalog.SKILLS.get(sid)
    if not sk:
        return {"error": f"未知 Skill {skill_id}", "hint": "先用 get_skill_catalog 查看编号"}
    return {"id": sid, **{k: sk[k] for k in ("name", "en", "purpose", "trigger",
                                             "input", "flow", "output", "boundary", "mcp")}}


def _form_fields(kind: str) -> dict[str, Any]:
    cfg = catalog.resolve_kind(kind)
    if not cfg:
        return {"error": f"未知 kind={kind}", "known_kinds": sorted(catalog.KIND_CONFIG)}
    return {"kind": cfg.get("kind", kind), "skill": cfg["skill"], "node": cfg["node"],
            "task": cfg.get("task"), "agent": cfg["agent"],
            "allow_fields": [{"name": f["n"], "hint": f.get("hint", "")}
                             for f in cfg["fields"]],
            "count": len(cfg["fields"])}


def _sop_meta() -> dict[str, Any]:
    from sunflow.sops import NODE_LABELS, NODE_ORDER, TASK_LABELS
    return {"stages": list(NODE_ORDER), "stage_labels": NODE_LABELS,
            "task_count": len(TASK_LABELS),
            "tasks": {k: {"label": v, "owner": task_owner_agent(k).brief()}
                      for k, v in TASK_LABELS.items()}}


def _idem_key(project_id: str, task_key: str, skill: str,
              params: dict[str, Any]) -> str:
    raw = json.dumps({"p": project_id, "t": task_key, "s": skill, "a": params},
                     sort_keys=True, ensure_ascii=False)
    return f"{project_id}:{task_key}:{skill}:{hashlib.sha1(raw.encode()).hexdigest()[:16]}"


def _compact_skill_result(resp: dict[str, Any]) -> dict[str, Any]:
    r = resp.get("result", {})
    return {
        "audit_id": resp.get("audit_id"),
        "error_code": resp.get("error_code"),
        "confidence": resp.get("confidence"),
        "rejected": r.get("rejected", False),
        "detail": r.get("detail"),
        "fills": [{"field": f["field"], "value": f["value"], "mode": f["mode"],
                   "confidence": f.get("confidence"),
                   "source_ref": (f.get("source_ref") or {}).get("ref_id"),
                   "source_title": (f.get("source_ref") or {}).get("title")}
                  for f in r.get("fills", [])],
        "unresolved": [{"field": u.get("field"), "reason": u.get("reason")}
                       for u in r.get("unresolved", [])],
        "summary": r.get("summary", ""),
        "explain_channel": r.get("explain_channel"),
        "hint": "这些是待确认的预填值，不代表流程已推进；确认动作只能由人执行。",
    }


def _skill_invoke(args: dict[str, Any]) -> dict[str, Any]:
    skill_name = str(args.get("skill_name") or "").strip()
    kind = str(args.get("kind") or "").strip()
    project_id = str(args.get("project_id") or "demo")
    task_key = str(args.get("task_key") or "")
    mat_ids = [str(x) for x in (args.get("material_ids") or []) if x]

    # 复用引擎的规范化：S01 / en / crm.skill.<en> 三种写法
    sid = _canon_skill(skill_name)
    if not sid:
        return {"error": f"Skill 未注册：{skill_name}", "hint": "先看 get_skill_catalog"}
    canon = catalog.canonical_kind(kind)
    cfg = catalog.resolve_kind(canon)
    if not cfg:
        return {"error": f"未知 kind={kind}", "known_kinds": sorted(catalog.KIND_CONFIG)}
    if sid != cfg["skill"]:
        return {"error": f"Skill {sid} 未挂载到 {canon}（应为 {cfg['skill']}），按 R2 拒绝"}
    if not task_key:
        task_key = cfg.get("task") or "pre." + canon
    params = {"kind": canon, "source_kind": kind, "material_ids": mat_ids}
    req = {
        "skill_name": catalog.skill_call_name(sid),
        "params": params,
        "project_id": project_id,
        "task_key": task_key,
        "idempotency_key": _idem_key(project_id, task_key, sid, params),
    }
    try:
        return _compact_skill_result(engine.invoke(req))
    except Exception as e:  # noqa: BLE001
        return {"error": f"Skill 调用失败：{e}"}


def _compact_rows(rows: list[Any], limit: int = 12) -> list[Any]:
    """业务数据可能很大，只把前若干行、每行前若干字段交给模型，避免上下文膨胀。"""
    out: list[Any] = []
    for x in rows[:limit]:
        if not isinstance(x, dict):
            out.append(str(x)[:200])
            continue
        out.append({k: (v if isinstance(v, (int, float, bool, type(None)))
                        else str(v)[:160])
                    for k, v in list(x.items())[:14]})
    return out


def _biz_list(kind: str, args: dict[str, Any]) -> dict[str, Any]:
    """只读业务数据：复用服务自己的 handler，保证与前端看到的是同一份数据。"""
    role = str(args.get("role") or "ism").lower()
    try:
        from sunflow import server
        fn = {"projects": server.api_projects, "todos": server.api_todos,
              "approvals": server.api_approvals}[kind]
        data = fn(role=role)
        rows = next((v for v in data.values() if isinstance(v, list)), [])
        return {"kind": kind, "role": role, "count": len(rows),
                "rows": _compact_rows(rows),
                "hint": "以上为真实业务数据；回答请引用具体名称，不要编造金额或容量。"}
    except Exception as e:  # noqa: BLE001
        return {"error": f"业务数据查询失败：{e}"}


HANDLERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "list_source_cards": lambda a: _compact_cards(a.get("material_ids")),
    "get_skill_catalog": lambda a: _compact_skills(),
    "get_skill_detail": lambda a: _skill_detail(str(a.get("skill_id", ""))),
    "get_form_fields": lambda a: _form_fields(str(a.get("kind", ""))),
    "get_sop_meta": lambda a: _sop_meta(),
    "get_audit": lambda a: engine.audit(str(a.get("audit_id", ""))) or {"error": "审计记录不存在"},
    "skill_invoke": _skill_invoke,
    "skill_override": lambda a: engine.override(
        str(a.get("project_id") or "demo"), str(a.get("task_key") or ""),
        str(a.get("field") or ""), str(a.get("ai_value") or ""),
        str(a.get("user_value") or ""), str(a.get("reason") or "")),
    "list_projects": lambda a: _biz_list("projects", a),
    "list_todos": lambda a: _biz_list("todos", a),
    "list_approvals": lambda a: _biz_list("approvals", a),
}


def execute(name: str, arguments: str | dict[str, Any], role: str,
            agent: str | None = None) -> dict[str, Any]:
    """执行一个工具调用，先做 Agent 边界与角色权限校验，再解析参数。"""
    allowed = {t["function"]["name"] for t in tools_for(role, agent)}
    if name not in TOOL_SCHEMAS:
        return {"error": f"工具未注册：{name}"}
    if name not in allowed:
        return {"error": f"当前角色无权调用 {name}（需 {TOOL_REQUIRES[name]} 能力）",
                "rejected": True}
    if isinstance(arguments, str):
        try:
            args = json.loads(arguments or "{}")
        except json.JSONDecodeError:
            return {"error": "工具参数不是合法 JSON"}
    else:
        args = arguments or {}
    if not isinstance(args, dict):
        return {"error": "工具参数必须是对象"}
    try:
        out = HANDLERS[name](args)
    except Exception as e:  # noqa: BLE001
        out = {"error": f"工具执行失败：{e}"}
    # INV-3：写类工具的结果必须带可核对的审计/来源标识
    if name == "skill_invoke" and isinstance(out, dict) and not out.get("error"):
        out["verified_by"] = "crm.skill.invoke"
    return out
