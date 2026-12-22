"""CLI：端到端演示完整旅程。

用法：
    python -m sunflow.cli demo            # 自动确认模式（demo 剧本）
    python -m sunflow.cli demo -i         # 交互模式：每个节点人工确认/修改
    python -m sunflow.cli sources         # 查看来源库（溯源实体）
    python -m sunflow.cli rules           # 查看规则库清单
    python -m sunflow.cli serve           # 以 Web 产品运行（FastAPI + 前端表单）
"""
from __future__ import annotations

import argparse
import sys
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from sunflow.data.seed import get_seed
from sunflow.rules import build_default_engine
from sunflow.sops import NODE_LABELS, NODE_ORDER, TASK_LABELS, TASK_ORDER, build_opportunity_sop, build_preflow

LINE = "─" * 66


def _fmt_fill(d: dict[str, Any]) -> str:
    mode = d.get("mode", "manual")
    badge = {"silent": "静默", "suggest": "建议", "calc": "计算", "manual": "手动"}[mode]
    prov = d.get("provenance")
    if prov:
        src = f"  ← {prov.get('title', '')} [{prov.get('ref_id')} · {prov.get('verdict')}]"
    else:
        src = "  ←（无数据源）"
    val = d.get("value")
    val_s = "（待录入）" if val in (None, "") else str(val)
    mark = "✓" if d.get("confirmed") else "·"
    return f"   {mark} [{badge}] {d.get('label')}: {val_s}{src}"


def _interrupt_payload(intr: Any) -> dict[str, Any]:
    value = getattr(intr, "value", None)
    if value is None and isinstance(intr, (list, tuple)):
        value = intr[0].value if intr else None
    return value if isinstance(value, dict) else {}


def _render_interrupt(intr: Any) -> None:
    p = _interrupt_payload(intr)
    print(f"\n{LINE}")
    print(f"⏸ 节点「{p.get('label', '')}」 · 负责：{p.get('owner', '')}")
    print(f"   {p.get('intro', '')}")
    for f in p.get("fields", []):
        print(_fmt_fill(f))
    print(LINE)


def _human_answer(intr: Any) -> dict[str, Any]:
    _render_interrupt(intr)
    edits: dict[str, Any] = {}
    while True:
        line = input("确认完成本节点？(回车=确认 / 字段名=值 修改 / q=退出): ").strip()
        if not line:
            return {"edits": edits}
        if line.lower() in ("q", "quit"):
            sys.exit(0)
        if "=" in line:
            k, v = line.split("=", 1)
            edits[k.strip()] = v.strip()
            print(f"   已暂存修改：{k.strip()} = {v.strip()}")
        else:
            print("   格式：字段名=值（可连续多行），直接回车确认。")


def _drive(graph: Any, init_state: dict[str, Any], thread: str,
           interactive: bool) -> dict[str, Any]:
    """驱动一张带 interrupt 的图直到结束，返回最终状态值。

    并行任务（法务 ∥ 财务）会同时挂起两个 interrupt：逐个渲染，
    并按 {interrupt_id: answer} 映射一次性恢复。
    """
    from sunflow.sops.driver import pending_interrupts, resume_command
    cfg = {"configurable": {"thread_id": thread}}
    state = graph.invoke(init_state, cfg)
    for _ in range(64):  # 安全护栏
        intrs = pending_interrupts(graph, cfg)
        if not intrs:
            return state
        answer = {"edits": {}}
        for i in intrs:
            if interactive:
                answer = _human_answer(i)   # 并行场景逐个确认（edits 合并到同一 answer）
            else:
                _render_interrupt(i)
                print("   ✅ demo 自动确认（-i 可人工修改任意预填值）\n")
        state = graph.invoke(resume_command(intrs, answer), cfg)
    raise RuntimeError("interrupt 循环异常（>64 次确认）")


def _print_events(state: dict[str, Any]) -> None:
    for ev in state.get("events", []):
        t = ev.get("type", "")
        if t == "task_auto":
            print(f"  ⚙ {ev['text']}")
        elif t == "gate_passed":
            print(f"  🚪 {ev['text']}")
        elif t == "node_confirmed":
            edits = f" · 人工修改 {ev['edited']}" if ev.get("edited") else ""
            print(f"  ✓ 「{ev['label']}」办结（{ev['owner']}）{edits}")
            print(f"    预填构成：静默 {ev['silent']} / 建议 {ev['suggest']} / 计算 {ev['calc']} / 手动 {ev['manual']}"
                  f" · 溯源：real {ev['provenance_real']} / infer {ev['provenance_infer']}")
        elif t == "handoff":
            print(f"  ⇢ {ev['text']}")
        elif t == "sop_matched":
            print(f"  🧩 {ev['text']}")
        elif t == "sop_done":
            print(f"  🏁 {ev['text']}")
        elif t == "milestone":
            print(f"  ● {ev['text']}")


