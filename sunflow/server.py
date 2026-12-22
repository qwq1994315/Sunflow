"""FastAPI 应用：把 LangGraph SOP 作为可运行的产品服务。

后端职责：
- 每次「开始旅程」创建一个会话（独立 MemorySaver + thread）
- interrupt() 的确认表单通过 HTTP 下发给前端（并行任务一次下发一个，恢复时按 id 映射）
- 前端提交 edits 后 Command(resume=...) 恢复执行，推进到下一个 interrupt 或办结
- /role/{role}：按角色拆分的产品页面（同一原型 UI，待办按角色过滤）

运行：
    python -m sunflow.server            # 默认 http://127.0.0.1:8766
    python -m sunflow.server --port 9000
    sunflow serve                       # CLI 子命令等价入口
"""
from __future__ import annotations

import argparse
import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from sunflow.agents.registry import AGENTS, task_owner_agent
from sunflow.data.form_templates import NODE_SKILL_FORMS, node_form_meta
from sunflow.data.project_forms import (
    UNITS, build_template, build_template_groups, merge_fields,
)
from sunflow.data.projects import (
    CANNED_PROJECTS, _customer_of, _site_of, complete_task, rollback_task, task_roles, waiting_for,
)
from sunflow.data.pool import claim as pool_claim, pool_of, reset as pool_reset
from sunflow.data import dispatch as dispatch_data
from sunflow.data import approvals as approval_data
from sunflow.data.records import build_records
from sunflow.data.seed import get_seed
from sunflow.data.todos import build as build_todos
from sunflow.rules import build_default_engine
from sunflow.sops import (
    NODE_LABELS, NODE_ORDER, NODE_TASKS, PRE_LABELS, PRE_NODES,
    SOP_TASKS, TASK_LABELS, TASK_NODE,
    build_opportunity_sop, build_preflow,
)
from sunflow.sops.driver import interrupt_payload, pending_interrupts, resume_command

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

ROLE_KEYS = ("ism", "sm", "iq", "sst", "sol", "pmo", "fl", "fin", "des", "pm")
ROLE_OF_KEY = {k: k.upper() for k in ROLE_KEYS}

# 试验页入口：页面 key = 角色 key + "2"（ism2 / iq2 / fl2 …）。同一个角色、同一套功能，
# 只把首页换成「集团入口版」。加新角色不用改这里 —— 统一按后缀生成。
ROLE_PAGE_ALIAS = {f"{k}2": k for k in ROLE_KEYS}

# 试验页 → 皮肤文件。目前所有集团入口版共用一个皮肤（skin-ism2.css）；
# 以后某个角色要单独调风格，只在这里加一条映射，不动其余页面。
SKIN_OF_PAGE = {p: "ism2" for p in ROLE_PAGE_ALIAS}

# 字段展示顺序：静默 → 建议 → 计算 → 手动（与规则引擎一致）
MODE_ORDER = {"silent": 0, "suggest": 1, "calc": 2, "manual": 3}

app = FastAPI(title="SunFlow AI-Native CRM", version="0.2.0")

from sunflow import security, store  # noqa: E402  （部署层，置于 app 之后避免循环导入）

security.install(app)


class UnlockIn(BaseModel):
    token: str = ""
    next: str = "/"


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    """容器健康检查 + 部署状态自检（不返回任何密钥明文）。"""
    from sunflow.llm.client import llm_config
    cfg = llm_config()
    return {
        "ok": True, "service": "sunflow", "version": "0.2.0",
        "agents": ["sop", "work"],
        "db": store.stats(),
        "llm": {"api_key_set": cfg["api_key_set"], "provider": cfg["provider"],
                "model": cfg["model"]},
        "security": {"access_token": bool(security.access_token()),
                     "rpm": security.rpm(), "daily_cap": security.daily_cap()},
    }


@app.get("/unlock")
def unlock_page():
    return security.unlock_page()


@app.post("/api/unlock")
def api_unlock(body: UnlockIn):
    return security.unlock_response(body.token, body.next)


# ---------------------------------------------------------------- 会话管理
class Session:
    """一个旅程会话：前置流 → 正式 SOP（子任务级），两段图顺序驱动。"""

    def __init__(self) -> None:
        self.id = uuid.uuid4().hex[:12]
        world, sources = get_seed()
        init: dict[str, Any] = {
            "seed": "huawei", "world": world,
            "fills": {}, "events": [], "node_status": {},
        }
        self.pre = build_preflow(checkpointer=MemorySaver())
        self.sop = build_opportunity_sop(checkpointer=MemorySaver())
        self.phase = "pre"
        self.cfg = {"configurable": {"thread_id": f"{self.id}-pre"}}
        self.state: dict[str, Any] = self.pre.invoke(init, self.cfg)

    # ---- 图驱动 ----
    def _intrs(self) -> list[Any]:
        return pending_interrupts(self.pre if self.phase == "pre" else self.sop, self.cfg)

    def _after_step(self) -> None:
        """检查当前图是否还有待确认任务；前置结束后切换到正式 SOP。"""
        if self._intrs():
            return
        if self.phase == "pre":
            # 前置办结 → 开启正式 SOP（新图 + 新 thread）
            self.phase = "sop"
            self.cfg = {"configurable": {"thread_id": f"{self.id}-sop"}}
            self.state = dict(self.state)
            self.state.setdefault("node_status", {})
            self.state = self.sop.invoke(self.state, self.cfg)

    def confirm(self, edits: dict[str, Any], task: str | None = None) -> None:
        graph = self.pre if self.phase == "pre" else self.sop
        intrs = self._intrs()
        if not intrs:
            raise HTTPException(status_code=409, detail="当前没有待确认任务")
        if task:
            # 按任务确认（并行支线各自确认，互不带过）
            match = [i for i in intrs if interrupt_payload(i).get("node") == task]
            if not match:
                waiting = [interrupt_payload(i).get("node") for i in intrs]
                raise HTTPException(status_code=409, detail=f"「{task}」当前不在等待办理（引擎等待: {waiting}）")
            self.state = graph.invoke(Command(resume={match[0].id: {"edits": edits}}), self.cfg)
        else:
            # 未指定任务：恢复全部等待（脚本/CLI 场景；并行任务同 edits 一起确认）
            self.state = graph.invoke(resume_command(intrs, {"edits": edits}), self.cfg)
        self._after_step()

    # ---- 快照（下发给前端的完整状态） ----
    def snapshot(self) -> dict[str, Any]:
        intrs = self._intrs()
        done = not intrs and self.phase == "sop"
        pend = interrupt_payload(intrs[0]) if intrs else None
        fills = self.state.get("fills", {})
        modes = {"silent": 0, "suggest": 0, "calc": 0, "manual": 0}
        verdicts = {"real": 0, "infer": 0, "none": 0}
        for f in fills.values():
            modes[f.get("mode", "manual")] += 1
            prov = f.get("provenance")
            if prov is None or prov.get("kind") == "manual":
                verdicts["none"] += 1
            else:
                verdicts[prov.get("verdict", "infer")] += 1
        # 阶段级状态（6 阶段：pending / active / done）
        ns = self.state.get("node_status", {})
        waiting_task = pend.get("node") if pend else None
        stage_status: dict[str, str] = {}
        for node in NODE_ORDER:
            tasks = NODE_TASKS.get(node, ())
            if all(ns.get(t) == "done" for t in tasks):
                stage_status[node] = "done"
            elif any(ns.get(t) == "done" for t in tasks) or (waiting_task and TASK_NODE.get(waiting_task) == node):
                stage_status[node] = "active"
            else:
                stage_status[node] = "pending"
        opp = (self.state.get("world") or {}).get("opportunity") or {}

        def fval(name: str, default: str | None = None) -> Any:
            f = fills.get(name)
            if f and f.get("value") not in (None, ""):
                return f["value"]
            return default

        return {
            "session": self.id,
            "phase": self.phase,
            "status": "done" if done else "waiting",
            "node": pend,                      # interrupt payload（确认表单，取第一个待确认任务）
            "pending_parallel": len(intrs),    # 并行待确认任务数（法务∥财务=2）
            "waiting": [interrupt_payload(i).get("node") for i in intrs],  # 全部等待中的子任务 key
            "node_status": ns,                 # 子任务 → done
            "stage_status": stage_status,      # 6 阶段 → pending/active/done
            "events": self.state.get("events", []),
            "stats": {"total": len(fills), "modes": modes, "verdicts": verdicts},
            "signed": bool(self.state.get("signed", False)),
            "opportunity": {
                "name": opp.get("name") or fval("opp_name", "-"),
                "account": opp.get("customer") or fval("customer", "-"),
                "amount": opp.get("amount", fval("intent_amount")),
                "contract_no": opp.get("contract_no") or fval("contract_no", "-"),
                "sop_template": self.state.get("sop_template") or opp.get("sop_template", "-"),
                "stage": opp.get("stage", "-"),
                "current_task": opp.get("current_task", "-"),
            },
        }


