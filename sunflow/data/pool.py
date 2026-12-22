"""任务认领/分配池：审批通过之后、还没人认领的那一段。

为什么要有池子而不是直接派人：
    报价任务 / 踏勘任务对「适用范围内的所有内部报价员 / 踏勘技术员」开放，系统不预先指派
    具体的人——谁认领归谁，认领人即这条商机的任务负责人。认领之后该任务离开池子、
    生成一条待办，后续办理与留痕都挂在认领人名下。

状态为什么不另建一张表：
    池子里的可见性 = 项目带 _pool 且没人认领；待办里的可见性 = 节点 active 且角色匹配。
    认领只做一件事——把「认领」节点置 done、「下一步」节点置 active，于是项目自动从池子
    消失、自动出现在认领人的待办里。两处口径同源，不会出现「池里没了、待办也没有」。

池子随角色变：
    内部报价员（IQ）看到的是「生成报价单（报价测算）」，对应 quote.claim → quote.generate；
    踏勘技术员（SST）看到的是「现场踏勘（踏勘回填）」，对应 survey.accept → survey.result。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sunflow.data.projects import (
    CANNED_PROJECTS, POOL_APPLY, _POOL_SEED, _pool_project, refresh_project,
)

# 角色 → 池子类型（没有池子权限的角色不在这张表里，首页也不会出现这个页签）
POOL_ROLES: dict[str, str] = {"iq": "quote", "sst": "survey"}

# 认领要推进的两个节点：认领节点置 done、下一步节点置 active（active = 停在负责人手上）
CLAIM_PATH: dict[str, tuple[str, str]] = {
    "quote": ("quote.claim", "quote.generate"),
    "survey": ("survey.accept", "survey.result"),
}

# 认领后项目列表/首页上显示的任务与责任人
AFTER: dict[str, tuple[str, str, str]] = {
    "quote": ("生成报价单", "内部报价员（IQ）", "IQ"),
    "survey": ("维护踏勘结果", "踏勘技术员（SST）", "SST"),
}

MEMBER: dict[str, str] = {"quote": "内部报价员", "survey": "踏勘技术员"}

# 池子空了说什么：按池子类型说人话，别把「生成报价单（报价测算）」硬塞进句子里
EMPTY_HINT: dict[str, str] = {
    "quote": "池子已清空 · 有新的报价任务审批通过后会自动出现在这里",
    "survey": "池子已清空 · 有新的踏勘任务分配下来后会自动出现在这里",
}


def role_kind(role: str) -> str | None:
    """本角色能认领哪类任务；没有池子权限返回 None。"""
    return POOL_ROLES.get((role or "").lower())


def _claimed_by(p: dict[str, Any]) -> str:
    return str((p.get("_pool_state") or {}).get("by") or "")


def _short(ts: str) -> str:
    """池子列表的时间列只到「月-日 时:分」（年份在同一个审批季里没信息量）。"""
    s = str(ts or "")
    return s[5:16] if len(s) >= 16 else s


def _row(p: dict[str, Any]) -> dict[str, Any]:
    pool = p.get("_pool") or {}
    at = pool.get("pool_at") or pool.get("approved_at") or ""
    try:
        days = max(1, (datetime.now() - datetime.strptime(str(at)[:10], "%Y-%m-%d")).days)
    except ValueError:
        days = 1
    who = _claimed_by(p)
    return {
        "id": p["id"],
        "name": p.get("name") or p.get("customer"),
        "customer": p.get("customer"),
        "type": pool.get("type") or "屋顶",
        "apply": pool.get("apply") or "",
        "kind": pool.get("kind") or "",
        "sales": pool.get("sales") or p.get("sales_owner") or "",
        "time_label": pool.get("time_label") or "审批通过时间",
        "pool_at": _short(at),
        "days": days,
        "owner_label": pool.get("owner_label") or POOL_APPLY.get(pool.get("kind") or "quote", {}).get("owner_label", ""),
        "owner": who,
        "capacity": p.get("capacity") or "",
        "code": p.get("code") or "",
        "approved_at": pool.get("approved_at") or "",
        "assigned_at": pool.get("assigned_at") or "",
    }


def pool_items(role: str) -> list[dict[str, Any]]:
    """本角色池子里还没被认领的任务（按进池时间正序：先来的先被人看到）。"""
    kind = role_kind(role)
    if not kind:
        return []
    rows = [
        _row(p) for p in CANNED_PROJECTS
        if (p.get("_pool") or {}).get("kind") == kind and not _claimed_by(p)
    ]
    rows.sort(key=lambda r: r.get("pool_at") or "")
    return rows


def pool_of(role: str) -> dict[str, Any]:
    """池子页签的一份完整载荷：行 + 列名 + 申请类型可选项（下拉框直接用）。"""
    kind = role_kind(role)
    rows = pool_items(role)
    meta = POOL_APPLY.get(kind or "", {})
    return {
        "role": (role or "").lower(),
        "kind": kind,
        "owner_label": meta.get("owner_label", ""),
        "time_label": meta.get("time_label", "审批通过时间"),
        "applies": [meta["apply"]] if meta.get("apply") else [],
        "rows": rows,
        "count": len(rows),
        "empty_hint": EMPTY_HINT.get(kind or "", "当前角色没有任务认领权限"),
    }


def claim(role: str, pid: str, user: str = "") -> dict[str, Any]:
    """认领：任务离开池子，在认领人名下生成一条待办。"""
    kind = role_kind(role)
    if not kind:
        raise PermissionError("当前角色没有任务认领权限")
    p = next((x for x in CANNED_PROJECTS if x["id"] == pid), None)
    if p is None or (p.get("_pool") or {}).get("kind") != kind:
        raise KeyError(pid)
    if _claimed_by(p):
        raise ValueError("这条任务已被别人认领")

    claim_key, next_key = CLAIM_PATH[kind]
    task, owner, wait_role = AFTER[kind]
    me = (user or "").strip() or ("李工" if kind == "quote" else "赵工")
    now = datetime.now()
    stamp = now.strftime("%m-%d %H:%M")

    p["_progress"][claim_key] = "done"
    p["_progress"][next_key] = "active"
    p["_pool_state"] = {"by": me, "at": stamp}
    p.setdefault("_notes", {})[claim_key] = (
        f"{stamp} 从【{MEMBER[kind]}任务池】认领 · 认领人即这条商机的任务负责人"
    )
    # 列表与首页读的是这几个字段，认领后要跟着节点一起变，否则项目页还写着「待认领」
    p["current_task"] = task
    p["current_owner"] = owner
    p["waiting_role"] = wait_role
    p["updated"] = "刚刚"
    p["task_days"] = 0
    p["status"] = "进行中"
    p["_pool"] = {**(p.get("_pool") or {}), "claimed_by": me, "claimed_at": stamp}
    refresh_project(p)

    return {
        "ok": True,
        "id": pid,
        "claimed_by": me,
        "task": task,
        "todo_id": f"{pid}:{next_key}",
        "pool": pool_of(role),
    }


def reset() -> int:
    """演示 / 探针用：把池子里的项目恢复成「刚进池、还没人认领」。

    认领是进程内的状态（演示数据没有库），所以跑完演示或回归要能一键回到初始：
    直接按种子重建项目再重算派生数据，比逐字段回滚可靠——不会漏掉哪个字段。

    只重建「报价任务池」：踏勘任务 2026-11-17 起不走池子（改成派单 → 接单，
    由 data/dispatch.py 管状态），按种子重建会把那两条待办打回「待认领」，所以跳过。
    """
    n = 0
    for i, p in enumerate(CANNED_PROJECTS):
        if not (p.get("_pool") or {}):
            continue
        if (p.get("_pool") or {}).get("kind") != "quote":
            continue
        seed = next((s for s in _POOL_SEED if s["id"] == p["id"]), None)
        if not seed:
            continue
        CANNED_PROJECTS[i] = refresh_project(_pool_project(seed))
        n += 1
    return n
