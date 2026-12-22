"""部署层回归：SQLite 持久化 + 口令 + 限流。零 token、可复现。

运行：python3 -m tests.test_deploy
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

KEYS = ("SUNFLOW_DB_PATH", "SUNFLOW_ACCESS_TOKEN", "SUNFLOW_AGENT_RPM",
        "SUNFLOW_AGENT_DAILY_CAP", "SUNFLOW_LLM_API_KEY", "DASHSCOPE_API_KEY")


def test_deploy_layer() -> None:
    saved = {k: os.environ.get(k) for k in KEYS}
    try:
        tmp = tempfile.mkdtemp(prefix="sf-deploy-")
        os.environ["SUNFLOW_DB_PATH"] = str(Path(tmp) / "sunflow.db")
        os.environ["SUNFLOW_ACCESS_TOKEN"] = "test-token-123"
        os.environ["SUNFLOW_AGENT_RPM"] = "2"
        os.environ["SUNFLOW_AGENT_DAILY_CAP"] = "3"
        os.environ.pop("SUNFLOW_LLM_API_KEY", None)
        os.environ.pop("DASHSCOPE_API_KEY", None)

        from sunflow import security, store
        assert store.enabled() and store.init_db()

        # 1. 审计落库与读回
        store.save_audit({"audit_id": "AGT-DEPLOY1", "kind": "work", "steps": []})
        assert store.get_audit("AGT-DEPLOY1")["kind"] == "work"
        assert any(a["audit_id"] == "AGT-DEPLOY1" for a in store.list_audits())
        assert store.get_audit("AGT-NOPE") is None

        # 2. 对话历史落库
        store.save_chat("ism:P-DEMO", "ism", "你好", "回答", "AGT-DEPLOY1", "model")
        assert store.chat_history("ism:P-DEMO") == [
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": "回答"},
        ]
        assert store.chat_history("other") == []

        # 3. 限流计数
        store.add_event("agent", "1.2.3.4")
        assert store.count_events("agent", "1.2.3.4", 60) == 1
        assert store.count_events("agent", "5.6.7.8", 60) == 0
        assert store.count_events_today("agent") >= 1
        assert store.stats()["audits"] >= 1

        # 4. 口令与配置
        assert security.verify_token("test-token-123")
        assert not security.verify_token("wrong")
        assert security.cookie_value() != "test-token-123"
        assert security.rpm() == 2 and security.daily_cap() == 3

        # 5. 中间件：白名单 / 401 / 解锁 / 限流（MockLLM 降级，不烧 token）
        from fastapi.testclient import TestClient
        import sunflow.server as server
        c = TestClient(server.app)
        assert c.get("/healthz").status_code == 200
        assert c.get("/healthz").json()["db"]["enabled"] is True
        assert c.get("/api/meta").status_code == 401
        r = c.post("/api/unlock", json={"token": "test-token-123", "next": "/home/ism"})
        assert r.status_code == 200 and r.json()["ok"] and r.json()["next"] == "/home/ism"
        assert c.get("/api/meta").status_code == 200
        codes = [c.post("/api/agent/work/chat", json={"message": "x"}).status_code
                 for _ in range(3)]
        assert 429 in codes, f"限流未触发: {codes}"

        # 6. engine 审计双写（无 key 走 MockLLM / 确定性路径）
        from sunflow.skills import engine
        out = engine.prefill("lead", project_id="P-DEPLOY")
        assert engine.audit(out["audit_id"]) is not None
        assert store.get_audit(out["audit_id"]) is not None
        assert any(a["audit_id"] == out["audit_id"] for a in engine.audit_log(50))

        print("✓ 部署层通过：SQLite 审计/对话/限流持久化 · 口令解锁 · 429 限流 · 零 token")
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


if __name__ == "__main__":
    test_deploy_layer()
