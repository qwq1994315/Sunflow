"""真实 CRM 数据 → 原型视图模型（只读适配层）。

2026-11-24：研发给了 mcp-server 的端点与凭证，实测 83 个工具全部可见。
本模块把研发返回的真实数据结构，**映射成 home.html 已经在消费的 /api/* 结构**，
让原型页面不需要重写渲染逻辑就能显示真实数据。

设计约束（很重要）：
- 只读。只调 tools/call 里的查询工具，绝不碰写工具 / reset。
- 默认关闭。SUNFLOW_MCP_SOURCE != remote 时，原型一行行为都不变。
- 缓存。board_opportunity_project_info 单次约 3.3s，必须带 TTL 缓存，
  否则每次刷新首页都要打内网；并发请求用锁合并，避免重复拉。
- 失败兜底。任何异常都返回 {"mcp_error": ...} 而不是抛 500，
  前端检测后自动回落原来的 /api/* 演示数据，页面不白屏。
- 凭证只从环境变量读，不落盘、不进产物、不回显。

只切「列表 / 待办」三块：商机列表、线索列表、今日待办 + 待办任务表。
项目详情 / 办理单 / 审批 / 阶段 timeline 仍走演示种子 —— 真实 MCP 没有
SOP 节点、timeline、表单字段这些结构，强切会白屏，这一点在交付说明里讲清。
"""
from __future__ import annotations

import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Callable

from sunflow.mcp_source import McpServerSource, BOARD_LANGUAGE

TTL = float(os.environ.get("SUNFLOW_MCP_TTL", "120"))
OWNER_ID = os.environ.get("SUNFLOW_MCP_OWNER_ID", "104")
PAGE_SIZE = int(os.environ.get("SUNFLOW_MCP_PAGE_SIZE", "50"))
# 商机列表最多渲染多少条（看板集合实测 263 条，全量 DOM 约 3.7k 节点，可接受）
MAX_PROJECTS = int(os.environ.get("SUNFLOW_MCP_MAX_PROJECTS", "263"))

_CACHE: dict[str, tuple[float, Any]] = {}
_LOCK = threading.Lock()                 # 只保护单例 / 锁字典的创建
_KEY_LOCKS: dict[str, threading.Lock] = {}   # 每个工具一把锁：不同工具可并行拉，首屏不被串行拖慢
_CLIENT: McpServerSource | None = None
_LAST_ERROR: str | None = None

STAGE_ORDER = ("前置", "初步沟通", "测算与报价", "踏勘和尽调", "综合评估", "意向合同签署", "签约完成")

# 研发返回的 phaseName 中英混排，统一对齐到原型的 7 个中文阶段
PHASE_CN = {
    "Initial Discussion": "初步沟通",
    "Project Calculations and Quotation": "测算与报价",
    "Site Survey & Due Diligence": "踏勘和尽调",
    "Site Survey": "踏勘和尽调",
    "Comprehensive Assessment": "综合评估",
    "Contract Signing Completed": "签约完成",
    "意向合同签署": "意向合同签署", "协议签约": "意向合同签署",
    "初步核实": "初步沟通", "方案协商": "初步沟通", "转移开发": "初步沟通",
    "Potential": "初步沟通", "Lead": "前置", "Opportunity": "初步沟通",
    "Preliminary research stage": "踏勘和尽调",
    "Project acquisition": "综合评估", "Project approval": "综合评估",
    "Project handover": "签约完成",
    "踏勘": "踏勘和尽调",
}
STATUS_CN = {
    "in_progress": "进行中", "completed": "已完成", "not_started": "未开始",
    "approve": "审批中", "transferred": "已转化", "assigned": "已分配",
    "closed": "已关闭", "unassigned": "未分配",
}
BIZ_CN = {"self_dev": "自开发", "epc": "EPC", "coop": "合作开发"}
SOL_CN = {
    "pv_plant": "工商业光伏电站", "pv_storage_plant": "工商业储能电站",
    "pv_storage_charging_station": "工商业充储电站", "carport_plant": "车棚光伏电站",
    "storage_plant": "工商业储能电站",
}
STATION_CN = {
    "epc-rooftop": "屋顶", "epc-carport": "车棚", "epc-ground-mounted": "地面",
}
FOLLOW_CN = {"not_contacted": "未联系", "contacted": "已联系", "following": "待再次联系"}