SESSIONS: dict[str, Session] = {}
CURRENT_ID: str | None = None   # 产品共享旅程：所有角色页面操作同一条商机流


def current_session() -> Session:
    """返回当前共享旅程会话（不存在则创建）。角色页面共用一条流程，才能体现接力。"""
    global CURRENT_ID
    if CURRENT_ID is None or CURRENT_ID not in SESSIONS:
        s = Session()
        SESSIONS[s.id] = s
        CURRENT_ID = s.id
    return SESSIONS[CURRENT_ID]


def _sess(sid: str) -> Session:
    s = SESSIONS.get(sid)
    if s is None:
        raise HTTPException(status_code=404, detail=f"会话不存在或已过期: {sid}")
    return s


# ---------------------------------------------------------------- API
class ConfirmBody(BaseModel):
    edits: dict[str, Any] = {}
    task: str | None = None   # 指定子任务 key 则只确认该任务（并行支线各自确认）


@app.get("/api/meta")
def api_meta() -> dict[str, Any]:
    return {
        "pre_nodes": list(PRE_NODES),
        "sop_nodes": list(NODE_ORDER),
        "node_labels": {**{k: NODE_LABELS[k] for k in NODE_ORDER}, **PRE_LABELS},
        "tasks": [
            {
                "key": t.key, "label": t.label, "node": t.node,
                "node_label": NODE_LABELS.get(t.node, t.node),
                "owner_role": t.owner_role, "auto": t.auto,
            }
            for t in SOP_TASKS
        ],
        "roles": [
            {
                "key": k, "role": ROLE_OF_KEY[k],
                "display_name": a.display_name, "description": a.description,
                "tools": list(a.tools), "owns_tasks": list(a.owns_tasks),
                "can_approve": bool(getattr(a, "can_approve", False)),
            }
            for k in ROLE_KEYS for a in [AGENTS[ROLE_OF_KEY[k]]]
        ],
        "agents": [  # 兼容旧字段
            {
                "role": a.role.value, "display_name": a.display_name,
                "description": a.description, "tools": list(a.tools),
                "owns_tasks": list(a.owns_tasks),
                "can_approve": bool(getattr(a, "can_approve", False)),
            }
            for a in AGENTS.values()
        ],
    }


@app.get("/api/sources")
def api_sources() -> dict[str, Any]:
    _, lib = get_seed()
    return {"sources": [s.to_dict() for s in lib.all()]}


@app.get("/api/rules")
def api_rules() -> dict[str, Any]:
    eng = build_default_engine()
    keys = [*PRE_NODES, *[t.key for t in SOP_TASKS]]
    return {"rules": {t: eng.describe(t) for t in keys}}


@app.post("/api/start")
def api_start() -> dict[str, Any]:
    s = Session()
    SESSIONS[s.id] = s
    return s.snapshot()


@app.get("/api/current")
def api_current() -> dict[str, Any]:
    """产品入口用的共享旅程：所有角色页面读写同一条商机流。"""
    return current_session().snapshot()


@app.post("/api/reset")
def api_reset() -> dict[str, Any]:
    """重置共享旅程（重新开始一条华威科技流程）。"""
    global CURRENT_ID
    if CURRENT_ID and CURRENT_ID in SESSIONS:
        del SESSIONS[CURRENT_ID]
    CURRENT_ID = None
    return current_session().snapshot()


