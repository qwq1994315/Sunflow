"""待审批：销售提交的 SOP 任务审批（销管视角的收件箱）。

口径说明：
    - 这里只放「销售已提交、等销管审批」的任务单。演示数据不复制表单字段，
      详情页的表单内容由 `/api/approvals/{id}` 从对应项目的 ic.submit 节点实时取，
      所以「提交的内容」和项目详情里看到的是同一份，不会两处打架。
    - 审批流固定两级：发起人（销售）→ 销售管理审批（销管组）→ 结束。
      审批组是按角色圈定的，不按人指派——组里任意一人处理即可。
"""
from __future__ import annotations

from typing import Any

# 销管审批组（组内任一人通过即过）。颜色用于头像底色，前端只拿来画圆圈。
APPROVERS: list[dict[str, str]] = [
    {"name": "Niki", "color": "#2f6bdd"},
    {"name": "HULIN001", "color": "#7c5cf0"},
    {"name": "chengyanyun", "color": "#7c5cf0"},
    {"name": "LAN", "color": "#e0355f"},
    {"name": "qi", "color": "#e0355f"},
    {"name": "Vincenzo", "color": "#e0355f"},
    {"name": "xueling", "color": "#8a8a98"},
    {"name": "jie", "color": "#e8722c"},
    {"name": "Junzhen", "color": "#2f6bdd"},
    {"name": "lei", "color": "#3f7ae0"},
    {"name": "Yankai", "color": "#2f6bdd"},
]

APPROVALS: list[dict[str, Any]] = [
    {
        "id": "AP202611170001",
        "flow": "CRM商机收资任务审批",
        "project_id": "proj-hongfa",
        "project": "宏发机械 · 厂房屋顶光伏",
        "task": "收资、资信初筛",
        "applicant": "陈经理",
        "applicant_key": "chengyanyun",
        "applicant_role": "内部销售经理（ISM）",
        "at": "2026-11-17 10:26",
        "kind": "ic",
        "node": "ic.submit",
        "status": "审批中",
    },
    {
        "id": "AP202611170002",
        "flow": "CRM商机收资任务审批",
        "project_id": "proj-tianma",
        "project": "天马精工 · 屋顶光伏",
        "task": "收资、资信初筛",
        "applicant": "文倩",
        "applicant_key": "qi wenqian",
        "applicant_role": "内部销售经理（ISM）",
        "at": "2026-11-17 09:12",
        "kind": "ic",
        "node": "ic.submit",
        "status": "审批中",
    },
    {
        "id": "AP202611160003",
        "flow": "CRM商机收资任务审批",
        "project_id": "proj-weisheng",
        "project": "威盛包装 · 车棚光伏",
        "task": "收资、资信初筛",
        "applicant": "陈经理",
        "applicant_key": "chengyanyun",
        "applicant_role": "内部销售经理（ISM）",
        "at": "2026-11-16 17:52",
        "kind": "ic",
        "node": "ic.submit",
        "status": "审批中",
    },
    {
        "id": "AP202611160004",
        "flow": "CRM商机收资任务审批",
        "project_id": "proj-shengfeng",
        "project": "盛丰电子 · 屋顶光伏",
        "task": "收资、资信初筛",
        "applicant": "文倩",
        "applicant_key": "qi wenqian",
        "applicant_role": "内部销售经理（ISM）",
        "at": "2026-11-16 11:29",
        "kind": "ic",
        "node": "ic.submit",
        "status": "审批中",
    },
    # 设计方案输出（4.2）→ 解决方案负责人审批。与收资审批分开：销管只看收资，
    # 解决方案负责人只看设计方案，两边收件箱互不串单（2026-11-23 用户口径）。
    {
        "id": "AP202611210001",
        "flow": "CRM设计方案输出审批",
        "project_id": "proj-shengfeng",
        "project": "盛丰电子 · 屋顶光伏",
        "task": "设计方案输出",
        "applicant": "林设计",
        "applicant_key": "lin",
        "applicant_role": "设计人员（DES）",
        "at": "2026-11-21 15:42",
        "kind": "design",
        "node": "assess.design",
        "status": "审批中",
    },
    {
        "id": "AP202611210002",
        "flow": "CRM设计方案输出审批",
        "project_id": "proj-zhonghong",
        "project": "中弘新材 · 厂房屋顶光伏",
        "task": "设计方案输出",
        "applicant": "林设计",
        "applicant_key": "lin",
        "applicant_role": "设计人员（DES）",
        "at": "2026-11-21 11:08",
        "kind": "design",
        "node": "assess.design",
        "status": "审批中",
    },
    {
        "id": "AP202611200003",
        "flow": "CRM设计方案输出审批",
        "project_id": "proj-ruihai",
        "project": "瑞海新材 · 园区屋顶光伏",
        "task": "设计方案输出",
        "applicant": "林设计",
        "applicant_key": "lin",
        "applicant_role": "设计人员（DES）",
        "at": "2026-11-20 16:25",
        "kind": "design",
        "node": "assess.design",
        "status": "审批中",
    },
]


