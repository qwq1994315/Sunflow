"""REST API 数据源：直连研发 admin-api，替代原 MCP JSON-RPC 通道。

2026-11-24 用户要求「MCP 接口全部停一下，改成 API 接口」，研发提供三个 REST 端点：

    线索列表  POST /admin-api/crm/common-leads/v2/page   body {pageNo, pageSize}
    商机列表  POST /admin-api/sop/project/page          body {pageNo, pageSize,
                                                            fuzzyParam, sortingFields,
                                                            type, ownerId}
    待办列表  GET  /admin-api/workbench/tasks?pageNo=&pageSize=

商机列表**必须**带 `type`（2026-11-24 用户指正）：研发商机管理列表口径是
`type:"crm"`；不传时同一租户会把 rtb / greenfield / joint / project 全混进来
（ownerId=104 实测 273 条），带 `type:"crm"` 才是 127 条，与研发系统看到的一致。

认证：请求头 `Authorization: <token>`，**裸 token，不带 Bearer 前缀**（研发 Postman 同款）。

与 MCP 的差异（实测）：
  - REST 字段比 MCP 全：线索有 leadsNum / leadsName / contactName / phone /
    followWarn / daysSinceLastFollow；商机有 capacity / taskQty / taskCompleteQty /
    areaName / location。MCP 缺的列在这里都有真值。
  - 任务详情**没有** REST 版（workbench/tasks/{id} 等 12 个候选路径均 404）。
    task_payload() 因此降级为「列表行 + 空字段 + 明确说明」，不臆造表单结构。

本模块只读：不调用任何写接口。
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Callable

# ---------------------------------------------------------------- 配置
DEFAULT_BASE = "http://10.0.54.253:30023"
TTL = float(os.environ.get("SUNFLOW_API_TTL", "120"))
# 商机列表默认**不带 ownerId**：研发接口不传时返回租户全量（实测 2465 条），
# 与研发「商机管理」列表一致；需要只看自己的商机时再把本环境变量设成 ownerId。
OWNER_ID = (os.environ.get("SUNFLOW_API_OWNER_ID") or "").strip()
PAGE_SIZE = int(os.environ.get("SUNFLOW_API_PAGE_SIZE", "100"))   # 研发上限 100
# 商机列表类型口径：研发「商机管理」列表固定传 crm；留空则不传（会混入 rtb/greenfield）
PROJECT_TYPE = (os.environ.get("SUNFLOW_API_PROJECT_TYPE", "crm") or "").strip()
MAX_PAGES = int(os.environ.get("SUNFLOW_API_MAX_PAGES", "30"))
TIMEOUT = float(os.environ.get("SUNFLOW_API_TIMEOUT", "40"))

_CACHE: dict[str, tuple[float, Any]] = {}
_LOCK = threading.RLock()
_KEY_LOCKS: dict[str, threading.Lock] = {}
_LAST_ERROR: str | None = None

STAGE_ORDER = ("前置", "初步沟通", "测算与报价", "踏勘和尽调", "综合评估", "意向合同签署", "签约完成")

# 研发 phaseName 中英混排（同一租户里两种语言并存），统一对齐到原型 7 个阶段。
# 未列出的名称落到「初步沟通」，并在 stage_raw 里保留原文，前端可悬停看真值。
PHASE_CN = {
    # —— 英文 ——
    "Initial Discussion": "初步沟通",
    "Potential": "初步沟通",
    "Opportunity": "初步沟通",
    "I STEP": "初步沟通",
    "BT": "初步沟通",
    "Lead": "前置",
    "Reserve stage": "前置",
    "Preliminary research stage": "踏勘和尽调",
    "Pre-DD stage": "踏勘和尽调",
    "Site Survey & Due Diligence": "踏勘和尽调",
    "Site Survey": "踏勘和尽调",
    "Project Calculations and Quotation": "测算与报价",
    "Acquisti Fornitori Preventivazione": "测算与报价",
    "Comprehensive Assessment": "综合评估",
    "Project acquisition": "综合评估",
    "Project approval": "综合评估",
    "Contract Signing Completed": "签约完成",
    "Project handover": "签约完成",
    # —— 中文 ——
    "初步沟通": "初步沟通",
    "初步核实": "初步沟通",
    "方案协商": "初步沟通",
    "转移开发": "初步沟通",
    "测算与报价": "测算与报价",
    "踏勘": "踏勘和尽调",
    "踏勘和尽调": "踏勘和尽调",
    "电网接入（GRID）": "踏勘和尽调",
    "综合评估": "综合评估",
    "意向合同签署": "意向合同签署",
    "协议签约": "意向合同签署",
    "签约完成": "签约完成",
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
# 研发 solutionType 实测是缩写（GAPES / GPESC / GPV），按前缀归一
SOL_PREFIX = (
    ("GAPES", "工商业储能电站"), ("GPESC", "工商业光伏储能"),
    ("GPV", "工商业光伏电站"), ("GES", "工商业储能电站"),
)
STATION_CN = {"epc-rooftop": "屋顶", "epc-carport": "车棚", "epc-ground-mounted": "地面"}
FOLLOW_CN = {"not_contacted": "未联系", "contacted": "已联系", "following": "待再次联系"}
# followWarn：normal 正常 / a1 首次跟进超期 / f14 14 天未处置
WARN_CN = {"normal": "正常", "a1": "首次跟进超期", "f14": "14天待处置"}


# ---------------------------------------------------------------- 基础工具
def enabled() -> bool:
    kind = (os.environ.get("SUNFLOW_DATA_SOURCE")
            or os.environ.get("SUNFLOW_MCP_SOURCE") or "").strip().lower()
    return kind in ("api", "remote", "crm")


def base_url() -> str:
    return (os.environ.get("SUNFLOW_API_BASE") or DEFAULT_BASE).rstrip("/")


def _token() -> str:
    tok = (os.environ.get("SUNFLOW_API_TOKEN")
           or os.environ.get("SUNFLOW_MCP_TOKEN") or "").strip()
    # 兼容用户误贴 "Bearer xxx"
    if tok.lower().startswith("bearer "):
        tok = tok[7:].strip()
    return tok


def _http(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """裸 token 认证；code != 0 视作失败并抛错，交由上层兜底。"""
    global _LAST_ERROR
    url = base_url() + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    tok = _token()
    if tok:
        req.add_header("Authorization", tok)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            raw = r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:200]
        _LAST_ERROR = f"HTTP {e.code} {path} {detail}"
        raise RuntimeError(_LAST_ERROR) from None
    except Exception as e:  # noqa: BLE001
        _LAST_ERROR = f"{type(e).__name__} {path} {e}"
        raise RuntimeError(_LAST_ERROR) from None

    try:
        payload = json.loads(raw)
    except Exception:
        _LAST_ERROR = f"非 JSON 返回 {path} {raw[:120]}"
        raise RuntimeError(_LAST_ERROR) from None
    if isinstance(payload, dict) and payload.get("code") not in (0, None):
        _LAST_ERROR = f"code={payload.get('code')} {payload.get('msg')} {path}"
        raise RuntimeError(_LAST_ERROR)
    _LAST_ERROR = None
    return payload.get("data") if isinstance(payload, dict) else payload


def _cached(key: str, loader: Callable[[], Any]) -> Any:
    now = time.time()
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and now - hit[0] < TTL:
            return hit[1]
        lock = _KEY_LOCKS.setdefault(key, threading.Lock())
    with lock:                      # 同一 key 只拉一次，不同 key 并行
        with _LOCK:
            hit = _CACHE.get(key)
            if hit and time.time() - hit[0] < TTL:
                return hit[1]
        val = loader()
        with _LOCK:
            _CACHE[key] = (time.time(), val)
        return val


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()


def _dt(ms: Any) -> str:
    try:
        v = int(ms)
    except (TypeError, ValueError):
        return ""
    if v <= 0:
        return ""
    if v > 10 ** 11:            # 毫秒
        v = v // 1000
    try:
        return datetime.fromtimestamp(v).strftime("%Y-%m-%d %H:%M")
    except Exception:  # noqa: BLE001
        return ""


def _days(ms: Any) -> int:
    try:
        v = int(ms)
    except (TypeError, ValueError):
        return 0
    if v <= 0:
        return 0
    if v > 10 ** 11:
        v = v // 1000
    try:
        return max(0, int((time.time() - v) // 86400))
    except Exception:  # noqa: BLE001
        return 0


def _stage(v: Any) -> str:
    k = str(v or "").strip()
    if not k:
        return "初步沟通"
    if k in STAGE_ORDER:
        return k
    return PHASE_CN.get(k, "初步沟通")


def _addr(loc: Any) -> str:
    if isinstance(loc, str):
        try:
            loc = json.loads(loc)
        except Exception:  # noqa: BLE001
            return loc
    if isinstance(loc, dict):
        return str(loc.get("projectAddress") or "")
    return ""


def _latlng(loc: Any) -> tuple[float | None, float | None]:
    if isinstance(loc, str):
        try:
            loc = json.loads(loc)
        except Exception:  # noqa: BLE001
            return None, None
    if not isinstance(loc, dict):
        return None, None
    try:
        return float(loc.get("latitude")), float(loc.get("longitude"))
    except (TypeError, ValueError):
        return None, None


def _region(loc: Any) -> str:
    """areaName 大面积为空（127/273），但 location 里的 adressComponents 有
    level_1（大区，如 Lazio）/ level_2（省，如 RM）。按 大区 / 省 拼，取不到再退国家。"""
    if isinstance(loc, str):
        try:
            loc = json.loads(loc)
        except Exception:  # noqa: BLE001
            return ""
    if not isinstance(loc, dict):
        return ""
    comp = loc.get("adressComponents") or loc.get("address_components") or {}
    if isinstance(comp, dict):
        l1 = str(comp.get("level_1") or "").strip()
        l2 = str(comp.get("level_2") or "").strip()
        if l1:
            return f"{l1} / {l2}" if l2 else l1
    country = ""
    if isinstance(comp, list):
        for c in comp:
            if not isinstance(c, dict):
                continue
            types = c.get("types") or []
            if "administrative_area_level_1" in types:
                country = str(c.get("long_name") or "")
                break
    return country


def _solution_one(v: Any) -> str:
    s = str(v or "").strip()
    if not s:
        return ""
    if s in SOL_CN:
        return SOL_CN[s]
    up = s.upper()
    for pre, name in SOL_PREFIX:
        if up.startswith(pre):
            return name
    return s


def _solution(v: Any) -> str:
    """solutionType 在 REST 里有三种形态：'pv_plant' / '["storage_plant"]' / 数组。

    不解析就会把 `["storage_plant"]` 原样怼到表格里（2026-11-24 实测踩到）。
    """
    if isinstance(v, (list, tuple)):
        raw = list(v)
    else:
        s = str(v or "").strip()
        if not s:
            return ""
        raw = None
        if s.startswith("[") or s.startswith(","):
            try:
                arr = json.loads(s)
                raw = arr if isinstance(arr, list) else None
            except Exception:  # noqa: BLE001
                raw = None
        if raw is None:
            raw = s.split(",")
    parts = [_solution_one(x) for x in raw]
    return "、".join(dict.fromkeys(p for p in parts if p))


def _capacity_mw(v: Any) -> str:
    """研发 capacity 单位是 kW（8512123 → 8512.123mw）。转 MW，保留 1 位小数。"""
    try:
        kw = float(v)
    except (TypeError, ValueError):
        return ""
    if kw <= 0:
        return ""
    mw = kw / 1000.0
    if mw >= 100:
        return f"{mw:,.0f} MW"
    return f"{mw:,.1f} MW"


def _err(e: Exception, **empty: Any) -> dict[str, Any]:
    return {"mcp_error": str(e), "source": "api", **empty}


# ---------------------------------------------------------------- 商机列表
def _project_body(page_no: int) -> dict[str, Any]:
    """研发商机管理列表的完整入参（缺 fuzzyParam / sortingFields / type 会串数据）。"""
    body: dict[str, Any] = {
        "pageNo": page_no,
        "pageSize": PAGE_SIZE,
        "fuzzyParam": "",
        "sortingFields": [],
    }
    if PROJECT_TYPE:
        body["type"] = PROJECT_TYPE
    if OWNER_ID:
        body["ownerId"] = int(OWNER_ID)
    return body


def _project_page(page_no: int) -> tuple[list[dict[str, Any]], int]:
    data = _http("POST", "/admin-api/sop/project/page", _project_body(page_no))
    if not isinstance(data, dict):
        return [], 0
    return list(data.get("list") or []), int(data.get("total") or 0)


def _project_rows() -> tuple[list[dict[str, Any]], int]:
    first, total = _project_page(1)
    rows = list(first)
    pages = min(MAX_PAGES, max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE))
    if pages > 1:
        with ThreadPoolExecutor(max_workers=4) as ex:
            for chunk in ex.map(_project_page, range(2, pages + 1)):
                rows += chunk[0]
    return rows, total


def projects_payload(role: str) -> dict[str, Any]:
    try:
        rows, total = _cached("projects", _project_rows)
    except Exception as e:  # noqa: BLE001
        return _err(e, projects=[], kpis={}, mcp={})

    items: list[dict[str, Any]] = []
    for x in rows:
        stg = _stage(x.get("phaseName"))
        tq = x.get("taskQty")
        tc = x.get("taskCompleteQty")
        try:
            prog = int(round(int(tc) * 100 / int(tq))) if int(tq or 0) > 0 else None
        except (TypeError, ValueError):
            prog = None
        owner = x.get("adminUserRespVO") or {}
        oname = ""
        if isinstance(owner, dict):
            oname = (str(owner.get("firstName") or "") + " " + str(owner.get("lastName") or "")).strip()
        lat, lng = _latlng(x.get("location"))
        items.append({
            "id": str(x.get("id") or ""),
            "name": x.get("name") or x.get("displayName") or "—",
            "customer": x.get("customerName") or "—",
            "code": x.get("code") or "",
            # REST 有真实容量与节点完成数 → 不再留空（MCP 时代只能显示「—」）
            "capacity": _capacity_mw(x.get("capacity")),
            "irr": "",                          # 研发侧仍无 IRR 字段
            "progress": prog if prog is not None else 0,
            "progress_known": prog is not None,
            "stage": stg,
            "stage_raw": str(x.get("phaseName") or ""),
            "stage_idx": STAGE_ORDER.index(stg) if stg in STAGE_ORDER else 1,
            "current_task": "—",
            "current_owner": oname or str(x.get("ownerId") or "—"),
            "status": STATUS_CN.get(str(x.get("status") or ""), "进行中"),
            "updated": _dt(x.get("updateTime")),
            "created_at": _dt(x.get("createTime")),
            "address": _addr(x.get("location")),
            "lat": lat, "lng": lng,
            "region": _region(x.get("location")) or str(x.get("areaName") or ""),
            "biz": BIZ_CN.get(str(x.get("bizMode") or ""), str(x.get("bizMode") or "")),
            "solution": _solution(x.get("solutionType")),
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
            "mcp": {"tool": "sop/project/page", "count": len(items),
                    "total_available": len(rows), "total_reported": total,
                    "truncated": len(rows) < total,
                    "role": role, "ownerId": OWNER_ID,
                    "type": PROJECT_TYPE or "(all)"}}


# ---------------------------------------------------------------- 线索列表
def _lead_rows() -> list[dict[str, Any]]:
    data = _http("POST", "/admin-api/crm/common-leads/v2/page",
                 {"pageNo": 1, "pageSize": PAGE_SIZE})
    if not isinstance(data, dict):
        return []
    return list(data.get("list") or [])


def leads_payload() -> dict[str, Any]:
    try:
        rows = _cached("leads", _lead_rows)
    except Exception as e:  # noqa: BLE001
        return _err(e, leads=[], mcp={})

    out: list[dict[str, Any]] = []
    for x in rows:
        num = str(x.get("leadsNum") or "")
        # daysSinceLastFollow 实测 11/13 为 null（只有跟过的线索才算），此时按
        # lastFollowTime 推算；连跟进记录都没有就退到 updateTime，至少不空着。
        base_ts = x.get("lastFollowTime") or x.get("updateTime")
        idle_raw = x.get("daysSinceLastFollow")
        if isinstance(idle_raw, (int, float)):
            idle = int(idle_raw)
        else:
            idle = _days(base_ts)
        warn = str(x.get("followWarn") or "")
        region = x.get("regionName") or x.get("cityName") or x.get("countryName") or ""
        out.append({
            # REST 有真正的 LD 编码与线索名称 —— 不再需要拿 id / demand 冒充
            "code": num or str(x.get("id") or ""),
            "code_src": "leadsNum" if num else "id",
            "name": x.get("leadsName") or x.get("sopProjectName") or "",
            "name_src": "leadsName" if x.get("leadsName") else "sopProjectName",
            "company": x.get("companyName") or "",
            "contact": x.get("contactName") or "",
            "tel": x.get("phone") or "",
            "email": x.get("email") or "",
            "telOn": False,
            "region": region,
            "source": x.get("sourceChannelName") or "",
            "status": STATUS_CN.get(str(x.get("status") or ""), str(x.get("status") or "")),
            "stage": FOLLOW_CN.get(str(x.get("followPhase") or ""), str(x.get("followPhase") or "")),
            "owner": x.get("ownerUserName") or "",
            "alert": WARN_CN.get(warn, warn or "正常"),
            "last": _dt(base_ts),
            "idle": idle,
            "next": x.get("nextActionType") or "",
            "nextAt": _dt(x.get("nextActionAt")),
            "closeReason": x.get("noInterestReasonRemark") or "",
            "biz": BIZ_CN.get(str(x.get("businessMode") or ""), str(x.get("businessMode") or "")),
            "type": STATION_CN.get(str(x.get("stationType") or ""), ""),
            "gender": "", "position": x.get("jobTitle") or "",
            "address": x.get("leadsAddress") or "",
            "demand": x.get("demand") or "",
            "grade": x.get("leadGrade") or "",
            "project": x.get("sopProjectName") or "",
        })
    return {"leads": out, "mcp": {"tool": "crm/common-leads/v2/page", "count": len(out)}}


# ---------------------------------------------------------------- 待办
def _task_rows() -> list[dict[str, Any]]:
    first = _http("GET", "/admin-api/workbench/tasks?pageNo=1&pageSize=%d" % PAGE_SIZE)
    if not isinstance(first, dict):
        return []
    rows = list(first.get("list") or [])
    total = int(first.get("total") or 0)
    pages = min(MAX_PAGES, max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE))
    if pages > 1:
        def one(p: int) -> list[dict[str, Any]]:
            d = _http("GET", "/admin-api/workbench/tasks?pageNo=%d&pageSize=%d" % (p, PAGE_SIZE))
            return list((d or {}).get("list") or []) if isinstance(d, dict) else []

        with ThreadPoolExecutor(max_workers=4) as ex:
            for chunk in ex.map(one, range(2, pages + 1)):
                rows += chunk
    return rows


def _todo_item(x: dict[str, Any], role: str, label: str) -> dict[str, Any]:
    pid = str(x.get("projectId") or "")
    tid = str(x.get("taskInstanceId") or "")
    days = int(x.get("durationDays") or 0)
    return {
        "id": f"{pid or 'api'}:{tid}",
        "project_id": pid,
        "project": x.get("projectName") or ("商机 #" + pid[-6:] if pid else "—"),
        "customer": "",
        "task": tid,
        # 真实任务名（研发返回原貌，中英混排不翻译）
        "label": x.get("todoName") or "任务",
        "stage": "",
        "owner": "—",
        "live": False,
        "days": days,
        "status": "处理中",
        "flag": "🚨",
        "action": "去处理",
        "meta": f"已用 {days} 天",
        "hint": "",              # AI 建议属原型能力，真实数据没有
        "seq": 99,
        "role": role, "role_label": label,
        "source": x.get("source") or "",
        "task_status": str(x.get("taskStatus") or ""),
        "started": _dt(x.get("startTime")),
        "created": _dt(x.get("createTime")),
    }


def todos_payload(role: str) -> dict[str, Any]:
    try:
        rows = _cached("todos", _task_rows)
    except Exception as e:  # noqa: BLE001
        return _err(e, role=role.upper(), count=0, todos=[], empty_hint="", mcp={})
    todos = [_todo_item(x, role, "CRM 真实待办") for x in rows]
    todos.sort(key=lambda t: -t["days"])
    return {"role": role.upper(), "count": len(todos), "todos": todos,
            "empty_hint": "当前没有流转到你手上的节点 · 流程到达时会自动出现在这里",
            "mcp": {"tool": "workbench/tasks", "count": len(todos), "owner_id": OWNER_ID}}


def todos_all_payload(role: str = "ism") -> dict[str, Any]:
    try:
        rows = _cached("todos", _task_rows)
    except Exception as e:  # noqa: BLE001
        return _err(e, count=0, roles=[], todos=[], mcp={})
    todos = [_todo_item(x, role, "CRM 真实待办") for x in rows]
    todos.sort(key=lambda t: -t["days"])
    return {"count": len(todos),
            "roles": [{"key": role, "label": "CRM 真实待办", "count": len(todos)}],
            "todos": todos,
            "mcp": {"tool": "workbench/tasks", "count": len(todos), "owner_id": OWNER_ID}}


# ---------------------------------------------------------------- 任务详情（降级）
def task_payload(task_id: str) -> dict[str, Any]:
    """研发 REST 目前没有任务详情接口（12 个候选路径实测全 404）。

    不冒充「有表单」：从待办列表里定位这一行，回填任务上下文，字段留空并说明原因。
    这样页面能打开、能看清「这条任务是什么」，但不会伪造 fieldRules。
    """
    try:
        rows = _cached("todos", _task_rows)
    except Exception as e:  # noqa: BLE001
        return _err(e, task={}, fields=[], actions=[], attachments=[], stats={}, mcp={})

    row = next((x for x in rows if str(x.get("taskInstanceId") or "") == str(task_id)), None)
    if row is None:
        return _err(RuntimeError("待办列表中未找到该任务"), task={}, fields=[],
                    actions=[], attachments=[], stats={}, mcp={})

    pid = str(row.get("projectId") or "")
    task = {
        "taskId": str(task_id),
        "taskNum": None,
        "taskName": str(row.get("todoName") or "任务"),
        "projectId": pid,
        "projectName": str(row.get("projectName") or ("商机 #" + pid[-6:] if pid else "—")),
        "phaseName": "",
        "phaseCn": "",
        "taskStatus": str(row.get("taskStatus") or ""),
        "statusCn": "处理中" if str(row.get("taskStatus")) == "in_progress" else str(row.get("taskStatus") or ""),
        "formVersion": None,
        "owners": "—",
        "collaborators": "—",
        "planStart": "", "planFinish": "", "forecastStart": "", "forecastFinish": "",
        "actualStart": _dt(row.get("startTime")), "actualFinish": "",
        "durationDays": int(row.get("durationDays") or 0),
        "source": str(row.get("source") or ""),
    }
    return {
        "task": task,
        "fields": [],
        "actions": [],
        "attachments": [],
        "stats": {"total": 0, "filled": 0, "required": 0, "requiredFilled": 0,
                  "preconditions": 0, "backTargets": 0, "manualTriggers": 0},
        "ai": {"enabled": False,
               "note": "AI 预填 / AI 判断 / Chat 属原型能力，研发接口暂未提供，本页不填充"},
        # 前端据此显示「详情字段接口未开放」，而不是报错白屏
        "no_detail_api": True,
        "detail_note": "研发 REST 目前只提供待办列表接口，任务详情（字段定义与已填值）尚无对应端点；"
                       "本页先展示任务上下文，字段区留空。",
        "mcp": {"tool": "workbench/tasks(list row)", "taskId": str(task_id),
                "rules": 0, "values": 0},
    }


# ---------------------------------------------------------------- 状态
def status() -> dict[str, Any]:
    with _LOCK:
        cache = {k: {"age_s": round(time.time() - t, 1),
                     "rows": (len(v[0]) if isinstance(v, tuple) else len(v))
                     if isinstance(v, (list, tuple)) else 1}
                 for k, (t, v) in _CACHE.items()}
    return {
        "enabled": enabled(),
        "source": "api",
        "server": "admin-api",
        "base": base_url(),
        "configured": bool(_token()),
        "ttl": TTL,
        "owner_id": OWNER_ID,
        "project_type": PROJECT_TYPE or "(all)",
        "project_scope": "ownerId=%s & type=%s" % (OWNER_ID or "-", PROJECT_TYPE or "all"),
        "cache": cache,
        "last_error": _LAST_ERROR,
    }