# ---------------------------------------------------------------- 项目查看（角色冷启动看板）
def _live_project(s: Session, role: str) -> dict[str, Any]:
    """把当前共享旅程实时构建为「项目」：最新进展 + 已走过所有节点的所有信息。"""
    snap = s.snapshot()
    ns = snap["node_status"]
    waiting = snap["waiting"]
    events = s.state.get("events", [])
    fills = dict(s.state.get("fills", {}))
    # 当前等待中的任务：字段还在 interrupt payload 里（确认后才写回 state.fills），
    # 项目详情要把「这个节点现在长什么样」也展示出来，所以先合进来。
    pend = snap.get("node") or {}
    for f in pend.get("fields") or []:
        fills.setdefault(f.get("field"), f)
    opp = snap["opportunity"]

    # live 项目也要按「业务表单」展示：模板做骨架，引擎实时值盖上去
    def _fv(field: str, default: Any = None) -> Any:
        v = (fills.get(field) or {}).get("value")
        return v if v not in (None, "", []) else default

    customer_guess = opp.get("account") if opp.get("account") not in (None, "", "-") else "华威科技"
    prof = {
        "customer": customer_guess,
        "station": _fv("solution_type") or opp.get("solution_type") or "车棚",
        "area": _fv("area") or 1112,
        "usage": _fv("annual_usage") or 1_420_000,
        "capacity": _fv("capacity") or 245,
        "ppa": _fv("ppa_price") or 0.11,
        "irradiance": _fv("irradiance") or 1248,
        "period": "2026-10",
        "address": opp.get("address") or _fv("project_address") or "Via Torino 21, 20123 Milano, Italy",
        "region": "意大利 · Milano",
        "contact": (snap.get("world", {}).get("lead", {}).get("contact") or {}).get("name") or "L. Ferrari",
        "existing_capacity": 222,
    }

    def task_item(key: str, label: str, stage: str) -> dict[str, Any]:
        owner = task_owner_agent(key)
        status = "done" if ns.get(key) == "done" else ("active" if key in waiting else "pending")
        note = ""
        for e in events:  # 取该任务最近一次办结/自动事件文本
            if e.get("task") == key and e.get("type") in ("node_confirmed", "task_auto"):
                note = e.get("text", "")
        # 该节点的全部字段（不做「有值才显示」的过滤）：值 + 单位 + 预填模式 + 完整溯源 + 规则归属
        node_fills = [f for f in fills.values() if f.get("node") == key]
        node_fills.sort(key=lambda f: (MODE_ORDER.get(f.get("mode"), 9), f.get("label") or ""))
        fields = [
            {
                "field": f.get("field"),
                "label": f.get("label", f.get("field")),
                "type": f.get("type"),
                "required": f.get("required", True),
                "value": f.get("value"),
                "unit": UNITS.get(f.get("field"), ""),
                "mode": f.get("mode"),
                "note": f.get("note", ""),
                "provenance": f.get("provenance"),
                "rule_id": f.get("rule_id", ""),
                "rule_name": f.get("rule_name", "") or "人工录入",
            }
            for f in node_fills
        ]
        preview = status == "pending"
        if preview:
            flds, grps = build_template(key), build_template_groups(key)
        else:
            flds, grps = merge_fields(prof, key, fields)
        return {"key": key, "stage": stage, "label": label, "owner": owner.brief(),
                "status": status, "note": note,
                # 未流转到的节点只有表单模板（无值、无来源）：负责人还没填，不能凭空给数
                "fields": flds,
                "groups": grps,
                # 节点自带 AI 技能卡（S12）：只在节点已流转到人手上时才挂
                "skill": (NODE_SKILL_FORMS[key](prof)
                          if (key in NODE_SKILL_FORMS and not preview) else None),
                "form": (node_form_meta(key, prof) or None) if not preview else None,
                "preview": preview}

    timeline = [task_item(k, PRE_LABELS[k], "前置") for k in PRE_NODES]
    for t in SOP_TASKS:
        stage_idx = NODE_ORDER.index(t.node)
        timeline.append(task_item(t.key, t.label, f"{stage_idx + 1:02d} {NODE_LABELS[t.node]}"))

    stage_status = snap["stage_status"]
    if snap["phase"] == "pre":  # 前置（录入线索/转商机）不占 SOP 阶段编号
        stage_label, cur_idx = "前置 · 线索流转", 0
    else:
        cur_idx = next((i for i, n in enumerate(NODE_ORDER) if stage_status.get(n) != "done"), len(NODE_ORDER) - 1)
        stage_label = NODE_LABELS[NODE_ORDER[cur_idx]]
    done_all = all(stage_status.get(n) == "done" for n in NODE_ORDER)
    last_note = events[-1]["text"] if events else "旅程刚开启"
    owners = {task_owner_agent(k).brief() for k in waiting}
    name = opp["name"] if opp["name"] not in (None, "", "-") else "华威科技 · 车棚光伏意向项目（线索阶段）"
    customer = opp["account"] if opp["account"] not in (None, "", "-") else "华威科技"
    # 跟进记录：字段溯源点开就落到这里的一条（live 的日期取自事件流水，不另造时间线）
    rec_seed = {
        "id": "live", "customer": customer, "amount": opp.get("amount"),
        "capacity": f'{fills["capacity"]["value"]} kWp' if fills.get("capacity") else "-",
        "_profile": {**prof, "customer": customer, "channel": prof.get("channel") or "展会"},
        "_notes": {e.get("task", f"e{i}"): e.get("text", "") for i, e in enumerate(events)},
    }
    recs = build_records(rec_seed)
    cap_no = fills.get("capacity", {}).get("value")
    # 线索侧口径：旅程还在前置（录入线索 / 转商机）时，这条在业务上属于「线索管理」，
    # 不是项目，项目列表里不该出现。线索行字段由后端给一份，前端不另存一遍；
    # 一旦转成商机，as_lead 变 None，它自动从线索表消失、出现在项目列表里。
    as_lead = None
    if snap["phase"] == "pre":
        as_lead = {
            "code": "LD202610260001",
            "name": name.replace("（线索阶段）", ""),
            "company": customer,
            "contact": prof.get("contact") or "",
            "tel": "",
            "region": "伦巴第大区",
            "source": "销售自拓",
            "status": "已分配",
            "stage": "未联系",
            "owner": "chengyanyun",
            "alert": "正常",
            "last": "2026-11-16 17:20:00",
            "idle": 1,
            "next": "补全线索并转商机",
            "nextAt": "今天 10:00",
            "type": "车棚",
            "address": prof.get("address") or "",
        }
    proj = {
        "id": "live", "live": True,
        "name": name, "customer": customer,
        "as_lead": as_lead,
        "capacity": (f'{fills["capacity"]["value"]} kWp' if fills.get("capacity") else "-"),
        "amount": (f'€{opp["amount"]:,}' if isinstance(opp.get("amount"), (int, float)) else "-"),
        "region": "意大利 · Milano",
        "stage_idx": cur_idx, "stage": stage_label,
        "current_task": " ∥ ".join(TASK_LABELS.get(k) or PRE_LABELS.get(k, k) for k in waiting) if waiting else "全流程办结",
        "current_owner": " ∥ ".join(sorted(owners)) if owners else "-",
        "related": "你录入的线索 · 你转的商机（引擎实时数据）",
        "summary": last_note,
        "updated": "实时",
        # 列表行口径：编号按「能力值」尾号生成（与演示项目同一编码规则），其余取画像 / 记录
        "code": f"SALES-2610-IT-{(int(cap_no) if isinstance(cap_no, (int, float)) else 245):04d}",
        "sales_owner": "陈经理",
        "followups": len(recs),
        "visit_at": "",
        "address": prof.get("address") or "地址待收集",
        "status": "进行中",
        "created_at": "2026-10-26",
        # 待办任务列表行口径：来源（线索阶段走 CRM 录入）+ 当前任务已用时长
        "source": "CRM", "task_days": 1,
        "waiting_me": any(
            role.upper() in task_roles(k)
            for k in waiting
        ),
        "done": done_all,
        "site": _site_of({**prof, "customer": customer}),
        "timeline": timeline,
        "records": recs,
    }
    # 客户信息页签：客户主数据 5 项 + 地址 3 项。live 的潜客来源取画像里的 channel（无则展会）
    proj["customer_profile"] = _customer_of(
        {**prof, "customer": customer, "channel": prof.get("channel") or "展会"}, proj)
    return proj


_PROJ_KEYS = ("id", "live", "name", "customer", "capacity", "amount", "stage", "stage_idx",
              "current_task", "current_owner", "related", "summary", "updated", "waiting_me", "done",
              # 列表行字段（对齐 workspace 项目列表：编号 / 销售经理 / 跟进 / 约访 / 地址 / 状态 / 创建）
              "code", "sales_owner", "followups", "visit_at", "address", "status", "created_at",
              # 待办任务列表：来源 / 已用时长
              "source", "task_days",
              # 线索侧：未转商机时给线索表用的一行（转商机后为 None）
              "as_lead")


@app.get("/api/projects")
def api_projects(role: str = "ism") -> dict[str, Any]:
    """与当前角色相关的项目列表：live 旅程（引擎实时）+ 演示项目。

    2026-11-19：列表要把「容量 / IRR / 项目进度」前置，因此这里补两个派生字段：
      irr      取项目测算口径 _profile.irr（如 8.9 → "8.9%"），线索刚转商机的 live 项目未测算给 "—"；
      progress 按 timeline 已办结节点占比算（0-100），前端画进度条。
    这两项不在 _PROJ_KEYS 里（那是详情字段白名单），只服务列表展示。
    """
    live = _live_project(current_session(), role)
    first = {k: live.get(k) for k in _PROJ_KEYS}
    first["irr"] = "—"          # 前置阶段尚未测算收益
    first["progress"] = 0
    items = [first]
    for p in CANNED_PROJECTS:
        item = {k: p.get(k) for k in _PROJ_KEYS}
        # 「等待我处理」不写死在演示数据里：按当前角色看项目卡在谁手上现算
        item["waiting_me"] = bool(waiting_for(p, role))
        irr = (p.get("_profile") or {}).get("irr")
        item["irr"] = f"{irr:.1f}%" if isinstance(irr, (int, float)) else "—"
        tl = p.get("timeline") or []
        done = sum(1 for t in tl if t.get("status") == "done")
        item["progress"] = round(done / len(tl) * 100) if tl else 0
        items.append(item)
    kpis = {
        "total": len(items),
        "waiting_me": sum(1 for i in items if i.get("waiting_me")),
        "others": sum(1 for i in items if not i.get("waiting_me") and not i.get("done")),
        "done": sum(1 for i in items if i.get("done")),
    }
    return {"projects": items, "kpis": kpis}


@app.get("/api/projects/{pid}")
def api_project_detail(pid: str, role: str = "ism") -> dict[str, Any]:
    """项目详情：最新进展 + 已走过所有节点的所有信息（live 为引擎实时数据）。"""
    if pid == "live":
        return _live_project(current_session(), role)
    for p in CANNED_PROJECTS:
        if p["id"] == pid:
            d = {k: v for k, v in p.items() if not k.startswith("_")}
            d["waiting_me"] = bool(waiting_for(p, role))
            # 踏勘派单状态：办理页据此显示「已派单 · 等待某某接单」，刷新后不丢
            d["dispatch"] = dispatch_data.of(pid)
            return d
    raise HTTPException(status_code=404, detail=f"项目不存在: {pid}")


