"""待办：把「所有项目里等我处理的节点」算出来，而不是只取引擎当前那一个节点。

为什么不能只看引擎：
    LangGraph 的共享旅程只有一条，同一时刻只能停在一个节点。但真实销售同时跟多个项目——
    宏发等我交初步沟通、天马等我签报价、威盛等我收尽调、恒力等我签意向、联盛等我收口签约。
    待办若只取「引擎当前等待」，其余项目里等我的活就全被藏起来（页面上看起来「一个待办都没有」）。
    所以待办 = Σ 项目里 status=active 且负责人是我 的节点（引擎实时项目 + 演示项目）。

每条待办必须说清「为什么现在轮到你了」：
    meta  = 硬信息（已停留 2 天 / 报价已提交 / 意向合同已双签）
    hint  = 交接语义（谁把什么递到你手上、还差什么、办完打开哪一步）
    否则待办只剩下一个任务名，谁也不知道点进去要干什么。

「录入线索」永远不进待办：它是人主动发起的事（名片到手了才录入），不存在「等着你处理」。
"""
from __future__ import annotations

from typing import Any

from sunflow.data.projects import CANNED_PROJECTS, task_roles
from sunflow.sops.meta import PRE_LABELS, TASK_LABELS, TASK_ORDER

# 展示顺序 = SOP 推进顺序（先转商机、再初步沟通…），不按停留天数：
# 销售是按「这条商机走到哪一步」理解待办的，不是按一个抽象分数。
SEQ: dict[str, int] = {"lead": -3, "convert": -2}
for _i, _k in enumerate(TASK_ORDER):
    SEQ[_k] = _i

# 引擎实时项目（华威科技）的待办语义；演示项目的语义写在 data/projects.py 的 _todos。
LIVE_SPEC: dict[str, dict[str, Any]] = {
    "convert": {
        "days": 3, "flag": "🆕", "action": "去转商机", "meta": "线索停留 3 天",
        "hint": "线索已确认未转商机 · 转商机后锁 SOP 并自动排任务",
    },
    "ic.submit": {
        "days": 1, "flag": "📞", "action": "去沟通", "meta": "引擎实时 · 等你提交",
        "hint": "客户档案/电费账单已静默带入 · 确认收资项后提交销管审核",
    },
    "quote.claim": {
        "days": 1, "flag": "🙋", "action": "去认领", "meta": "引擎实时 · 报价任务待认领",
        "hint": "报价任务对适用范围内的内部报价员开放 · 认领后你就是这条商机的任务负责人",
    },
    "quote.generate": {
        "days": 1, "flag": "🧮", "action": "去出报价", "meta": "引擎实时 · 等你生成报价单",
        "hint": "按 PPA 双目标配比生成报价单 · 计算项可点「AI 计算」复算",
    },
    "quote.sign": {
        "days": 1, "flag": "✍️", "action": "去签署", "meta": "引擎实时 · 报价已生成",
        "hint": "客户回签件到手后登记双签日期与采用版本 · 签完自动分配踏勘",
    },
    "survey.assign": {
        "days": 1, "flag": "🧭", "action": "去分配", "meta": "引擎实时 · 报价已签署",
        "hint": "分配踏勘给踏勘技术员 · 负责人继承报价最终任务人",
    },
    "survey.accept": {
        "days": 1, "flag": "🧰", "action": "去接单", "meta": "引擎实时 · 踏勘任务已分配",
        "hint": "接单前分配任务保持未完成 · 接单后约定现场踏勘时间",
    },
    "survey.result": {
        "days": 1, "flag": "📐", "action": "去回填", "meta": "引擎实时 · 现场实测中",
        "hint": "回填实测数据 · 与尽调支线汇合后开启综合评估",
    },
    "survey.dd": {
        "days": 1, "flag": "🗂", "action": "去收资", "meta": "引擎实时 · 与踏勘并行",
        "hint": "与踏勘支线并行 · 收齐后与踏勘结果一起开综合评估",
    },
    "contract.sign": {
        "days": 1, "flag": "📜", "action": "去签署", "meta": "引擎实时 · PM 已立项",
        "hint": "意向合同模板已带入报价 · 双签后进签约完成",
    },
    "closing.sign": {
        "days": 1, "flag": "🏁", "action": "去办结", "meta": "引擎实时 · 正式合同已双签",
        "hint": "签约收尾核对 · AI 已给出完成摘要与遗留事项，核对后办结即归档成单",
    },
}