def enabled() -> bool:
    return os.environ.get("SUNFLOW_MCP_SOURCE", "local").strip().lower() in ("remote", "crm", "mcp")


def _client() -> McpServerSource:
    """单例 + 会话预热：initialize 必须在全局锁里先跑一次，
    否则三个工具并发首调会各自 initialize，session id 互相覆盖导致 404/400。"""
    global _CLIENT
    with _LOCK:
        if _CLIENT is None:
            _CLIENT = McpServerSource()
            _CLIENT._ensure_session()   # 一次性握手，后续 tools/call 共用同一 session
        return _CLIENT


def _cached(key: str, loader: Callable[[], Any]) -> Any:
    now = time.time()
    hit = _CACHE.get(key)
    if hit and now - hit[0] < TTL:
        return hit[1]
    with _LOCK:
        lk = _KEY_LOCKS.setdefault(key, threading.Lock())
    with lk:                              # 同一工具串行（防重复拉），不同工具并行
        hit = _CACHE.get(key)
        if hit and time.time() - hit[0] < TTL:
            return hit[1]
        data = loader()
        _CACHE[key] = (time.time(), data)
        return data


def _call(tool: str, args: dict[str, Any]) -> Any:
    global _LAST_ERROR
    try:
        v = _cached(tool + "|" + repr(sorted(args.items())),
                    lambda: _client().call_tool_by_name(tool, args))
        _LAST_ERROR = None
        return v
    except Exception as e:  # noqa: BLE001 - 兜底，页面不能白屏
        _LAST_ERROR = f"{type(e).__name__}: {e}"
        raise


def _rows(v: Any, *keys: str) -> list[dict[str, Any]]:
    if isinstance(v, list):
        return [x for x in v if isinstance(x, dict)]
    if isinstance(v, dict):
        for k in keys:
            if isinstance(v.get(k), list):
                return [x for x in v[k] if isinstance(x, dict)]
    return []


def _dt(s: Any) -> str:
    """2026-11-24T03:04:08 → 2026-11-24 03:04（原型的更新时间口径）。"""
    t = str(s or "").strip()
    if not t:
        return ""
    return t.replace("T", " ")[:16]


def _days(s: Any) -> int:
    t = str(s or "").strip()
    if not t:
        return 0
    try:
        d = datetime.fromisoformat(t.replace("Z", "").split(".")[0])
        return max(0, (datetime.now() - d).days)
    except ValueError:
        return 0


def _stage(v: Any) -> str:
    k = str(v or "").strip()
    if k in STAGE_ORDER:
        return k
    return PHASE_CN.get(k, "初步沟通")


def _addr(loc: Any) -> str:
    if isinstance(loc, dict):
        return str(loc.get("projectAddress") or "")
    if isinstance(loc, str) and loc.startswith("{"):
        import json
        try:
            return str(json.loads(loc).get("projectAddress") or "")
        except (ValueError, TypeError):
            return ""
    return ""


def _err(e: Exception, **empty: Any) -> dict[str, Any]:
    return {"mcp_error": f"{type(e).__name__}: {e}", **empty}