@app.get("/api/quote/plans")
def api_quote_plans(
    cap: int = 0, gen: int = 0, ppa: int = 0, capex: int = 0,
    grid: int = 130, irr: float = 9.0,
    cap0: int = 0, gen0: int = 0, ppa0: int = 104, capex0: int = 0,
    customer: str = "客户",
) -> dict[str, Any]:
    """「重新测算」：按表单当前 4 项参数重出三套方案（与进页时同一份公式）。

    为什么放服务端：方案值、方案排序、待确认项都是业务口径，前端只负责展示与回填；
    两处各写一套公式早晚会算出两个数。这里只做一次比例换算 ——
    IRR 随「年售电收入 / 投资」等比变化，容量、发电量、投资、电价任一项改动都会反映到三套方案上。
    """
    from sunflow.data.form_templates import (
        Q_PPA, Q_SAVE, Q_IRR, _quote_common_basis, _quote_plans_nums, _quote_scheme_out,
    )

    cap = cap or cap0 or 1
    gen = gen or gen0 or 1
    capex = capex or capex0 or 1
    ppa = ppa or ppa0 or 1

    def ratio(x: float, x0: float) -> float:
        return (x / x0) if x0 else 1.0

    # IRR 基准：以进页时的底数为 1.0，只按「收入 / 投资」的比例缩放
    k = ratio(gen * ppa / capex, (gen0 * ppa0 / capex0) if (gen0 and capex0) else 0)
    base_irr = round(max(1.0, min(30.0, irr * k)), 1)

    plans = _quote_plans_nums(cap, gen, capex, grid, ppa, base_irr, customer)
    return {
        "schemes": [_quote_scheme_out(pl, customer) for pl in plans],
        "common": _quote_common_basis(grid),
        "baseline": {"cap": cap, "gen": gen, "capex": capex, "grid": grid,
                     "ppa": ppa, "irr": base_irr, "customer": customer},
        "keys": {"ppa": Q_PPA, "save": Q_SAVE, "irr": Q_IRR},
    }


# ---------------------------------------------------------------- 预装 Skill 能力层（真实 AI 预填）
# 13 个 S01–S13 工作流型 Skill 的注册表 / 执行引擎 / 输入适配，见 sunflow/skills/。
# 协议 spec/contracts/skill-call.schema.json（skill_name/params/project_id/task_key/
# idempotency_key → result/confidence/explain/audit_id），规则 MOD-11。
# 必须声明在 /api/{sid} 通配之前，否则会被当成会话 id。
class SkillInvoke(BaseModel):
    skill_name: str
    params: dict[str, Any] = {}
    project_id: str = "demo"
    task_key: str = ""
    idempotency_key: str = ""
    force: bool = False


class SkillOverride(BaseModel):
    project_id: str = "demo"
    task_key: str = ""
    field: str = ""
    ai_value: str = ""
    user_value: str = ""
    reason: str = ""


class SkillUpload(BaseModel):
    filename: str
    data: str


@app.get("/api/skills/status")
def api_skills_status() -> dict[str, Any]:
    from sunflow.skills import engine
    return engine.status()


@app.get("/api/skills/catalog")
def api_skills_catalog() -> dict[str, Any]:
    """13 Skill + 18 任务 + kind/node 映射 + 字段白名单（前端唯一事实源）。"""
    from sunflow.skills import catalog
    return catalog.catalog_payload()


@app.get("/api/skills/library")
def api_skills_library() -> dict[str, Any]:
    """本次 Skill 可读到的来源卡与已上传材料清单。"""
    from sunflow.skills import sources
    return sources.library_payload()


@app.post("/api/skills/invoke")
def api_skills_invoke(body: SkillInvoke) -> dict[str, Any]:
    from sunflow.skills import engine
    req = body.model_dump()
    if not req.get("force"):
        req.pop("force", None)
    try:
        return engine.invoke(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Skill 调用失败: {e}") from None


@app.get("/api/skills/prefill")
def api_skills_prefill(kind: str, project_id: str = "demo",
                       material_ids: str = "", force: bool = False) -> dict[str, Any]:
    """办理单进页入口：按 kind 找 Skill → 真实执行 → 返回可覆盖字段的 fills。"""
    from sunflow.skills import engine
    ids = [x for x in material_ids.split(",") if x]
    return engine.prefill(kind, project_id, ids, force)


@app.post("/api/skills/override")
def api_skills_override(body: SkillOverride) -> dict[str, Any]:
    """MOD-11-R7：人工覆盖 AI 预填值，记录 override 事件。"""
    from sunflow.skills import engine
    return engine.override(body.project_id, body.task_key, body.field,
                           body.ai_value, body.user_value, body.reason)


@app.post("/api/skills/upload")
def api_skills_upload(body: SkillUpload) -> dict[str, Any]:
    """办理单上传 PDF/图片 → 本地 PDFKit/Vision OCR → 会话级来源卡。"""
    from sunflow.skills import sources
    try:
        return {"ok": True, **sources.add_material(body.filename, body.data)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"材料解析失败: {e}") from None


@app.get("/api/skills/audit/{audit_id}")
def api_skills_audit(audit_id: str) -> dict[str, Any]:
    from sunflow.skills import engine
    rec = engine.audit(audit_id)
    if not rec:
        raise HTTPException(status_code=404, detail="审计记录不存在")
    return rec


@app.get("/api/skills/audit")
def api_skills_audit_log(limit: int = 50) -> dict[str, Any]:
    from sunflow.skills import engine
    return {"count": len(engine.audit_log(limit)), "logs": engine.audit_log(limit)}


# ---------------------------------------------------------------- Agent 能力（本地 tool-use loop）
# 模型只选工具、不直接写字段；字段值只经 crm.skill.invoke 产出并带溯源；
# loop 每轮记入 skills 引擎审计，无 key / 超时 / 异常一律降级确定性文本。
class AgentRunIn(BaseModel):
    message: str
    role: str = "ism"
    project_id: str = "demo"
    task_key: str = ""
    messages: list[dict[str, Any]] = []
    context: str = ""


class SopPrefillIn(BaseModel):
    role: str = "ism"
    task_key: str = ""
    kind: str = ""
    project_id: str = "demo"
    material_ids: list[str] = []


@app.get("/api/agent/status")
def api_agent_status() -> dict[str, Any]:
    from sunflow.agent import loop, sop_agent, work_agent
    return {**loop.status(), "sop": sop_agent.status(), "work": work_agent.status()}


@app.get("/api/agent/tools")
def api_agent_tools(role: str = "ism") -> dict[str, Any]:
    from sunflow.agent import tools
    return {"role": role, **tools.role_caps(role),
            "schemas": tools.tools_for(role)}


@app.post("/api/agent/run")
def api_agent_run(body: AgentRunIn) -> dict[str, Any]:
    from sunflow.agent import loop
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="message 不能为空")
    try:
        return loop.run(body.message, role=body.role, project_id=body.project_id,
                        task_key=body.task_key, messages=body.messages or None)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Agent 运行失败: {e}") from None


@app.get("/api/agent/audit/{audit_id}")
def api_agent_audit(audit_id: str) -> dict[str, Any]:
    from sunflow.skills import engine
    rec = engine.audit(audit_id)
    if not rec:
        raise HTTPException(status_code=404, detail="审计记录不存在")
    return rec


# ---- 一阶段两个 Agent：SOP 任务处理 / 非 SOP 工作 ----
@app.post("/api/agent/sop/prefill")
def api_sop_prefill(body: SopPrefillIn) -> dict[str, Any]:
    from sunflow.agent import sop_agent
    if not body.task_key.strip() and not body.kind.strip():
        return {"ok": False, "agent": "sop", "error": "task_key 或 kind 至少给一个"}
    try:
        return sop_agent.prefill(role=body.role, task_key=body.task_key, kind=body.kind,
                                 project_id=body.project_id,
                                 material_ids=body.material_ids or None)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "agent": "sop", "error": f"SOP 预填失败：{e}"}


@app.get("/api/agent/sop/explain")
def api_sop_explain(field: str, role: str = "ism", task_key: str = "",
                    kind: str = "", audit_id: str = "",
                    project_id: str = "demo") -> dict[str, Any]:
    """点溯源：回答「预填逻辑是什么」+「来源是什么」两层。"""
    from sunflow.agent import sop_agent
    if not field.strip():
        return {"ok": False, "agent": "sop", "error": "field 不能为空"}
    if not task_key.strip() and not kind.strip():
        return {"ok": False, "agent": "sop", "error": "task_key 或 kind 至少给一个"}
    try:
        return sop_agent.explain(field=field, role=role, task_key=task_key,
                                  kind=kind, audit_id=audit_id, project_id=project_id)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "agent": "sop", "error": f"溯源解释失败：{e}"}


