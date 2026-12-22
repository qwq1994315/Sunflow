"""数据源层：把「AI 侧查什么」和「向谁查」隔离。

依据《MCP 能力差距分析与实现方案》（2026-11-16，SYNCRO-EPC-backend new-mcp 分支）：
研发侧已有 Java mcp-server（81 个 java 文件、81 个 @Tool），因此本工程**不再自建 MCP Server**，
而是作为 MCP Client 调用它。两个实现：

- LocalSunflowSource：回落本机 8766 的 /api/*（演示种子数据，零配置即可跑通链路）
- McpServerSource：通过 MCP 协议 tools/call 调研发已有的 mcp-server（真实数据）

切换：SUNFLOW_MCP_SOURCE = local | remote（默认 local）

设计约束：
- 只读。不暴露写操作 / reset，避免 Agent 误改数据（报告 §6：写工具生产默认关闭）。
- 凭证只从环境变量读，不落盘、不进日志、不回显给模型。
- 缺配置时抛 NotConfigured 并列出缺失项，不静默返回空。
- 工具名不猜：由 SUNFLOW_MCP_TOOL_MAP 显式映射，先用 connection_status() 取实际 tools/list。
"""
from __future__ import annotations

import json
import os
from typing import Any, Protocol

import httpx

ROLE_KEYS = ("ism", "sm", "iq", "sst", "sol", "pmo", "fl", "fin", "des", "pm")
DEFAULT_LOCAL_BASE = "http://127.0.0.1:8766"
PROTOCOL_VERSION = "2025-03-26"

# 需要向研发确认 / 提供的运行时配置（报告本身是静态分析，未含这些信息）
REMOTE_ENV = {
    "SUNFLOW_MCP_SERVER_URL": "研发 mcp-server 的 MCP HTTP 端点（Streamable HTTP / SSE）",
    "SUNFLOW_MCP_TOKEN": "Bearer token 或会话凭证（可选；内网白名单时留空）",
    "SUNFLOW_MCP_AUTH_HEADER": "认证头名，默认 Authorization",
    "SUNFLOW_MCP_TOOL_MAP": 'JSON：本工程能力名 -> 研发工具名，如 {"list_my_todos":"sop_statistic_task_page"}',
    "SUNFLOW_MCP_FIELD_MAP": 'JSON：研发字段 -> 原型字段，如 {"customerName":"customer"}',
}

# 本工程要查的逻辑能力；对应研发工具名由 TOOL_MAP 填入
CAPABILITIES = (
    "list_opportunities", "get_opportunity", "list_my_todos", "list_all_todos",
    "list_approvals", "get_approval", "get_task_pool", "get_dispatch",
    "get_quote_plans", "get_crm_meta",
)

# 2026-11-24 实连研发 MCP（thunderpower-mcp / 协议 2025-03-26 / 83 个工具）后确认的真实工具名。
# 报告里判「C 档未开放」的线索 / 待办 / 附件 / 报价单，实测全部已注册，因此默认映射直接可用。
# 仍可用 SUNFLOW_MCP_TOOL_MAP 覆盖任意一项。
DEFAULT_TOOL_MAP = {
    # 商机列表：取看板集合，字段最全（name/code/customerName/bizMode/solutionType/updateTime/phaseName/currentTasks）
    "list_opportunities": "board_opportunity_project_info",
    "get_opportunity": "crm_opportunity_info",
    # 待办：ownerId / projectId 至少一个，ownerId 传了就按该负责人过滤（报告说「写死登录人」不成立）
    "list_my_todos": "sop_task_todo_page",
    "list_all_todos": "sop_task_todo_page",
    # 审批待办 / 审批详情
    "list_approvals": "bpm_task_todo_page",
    "get_approval": "bpm_process_approval_detail",
    # 任务池：CRM 项目池视图
    "get_task_pool": "sop_project_page_4_crm",
    # 派单 / 分工：无独立工具，用阶段任务列表兜底
    "get_dispatch": "crm_opportunity_phase_task_list",
    "get_quote_plans": "crm_quotation_page",
    "get_crm_meta": "system_dict_batch_list",
}

# board_opportunity_project_info 的 language 只认 "EN"（zh-CN / ZH_CN 都会抛
# No enum constant ...BoardLanguageEnum），此坑已实测确认。
BOARD_LANGUAGE = "EN"


class NotConfigured(RuntimeError):
    """数据源还没配齐，错误信息里带缺失项清单。"""