# ---------------------------------------------------------------- 商机列表
def projects_payload(role: str) -> dict[str, Any]:
    try:
        raw = _call("board_opportunity_project_info", {"language": BOARD_LANGUAGE})
        rows = _rows(raw, "data", "list")[:MAX_PROJECTS]
    except Exception as e:  # noqa: BLE001
        return _err(e, projects=[], kpis={}, mcp={})

    items: list[dict[str, Any]] = []
    for x in rows:
        cts = x.get("currentTasks") or []
        cur = cts[0] if cts and isinstance(cts[0], dict) else {}
        owners = cur.get("ownerNames") or []
        stg = _stage(x.get("phaseName"))
        items.append({
            "id": str(x.get("projectId") or ""),
            "name": x.get("name") or "—",
            "customer": x.get("customerName") or "—",
            "code": x.get("code") or "",
            "capacity": "",                      # 真实侧无此字段 → 留空（产品已确认）
            "irr": "",                          # 真实侧无此字段 → 留空
            "progress": 0,                      # 真实侧无 SOP 节点进度 → 0
            "stage": stg,
            "stage_idx": STAGE_ORDER.index(stg) if stg in STAGE_ORDER else 1,
            "current_task": cur.get("name") or "—",
            "current_owner": "、".join(str(o) for o in owners) if owners else str(x.get("ownerId") or "—"),
            "status": STATUS_CN.get(str(x.get("status") or ""), "进行中"),
            "updated": _dt(x.get("updateTime")),
            "created_at": _dt(x.get("createTime")),
            "address": _addr(x.get("location")),
            "region": str(x.get("areaName") or ""),
            # 真实侧无 bizMode 时留空，前端 remote 模式显示「—」，不套演示默认「自开发」
            "biz": BIZ_CN.get(str(x.get("bizMode") or ""), str(x.get("bizMode") or "")),
            "solution": SOL_CN.get(str(x.get("solutionType") or ""), ""),
            "waiting_me": False, "done": False, "live": False, "as_lead": None,
            "summary": "", "related": [], "source": "", "task_days": 0,
        })
    kpis = {
        "total": len(items),
        "waiting_me": 0,
        "others": sum(1 for i in items if i["status"] != "已完成"),
        "done": sum(1 for i in items if i["status"] == "已完成"),
    }
    return {"projects": items, "kpis": kpis,
            "mcp": {"tool": "board_opportunity_project_info", "count": len(items),
                    "total_available": len(rows), "role": role}}


# ---------------------------------------------------------------- 线索列表
def _lead_detail(lid: str) -> dict[str, Any]:
    """crm_leads_page 的 contacts 实测 13/13 为空，联系人只在 crm_leads_get 里。
    详情与列表字段集相同（多 contacts），失败降级为空 dict，不影响整表。"""
    try:
        v = _call("crm_leads_get", {"id": str(lid)})
    except Exception:  # noqa: BLE001
        return {}
    node = v.get("data") if isinstance(v, dict) and isinstance(v.get("data"), dict) else v
    return node if isinstance(node, dict) else {}


def _with_lead_contacts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """并行补详情。13 条串行约 5s，4 并发约 1s；结果进 TTL 缓存，只慢第一次。"""
    ids = [str(x.get("id") or "") for x in rows]
    if not ids:
        return rows
    workers = min(4, len(ids))
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        details = list(ex.map(lambda i: _lead_detail(i) if i else {}, ids))
    merged_rows: list[dict[str, Any]] = []
    for base, det in zip(rows, details):
        merged = dict(base)
        for k, v in (det or {}).items():
            if v not in (None, "", [], {}):     # 详情优先填，但不拿空值覆盖列表已有值
                merged[k] = v
        merged_rows.append(merged)
    return merged_rows


def leads_payload() -> dict[str, Any]:
    try:
        raw = _call("crm_leads_page", {"pageNo": 1, "pageSize": 50})
        rows = _rows(raw, "list", "data")
    except Exception as e:  # noqa: BLE001
        return _err(e, leads=[], mcp={})

    rows = _with_lead_contacts(rows)

    out: list[dict[str, Any]] = []
    for x in rows:
        cs = x.get("contacts") or []
        c = next((i for i in cs if isinstance(i, dict)), {})
        idle = _days(x.get("updateTime"))
        alert = "首次跟进超期" if idle >= 30 else ("14天待处置" if idle >= 14 else "正常")
        # 研发的 crm_leads_page / crm_leads_get 都**不返回 leadsName（线索名称）**，也不返回
        # LD 开头的线索编码（只有数字 id）。code 留空不臆造；name 退到 demand（核心需求）
        # 并打 name_src 标记，前端据此在 title 里说明「暂显示核心需求」。
        name = x.get("leadsName") or x.get("demand") or ""
        name_src = "leadsName" if x.get("leadsName") else ("demand" if x.get("demand") else "")
        # code 必须非空：前端拿它做行 key（勾选 / 更多操作 / 详情跳转）。真实没有 LD 编码时
        # 用数字 id 兜底保唯一，另给 code_src 标记，前端编码列据此显示「—」而不是冒充编码。
        lid = str(x.get("id") or "")
        real_code = str(x.get("code") or x.get("leadsCode") or "")
        out.append({
            "code": real_code or lid,
            "code_src": "leadsCode" if real_code else "id",
            "name": name or ("线索 " + str(x.get("id") or "")),
            "name_src": name_src,
            "company": x.get("companyName") or "",
            "contact": c.get("contactName") or "",
            "tel": c.get("phone") or c.get("mobile") or "",
            "telOn": False,
            "region": x.get("regionName") or x.get("countryName") or "",
            "source": x.get("sourceChannelName") or "",
            "status": STATUS_CN.get(str(x.get("status") or ""), str(x.get("status") or "")),
            "stage": FOLLOW_CN.get(str(x.get("followPhase") or ""), str(x.get("followPhase") or "")),
            "owner": x.get("ownerUserName") or "",
            "alert": alert,
            "last": _dt(x.get("updateTime")),
            "idle": idle,
            "next": "", "nextAt": "", "closeReason": "",   # 真实侧无 → 留空
            "biz": BIZ_CN.get(str(x.get("businessMode") or ""), str(x.get("businessMode") or "")),
            "type": STATION_CN.get(str(x.get("stationType") or ""), ""),
            "gender": "", "position": "", "email": c.get("email") or "",
            "address": x.get("leadsAddress") or "",
        })
    return {"leads": out,
            "mcp": {"tool": "crm_leads_page+crm_leads_get", "count": len(out)}}