@app.post("/api/agent/work/chat")
def api_work_chat(body: AgentRunIn) -> dict[str, Any]:
    from sunflow.agent import work_agent
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="message 不能为空")
    try:
        return work_agent.chat(body.message, role=body.role,
                               project_id=body.project_id, task_key=body.task_key,
                               messages=body.messages or None, context=body.context)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"工作 Agent 对话失败: {e}") from None


# ---------------------------------------------------------------- 真实报价方案（WiseGlow Preventivo）
# 业务给了《报价单生成 Prompt》：从旧报价单只取数据，按固定 8 页意大利语版式出稿。
# 与上面 /api/quote/plans（原型「重新测算」演示接口）互不相关，路径也分开。
class PreventivoUpload(BaseModel):
    filename: str
    data: str


class PreventivoGenerate(BaseModel):
    doc_id: str
    fields: dict[str, Any] | None = None


@app.post("/api/preventivo/upload")
def api_preventivo_upload(body: PreventivoUpload) -> dict[str, Any]:
    from sunflow.quote import service
    try:
        return service.create_job(body.filename, body.data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"解析失败: {e}") from None


@app.post("/api/preventivo/generate")
def api_preventivo_generate(body: PreventivoGenerate) -> dict[str, Any]:
    from sunflow.quote import service
    try:
        return service.generate(body.doc_id, body.fields)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"生成失败: {e}") from None


@app.get("/api/preventivo/preview/{doc_id}")
def api_preventivo_preview(doc_id: str) -> HTMLResponse:
    from sunflow.quote import service
    try:
        return HTMLResponse(service.get_html(doc_id))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None


@app.get("/api/preventivo/pdf/{doc_id}")
def api_preventivo_pdf(doc_id: str) -> FileResponse:
    from sunflow.quote import service
    try:
        p = service.get_pdf(doc_id)
        return FileResponse(p, media_type="application/pdf", filename=p.name)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None


@app.get("/api/preventivo/note/{doc_id}")
def api_preventivo_note(doc_id: str) -> PlainTextResponse:
    from sunflow.quote import service
    try:
        return PlainTextResponse(service.get_note(doc_id))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None


@app.get("/api/preventivo/samples")
def api_preventivo_samples() -> dict[str, Any]:
    """「报价单文件」字段已就位的两份报价员交付文件（含解析结果，可直接生成）。"""
    from sunflow.quote import service
    try:
        return {"samples": service.samples()}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"预置文件解析失败: {e}") from None


@app.get("/api/preventivo/sample/{key}")
def api_preventivo_sample(key: str) -> FileResponse:
    """下载预置的原始报价员交付 PDF。"""
    from sunflow.quote import service
    try:
        p = service.sample_file(key)
        return FileResponse(p, media_type="application/pdf", filename=p.name)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None


@app.get("/api/todos")
def api_todos(role: str = "ism") -> dict[str, Any]:
    """本角色待办：所有项目里等我处理的节点（引擎实时 + 演示项目）。

    必须声明在 /api/{sid} 之前，否则会被当成会话 id。
    """
    s = current_session()
    snap = s.snapshot()
    return build_todos(role, _live_project(s, role), snap.get("waiting") or [])


@app.get("/api/todos/all")
def api_todos_all() -> dict[str, Any]:
    """一人多角色：把全部角色的待办聚合成一份，每条标注所属角色与角色中文名。

    首页「待办任务」页签的角色筛选据此工作 —— 同一个人可能兼任多个角色，
    待办不能只按当前登录页那一个角色算。前端默认仍只显示当前角色（保持既有口径），
    切到「全部」或某个具体角色时，按 todo.role 过滤并用该角色的 /role/{role} 深链办理。

    必须声明在 /api/{sid} 之前（两段路径本来也不会被一段参数捕获，但与 /api/todos 同组更清晰）。
    """
    s = current_session()
    waiting = s.snapshot().get("waiting") or []
    todos: list[dict[str, Any]] = []
    roles: list[dict[str, Any]] = []
    for k in ROLE_KEYS:
        d = build_todos(k, _live_project(s, k), waiting)
        label = AGENTS[ROLE_OF_KEY[k]].display_name
        for t in d["todos"]:
            todos.append({**t, "role": k, "role_label": label})
        if d["todos"]:
            roles.append({"key": k, "label": label, "count": d["count"]})
    # 排序口径与单角色一致：按 SOP 推进顺序，同一任务按停留时长降序
    todos.sort(key=lambda x: (x.get("seq", 99), -x.get("days", 0)))
    return {"count": len(todos), "roles": roles, "todos": todos}


# ---------------------------------------------------------------- 真实数据源（只读）
# 2026-11-24：研发 mcp-server 实测接入（83 个工具）。
# 这一组 /api/mcp/* 返回的结构与上面的 /api/* 完全一致，前端只需开关 API 前缀即可。
# 必须声明在 /api/{sid} 之前 —— 否则会被当成会话 id。
# 任何异常由 mcp_view 收成 {"mcp_error": ...}，前端检测后自动回落演示数据，不白屏。
@app.get("/api/mcp/status")
def api_mcp_status() -> dict[str, Any]:
    from sunflow.data import crm_api
    return crm_api.status()


@app.get("/api/mcp/projects")
def api_mcp_projects(role: str = "ism") -> dict[str, Any]:
    from sunflow.data import crm_api
    return crm_api.projects_payload(role)


@app.get("/api/mcp/leads")
def api_mcp_leads() -> dict[str, Any]:
    from sunflow.data import crm_api
    return crm_api.leads_payload()


@app.get("/api/mcp/todos/all")
def api_mcp_todos_all(role: str = "ism") -> dict[str, Any]:
    from sunflow.data import crm_api
    return crm_api.todos_all_payload(role)


@app.get("/api/mcp/todos")
def api_mcp_todos(role: str = "ism") -> dict[str, Any]:
    from sunflow.data import crm_api
    return crm_api.todos_payload(role)


@app.get("/api/mcp/task/{task_id}")
def api_mcp_task(task_id: str) -> dict[str, Any]:
    """真实任务详情（fieldRules / fieldValues / 上下文），只读。"""
    from sunflow.data import crm_api
    return crm_api.task_payload(task_id)


@app.post("/api/mcp/refresh")
def api_mcp_refresh() -> dict[str, Any]:
    """手动清缓存（不重启服务即可重新拉一次真实数据）。"""
    from sunflow.data import crm_api
    crm_api.clear_cache()
    return {"ok": True, **crm_api.status()}


@app.get("/api/pool")
def api_pool(role: str = "iq") -> dict[str, Any]:
    """任务认领/分配池：审批通过、还没人认领的报价 / 踏勘任务。

    必须声明在 /api/{sid} 之前，否则会被当成会话 id。
    只对内部报价员（iq）/ 踏勘技术员（sst）有行——其他角色的池子是空的。
    """
    return pool_of(role)


@app.post("/api/pool/{pid}/claim")
def api_pool_claim(pid: str, role: str = "iq", user: str = "") -> dict[str, Any]:
    """认领：任务离开池子，在认领人名下生成一条待办（节点 active）。

    认领人即任务负责人，所以这里同时把项目上的 current_task / current_owner 改掉，
    首页的待办、项目列表、项目详情三处读同一份状态，不需要各自再补一次。
    """
    try:
        return pool_claim(role, pid, user)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"池子里没有这条任务: {pid}")
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/api/pool/reset")
def api_pool_reset() -> dict[str, Any]:
    """演示 / 回归用：清空认领记录，池子回到初始（认领只在进程内存里）。"""
    return {"ok": True, "reset": pool_reset()}


# ---------------------------------------------------------------- 踏勘派单
class DispatchIn(BaseModel):
    """派单表单（与「分配踏勘人员」页的 9 项一一对应，接单状态/拒单原因由接单侧回写）。"""
    mode: str = ""
    person: str = ""
    person_id: str = ""
    plan_start: str = ""
    plan_end: str = ""
    resource: str = ""
    contact: str = ""
    drone: str = ""
    user: str = "李工"