def _stats(state: dict[str, Any]) -> None:
    fills = state.get("fills", {})
    modes = {"silent": 0, "suggest": 0, "calc": 0, "manual": 0}
    verdicts = {"real": 0, "infer": 0, "none": 0}
    for f in fills.values():
        modes[f.get("mode", "manual")] += 1
        prov = f.get("provenance")
        if prov is None or prov.get("kind") == "manual":
            verdicts["none"] += 1
        else:
            verdicts[prov.get("verdict", "infer")] += 1
    print(f"\n{LINE}")
    print("统计：字段共 %d 项 · 静默 %d / 建议 %d / 计算 %d / 手动 %d" % (
        len(fills), modes["silent"], modes["suggest"], modes["calc"], modes["manual"]))
    print("溯源：有原始记录 %d · AI 推断 %d · 无数据源 %d" % (
        verdicts["real"], verdicts["infer"], verdicts["none"]))
    opp = (state.get("world") or {}).get("opportunity") or {}
    print(f"结论：商机 {opp.get('name', '-')} · {opp.get('sop_template', '-')} · signed={state.get('signed', False)}")
    print(LINE)


def run_journey(interactive: bool = False, verbose: bool = True) -> dict[str, Any]:
    """跑完整旅程：前置流 → 正式 SOP，返回最终状态（供测试断言）。"""
    world, _ = get_seed()
    init: dict[str, Any] = {"seed": "huawei", "world": world, "fills": {}, "events": [], "node_status": {}}

    if verbose:
        print("=" * 66)
        print("SunFlow AI-Native · 端到端旅程（LangGraph SOP + 规则库 + 溯源）")
        print("=" * 66)
        print("\n【前置 · 线索流转】录入线索 → 线索转商机（独立于正式 SOP）")

    pre_graph = build_preflow(checkpointer=MemorySaver())
    pre_state = _drive(pre_graph, init, "pre", interactive)
    if verbose:
        _print_events(pre_state)
        print("\n【正式 SOP · 6 阶段 · 20 子任务】" + " ⇢ ".join(NODE_LABELS[k] for k in NODE_ORDER))

    sop_state = dict(pre_state)
    sop_state.setdefault("node_status", {})
    sop_graph = build_opportunity_sop(checkpointer=MemorySaver())
    final = _drive(sop_graph, sop_state, "sop", interactive)
    if verbose:
        _print_events(final)
        _stats(final)
    return final


def cmd_sources() -> None:
    _, lib = get_seed()
    print(f"来源库（{len(lib.all())} 条溯源实体）：")
    for s in lib.all():
        conf = f" · 置信 {s.confidence:.2f}" if s.confidence is not None else ""
        print(f"  [{s.ref_id}] {s.title} · {s.kind.value} · {s.verdict}{conf}")
        for line in s.excerpt[:2]:
            print(f"      「{line}」")


def cmd_rules() -> None:
    eng = build_default_engine()
    from sunflow.sops.meta import PRE_LABELS, PRE_NODES, SOP_TASKS
    from sunflow.agents.registry import task_owner_agent
    for t in (*PRE_NODES, *[x.key for x in SOP_TASKS]):
        label = PRE_LABELS.get(t) or TASK_LABELS.get(t, t)
        owner = task_owner_agent(t).brief()
        print(f"\n任务 {label} · 负责：{owner}：")
        for line in eng.describe(t):
            print(f"  - {line}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sunflow", description="SunFlow AI-Native CRM 验证工程")
    sub = parser.add_subparsers(dest="cmd")
    demo = sub.add_parser("demo", help="跑端到端旅程")
    demo.add_argument("-i", "--interactive", action="store_true", help="人工确认模式")
    sub.add_parser("sources", help="查看来源库")
    sub.add_parser("rules", help="查看规则库")
    serve_p = sub.add_parser("serve", help="以 Web 产品运行（FastAPI + 前端表单）")
    serve_p.add_argument("--port", type=int, default=8766, help="监听端口（默认 8766）")
    serve_p.add_argument("--host", default="127.0.0.1", help="监听地址")
    args = parser.parse_args(argv)

    if args.cmd == "sources":
        cmd_sources()
    elif args.cmd == "rules":
        cmd_rules()
    elif args.cmd == "demo":
        run_journey(interactive=args.interactive)
    elif args.cmd == "serve":
        from sunflow.server import serve
        print(f"SunFlow 以 Web 产品运行：http://{args.host}:{args.port}（Ctrl+C 停止）")
        serve(port=args.port, host=args.host)
    else:
        parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