# ---------------------------------------------------------------- 待办
def _todo_rows() -> list[dict[str, Any]]:
    raw = _call("sop_task_todo_page",
                {"ownerId": OWNER_ID, "pageNo": 1, "pageSize": PAGE_SIZE})
    return _rows(raw, "list", "data")


def _todo_item(x: dict[str, Any], role: str, label: str) -> dict[str, Any]:
    days = _days(x.get("planStartTime"))
    pid = str(x.get("projectId") or "")
    # projectName 在研发数据里大面积为空（50 条里 14 条空），而 projectId 与
    # crm_project_page / sop_project_page_4_crm 都不互通，反查不到名字。
    # 不臆造项目名，用商机编号后 6 位兜底，至少可追溯。
    pname = x.get("projectName") or ("商机 #" + pid[-6:] if pid else "—")
    return {
        "id": f"{pid or 'mcp'}:{x.get('taskId') or ''}",
        "project_id": pid,
        "project": pname,
        "customer": "",
        "task": str(x.get("taskId") or ""),
        # 保留研发返回的原始任务名（中英混排即真实数据原貌），不臆造中文翻译
        "label": x.get("taskName") or "任务",
        "stage": _stage(x.get("phaseName")),
        "owner": x.get("ownerName") or "—",
        "live": False,
        "days": days,
        "status": "处理中",      # 不映射成「待接单」，避免误触发接单/拒单按钮
        "flag": "🚨",
        "action": "去处理",
        "meta": f"已停留 {days} 天",
        "hint": "",              # AI 建议是原型能力，真实数据没有 → 留空
        "seq": int(x.get("taskNum") or 99),
        "role": role, "role_label": label,
    }


def todos_payload(role: str) -> dict[str, Any]:
    try:
        rows = _todo_rows()
    except Exception as e:  # noqa: BLE001
        return _err(e, role=role.upper(), count=0, todos=[], empty_hint="", mcp={})
    todos = [_todo_item(x, role, "CRM 真实待办") for x in rows]
    todos.sort(key=lambda t: (t["seq"], -t["days"]))
    return {"role": role.upper(), "count": len(todos), "todos": todos,
            "empty_hint": "当前没有流转到你手上的节点 · 流程到达时会自动出现在这里",
            "mcp": {"tool": "sop_task_todo_page", "count": len(todos), "owner_id": OWNER_ID}}


def todos_all_payload(role: str = "ism") -> dict[str, Any]:
    try:
        rows = _todo_rows()
    except Exception as e:  # noqa: BLE001
        return _err(e, count=0, roles=[], todos=[], mcp={})
    todos = [_todo_item(x, role, "CRM 真实待办") for x in rows]
    todos.sort(key=lambda t: (t["seq"], -t["days"]))
    return {"count": len(todos),
            "roles": [{"key": role, "label": "CRM 真实待办", "count": len(todos)}],
            "todos": todos,
            "mcp": {"tool": "sop_task_todo_page", "count": len(todos), "owner_id": OWNER_ID}}


