"""端到端冒烟测试：不依赖 pytest，可直接 `python -m tests.test_flow`。"""
from __future__ import annotations

import sys

from sunflow.cli import run_journey
from sunflow.sops import NODE_ORDER, TASK_ORDER
from sunflow.sops.meta import SOP_TASKS


def test_full_journey() -> None:
    state = run_journey(interactive=False, verbose=False)

    # 1. 前置完成 + SOP 模板匹配生效
    assert state.get("converted") is True, "线索未转商机"
    assert state.get("sop_template") == "商机-意大利_车棚_SOP V18", "SOP 模板匹配规则未生效"

    # 2. 全部子任务办结（TASK_ORDER 全量）且 6 阶段各自收口
    node_status = state.get("node_status", {})
    for key in TASK_ORDER:
        assert node_status.get(key) == "done", f"子任务 {key} 未办结: {node_status.get(key)}"

    # 3. 全流程办结
    assert state.get("signed") is True, "未签约归档"
    opp = (state.get("world") or {}).get("opportunity") or {}
    assert opp.get("stage") == "签约完成"

    # 4. 溯源完备：所有预填字段都带 provenance（手动字段指向 SRC-NONE）
    fills = state.get("fills", {})
    assert len(fills) >= 40, f"字段数异常: {len(fills)}"
    no_prov = [n for n, f in fills.items() if f.get("provenance") is None]
    assert not no_prov, f"存在无溯源字段: {no_prov}"

    # 5. 关键规则命中抽查
    assert fills["lead_name"]["value"] == "华威科技 · 车棚光伏意向项目"
    assert fills["lead_name"]["provenance"]["ref_id"] == "CARD-001"
    assert fills["annual_usage"]["provenance"]["ref_id"] == "BILL-001"
    assert fills["ppa_price"]["mode"] == "calc"
    assert fills["irr"]["value"] == 8.6 and fills["irr"]["provenance"]["ref_id"] == "RULE-IRR"
    assert fills["missing_docs"]["mode"] == "manual"
    assert fills["contract_no"]["value"] == "CT-2026-0421"

    # 6. 新增子任务规则命中抽查（销管审核 / 报价签署 / 并行评估 / 投决立项）
    assert fills["ic_review_result"]["value"] == "通过" and fills["ic_review_result"]["provenance"]["ref_id"] == "RULE-IC-REVIEW"
    assert fills["quote_sign_status"]["value"] == "已签署"
    assert fills["solution_version"]["value"] == "意大利车棚解决方案 v2"
    assert fills["legal_result"]["provenance"]["ref_id"] == "SOL-DOC"
    assert fills["finance_result"]["mode"] == "suggest"
    assert fills["decision_result"]["value"] == "通过"
    assert fills["approve_result"]["value"] == "立项"

    # 7. 事件流完整：HITL 确认 17 + 系统自动 4 + 门禁 5 + 办结 1
    events = state.get("events", [])
    types = [e["type"] for e in events]
    # HITL 确认事件 = 正式 SOP 全部非 auto 任务 + 前置流 lead/convert 两节点
    hitl_tasks = sum(1 for t in SOP_TASKS if not t.auto)
    assert types.count("node_confirmed") == hitl_tasks + 2, f"任务确认事件数异常: {types.count('node_confirmed')}"
    assert types.count("task_auto") == 4, f"自动任务事件数异常: {types.count('task_auto')}"  # 认领 + 分配踏勘 + 接单（折叠代发） + 分配解决方案人员
    assert types.count("gate_passed") == 5, f"门禁事件数异常: {types.count('gate_passed')}"
    assert types.count("sop_done") == 1
    assert types.count("sop_matched") == 1
    # 认领/负责人继承语义在事件文本中可查
    joined = " ".join(e.get("text", "") for e in events)
    assert "认领" in joined and "继承" in joined, "认领制/负责人继承未体现"
    # 8. 并行汇合语义：踏勘链与尽调收资、法务与财务均有支线等待事件；门禁无重复
    assert types.count("branch_wait") == 4, f"并行支线等待事件数异常: {types.count('branch_wait')}"
    gates = [e["to_node"] for e in events if e["type"] == "gate_passed"]
    assert len(gates) == len(set(gates)) == 5, f"门禁事件重复或缺失: {gates}"

    print(f"✓ 全部断言通过：{len(TASK_ORDER)} 子任务办结（踏勘链∥尽调、法务∥财务双并行） · {len(fills)} 字段全溯源 · 规则命中正确")


if __name__ == "__main__":
    test_full_journey()
    sys.exit(0)
