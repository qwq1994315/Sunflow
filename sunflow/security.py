"""作品集公网访问保护：访问口令 + Agent 调用限流/每日配额。

- SUNFLOW_ACCESS_TOKEN 未设置时整站开放（本地开发不受影响）
- 设置后，除白名单外所有请求需要 HttpOnly cookie sf_token
- /api/agent/* 的写/对话类接口按 IP 做每分钟限流 + 全局每日配额，
  计数落 SQLite（启用时），否则内存滑动窗口兜底
"""
from __future__ import annotations

import hashlib
import hmac
import os
import threading
import time
from collections import defaultdict, deque
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from sunflow import store

COOKIE_NAME = "sf_token"
WHITELIST = ("/healthz", "/unlock", "/api/unlock", "/favicon.ico")
RATE_PATHS = (
    "/api/agent/work/chat", "/api/agent/sop/prefill",
    "/api/agent/sop/explain", "/api/agent/run",
)

UNLOCK_HTML = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SunFlow · 访问口令</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f6f7fb;
font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#1b2030}
.card{background:#fff;border:1px solid #e5e8f0;border-radius:16px;padding:36px;width:min(380px,88vw);
box-shadow:0 8px 30px rgba(20,30,60,.06)}h1{font-size:18px;font-weight:500;margin:0 0 6px}
p{color:#7b839a;margin:0 0 22px;font-size:13px}input{width:100%;box-sizing:border-box;padding:11px 13px;
border:1px solid #dfe3ed;border-radius:9px;font-size:14px;outline:none}input:focus{border-color:#5b6cf0}
button{width:100%;margin-top:12px;padding:11px;border:0;border-radius:9px;background:#5b6cf0;color:#fff;
font-size:14px;cursor:pointer}.err{color:#d0453b;font-size:12px;margin-top:10px;min-height:16px}</style>
</head><body><div class="card"><h1>SunFlow · AI-Native CRM</h1>
<p>这是一个需要访问口令的作品集演示，请输入口令继续。</p>
<input id="t" type="password" placeholder="访问口令" autocomplete="off">
<button id="b">进入</button><div class="err" id="e"></div></div>
<script>
const go=async()=>{const v=document.getElementById('t').value.trim();if(!v)return;
const r=await fetch('/api/unlock',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({token:v})});const d=await r.json();
if(d.ok){location.href=d.next||'/';}else{document.getElementById('e').textContent=d.error||'口令不正确';}};
document.getElementById('b').onclick=go;
document.getElementById('t').addEventListener('keydown',e=>{if(e.key==='Enter')go();});
</script></body></html>"""


def access_token() -> str:
    return (os.environ.get("SUNFLOW_ACCESS_TOKEN") or "").strip()


def cookie_value(token: str | None = None) -> str:
    return hashlib.sha256(("sunflow:" + (token or access_token())).encode()).hexdigest()


def verify_token(token: str) -> bool:
    want = access_token()
    return bool(want) and hmac.compare_digest(str(token or ""), want)


def rate_enabled() -> bool:
    return bool(access_token()) or store.enabled()


def rpm() -> int:
    try:
        return max(1, int(os.environ.get("SUNFLOW_AGENT_RPM", "10")))
    except ValueError:
        return 10


def daily_cap() -> int:
    try:
        return max(1, int(os.environ.get("SUNFLOW_AGENT_DAILY_CAP", "200")))
    except ValueError:
        return 200


# 无 SQLite 时的内存兜底（进程内有效）
_MEM: dict[tuple[str, str], deque[float]] = defaultdict(deque)
_MEM_DAY: deque[float] = deque()
_LOCK = threading.Lock()


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for") or ""
    return (fwd.split(",")[0].strip() if fwd else "") or (
        request.client.host if request.client else "unknown")


def _count_and_add(bucket: str, ip: str, window_s: float) -> tuple[int, int]:
    """返回 (本 IP 窗口内次数含本次, 今日全局次数含本次)。"""
    if store.enabled():
        store.add_event(bucket, ip)
        return (store.count_events(bucket, ip, window_s),
                store.count_events_today(bucket))
    now = time.time()
    with _LOCK:
        dq = _MEM[(bucket, ip)]
        while dq and dq[0] < now - window_s:
            dq.popleft()
        dq.append(now)
        _MEM_DAY.append(now)
        while _MEM_DAY and _MEM_DAY[0] < now - 86400:
            _MEM_DAY.popleft()
        return len(dq), len(_MEM_DAY)


def install(app: Any) -> None:
    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        whitelisted = path in WHITELIST or path.startswith("/static/")

        if access_token() and not whitelisted:
            if not hmac.compare_digest(request.cookies.get(COOKIE_NAME, ""), cookie_value()):
                if path.startswith("/api/"):
                    return JSONResponse({"ok": False, "error": "需要访问口令"}, status_code=401)
                return RedirectResponse(url="/unlock?next=" + path, status_code=307)

        if rate_enabled() and path in RATE_PATHS:
            n_ip, n_day = _count_and_add("agent", _client_ip(request), 60.0)
            if n_ip > rpm():
                return JSONResponse(
                    {"ok": False, "error": f"调用过于频繁（每分钟 {rpm()} 次上限），请稍后再试"},
                    status_code=429, headers={"Retry-After": "60"})
            if n_day > daily_cap():
                return JSONResponse(
                    {"ok": False, "error": f"今日 Agent 调用配额（{daily_cap()} 次）已用尽"},
                    status_code=429)

        return await call_next(request)


def unlock_response(token: str, next_path: str = "/") -> JSONResponse:
    if not access_token():
        return JSONResponse({"ok": True, "next": next_path})
    if not verify_token(token):
        return JSONResponse({"ok": False, "error": "口令不正确"}, status_code=401)
    safe = next_path if next_path.startswith("/") and not next_path.startswith("//") else "/"
    r = JSONResponse({"ok": True, "next": safe})
    r.set_cookie(COOKIE_NAME, cookie_value(), httponly=True, samesite="lax",
                 max_age=30 * 86400, path="/")
    return r


def unlock_page() -> HTMLResponse:
    return HTMLResponse(UNLOCK_HTML, headers={"Cache-Control": "no-store"})