# ---------------------------------------------------------------- 任务详情（真实表单）
# 2026-11-24：sop_task_detail 实测返回完整表单结构 —— fieldRules（字段定义：
# 类型/必填/枚举）、fieldValues（已填值）、owners、计划·预测·实际时间、
# formVersion、availableActions、attachments、preconditions 等。研发静态报告里
# 「缺 3 类结构」是旧结论，已被实测推翻。这里整理成前端可直接渲染的结构。
# 只读：本层绝不调 sop_task_edit / sop_task_submit / finish 等写工具。

# fieldName 是 {{$t.xxx}} 国际化占位，这里只做「已知字段」的中文对照；
# 字典外的字段保留研发原始 key，不臆造翻译。
FIELD_CN = {
    "businessModel": "业务模式", "projectType": "项目类型", "roofType": "屋顶类型",
    "constructionMaterial": "屋面材料", "area": "面积", "Roof_rebuilding": "屋顶翻新",
    "Asbestos_removal": "石棉清除", "landProperty": "土地性质", "landAreaCRM": "土地面积",
    "Site_ownership_type": "场地权属类型", "customer_sexistingsystem": "客户现有系统",
    "installedPower": "装机容量", "installTime": "安装时间", "panelBrand": "组件品牌",
    "inverterBrand": "逆变器品牌", "Customer_interest": "客户意向度",
    "Customer_Needs": "客户需求", "electricityBill": "电费账单",
    "Annual_electricity_consumption": "年用电量", "Annual_electricity_cost": "年电费",
    "floorPlan": "平面图", "Layout_Area_Screenshot": "布局 / 面积截图",
    "projectNameAll": "项目名称", "expectIncome": "预期收益", "capacity": "容量",
    "coopMode": "合作模式", "solutionType": "解决方案类型", "description": "项目描述",
}
FIELD_TYPE = {
    "DictSelect": "select", "ThousandInputNumber": "number",
    "UploadFile": "upload", "datePicker": "date", "input": "text",
}


def _field_label(rule: dict[str, Any]) -> str:
    fid = str(rule.get("fieldId") or "")
    fn = str(rule.get("fieldName") or "")
    m = re.search(r"\$t\.([A-Za-z0-9_]+)", fn)
    key = m.group(1) if m else fid
    return FIELD_CN.get(fid) or FIELD_CN.get(key) or (key or fid or "字段")