# 其他角色/其他节点的通用语义：至少要让人知道「点开是什么、办完发生什么」
GENERIC_SPEC: dict[str, Any] = {
    "days": 1, "flag": "🚨", "action": "去办理", "meta": "引擎实时 · 等你办理",
    "hint": "引擎实时旅程停在你这一步 · 点开看 AI 预填，确认即办结并推进下一环节",
}

# 演示项目待办按角色开放：内部销售经理（本链路主视角）+ 内部报价员 / 踏勘技术员
# （测算与报价整段归报价员、踏勘和尽调归报价员 ∥ 踏勘技术员，2026-11-04 口径）
# 2026-11-20：设计人员（DES）承接「解决方案输出」（中弘新材 · 综合评估），一并开放
DEMO_ROLES = {"ISM", "IQ", "SST", "DES", "PM"}


def _item(project_id: str, project: str, customer: str, task: str, label: str,
          stage: str, owner: str, spec: dict[str, Any], live: bool,
          extra: dict[str, Any] | None = None) -> dict[str, Any]:
    days = spec.get("days", 1)
    item: dict[str, Any] = {
        "id": f"{project_id}:{task}",
        "project_id": project_id,
        "project": project,
        "customer": customer,
        "task": task,
        "label": label,
        "stage": stage,
        "owner": owner,
        "live": live,
        "days": days,
        # 待办状态：只有「还没接单的踏勘任务」是待接单（列表里只给接单 / 拒单两个动作，
        # 点不进表单）；其余都是处理中。
        "status": "待接单" if task == "survey.accept" else "处理中",
        "flag": spec.get("flag", "🚨"),
        "action": spec.get("action", "去处理"),
        "meta": spec.get("meta") or f"已停留 {days} 天",
        "hint": spec.get("hint", ""),
        "seq": SEQ.get(task, 99),
    }
    if extra:
        item.update(extra)
    return item


def _dispatch_spec(pid: str, spec: dict[str, Any]) -> dict[str, Any]:
    """把派单状态翻译成待办上的一句话（这决定「为什么现在还在我手上」）。"""
    try:
        from sunflow.data.dispatch import of as dispatch_of
    except Exception:                       # 数据层不可用时保持原样，不影响其它待办
        return spec
    d = dispatch_of(pid)
    if not d:
        return spec
    who = d.get("person") or "踏勘人员"
    at = d.get("at") or ""
    if d.get("status") == "已拒单":
        return {**spec, "days": 1, "flag": "↩️", "action": "去改派",
                "meta": f"{who} 已拒单 · {d.get('reject_reason') or '未填写原因'}",
                "hint": "改选人员或排期后重新派单 · 接单前任务一直挂在你手上"}
    if d.get("status") == "已接单":
        return spec                          # 接单后 assign 已 done，正常不会再走到这里
    return {**spec, "days": 1, "flag": "⏳", "action": "去改派",
            "meta": f"已派单 {at} · 等待 {who} 接单",
            "hint": "接单前可随时改人 / 改期后重新派单 · 接单后本任务自动完成"}