def for_role(role: str) -> list[dict[str, Any]]:
    """按角色分收件箱：销管（sm）只看收资审批，解决方案负责人（sol）只看设计方案审批。

    这两条审批链的审批组不是同一批人（销管组 / 方案负责人），混在一张表里会让
    对方看到不该他审的单子，所以这里按 `kind` 过滤，而不是只判断「有没有权限」。
    """
    if role == "sm":
        return [a for a in APPROVALS if a.get("kind", "ic") == "ic"]
    if role == "sol":
        return [a for a in APPROVALS if a.get("kind") == "design"]
    return []


def design_groups(proj: dict[str, Any] | None,
                  node: dict[str, Any] | None = None) -> dict[str, Any]:
    """设计方案审批的提交内容：字段与「设计方案输出」办理单同源。

    以前这里给的是「提交范围 + 核对点」两段说明（怕 17 个空格子不好看），但审批人
    要审的是设计本身：组件功率、串并结构、容配比、并网电压这些参数，以及物料清单 /
    服务项。所以现在直接拿项目的 4.2 节点（groups 由 design_output 生成、form 由
    design_form_meta 生成）原样回放，只有节点缺失时才退回模板结构 —— 字段名永远
    与办理单一致，审批人和设计人员看到的是同一张单。
    """
    from sunflow.data.form_templates import design_output

    p = proj or {}
    nd = node or {}
    hints = {s.get("t"): s.get("q") for s in (design_output(p) or [])}

    groups: list[dict[str, Any]] = []
    for g in nd.get("groups") or []:
        fields = [{
            "label": f.get("label"),
            "value": f.get("value"),
            "unit": f.get("unit", ""),
            "type": f.get("type", "text"),
            "mode": f.get("mode", ""),
        } for f in (g.get("fields") or [])]
        if fields:
            rule = g.get("rule") or ""
            groups.append({"rule": rule, "hint": hints.get(rule, ""), "fields": fields})
    if not groups:
        for sec in design_output(p) or []:
            groups.append({
                "rule": sec.get("t") or "",
                "hint": sec.get("q") or "",
                "fields": [{
                    "label": f.get("label"), "value": f.get("value"),
                    "unit": f.get("unit", ""), "type": f.get("type", "text"), "mode": "",
                } for f in sec.get("fields") or []],
            })

    form = nd.get("form") or {}
    mats = [r for r in (form.get("materials") or []) if isinstance(r, (list, tuple))]
    svcs = [r for r in (form.get("services") or []) if isinstance(r, (list, tuple))]
    tables = [
        {
            "title": "物料清单",
            "cols": ["物料名称", "物料编码", "单位", "数量", "备注", "规格", "内部型号", "物料描述"],
            # 8 列平分会把规格 / 描述挤成省略号，按办理页的列宽比例给一版（合计 100%）
            "widths": ["17%", "12%", "6%", "7%", "10%", "17%", "12%", "19%"],
            "rows": [[("" if c is None else str(c)) for c in list(r)[:8]] for r in mats],
            "empty": "设计人员尚未录入物料清单",
        },
        {
            "title": "服务项",
            "cols": ["序号", "服务项", "单位", "数量", "备注"],
            "widths": ["6%", "30%", "9%", "9%", "46%"],
            "rows": [[str(i + 1)] + [("" if c is None else str(c)) for c in list(r)[:4]]
                     for i, r in enumerate(svcs)],
            "empty": "设计人员尚未录入服务项",
        },
    ]
    return {"groups": groups, "tables": tables, "bom": form.get("bom") or ""}


def get(aid: str) -> dict[str, Any] | None:
    return next((a for a in APPROVALS if a["id"] == aid), None)


def flow_of(a: dict[str, Any]) -> list[dict[str, Any]]:
    """审批流：发起人 → 审批环节 → 结束。

    收资审批的审批环节是销管组（组内任一人处理即可）；设计方案审批的审批环节
    是解决方案负责人（周方案）。两条链共用同一套渲染，只有环节标题 / 审批人不同。
    """
    design = a.get("kind") == "design"
    return [
        {
            "kind": "start",
            "title": "发起人",
            "at": a["at"] + ":16",
            "people": [{"name": a["applicant"],
                        "color": "#7c5cf0" if design else "#5b5bd6"}],
            "note": a.get("applicant_role", ""),
        },
        {
            "kind": "doing",
            "title": "解决方案负责人审批" if design else "销售管理审批",
            "at": a["at"] + ":17",
            "status": a["status"],
            "people": ([{"name": "周方案", "color": "#7c5cf0"}] if design else APPROVERS),
            "note": "解决方案负责人审批 · 周方案" if design else "组内任意一人处理即可",
        },
        {"kind": "end", "title": "结束", "at": "", "people": [], "note": ""},
    ]