def _field_value(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        import json
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def _opt_text(opts: list[dict[str, Any]], val: str) -> str:
    """DictSelect 的值是 code，映射成可读 name；多选按逗号拆。"""
    if not val:
        return ""
    parts = [x.strip() for x in val.split(",") if x.strip()]
    names = []
    for x in parts:
        hit = next((str(o.get("name")) for o in opts if str(o.get("code")) == x), None)
        names.append(hit or x)
    return "、".join(names)


def task_payload(task_id: str) -> dict[str, Any]:
    """单条真实任务的完整表单视图。失败返回 mcp_error，前端显示错误态并引导回落。"""
    try:
        d = _call("sop_task_detail", {"taskId": task_id})
    except Exception as e:  # noqa: BLE001
        return _err(e, task={}, fields=[], actions=[], attachments=[], stats={}, mcp={})
    if not isinstance(d, dict):
        return _err(RuntimeError("任务详情返回结构异常"), task={}, fields=[],
                    actions=[], attachments=[], stats={}, mcp={})
    if d.get("mcp_error"):
        return {"mcp_error": d["mcp_error"], "task": {}, "fields": [],
                "actions": [], "attachments": [], "stats": {}, "mcp": {}}

    # 已填值按 fieldId 建索引（明细行 plotId/detailRowId 实测均为空，先按主字段）
    vals: dict[str, str] = {}
    for fv in (d.get("fieldValues") or []):
        if isinstance(fv, dict) and fv.get("fieldId"):
            vals[str(fv["fieldId"])] = _field_value(fv.get("fieldValue"))

    fields: list[dict[str, Any]] = []
    for r in (d.get("fieldRules") or []):
        if not isinstance(r, dict):
            continue
        fid = str(r.get("fieldId") or "")
        opts = [{"code": str(o.get("code")), "name": str(o.get("name"))}
                for o in (r.get("enumOptions") or []) if isinstance(o, dict)]
        ftype = FIELD_TYPE.get(str(r.get("fieldType") or ""), "text")
        raw = vals.get(fid, "")
        # 空值判定：null / "" / [] / {} 都算没填
        filled = bool(raw) and raw not in ("null", "[]", "{}", "None")
        fields.append({
            "id": fid,
            "label": _field_label(r),
            "type": ftype,
            "typeRaw": str(r.get("fieldType") or ""),
            "required": bool(r.get("required")),
            "unit": str(r.get("unit") or ""),
            "group": str(r.get("fieldGroup") or ""),
            "options": opts,
            "value": raw,
            "valueText": _opt_text(opts, raw) if ftype == "select" else raw,
            "filled": filled,
        })

    owners = d.get("owners") or []
    collabs = d.get("collaborators") or []
    def _names(arr: list[Any]) -> str:
        return "、".join(str(x.get("userName") or x.get("userId") or "")
                        for x in arr if isinstance(x, dict)) or "—"

    task = {
        "taskId": str(d.get("taskId") or task_id),
        "taskNum": d.get("taskNum"),
        "taskName": str(d.get("taskName") or "任务"),
        "projectId": str(d.get("projectId") or ""),
        "phaseName": str(d.get("phaseName") or ""),
        "phaseCn": _stage(d.get("phaseName")),
        "taskStatus": str(d.get("taskStatus") or ""),
        "statusCn": STATUS_CN.get(str(d.get("taskStatus") or ""), str(d.get("taskStatus") or "")),
        "formVersion": d.get("formVersion"),
        "owners": _names(owners),
        "collaborators": _names(collabs),
        "planStart": _dt(d.get("planStartTime")),
        "planFinish": _dt(d.get("planFinishTime")),
        "forecastStart": _dt(d.get("forecastStartTime")),
        "forecastFinish": _dt(d.get("forecastFinishTime")),
        "actualStart": _dt(d.get("actualStartTime")),
        "actualFinish": _dt(d.get("actualFinishTime")),
    }
    actions = [{"code": str(a.get("code")), "name": str(a.get("name"))}
               for a in (d.get("availableActions") or []) if isinstance(a, dict)]
    atts = [a for a in (d.get("attachments") or []) if isinstance(a, dict)]
    stats = {
        "total": len(fields),
        "filled": sum(1 for f in fields if f["filled"]),
        "required": sum(1 for f in fields if f["required"]),
        "requiredFilled": sum(1 for f in fields if f["required"] and f["filled"]),
        "preconditions": len(d.get("preconditions") or []),
        "backTargets": len(d.get("backTargetTasks") or []),
        "manualTriggers": len(d.get("manualTriggerTasks") or []),
    }
    return {
        "task": task, "fields": fields, "actions": actions, "attachments": atts,
        "stats": stats,
        # AI 预填 / AI 判断 / Chat 是原型能力，真实 MCP 暂未提供 → 明确留白，不臆造
        "ai": {
            "enabled": False,
            "note": "AI 预填 / AI 判断 / Chat 属原型能力，研发 MCP 暂未提供，本页不填充",
        },
        "mcp": {"tool": "sop_task_detail", "taskId": task_id,
                "rules": len(fields), "values": len(vals)},
    }


# ---------------------------------------------------------------- 状态
def status() -> dict[str, Any]:
    """给前端角标 / 排障用；URL 与 token 一律不回显。

    刻意不在这里跑 tools/list —— 那是额外一次内网往返，页面加载不该等它。
    """
    url = os.environ.get("SUNFLOW_MCP_SERVER_URL", "")
    return {
        "enabled": enabled(),
        "source": "remote" if enabled() else "local",
        "server": url.rsplit("/", 1)[-1] if url else "",
        "configured": bool(url),
        "ttl": TTL,
        "owner_id": OWNER_ID,
        "cache": {k: {"age_s": round(time.time() - t, 1), "rows": len(v) if isinstance(v, (list, dict)) else 0}
                  for k, (t, v) in _CACHE.items()},
        "last_error": _LAST_ERROR,
    }


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()