class DispatchActIn(BaseModel):
    reason: str = ""
    user: str = ""


@app.get("/api/dispatch/people")
def api_dispatch_people(q: str = "", mode: str = "") -> dict[str, Any]:
    """踏勘人员候选（搜索用）：姓名 / 组织 / 技能 / 电话都能命中。"""
    return {"people": dispatch_data.people_of(q, mode)}


@app.post("/api/dispatch/reset")
def api_dispatch_reset(pid: str = "") -> dict[str, Any]:
    """演示 / 回归用：清掉派单记录并把项目进度退回「等派单」。

    必须声明在 /api/dispatch/{pid} 之前，否则 reset 会被当成项目 id。
    """
    dispatch_data.reset(pid or None)
    return {"ok": True}


@app.get("/api/dispatch/{pid}")
def api_dispatch_state(pid: str) -> dict[str, Any]:
    """某项目的派单状态 + 全部候选人员（办理页进页就用它渲染）。"""
    return {"dispatch": dispatch_data.of(pid), "people": dispatch_data.people_of()}


@app.post("/api/dispatch/{pid}")
def api_dispatch_assign(pid: str, body: DispatchIn) -> dict[str, Any]:
    """派单 / 重新派单：任务仍是「处理中」，待踏勘人员接单后才结束。"""
    if not body.person:
        raise HTTPException(status_code=422, detail="请先选择踏勘人员")
    d = dispatch_data.assign(pid, body.model_dump(), body.user)
    return {"ok": True, "dispatch": d, "todos": build_todos("iq", {}, [])}


@app.post("/api/dispatch/{pid}/accept")
def api_dispatch_accept(pid: str, body: DispatchActIn | None = None) -> dict[str, Any]:
    """踏勘人员接单：派单任务办结 → 报价员待办消失，踏勘员转入「维护踏勘结果」。"""
    d = dispatch_data.accept(pid, (body.user if body else "") or "")
    if not d:
        raise HTTPException(status_code=404, detail="这个项目还没有派单记录")
    return {"ok": True, "dispatch": d, "todos": build_todos("sst", {}, [])}


@app.post("/api/dispatch/{pid}/reject")
def api_dispatch_reject(pid: str, body: DispatchActIn) -> dict[str, Any]:
    """踏勘人员拒单：记原因，派单任务仍挂在报价员手上等他改派。"""
    d = dispatch_data.reject(pid, body.reason, body.user)
    if not d:
        raise HTTPException(status_code=404, detail="这个项目还没有派单记录")
    return {"ok": True, "dispatch": d, "todos": build_todos("sst", {}, [])}


# ---------------------------------------------------------------- 办结一个节点（演示项目）
class TaskDoneIn(BaseModel):
    task: str = ""
    note: str = ""
    role: str = "sst"
    # "review" = 提交后停在审批中（设计方案输出走审批，办结与否看方案负责人）
    status: str = "done"


@app.post("/api/projects/{pid}/done")
def api_project_done(pid: str, body: TaskDoneIn) -> dict[str, Any]:
    """办理页提交：把该节点置 done 并按拓扑开下一节点。

    踏勘结果这类演示项目的表单提交必须落库（进程内），否则回首页待办又出现。
    """
    p = next((x for x in CANNED_PROJECTS if x["id"] == pid), None)
    if p is None:
        raise HTTPException(status_code=404, detail=f"项目不存在: {pid}")
    if not body.task:
        raise HTTPException(status_code=422, detail="缺少节点 key")
    # 只允许「办结」或「提交待审批」两种落点，其它值一律按办结处理
    st = "review" if body.status == "review" else "done"
    complete_task(p, body.task, body.note, status=st)
    return {"ok": True, "project": {k: v for k, v in p.items() if not k.startswith("_")},
            "todos": build_todos(body.role or "sst", {}, [])}


# ---------------------------------------------------------------- 任务回退（演示项目）
class TaskRollbackIn(BaseModel):
    task: str = ""
    reason: str = ""
    missing: str = ""
    expect_date: str = ""
    role: str = ""
    snapshot: dict[str, Any] | None = None


@app.post("/api/projects/{pid}/rollback")
def api_project_rollback(pid: str, body: TaskRollbackIn) -> dict[str, Any]:
    """任务回退：节点恢复「未开始」（从所有待办里退出），已填记录以快照留在时间线上。

    与 /done 相反：/done 往前推一格，/rollback 把这一格退回未开始，但不删数据。
    """
    p = next((x for x in CANNED_PROJECTS if x["id"] == pid), None)
    if p is None:
        raise HTTPException(status_code=404, detail=f"项目不存在: {pid}")
    if not body.task:
        raise HTTPException(status_code=422, detail="缺少节点 key")
    rollback_task(p, body.task, reason=body.reason, missing=body.missing,
                  expect_date=body.expect_date, role=body.role, snapshot=body.snapshot)
    return {"ok": True, "project": {k: v for k, v in p.items() if not k.startswith("_")},
            "todos": build_todos(body.role or "ism", {}, [])}




@app.get("/api/approvals")
def api_approvals(role: str = "sm") -> dict[str, Any]:
    """待审批收件箱：销售提交的 SOP 任务审批（销管视角）。"""
    return {"approvals": approval_data.for_role(role)}


@app.get("/api/approvals/{aid}")
def api_approval_detail(aid: str) -> dict[str, Any]:
    """审批详情：流程信息 + 提交内容。

    两路都回放项目节点原文，不另存一份提交快照：
      收资审批（ic.submit）→ 销售填的字段分组；
      设计方案审批（assess.design）→ 4.2 办理单的 17 项字段 + 物料清单 / 服务项两张表明细。
    审批人看到的字段与设计人员办理时是同一张单（design_output / design_form_meta）。
    """
    a = approval_data.get(aid)
    if not a:
        raise HTTPException(status_code=404, detail=f"审批单不存在: {aid}")
    proj = next((p for p in CANNED_PROJECTS if p["id"] == a["project_id"]), None)
    node = next((t for t in (proj or {}).get("timeline", [])
                 if t["key"] == (a.get("node") or "ic.submit")), None)
    tables: list[dict[str, Any]] = []
    bom = ""
    if a.get("kind") == "design":
        payload = approval_data.design_groups(proj, node)
        groups, tables, bom = payload["groups"], payload["tables"], payload["bom"]
    else:
        groups = [g for g in (node or {}).get("groups", []) if g.get("fields")]
    return {
        **a,
        "groups": groups,
        "tables": tables,
        "bom": bom,
        "flow": approval_data.flow_of(a),
        "project_owner": (proj or {}).get("current_owner", ""),
        "code": (proj or {}).get("code", ""),
        "address": (proj or {}).get("address", ""),
    }


@app.get("/api/{sid}")
def api_state(sid: str) -> dict[str, Any]:
    return _sess(sid).snapshot()


@app.post("/api/{sid}/confirm")
def api_confirm(sid: str, body: ConfirmBody) -> dict[str, Any]:
    s = _sess(sid)
    s.confirm(body.edits, task=body.task)
    return s.snapshot()


# ---------------------------------------------------------------- 页面
@app.get("/")
def index() -> HTMLResponse:
    """全角色汇总视图（原型工作台，视觉/交互零改动），bridge.js 接入实时引擎。"""
    html = (WEB_DIR / "prototype.html").read_text(encoding="utf-8")
    return HTMLResponse(_stamp(html), headers=NO_CACHE)


NO_CACHE = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}


def _stamp(html: str) -> str:
    """给注入脚本加版本号（按文件 mtime）：浏览器不会拿旧缓存跑新页面。"""
    for name in ("bridge.js", "role.js", "home-bridge.js"):
        f = WEB_DIR / name
        ver = int(f.stat().st_mtime) if f.exists() else 0
        html = html.replace(f'src="/static/{name}"', f'src="/static/{name}?v={ver}"')
    return html


