#!/usr/bin/env python3
"""把「ISM · 收资、资信初筛」待办办理页抽成一个独立单文件 HTML。

背景：这一页在线上不是独立文件，是 5 份东西拼出来的——

    prototype.html      页面骨架 + 全部 CSS + 业务表单（SOP_FORMS）
  + role.js            角色化：拉 /api/todos、渲染待办板、打开表单
  + bridge.js          后端 LangGraph 会话播报（/api/current）
  + home-bridge.js     深链 ?todo= 打开待办 + BOT 顶栏/左栏外壳
  + task-shell.css     .bf-chrome / .bf-rail 的视觉
  + /api/* 的运行时数据（todos / projects / meta / current / 项目详情）

本脚本把上面 5 份源码原样内联，再把运行时接口响应做成一张快照表 + 一个 fetch
影子实现，产出一个**离线双击就能打开、外观与实际页面一致**的单文件 HTML。

生成的 HTML 与线上页面完全解耦：改它不会影响 /home、/role、项目详情等任何页面。

用法：
    python3 sunflow/web/build_standalone.py                 # 用 web/standalone-data.json
    python3 sunflow/web/build_standalone.py --record        # 先从跑着的服务重录一次快照
    python3 sunflow/web/build_standalone.py --role ism --todo proj-hongfa:ic.submit
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parent
OUT = WEB / "standalone-ism-intake.html"
DATA = WEB / "standalone-data.json"
BASE = "http://127.0.0.1:8766"

DEFAULT_ROLE = "ism"
DEFAULT_TODO = "proj-hongfa:ic.submit"          # 宏发机械 · 01 初步沟通 · 收资、资信初筛


def fetch_json(path: str) -> str:
    with urllib.request.urlopen(BASE + path, timeout=10) as r:
        return r.read().decode("utf-8")


def record(role: str, todo: str, proj_id: str) -> dict[str, str]:
    """把这一页启动时会用到的接口全部抓一遍（键 = "GET /api/..."）。"""
    snap: dict[str, str] = {}
    paths = [
        f"/api/todos?role={role}",
        f"/api/projects?role={role}",
        f"/api/projects/{proj_id}?role={role}",
        "/api/current",
        "/api/meta",
    ]
    for p in paths:
        try:
            snap["GET " + p] = fetch_json(p)
            print(f"  录到 {p} ({len(snap['GET ' + p])} 字节)")
        except Exception as e:                                    # noqa: BLE001
            print(f"  ! 跳过 {p}: {e}", file=sys.stderr)
    if "GET /api/current" in snap:
        sid = json.loads(snap["GET /api/current"]).get("session")
        if sid:
            try:
                snap["GET /api/" + sid] = fetch_json("/api/" + sid)
                print(f"  录到 /api/{sid}")
            except Exception as e:                                # noqa: BLE001
                print(f"  ! 跳过 /api/{sid}: {e}", file=sys.stderr)
    return snap


def patch_home_bridge(src: str) -> str:
    """home-bridge 原来靠 location.search 判断 entry/todo；file:// 下没有 query，
    改成优先读页面里写死的 window.__SF_SA_PARAMS__。除这两行外一字不动。"""
    old = (
        '  var params;\n'
        '  try { params = new URLSearchParams(location.search); } catch (e) { return; }\n'
        '  if (!params || params.get("entry") !== "home") return;'
    )
    new = (
        '  var params;\n'
        '  /* 单文件版改动：参数从页面里取（file:// 没有 query string），其余逻辑与线上一致 */\n'
        '  try { params = new URLSearchParams(window.__SF_SA_PARAMS__ || location.search); } catch (e) { return; }\n'
        '  if (!params || params.get("entry") !== "home") return;'
    )
    if old not in src:
        raise SystemExit("home-bridge.js 的入口判断变了，patch_home_bridge 需要同步更新")
    return src.replace(old, new)


DATA_LAYER = """<script>
/* ============================================================================
 * 单文件版数据层（只在这个文件里存在，线上页面没有）
 *   线上这一页的数据来自后端 /api/*；这里换成一张录制好的响应快照 + fetch 影子。
 *   想改数据：直接改下面的 SNAP（键 = "GET /api/..."，值是 JSON 字符串）。
 *   想接真接口：把 window.fetch 换回原生（删除本段 try/catch 里的覆盖即可）。
 * ========================================================================== */