# ---------------------------------------------------------------------------
# 项目详情 · 子任务级审批（2026-11-20）
#
# 口径：不是所有子任务都走审批。目前只有两条：
#   - ic.submit（1.1 收资、资信初筛）→ 销售管理审批
#   - assess.design（4.2 设计方案输出）→ 解决方案负责人审批
# 其余子任务点「审批」显示空态。审批流固定三级：发起人 → 审批环节 → 结束，
# 状态跟节点状态走（done = 审批通过，active = 审批中，pending = 还没发起）。
# ---------------------------------------------------------------------------
TASK_APPROVAL: dict[str, dict[str, Any]] = {
    "ic.submit": {
        "flow": "CRM商机收资任务审批",
        "stage": {
            "name": "销售管理审批",
            "role": "销管（SM）",
            "approver": "吴销管",
            "color": "#2f6bdd",
            "advice": "同意",
        },
        "note": "收资资料齐备 · 资信初筛无异常",
    },
    "assess.design": {
        "flow": "CRM设计方案输出审批",
        "stage": {
            "name": "解决方案负责人审批",
            "role": "解决方案负责人（SOL）",
            "approver": "周方案",
            "color": "#7c5cf0",
            "advice": "同意，转方案编制",
        },
        "note": "排布与单线符合踏勘实测 · 结构复核满足承载要求",
    },
}

# 各项目这两条任务的发起 / 审批时间（演示固定值，避免每次刷新时间乱跳）
_APPROVAL_AT: dict[str, dict[str, tuple[str, str]]] = {
    "proj-hongfa": {"ic.submit": ("2026-11-17 10:26:14", "2026-11-17 10:34:02")},
    "proj-tianma": {"ic.submit": ("2026-11-14 09:41:02", "2026-11-14 10:07:38"),
                    "assess.design": ("2026-11-17 14:12:20", "2026-11-17 16:35:47")},
    "proj-shengfeng": {"ic.submit": ("2026-09-29 15:08:11", "2026-09-29 16:02:44"),
                       "assess.design": ("2026-11-16 10:05:33", "2026-11-16 11:48:09")},
    "proj-zhonghong": {"ic.submit": ("2026-09-23 11:20:07", "2026-09-23 13:40:52"),
                       "assess.design": ("2026-11-19 09:32:18", "2026-11-19 11:15:26")},
    "proj-ruihai": {"ic.submit": ("2026-08-28 17:12:45", "2026-08-30 09:26:31"),
                    "assess.design": ("2026-11-12 14:03:59", "2026-11-12 15:47:12")},
    "proj-hengli": {"ic.submit": ("2026-08-21 10:44:03", "2026-08-21 11:33:27"),
                    "assess.design": ("2026-11-14 09:18:44", "2026-11-14 10:52:05")},
    "proj-liansheng": {"ic.submit": ("2026-08-15 16:29:38", "2026-08-16 09:11:52"),
                       "assess.design": ("2026-11-13 15:22:10", "2026-11-13 16:58:30")},
}
_DEFAULT_AT = ("2026-11-18 09:20:00", "2026-11-18 10:36:00")


def _who(name: str, role: str, color: str) -> dict[str, str]:
    return {"name": name, "role": role, "color": color}


def task_approval(project: dict[str, Any], key: str, status: str) -> dict[str, Any] | None:
    """子任务审批流：发起的节点才返回，其余给 None（前端显示「暂无数据」）。"""
    cfg = TASK_APPROVAL.get(key)
    if cfg is None or status not in ("done", "active", "review"):
        return None

    pid = project.get("id", "")
    ats = _APPROVAL_AT.get(pid, {})
    submitted, decided = ats.get(key, _DEFAULT_AT)
    # 本次会话里刚提交（status=review）的单子用真实提交时间，别拿演示固定值糊过去，
    # 否则会出现「今天提交、抽屉里写着上礼拜发起」这种穿帮。
    dyn = (project.get("_approval_at") or {}).get(key)
    if dyn:
        submitted, decided = dyn, ""
    passed = status == "done"
    stage = cfg["stage"]

    if key == "ic.submit":
        applicant = project.get("sales_owner") or "陈经理"
        applicant_role = "内部销售经理（ISM）"
        applicant_color = "#5b5bd6"
    else:
        applicant = "林设计"
        applicant_role = "设计人员（DES）"
        applicant_color = "#7c5cf0"

    steps: list[dict[str, Any]] = [
        {
            "kind": "start",
            "title": "发起人",
            "at": submitted,
            "status": "done",
            "people": [_who(applicant, applicant_role, applicant_color)],
            "note": "",
        },
        {
            "kind": "approve",
            "title": stage["name"],
            "at": decided or submitted,
            "status": "done" if passed else "running",
            "result": "审批通过" if passed else "审批中",
            "advice": stage["advice"] if passed else "",
            "people": [_who(stage["approver"], stage["role"], stage["color"])],
            "note": "",
        },
        {
            "kind": "end",
            "title": "结束",
            "at": decided if passed else "",
            "status": "done" if passed else "pending",
            "people": [],
            "note": "",
        },
    ]

    return {
        "flow": cfg["flow"],
        "no": "AP" + submitted[:10].replace("-", "") + pid[-4:].upper(),
        "status": "passed" if passed else "running",
        "statusText": "审批通过" if passed else "审批中",
        "submittedAt": submitted,
        "decidedAt": decided if passed else "",
        "steps": steps,
        "note": cfg["note"],
    }