def _skin_link(page: str) -> str:
    """试验页皮肤：/role/{page} 若登记在 ROLE_PAGE_ALIAS 且有 skin-{page}.css，就挂上。

    位置在 </body> 前 —— 晚于 role.js 运行时注入到 head 的样式，因此皮肤文件里
    普通选择器即可覆盖角色页样式，不必写 !important，也不会碰到 /role/ism。

    试验页统一套 BOT 宿主外壳（与 /home/{role} 任务页同一套 .bf-* 骨架）：
    - task-shell.css：.bf-chrome / .bf-rail 的视觉（其余规则都限定 body.sf-focus，不外溢）
    - bot-shell.js：把原型顶栏与 76px 图标轨换成 BOT 顶栏 + BOT 左栏
    """
    skin_page = SKIN_OF_PAGE.get(page)
    if not skin_page:
        return ""
    f = WEB_DIR / f"skin-{skin_page}.css"
    if not f.exists():
        return ""
    out = []
    shell = WEB_DIR / "task-shell.css"
    if shell.exists():
        out.append(f'<link rel="stylesheet" href="/static/task-shell.css?v={int(shell.stat().st_mtime)}">')
    # 皮肤最后加载：同权重的覆盖关系写起来不用算顺序
    out.append(f'<link rel="stylesheet" href="/static/skin-{skin_page}.css?v={int(f.stat().st_mtime)}">')
    bot = WEB_DIR / "bot-shell.js"
    if bot.exists():
        out.append(f'<script src="/static/bot-shell.js?v={int(bot.stat().st_mtime)}"></script>')
    # hub-proj.js：工作台队列加「项目列表」页签（只叠加 DOM，不动 role.js）
    hub = WEB_DIR / "hub-proj.js"
    if hub.exists():
        out.append(f'<script src="/static/hub-proj.js?v={int(hub.stat().st_mtime)}"></script>')
    return "\n" + "\n".join(out)


@app.get("/role/{role}")
def role_page(role: str, entry: str | None = None, todo: str | None = None) -> HTMLResponse:
    """按角色进入的产品页面：同一原型 UI，待办只显示该角色的任务。

    role 也接受试验页 key（如 ism2 / iq2 / fl2）：页面拿到的是试验页 key，JS 侧再折回角色口径取数据，
    这样功能与 /role/{角色} 逐项一致，只有首页形态与视觉不同。

    entry=home（来自应用首页 /home/{role}）时额外注入 home-bridge.js：
    深链打开 ?todo=<pid>:<task> 对应的待办卡，并在顶栏提供「⌂ 应用首页」回巢入口。
    """
    if role not in ROLE_KEYS and role not in ROLE_PAGE_ALIAS:
        raise HTTPException(status_code=404, detail=f"未知角色: {role}（可选 {tuple(ROLE_KEYS) + tuple(ROLE_PAGE_ALIAS)}）")
    html = (WEB_DIR / "prototype.html").read_text(encoding="utf-8")
    html = html.replace("window.SUNFLOW_ROLE=null", f"window.SUNFLOW_ROLE='{role}'")
    if entry == "home":
        html = html.replace("</body>", '<script src="/static/home-bridge.js"></script>\n</body>')
        # 从应用首页进来的一切页面都套 BOT 骨架：
        # 原型自己的顶栏 / 左栏待办 / 右栏对话收起，只留应用内容（任务表单 / 项目查看）
        css = WEB_DIR / "task-shell.css"
        ver = int(css.stat().st_mtime) if css.exists() else 0
        html = html.replace(
            "</body>",
            f'<link rel="stylesheet" href="/static/task-shell.css?v={ver}">\n</body>',
        )
    skin = _skin_link(role)
    if skin:
        html = html.replace("</body>", skin + "\n</body>")
    return HTMLResponse(_stamp(html), headers=NO_CACHE)


@app.get("/static/skin-{name}.css")
def skin_css(name: str) -> FileResponse:
    """试验页皮肤样式表（只在 /role/{name} 引用；不存在即 404）。"""
    f = WEB_DIR / f"skin-{name}.css"
    if not f.exists():
        raise HTTPException(status_code=404, detail=f"没有皮肤: {name}")
    return FileResponse(f, media_type="text/css", headers=NO_CACHE)


@app.get("/static/bridge.js")
def bridge_js() -> FileResponse:
    return FileResponse(WEB_DIR / "bridge.js", media_type="application/javascript", headers=NO_CACHE)


@app.get("/static/role.js")
def role_js() -> FileResponse:
    return FileResponse(WEB_DIR / "role.js", media_type="application/javascript", headers=NO_CACHE)


@app.get("/static/home-bridge.js")
def home_bridge_js() -> FileResponse:
    """应用首页桥（只在 /role/{role}?entry=home 时注入）。"""
    return FileResponse(WEB_DIR / "home-bridge.js", media_type="application/javascript", headers=NO_CACHE)


@app.get("/static/task-shell.css")
def task_shell_css() -> FileResponse:
    """BOT 骨架样式：任务办理页（?todo= 深链）与试验页（/role/{role}2）共用。"""
    f = WEB_DIR / "task-shell.css"
    if not f.exists():
        raise HTTPException(status_code=404, detail="没有 task-shell.css")
    return FileResponse(f, media_type="text/css", headers=NO_CACHE)


@app.get("/static/bot-shell.js")
def bot_shell_js() -> FileResponse:
    """试验页的 BOT 外壳（顶栏 + 左栏），只由 _skin_link 注入。"""
    f = WEB_DIR / "bot-shell.js"
    if not f.exists():
        raise HTTPException(status_code=404, detail="没有 bot-shell.js")
    return FileResponse(f, media_type="application/javascript", headers=NO_CACHE)


@app.get("/static/hub-proj.js")
def hub_proj_js() -> FileResponse:
    """工作台队列的「处理队列 / 项目列表」双页签，只由 _skin_link 注入。"""
    f = WEB_DIR / "hub-proj.js"
    if not f.exists():
        raise HTTPException(status_code=404, detail="没有 hub-proj.js")
    return FileResponse(f, media_type="application/javascript", headers=NO_CACHE)


# ---------------------------------------------------------------- 应用首页（BOT 骨架版）
def _home_html(page: str, role: str) -> HTMLResponse:
    """应用首页族页面：BOT 骨架 + 实时数据（todos / projects API），角色由服务端注入。"""
    if role not in ROLE_KEYS:
        raise HTTPException(status_code=404, detail=f"未知角色: {role}（可选 {tuple(ROLE_KEYS)}）")
    html = (WEB_DIR / page).read_text(encoding="utf-8")
    html = html.replace("window.SUNFLOW_ROLE = null", f"window.SUNFLOW_ROLE = '{role}'")
    # 2026-11-24：数据源开关（由启动时的 SUNFLOW_MCP_SOURCE 决定）。
    # 只在页面里注入一个布尔，不含端点 / 凭证；前端据此决定 API 前缀。
    # 默认 local → 行为与改动前逐字一致，去掉环境变量重启即切回演示数据。
    from sunflow.data import crm_api
    src = "remote" if crm_api.enabled() else "local"
    html = html.replace("window.SUNFLOW_MCP_SOURCE = null",
                        f"window.SUNFLOW_MCP_SOURCE = '{src}'")
    return HTMLResponse(html, headers=NO_CACHE)


@app.get("/calc")
def calc_page() -> FileResponse:
    """WiseGlow 收益测算工具（外嵌页）。

    「生成报价单」字段最下方 →「发起测算」→ 覆盖层 iframe 打开这一页：
    测算、出报价单、下载都在这里发生；左上「‹ 返回「生成报价单」」回待办。
    参数（pid / role / key / back / cust / tool）只用于回链与页头客户名，不参与计算。
    """
    f = WEB_DIR / "calc.html"
    if not f.exists():
        raise HTTPException(status_code=404, detail="没有 calc.html")
    return FileResponse(f, media_type="text/html", headers=NO_CACHE)


@app.get("/static/img/{name}")
def static_img(name: str) -> FileResponse:
    """web/img 下的静态资源（测算工具界面截图等）。只放行安全文件名，避免路径穿越。"""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        raise HTTPException(status_code=404, detail="资源不存在")
    f = WEB_DIR / "img" / name
    if not f.exists():
        raise HTTPException(status_code=404, detail="资源不存在")
    media = "image/png" if name.lower().endswith(".png") else "application/octet-stream"
    return FileResponse(f, media_type=media, headers=NO_CACHE)


