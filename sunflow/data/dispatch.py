"""踏勘派单：内部报价员派单 → 踏勘人员接单（接单前任务一直挂在报价员手上）。

口径（2026-11-17）：
- 报价单双签后，03「踏勘和尽调」的第一条待办是 **分配踏勘人员**，负责人是内部报价员；
- 报价员选执行方式（自有人员 / 本地合作伙伴）、搜索选踏勘人员、排进场与完成日期，
  点【派单】即可 —— 但任务**不结束**：踏勘人员接单前，这条待办一直显示「处理中」，
  报价员可以随时改参数重新派单（改派、换人、换期）；
- 踏勘人员接单后，派单任务才算完成、从报价员待办列表消失，接着由踏勘人员办
  「维护踏勘结果」（survey.result）；
- 接单状态 / 拒单原因由踏勘人员侧回写，派单时这两项是空的（表单里只读展示）。

为什么单独一份状态：
    派单信息（人 / 期 / 方式 / 派单时刻）不属于项目画像，也不该塞进 SOP 进度里；
    而它又必须跨请求保留（刷新首页后待办要还显示「已派单 · 等某某接单」），
    所以放进程内的一份 dict，与 pool.py 的池子状态同一种做法。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sunflow.data.projects import CANNED_PROJECTS, SURVEY_DEMO, refresh_project

# 派单候选：内部踏勘组 + 本地合作伙伴。skills / load 用于「搜索选中」时给人判断依据。
PEOPLE: list[dict[str, Any]] = [
    {"id": "sst-zhao", "name": "赵工", "org": "内部踏勘组 · 一组",
     "kind": "自有人员", "skills": "屋顶 / 车棚 · 结构复核 · 无人机",
     "load": "本周可派 · 手上 1 单", "phone": "+39 348 220 1177"},
    {"id": "sst-qian", "name": "钱工", "org": "内部踏勘组 · 二组",
     "kind": "自有人员", "skills": "平屋顶 · 电气并网 · 中压接入",
     "load": "本周可派 · 手上 2 单", "phone": "+39 348 220 1188"},
    {"id": "sst-sun", "name": "孙工", "org": "内部踏勘组 · 一组",
     "kind": "自有人员", "skills": "车棚 · 消防通道 · 阴影分析",
     "load": "下周可派 · 手上 3 单", "phone": "+39 348 220 1199"},
    {"id": "loc-brescia", "name": "Brescia 本地勘查（Marco B.）", "org": "本地合作伙伴 · Lombardia",
     "kind": "本地合作伙伴", "skills": "Brescia / Bergamo 现场 · 结构初评 · 意语沟通",
     "load": "48h 内可进场 · 按次结算", "phone": "+39 030 771 2200"},
    {"id": "loc-verona", "name": "Verona 本地勘查（Luca F.）", "org": "本地合作伙伴 · Veneto",
     "kind": "本地合作伙伴", "skills": "Verona / Padova 现场 · 屋面测绘 · 无人机航拍",
     "load": "72h 内可进场 · 按次结算", "phone": "+39 045 880 3311"},
]

# 各项目 03 节点的初始进度（reset 时恢复成这个）。
# weisheng 是「报价员刚拿到派单权」的起点；其余踏勘演示项目全部由 SURVEY_DEMO 派生，
# 已接单 → result active（处理中），待接单 → accept active（待接单）。
def _demo_progress(cfg: dict[str, Any]) -> dict[str, str]:
    accepted = cfg["dispatch"]["status"] == "已接单"
    return {
        "survey.assign": "done",
        "survey.accept": "done" if accepted else "active",
        "survey.result": "active" if accepted else "pending",
        "survey.dd": "done",
    }


INITIAL_PROGRESS: dict[str, dict[str, str]] = {
    "proj-weisheng": {
        "survey.assign": "active", "survey.accept": "pending",
        "survey.dd": "done", "survey.result": "pending",
    },
}
for _pid, _cfg in SURVEY_DEMO.items():
    INITIAL_PROGRESS[_pid] = _demo_progress(_cfg)

# 演示起点就存在的派单记录：SURVEY_DEMO 里每个踏勘项目一条。
# route=none 表示它不是从报价员的派单页派出来的（没有报价员在等回执），
# 拒单后直接退回「待重新分配」，不生成谁的待办。
_SEED: dict[str, dict[str, Any]] = {
    pid: dict(cfg["dispatch"]) for pid, cfg in SURVEY_DEMO.items()
}


def _seed_state() -> dict[str, dict[str, Any]]:
    return {pid: dict(d) for pid, d in _SEED.items()}


STATE: dict[str, dict[str, Any]] = _seed_state()

# 派单表单里允许写入的字段（白名单，避免把任意 payload 塞进状态）
_FIELDS = ("mode", "person", "person_id", "plan_start", "plan_end",
           "resource", "contact", "drone")


def _now() -> str:
    return datetime.now().strftime("%m-%d %H:%M")


def _project(pid: str) -> dict[str, Any] | None:
    return next((p for p in CANNED_PROJECTS if p["id"] == pid), None)


def people_of(q: str = "", mode: str = "") -> list[dict[str, Any]]:
    """候选踏勘人员：按关键词（姓名 / 组织 / 技能）与执行方式过滤。"""
    kw = (q or "").strip().lower()
    out = []
    for p in PEOPLE:
        if mode and p["kind"] != mode:
            continue
        hay = " ".join([p["name"], p["org"], p["skills"], p["phone"]]).lower()
        if kw and kw not in hay:
            continue
        out.append(p)
    return out


def of(pid: str) -> dict[str, Any] | None:
    """这个项目的派单状态（没派过返回 None）。"""
    return STATE.get(pid)


def assign(pid: str, payload: dict[str, Any], user: str = "李工") -> dict[str, Any]:
    """派单 / 重新派单：写入派单信息，接单状态回到「待接单」，任务仍挂在报价员手上。"""
    p = _project(pid)
    d = {k: payload.get(k, "") for k in _FIELDS}
    d["status"] = "待接单"
    d["reject_reason"] = ""
    d["at"] = _now()
    d["by"] = user
    d["revisions"] = int((STATE.get(pid) or {}).get("revisions", 0)) + 1
    d["accepted_at"] = ""
    d["accepted_by"] = ""
    d["route"] = "iq"                       # 这条是报价员派出去的，拒单要退回他手上
    STATE[pid] = d
    # 派单不办结 assign（正是「待办保持处理中」的来源），只把「踏勘接单」开到踏勘人员那边：
    # 从这一刻起两条待办同时存在 —— 报价员盯着"等接单"，踏勘员那边能接单 / 拒单。
    if p is not None:
        p["_progress"]["survey.assign"] = "active"
        p["_progress"]["survey.accept"] = "active"
        refresh_project(p)
    return d


def accept(pid: str, user: str = "") -> dict[str, Any] | None:
    """踏勘人员接单：派单任务完成 → 报价员待办消失，这条「维护踏勘结果」转为处理中（可填表单）。"""
    d = STATE.get(pid)
    if not d:
        return None
    d["status"] = "已接单"
    d["reject_reason"] = ""
    d["accepted_at"] = _now()
    d["accepted_by"] = user or d.get("person", "")
    p = _project(pid)
    if p is not None:
        p["_progress"]["survey.assign"] = "done"
        p["_progress"]["survey.accept"] = "done"
        p["_progress"]["survey.result"] = "active"
        p["_progress"]["survey.dd"] = "done"
        # 接单后项目卡上的当前任务跟着换人：报价员那条已办结，轮到踏勘技术员填结果
        p["current_task"] = "维护踏勘结果"
        p["current_owner"] = "踏勘技术员（SST）"
        p["waiting_role"] = "SST"
        p["updated"] = _now()
        refresh_project(p)
    return d


def reject(pid: str, reason: str = "", user: str = "") -> dict[str, Any] | None:
    """踏勘人员拒单：记原因。

    - 报价员派出来的（route=iq）：任务退回报价员改派，他那边待办不消失；
    - 演示起点就派好的（route=none）：没有人在等回执，这条待办直接从踏勘技术员列表消失，
      项目退回「待重新分配踏勘人员」。
    """
    d = STATE.get(pid)
    if not d:
        return None
    d["status"] = "已拒单"
    d["reject_reason"] = reason or "现场排期冲突"
    d["accepted_at"] = _now()
    d["accepted_by"] = user or d.get("person", "")
    p = _project(pid)
    if p is not None:
        back_to_iq = d.get("route") == "iq"
        p["_progress"]["survey.assign"] = "active" if back_to_iq else "done"
        p["_progress"]["survey.accept"] = "pending"
        if not back_to_iq:
            p["current_task"] = "待重新分配踏勘人员"
            p["current_owner"] = "内部报价员（IQ）"
            p["waiting_role"] = ""
        p["updated"] = _now()
        refresh_project(p)
    return d


# 走「派单」这条链路的项目（reset 时连项目进度一起退回初始态）
DISPATCH_PIDS = set(INITIAL_PROGRESS)

# 项目卡上的「当前任务 / 负责人 / 等待角色」：accept / reject 会改它，复位时按这张表还原
_INITIAL_CARD: dict[str, tuple[str, str, str]] = {
    "proj-weisheng": ("分配踏勘人员", "内部报价员（IQ）", "IQ"),
}
for _pid in SURVEY_DEMO:
    _INITIAL_CARD[_pid] = ("维护踏勘结果", "踏勘技术员（SST）", "SST")


def reset(pid: str | None = None) -> None:
    """演示 / 回归复位：派单状态回到演示起点（华瑞已接单 / 永泰待接单），项目进度退回初始态。"""
    targets = {pid} if pid else (set(STATE.keys()) | DISPATCH_PIDS)
    for _id in targets:
        STATE.pop(_id, None)
    for _id, seed in _SEED.items():
        if _id in targets:
            STATE[_id] = dict(seed)
    for p in CANNED_PROJECTS:
        if p["id"] not in targets:
            continue
        want = INITIAL_PROGRESS.get(p["id"], {})
        changed = False
        for k, v in want.items():
            if p["_progress"].get(k) != v:
                p["_progress"][k] = v
                changed = True
        card = _INITIAL_CARD.get(p["id"])
        if card:
            task, owner, wait = card
            if (p.get("current_task"), p.get("current_owner"), p.get("waiting_role")) != (task, owner, wait):
                p["current_task"], p["current_owner"], p["waiting_role"] = task, owner, wait
                changed = True
        if changed:
            refresh_project(p)