def demo_todos(role: str) -> list[dict[str, Any]]:
    """演示项目里「等我处理」的节点。"""
    r = (role or "").upper()
    if r not in DEMO_ROLES:
        return []
    out: list[dict[str, Any]] = []
    for p in CANNED_PROJECTS:
        for t in p.get("timeline", []):
            key = t.get("key", "")
            if t.get("status") != "active" or r not in task_roles(key):
                continue
            spec = (p.get("_todos") or {}).get(key, {})
            # 踏勘派单：派出去但对方还没接单时，这条待办仍挂在报价员手上，
            # 文案要跟着派单状态走（未派 / 已派待接 / 被拒），否则点进去像是没派过。
            if key == "survey.assign":
                spec = _dispatch_spec(p["id"], spec)
            out.append(_item(
                p["id"], p["name"], p["customer"], key, t["label"], t["stage"], t["owner"],
                spec, False,
                {"amount": p.get("amount"), "capacity": p.get("capacity"),
                 "updated": p.get("updated")},
            ))
    return out


def _role_extra_todos(role: str) -> list[dict[str, Any]]:
    """角色专属的额外演示待办（demo_todos 只对 ISM / IQ / SST 开放）。

    盛丰的「法务合规评估」节点虽已回到 active，但 FL 不在 DEMO_ROLES 里，
    不会从项目节点自动拿到待办。这里按业务事实补这一条，让法务视角有
    「今日待办 / 待办任务」可点进新办理单；build() 按 id 去重，不会重复。
    """
    r = (role or "").upper()
    if r != "FL":
        return []
    p = next((x for x in CANNED_PROJECTS if x.get("id") == "proj-shengfeng"), None)
    if not p:
        return []
    spec = {
        "days": 1,
        "flag": "⚖️",
        "action": "去评估",
        "meta": "合同模版待选定 · AI 待初评",
        "hint": "先选合同模版 → 点「AI 自动评估」→ 逐项核对结论、证据索引与待核问题后提交",
    }
    return [_item(
        p["id"], p["name"], p["customer"], "assess.legal", "法务合规评估",
        "综合评估", "法务（FL）", spec, False,
        {"amount": p.get("amount"), "capacity": p.get("capacity"),
         "updated": p.get("updated")},
    )]


def live_todos(live: dict[str, Any], waiting: list[str], role: str) -> list[dict[str, Any]]:
    """引擎实时旅程里「等我处理」的节点（华威科技）。"""
    r = (role or "").upper()
    by_key = {t.get("key"): t for t in live.get("timeline", [])}
    out: list[dict[str, Any]] = []
    for key in waiting or []:
        if key == "lead" or r not in task_roles(key):
            continue
        t = by_key.get(key, {})
        spec = LIVE_SPEC.get(key) or GENERIC_SPEC
        label = t.get("label") or TASK_LABELS.get(key) or PRE_LABELS.get(key, key)
        stage = t.get("stage") or PRE_LABELS.get(key, "")
        owner = t.get("owner") or "内部销售经理（ISM）"
        short = str(live.get("customer") or "华威科技").split("（")[0]
        out.append(_item(
            "live", live.get("name", "华威科技"), short,
            key, label, stage, owner, spec, True,
            {"amount": live.get("amount"), "capacity": live.get("capacity"),
             "updated": live.get("updated")},
        ))
    return out


def build(role: str, live: dict[str, Any], waiting: list[str]) -> dict[str, Any]:
    """本角色的全部待办（引擎实时排在前面，同一任务按停留时长降序）。"""
    todos = live_todos(live, waiting, role) + demo_todos(role)
    # 角色专属待办：与已算出的待办同 id 时让位给真实的那条，不重复列
    seen = {t["id"] for t in todos}
    for t in _role_extra_todos(role):
        if t["id"] not in seen:
            todos.append(t)
            seen.add(t["id"])
    # 设计人员的待办卡按钮统一「去处理」：不再按节点细分「去出图 / 去编制」，
    # 新增的 DES 节点也不用再回来改文案（2026-11-20 定稿）。
    if (role or "").upper() == "DES":
        for t in todos:
            if t.get("status") != "待接单":
                t["action"] = "去处理"
    todos.sort(key=lambda x: (x["seq"], -x["days"]))
    return {
        "role": (role or "").upper(),
        "count": len(todos),
        "todos": todos,
        "empty_hint": "当前没有流转到你手上的节点 · 流程到达时会自动出现在这里",
    }