@app.get("/home")
def home_default() -> HTMLResponse:
    """应用首页默认角色：内部销售经理（本链路主视角）。"""
    return _home_html("home.html", "ism")


@app.get("/home/{role}")
def home_role(role: str) -> HTMLResponse:
    """CRM 应用首页：今日待办 + 快速开始 + 按阶段 + 项目列表。

    与 /role/{role} 的分工：这里是「工作入口」（BOT 骨架的应用包首页），
    /role/{role} 是「办理现场」（SOP 表单 / 项目查看）。待办卡深链过去，
    顶栏「⌂ 应用首页」链回来。
    """
    return _home_html("home.html", role)


@app.get("/home/{role}/todos")
def home_role_todos(role: str) -> HTMLResponse:
    """今日待办 · 查看全部：本角色全部待办（阶段分组 + 筛选 + 搜索）。"""
    return _home_html("todos.html", role)


@app.get("/home/{role}/lead/{code}")
def home_role_lead(role: str, code: str) -> HTMLResponse:
    """线索详情：线索管理列表点进来的一条线索。

    独立路由（而不是首页里的抽屉/弹层）—— 详情页信息密度高、可分享、可刷新，
    与首页各自维护。数据由首页点击时写入 localStorage，直接打开链接用同结构兜底。
    """
    return _home_html("lead.html", role)


@app.get("/home/{role}/task/{task_id}")
def home_role_task(role: str, task_id: str) -> HTMLResponse:
    """真实任务表单页：待办「去处理」进入，字段来自研发 MCP 的 sop_task_detail。

    独立页面（不复用 prototype.html / role.js 演示表单），避免影响其他页面。
    AI 预填 / AI 判断 / Chat 属原型能力，真实 MCP 暂未提供 → 页面明确留白。
    """
    return _home_html("task.html", role)


@app.get("/home/{role}/project/{pid}")
def home_role_project(role: str, pid: str) -> HTMLResponse:
    """项目详情：项目名/阶段/负责人 + SOP 阶段条 + 8 个页签（任务·排期·项目·客户·测算·附件·日志·团队）。

    与「办理现场」(/role/{role}?proj=…) 的分工：这里是读档页——看全流程、看已填字段、
    看排期与附件；真正要动手办理还是回办理页。数据全部走 /api/projects/{pid}。
    """
    return _home_html("project.html", role)


@app.get("/ainative2")
def home_ainative_v2() -> FileResponse:
    """AI native 首页原型（工作项流）：问候 + 搜索入口 + 建议条 + 卡内动作 + Agent 概览 + 底部导航。

    独立页面，不参与 /home/{role} 的路由与皮肤注入。
    """
    return FileResponse(WEB_DIR / "home-ainative-v2.html")




@app.get("/app")
def app_form() -> FileResponse:
    """工程化最小确认表单（对照页）：完全由后端 payload 渲染的朴素版。"""
    return FileResponse(WEB_DIR / "app.html")


@app.get("/probe")
def probe() -> FileResponse:
    """开发探针页：自动化验证 bridge 链路（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe.html")


@app.get("/probe-role")
def probe_role() -> FileResponse:
    """开发探针页 2：角色页子任务卡点击链路（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_role.html")


@app.get("/probe-lead")
def probe_lead() -> FileResponse:
    """开发探针页 3：角色页「录入线索」卡 → 工作区表单链路（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_lead.html")


@app.get("/probe-todo")
def probe_todo() -> FileResponse:
    """开发探针页 4：全角色待办巡检（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_todo.html")


@app.get("/probe-projects")
def probe_projects() -> FileResponse:
    """开发探针页 5：ISM 冷启动看板（快速开始 + 项目查看）（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_projects.html")


@app.get("/probe-fit")
def probe_fit() -> FileResponse:
    """开发探针页 6：冷启动首页一屏容纳量测（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_fit.html")


@app.get("/probe-expand")
def probe_expand() -> FileResponse:
    """开发探针页：工作区全屏 / 收起对话 / 收起侧栏 三态布局（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_expand.html")


@app.get("/probe-hubtools")
def probe_hubtools() -> FileResponse:
    """开发探针页：集团入口版的角色能力卡（千人千面）与卡片动作（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_hubtools.html")


@app.get("/probe-pool")
def probe_pool() -> FileResponse:
    """开发探针页 8：任务认领/分配池（页签位置 · 表列 · 认领后转待办）（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_pool.html")


@app.get("/probe-dispatch")
def probe_dispatch() -> FileResponse:
    """开发探针页：分配踏勘人员 → 派单 → 接单 全链路（单模块 / 待办不消失 / 接单后消失）（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_dispatch.html")


@app.get("/probe-surveyresult")
def probe_survey_result() -> FileResponse:
    """开发探针页：踏勘技术员的「维护踏勘结果」（待接单/处理中 · 两页签表单 · 提交归档）（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_survey_result.html")


@app.get("/probe-hubtab")
def probe_hubtab() -> FileResponse:
    """开发探针页 7：集团入口页多标签（待办新标签 ↔ 工作台往返）（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_hubtab.html")


@app.get("/probe-form")
def probe_form() -> FileResponse:
    """开发探针页：从工作台开出的 SOP 表单宽度 / 左右留白（不顶格）（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_form.html")


@app.get("/probe-quote")
def probe_quote() -> FileResponse:
    """开发探针页：报价签署页「版本下拉 → 联动代入 → 技能卡唤起」链路（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_quote.html")


@app.get("/probe-contract")
def probe_contract() -> FileResponse:
    """开发探针页：意向合同签署页「3 项飞书合同回读 → S12 技能卡待启用 → 唤起输出」（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_contract.html")


@app.get("/probe-close")
def probe_close() -> FileResponse:
    """开发探针页：完成正式签约页「进页即输出完成摘要/状态依据/遗留事项 → 点完成触发状态变化」（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_close.html")


@app.get("/probe-quotegen")
def probe_quotegen() -> FileResponse:
    """开发探针页：生成报价单页「原始 6 项 + 测算口径 → S02 三套方案待启用 → 采纳即代入方案值」（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_quotegen.html")


@app.get("/probe-appr")
def probe_appr() -> FileResponse:
    """开发探针页：销管「待审批」详情弹窗（半透明遮罩 + 居中窗口 + 遮罩/ESC 关闭）（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_appr.html")


@app.get("/probe-assign")
def probe_assign() -> FileResponse:
    """开发探针页：项目详情子任务卡的「分配负责人」（可搜索成员选择器 · 选中即更新 · 刷新保留）（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_assign.html")


@app.get("/probe-detail-nav")
def probe_detail_nav() -> FileResponse:
    """开发探针页：项目详情「项目地址 → 卫星地图定位窗（演示）」与子任务卡「我的在办待办 → 直达办理表单」（非产品入口）。"""
    return FileResponse(WEB_DIR / "probe_detail_nav.html")


def serve(port: int = 8766, host: str = "127.0.0.1") -> None:
    """启动 HTTP 服务。

    本地开发：只绑 127.0.0.1（默认行为不变）。
    对外分享：托管环境会注入 PORT 并要求绑 0.0.0.0；内网分享可显式
    `HOST=0.0.0.0 python -m sunflow.server`，同事用 http://<本机IP>:8766 访问。
    """
    import os

    import uvicorn

    from sunflow.llm.client import load_dotenv
    load_dotenv()      # 服务启动才载入 .env；纯库调用与回归测试保持零 token
    store.init_db()    # .env 加载后再建 SQLite 表，保证 SUNFLOW_DB_PATH 生效
    port = int(os.environ.get("PORT") or port)
    host = os.environ.get("HOST") or ("0.0.0.0" if os.environ.get("PORT") else host)
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    from sunflow.llm.client import load_dotenv
    load_dotenv()  # 服务启动才载入 .env；纯库调用与回归测试保持零 token
    p = argparse.ArgumentParser(prog="sunflow-server")
    p.add_argument("--port", type=int, default=8766)
    p.add_argument("--host", default="127.0.0.1")
    args = p.parse_args()
    serve(args.port, args.host)