class DataSource(Protocol):
    name: str

    def connection_status(self) -> dict[str, Any]: ...
    def list_opportunities(self, role: str, stage: str = "", keyword: str = "") -> dict[str, Any]: ...
    def get_opportunity(self, pid: str, role: str = "ism") -> dict[str, Any]: ...
    def list_my_todos(self, role: str) -> dict[str, Any]: ...
    def list_all_todos(self) -> dict[str, Any]: ...
    def list_approvals(self, role: str) -> dict[str, Any]: ...
    def get_approval(self, aid: str) -> dict[str, Any]: ...
    def get_task_pool(self, role: str) -> dict[str, Any]: ...
    def get_dispatch(self, pid: str) -> dict[str, Any]: ...
    def get_quote_plans(self, **kw: Any) -> dict[str, Any]: ...
    def get_crm_meta(self) -> dict[str, Any]: ...


class LocalSunflowSource:
    """回落实现：调本机 8766 现有 /api/*。业务逻辑一行都不用重写。"""

    name = "local-sunflow-8766"

    def __init__(self) -> None:
        self.base = os.environ.get("SUNFLOW_BASE_URL", DEFAULT_LOCAL_BASE).rstrip("/")
        self._client = httpx.Client(timeout=15.0)

    def _get(self, path: str, **params: Any) -> Any:
        q = {k: v for k, v in params.items() if v not in (None, "")}
        r = self._client.get(self.base + path, params=q)
        r.raise_for_status()
        return r.json()

    def connection_status(self) -> dict[str, Any]:
        try:
            meta = self._get("/api/meta")
            return {"source": self.name, "base": self.base, "reachable": True,
                    "note": "当前是演示种子数据（进程内存），不是真实 CRM 数据",
                    "meta_keys": sorted(list(meta.keys()))[:12]}
        except Exception as e:
            return {"source": self.name, "base": self.base, "reachable": False,
                    "error": f"{type(e).__name__}: {e}",
                    "hint": "先启动真服务：cd sunflow && python3 -m sunflow.server --port 8766"}

    def list_opportunities(self, role: str, stage: str = "", keyword: str = "") -> dict[str, Any]:
        d = self._get("/api/projects", role=role)
        items = d.get("projects", [])
        if stage:
            items = [x for x in items if stage in str(x.get("stage", ""))]
        if keyword:
            k = keyword.lower()
            items = [x for x in items if k in json.dumps(x, ensure_ascii=False).lower()]
        return {"source": self.name, "count": len(items), "kpis": d.get("kpis"),
                "projects": items}

    def get_opportunity(self, pid: str, role: str = "ism") -> dict[str, Any]:
        return self._get(f"/api/projects/{pid}", role=role)

    def list_my_todos(self, role: str) -> dict[str, Any]:
        return self._get("/api/todos", role=role)

    def list_all_todos(self) -> dict[str, Any]:
        return self._get("/api/todos/all")

    def list_approvals(self, role: str) -> dict[str, Any]:
        return self._get("/api/approvals", role=role)

    def get_approval(self, aid: str) -> dict[str, Any]:
        return self._get(f"/api/approvals/{aid}")

    def get_task_pool(self, role: str) -> dict[str, Any]:
        return self._get("/api/pool", role=role)

    def get_dispatch(self, pid: str) -> dict[str, Any]:
        return self._get(f"/api/dispatch/{pid}")

    def get_quote_plans(self, **kw: Any) -> dict[str, Any]:
        return self._get("/api/quote/plans", **kw)

    def get_crm_meta(self) -> dict[str, Any]:
        return self._get("/api/meta")