(function () {
  "use strict";
  var SNAP = __SNAP__;

  var origFetch = window.fetch ? window.fetch.bind(window) : null;
  function jsonRes(text, status) {
    return new Response(text, {
      status: status || 200,
      headers: { "Content-Type": "application/json; charset=utf-8" },
    });
  }
  function pathOf(url) {
    return String(url || "").replace(/^https?:\\/\\/[^/]+/, "").replace(/^file:\\/\\/\\/?[^/]*/, "");
  }
  window.fetch = function (input, init) {
    var url = typeof input === "string" ? input : (input && input.url) || "";
    var method = ((init && init.method) || (input && input.method) || "GET").toUpperCase();
    var path = pathOf(url);
    if (path.indexOf("/api/") !== 0) {
      /* 非接口资源（本来也没有）→ 交回原生；离线时直接失败 */
      return origFetch ? origFetch(input, init) : Promise.reject(new Error("offline: " + path));
    }
    var key = method + " " + path;
    if (Object.prototype.hasOwnProperty.call(SNAP, key)) {
      return Promise.resolve(jsonRes(SNAP[key]));
    }
    /* 没录到的项目详情：退回项目列表里同 id 的那条，避免整页空白 */
    var m = path.match(/^\\/api\\/projects\\/([^/?]+)/);
    if (method === "GET" && m) {
      try {
        var list = JSON.parse(SNAP["GET /api/projects?role=__ROLE__"] || "{}");
        var hit = (list.projects || []).filter(function (p) { return p.id === m[1]; })[0];
        if (hit) return Promise.resolve(jsonRes(JSON.stringify(hit)));
      } catch (e) { /* 落到下面的空响应 */ }
    }
    /* 写操作（确认办结 / 结项）没有后端可打：回一份与办结后同形的快照 */
    if (method === "POST" && /^\\/api\\/[^/]+\\/confirm$/.test(path)) {
      var sid = path.split("/")[2];
      if (SNAP["GET /api/" + sid]) return Promise.resolve(jsonRes(SNAP["GET /api/" + sid]));
    }
    console.warn("[单文件版] 未录制的接口，已返回空响应：" + key + "（改交互时可在此补数据）");
    return Promise.resolve(jsonRes(method === "GET" ? "{}" : '{"ok":true}'));
  };
})();
</script>"""

def build(role: str, todo: str, snap: dict[str, str]) -> str:
    html = (WEB / "prototype.html").read_text(encoding="utf-8")
    bridge = (WEB / "bridge.js").read_text(encoding="utf-8")
    role_js = (WEB / "role.js").read_text(encoding="utf-8")
    home = patch_home_bridge((WEB / "home-bridge.js").read_text(encoding="utf-8"))
    shell_css = (WEB / "task-shell.css").read_text(encoding="utf-8")

    for name, body in (("bridge.js", bridge), ("role.js", role_js), ("home-bridge.js", home)):
        if "</script" in body:
            raise SystemExit(f"{name} 里出现 </script，不能直接内联")

    params = f"entry=home&todo={todo}"
    data_js = (
        DATA_LAYER.replace("__SNAP__", json.dumps(snap, ensure_ascii=False, indent=1))
        .replace("__ROLE__", role)
    )

    tail_old = (
        '<script>window.SUNFLOW_ROLE=null</script>\n'
        '<script src="/static/bridge.js" defer></script>\n'
        '<script src="/static/role.js" defer></script>\n'
        '</body>'
    )
    if tail_old not in html:
        raise SystemExit("prototype.html 的尾部脚本结构变了，build() 需要同步更新")

    tail_new = (
        f'<script>window.SUNFLOW_ROLE={role!r}; window.__SF_SA_PARAMS__={params!r};</script>\n'
        + data_js + "\n"
        + "<script>\n/* ---- bridge.js（原样内联） ---- */\n" + bridge + "\n</script>\n"
        + "<script>\n/* ---- role.js（原样内联） ---- */\n" + role_js + "\n</script>\n"
        + "<style>\n/* ---- task-shell.css（原样内联） ---- */\n" + shell_css + "\n</style>\n"
        + "<script>\n/* ---- home-bridge.js（内联；仅改入口参数来源） ---- */\n" + home + "\n</script>\n"
        + "</body>"
    )
    html = html.replace(tail_old, tail_new)

    header = (
        "<!--\n"
        "  SunFlow · 独立单文件版 —— 内部销售经理（ISM）办理「收资、资信初筛」\n"
        f"  入口参数：{params}  · 角色：{role}\n\n"
        "  来源（内联，未改逻辑）：web/prototype.html + role.js + bridge.js + home-bridge.js + task-shell.css\n"
        "  数据：web/standalone-data.json（/api/* 响应快照）\n"
        "  生成：python3 sunflow/web/build_standalone.py\n\n"
        "  这个文件与线上页面零耦合，可以随便改；要回到线上页面请另开浏览器标签。\n"
        "-->\n"
    )
    return html.replace("<head>", "<head>\n" + header, 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", default=DEFAULT_ROLE)
    ap.add_argument("--todo", default=DEFAULT_TODO)
    ap.add_argument("--record", action="store_true", help="先从跑着的服务重录接口快照")
    ap.add_argument("--force", action="store_true", help="覆盖已被手工改过交互的单文件")
    args = ap.parse_args()

    # 这个文件已经被就地改过分组交互（平铺 / 底部确认 / 已确认组不收起）。
    # 直接重跑会把这些改动冲掉，所以默认不覆盖。
    if OUT.exists() and not args.force:
        print(f"{OUT.name} 已存在（且已被手工改过交互），本次不覆盖。\n"
              f"  真要重新生成基线版：python3 web/build_standalone.py --force（会丢掉手改内容）\n"
              f"  只想更新数据：改 web/standalone-data.json 后 --force，再把手改的两个函数挑回来。")
        return

    proj_id = args.todo.split(":")[0]
    if args.record or not DATA.exists():
        print("录制接口快照…")
        snap = record(args.role, args.todo, proj_id)
        DATA.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  写入 {DATA.relative_to(WEB.parent)}")
    else:
        snap = json.loads(DATA.read_text(encoding="utf-8"))
        print(f"用已有快照 {DATA.relative_to(WEB.parent)}（{len(snap)} 个接口）")

    html = build(args.role, args.todo, snap)
    OUT.write_text(html, encoding="utf-8")
    kb = len(html.encode("utf-8")) / 1024
    print(f"生成 {OUT.relative_to(WEB.parent)} · {kb:.0f} KB · 单文件无外链")


if __name__ == "__main__":
    main()
