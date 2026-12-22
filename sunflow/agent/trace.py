"""Agent 运行轨迹：把模型与工具的每一轮记进现有审计体系。

接入方式：调用 skills.engine.record_agent_audit()，使 /api/skills/audit
与 /api/skills/audit/{id} 能直接查到 Agent 运行记录，与 Skill 调用共用一套审计。
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sunflow.skills import engine


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _digest(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


class AgentTrace:
    def __init__(self, role: str, project_id: str, task_key: str,
                 message: str, model: str, provider: str) -> None:
        self.run_id = "AGT-" + uuid.uuid4().hex[:12].upper()
        self.role = role
        self.project_id = project_id
        self.task_key = task_key
        self.message = message
        self.model = model
        self.provider = provider
        self.started_at = _now()
        self.steps: list[dict[str, Any]] = []
        self.answer = ""
        self.channel = "mock"
        self.degraded = True
        self.error: str | None = None

    def model_step(self, turn: int, messages: list[dict[str, Any]],
                   out: dict[str, Any]) -> None:
        self.steps.append({
            "type": "model", "turn": turn,
            "messages_hash": _digest(messages),
            "messages_len": len(messages),
            "model": out.get("model") or self.model,
            "content": (out.get("content") or "")[:600],
            "tool_calls": [c["name"] for c in out.get("tool_calls", [])],
            "usage": out.get("usage"),
        })

    def tool_step(self, turn: int, call: dict[str, Any],
                  result: dict[str, Any]) -> None:
        args = call.get("arguments")
        self.steps.append({
            "type": "tool", "turn": turn,
            "tool_call_id": call.get("id"),
            "name": call.get("name"),
            "arguments_hash": _digest(args),
            "result_hash": _digest(result),
            "audit_id": result.get("audit_id"),
            "source_refs": [f.get("source_ref") for f in result.get("fills", [])
                            if isinstance(f, dict) and f.get("source_ref")],
            "error": result.get("error"),
            "rejected": result.get("rejected", False),
        })

    def finish(self, answer: str, channel: str, degraded: bool,
               error: str | None = None) -> None:
        self.answer = answer
        self.channel = channel
        self.degraded = degraded
        self.error = error

    def source_refs(self) -> list[str]:
        return sorted({r for s in self.steps if s["type"] == "tool"
                       for r in (s.get("source_refs") or []) if r})

    def audit_ids(self) -> list[str]:
        return [s["audit_id"] for s in self.steps
                if s["type"] == "tool" and s.get("audit_id")]

    def to_audit(self, elapsed_ms: float, turns: int) -> dict[str, Any]:
        return {
            "audit_id": self.run_id,
            "kind": "agent.run",
            "role": self.role,
            "project_id": self.project_id,
            "task_key": self.task_key,
            "message": self.message[:300],
            "model": self.model,
            "provider": self.provider,
            "answer": self.answer[:800],
            "channel": self.channel,
            "degraded": self.degraded,
            "error": self.error,
            "turns": turns,
            "elapsed_ms": elapsed_ms,
            "steps": self.steps,
            "tool_calls": sum(1 for s in self.steps if s["type"] == "tool"),
            "source_refs": self.source_refs(),
            "linked_audits": self.audit_ids(),
            "created_at": self.started_at,
            "replays": 0,
        }

    def record(self, elapsed_ms: float, turns: int) -> str:
        from sunflow import store
        engine.record_agent_audit(self.to_audit(elapsed_ms, turns))
        store.save_chat(f"{self.role}:{self.project_id}", self.role, self.message,
                        self.answer, self.run_id, self.channel)
        return self.run_id