class McpServerSource:
    """MCP Client：通过 tools/call 调研发已有的 Java mcp-server。

    工具名不写死 —— 报告 §4 指出 38 个权限码缺失、且商机看板 3 个工具权限注解被注释，
    代码里的 81 个 @Tool 与实际对当前账号可见的工具并不等价。因此先用 connection_status()
    取真实 tools/list，再把工具名填进 SUNFLOW_MCP_TOOL_MAP。
    """

    name = "existing-java-mcp-server"

    def __init__(self) -> None:
        self.url = os.environ.get("SUNFLOW_MCP_SERVER_URL", "").rstrip("/")
        token = os.environ.get("SUNFLOW_MCP_TOKEN", "")
        header = os.environ.get("SUNFLOW_MCP_AUTH_HEADER", "Authorization")
        self.headers = {header: f"Bearer {token}"} if token else {}
        # 默认映射兜底，环境变量覆盖
        self.tool_map = {**DEFAULT_TOOL_MAP, **self._json_env("SUNFLOW_MCP_TOOL_MAP")}
        self.field_map = self._json_env("SUNFLOW_MCP_FIELD_MAP")
        self.session_id: str | None = None
        self._id = 0
        self._client = httpx.Client(timeout=25.0, headers={
            **self.headers,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        })

    @staticmethod
    def _json_env(key: str) -> dict[str, Any]:
        raw = os.environ.get(key, "").strip()
        if not raw:
            return {}
        try:
            v = json.loads(raw)
            return v if isinstance(v, dict) else {}
        except json.JSONDecodeError as e:
            raise NotConfigured(f"{key} 不是合法 JSON：{e}") from e

    def _missing(self) -> list[str]:
        miss: list[str] = []
        if not self.url:
            miss.append("SUNFLOW_MCP_SERVER_URL（研发 mcp-server 的 MCP HTTP 端点）")
        unmapped = [c for c in CAPABILITIES if c not in self.tool_map]
        if unmapped:
            miss.append("SUNFLOW_MCP_TOOL_MAP 未映射：" + ", ".join(unmapped))
        return miss

    def _rpc(self, method: str, params: dict[str, Any] | None = None) -> Any:
        if not self.url:
            raise NotConfigured(
                "研发 mcp-server 尚未配置，还缺：\n  - " + "\n  - ".join(self._missing())
                + "\n\n需向研发要：MCP 端点地址 + 认证方式 + 实测 tools/list；"
                + "见 REMOTE_ENV 说明：" + "; ".join(f"{k}={v}" for k, v in REMOTE_ENV.items())
            )
        self._id += 1
        payload = {"jsonrpc": "2.0", "id": self._id, "method": method,
                   "params": params or {}}
        h = dict(self._client.headers)
        if self.session_id:
            h["Mcp-Session-Id"] = self.session_id
        r = self._client.post(self.url, json=payload, headers=h)
        sid = r.headers.get("Mcp-Session-Id")
        if sid:
            self.session_id = sid
        r.raise_for_status()
        ctype = r.headers.get("content-type", "")
        if "text/event-stream" in ctype:
            for line in r.text.splitlines():
                if line.startswith("data:"):
                    body = json.loads(line[5:].strip())
                    break
            else:
                raise RuntimeError("SSE 响应里没有 data: 行")
        else:
            body = r.json()
        if "error" in body:
            raise RuntimeError(f"MCP {method} 返回错误：{json.dumps(body['error'], ensure_ascii=False)}")
        return body.get("result", {})

    def _ensure_session(self) -> None:
        if self.session_id is None:
            self._rpc("initialize", {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "sunflow-ai-native-crm", "version": "0.1.0"},
            })

    def connection_status(self) -> dict[str, Any]:
        """取研发 mcp-server 实际可见的工具清单 —— 验证报告里 81 个 @Tool 的真实可见性。"""
        miss = self._missing()
        if not self.url:
            return {"source": self.name, "configured": False, "missing": miss,
                    "note": "报告是静态代码分析，未含运行时接入信息"}
        try:
            self._ensure_session()
            res = self._rpc("tools/list")
            tools = res.get("tools", [])
            return {"source": self.name, "url": self.url, "configured": True,
                    "visible_tool_count": len(tools),
                    "visible_tools": [t.get("name") for t in tools][:120],
                    "mapped": {k: v for k, v in self.tool_map.items() if v},
                    "unmapped": [c for c in CAPABILITIES if c not in self.tool_map],
                    "note": "报告 §4：权限码缺失会导致非超管看到的工具少于代码里的 @Tool 数"}
        except Exception as e:
            return {"source": self.name, "url": self.url, "configured": False,
                    "error": f"{type(e).__name__}: {e}", "missing": miss}

    def call_tool_by_name(self, tool: str, args: dict[str, Any] | None = None) -> Any:
        """按研发工具名直接调用（不走 CAPABILITIES 的逻辑映射）。

        给「原型页面切真实数据」这类场景用：调用方已经从 tools/list 确认了工具名，
        不需要再绕一层 SUNFLOW_MCP_TOOL_MAP。仍复用同一会话 / 字段映射 / 错误处理。
        """
        if not self.url:
            raise NotConfigured(
                "研发 mcp-server 尚未配置，还缺：\n  - " + "\n  - ".join(self._missing())
                + "\n\n需向研发要：MCP 端点地址 + 认证方式 + 实测 tools/list；"
                + "见 REMOTE_ENV 说明：" + "; ".join(f"{k}={v}" for k, v in REMOTE_ENV.items())
            )
        self._ensure_session()
        res = self._rpc("tools/call", {"name": tool, "arguments": args or {}})
        if res.get("isError"):
            raise RuntimeError(f"工具 {tool} 返回错误：{res.get('content')}")
        parts = res.get("content") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        try:
            return self._map(json.loads(text))
        except (json.JSONDecodeError, TypeError):
            return {"tool": tool, "text": text}

    def _call_tool(self, logical: str, args: dict[str, Any] | None = None) -> Any:
        if not self.url:
            raise NotConfigured(
                "研发 mcp-server 尚未配置，还缺：\n  - " + "\n  - ".join(self._missing())
                + "\n\n需向研发要：MCP 端点地址 + 认证方式 + 实测 tools/list；"
                + "见 REMOTE_ENV 说明：" + "; ".join(f"{k}={v}" for k, v in REMOTE_ENV.items())
            )
        tool = self.tool_map.get(logical)
        if not tool:
            raise NotConfigured(
                f'能力 "{logical}" 未映射到研发工具名。请先调用 connection_status() 取实际 '
                f'tools/list，再把它填进 SUNFLOW_MCP_TOOL_MAP（例如 {{"{logical}":"实际工具名"}}）。'
            )
        return self.call_tool_by_name(tool, args)

    def _map(self, obj: Any) -> Any:
        """按 FIELD_MAP 把研发字段对齐到原型口径；没配就原样返回。

        FIELD_MAP 的方向是「研发字段名 -> 原型字段名」，例如
        {"customerName": "customer", "taskName": "label"}。
        递归处理任意层级：顶层字段、嵌套对象、列表里的对象都要改名。
        """
        if not self.field_map:
            return obj

        def walk(x: Any) -> Any:
            if isinstance(x, list):
                return [walk(i) for i in x]
            if isinstance(x, dict):
                return {self.field_map.get(k, k): walk(v) for k, v in x.items()}
            return x

        return walk(obj)

    def list_opportunities(self, role: str, stage: str = "", keyword: str = "") -> dict[str, Any]:
        # 实测：所有筛选参数均可选，不传即返回全量（263 条看板商机）；language 只认 "EN"
        args: dict[str, Any] = {"language": BOARD_LANGUAGE}
        if keyword:
            args["projectIds"] = [keyword]
        return self._call_tool("list_opportunities", args)

    def get_opportunity(self, pid: str, role: str = "ism") -> dict[str, Any]:
        return self._call_tool("get_opportunity", {"projectId": pid})

    def list_my_todos(self, role: str) -> dict[str, Any]:
        # 实测：ownerId 传了就按该负责人过滤（1855 条），报告「固定当前登录人」不成立。
        # 传数字用户 ID 才有效；传角色串会被忽略而返回全量，故此处仅在有数字 ID 时带上。
        args: dict[str, Any] = {"pageNo": 1, "pageSize": 50}
        if role.isdigit():
            args["ownerId"] = role
        return self._call_tool("list_my_todos", args)

    def list_all_todos(self) -> dict[str, Any]:
        return self._call_tool("list_all_todos", {"pageNo": 1, "pageSize": 100})

    def list_approvals(self, role: str) -> dict[str, Any]:
        return self._call_tool("list_approvals", {"reqDTO": {"pageNo": 1, "pageSize": 50}})

    def get_approval(self, aid: str) -> dict[str, Any]:
        return self._call_tool("get_approval", {"processInstanceId": aid})

    def get_task_pool(self, role: str) -> dict[str, Any]:
        return self._call_tool("get_task_pool", {"pageNo": 1, "pageSize": 50})

    def get_dispatch(self, pid: str) -> dict[str, Any]:
        return self._call_tool("get_dispatch", {"projectId": pid})

    def get_quote_plans(self, **kw: Any) -> dict[str, Any]:
        return self._call_tool("get_quote_plans", dict(kw))

    def get_crm_meta(self) -> dict[str, Any]:
        return self._call_tool("get_crm_meta", {
            "dictTypes": ["business_model", "station_type", "leads_status", "follow_phase"]})


def build_source() -> DataSource:
    kind = os.environ.get("SUNFLOW_MCP_SOURCE", "local").strip().lower()
    if kind in ("remote", "crm", "mcp"):
        return McpServerSource()
    return LocalSunflowSource()
