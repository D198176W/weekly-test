"""API 集成测试 — 测试完整 HTTP 请求链路。"""

import pytest
from fastapi.testclient import TestClient
from typing import Any

from src.api.routes import (
    router, init_components, MockFeishuClient, AuditLogger,
)
from src.main import app


def _make_request(
    *,
    request_id: str = "req-api-test-001",
    task_id: str = "task-api-001",
    employee_id: str = "emp-001",
    project_id: str = "proj-001",
    dry_run: bool = True,
    **payload_kwargs: Any,
) -> dict[str, Any]:
    """构造 BaseRequest 格式的请求体。"""
    payload = {"week_id": "2026-W23"}
    payload.update(payload_kwargs)
    return {
        "request_id": request_id,
        "task_id": task_id,
        "employee_id": employee_id,
        "project_id": project_id,
        "dry_run": dry_run,
        "payload": payload,
    }


@pytest.fixture
def client():
    """创建测试客户端，使用独立的 seed 数据。"""
    feishu = MockFeishuClient()
    for i in range(5):
        feishu.add_weekly_task({
            "record_id": f"test_rec_{i:03d}",
            "title": f"API 测试任务 {i}",
            "owner_id": f"emp_{['zhangsan', 'lisi'][i % 2]}",
            "priority": ["high", "medium"][i % 2],
            "status": ["done", "done", "in_progress", "blocked", "done"][i],
            "due_date": "2026-06-10T00:00:00Z",
            "week_id": "2026-W23",
        })
    audit = AuditLogger(log_dir="test_logs")
    init_components(feishu_client=feishu, audit_logger=audit)

    with TestClient(app) as c:
        yield c

    import shutil
    from pathlib import Path
    d = Path("test_logs")
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)


# ────────────────────────────────────────────────
# 健康检查
# ────────────────────────────────────────────────

class TestHealthCheck:
    def test_health(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


# ────────────────────────────────────────────────
# 归档运行 (POST /run)
# ────────────────────────────────────────────────

class TestRunArchive:
    def test_run_success_returns_needs_confirmation(self, client):
        body = _make_request()
        resp = client.post("/api/modules/archive/run", json=body)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "needs_confirmation"
        assert data["confirmation"]["required"] is True
        assert data["confirmation"]["confirm_token"].startswith("confirm_")
        assert data["machine_fields"]["week_id"] == "2026-W23"
        assert data["machine_fields"]["archived_records_count"] == 5
        assert len(data["errors"]) == 0
        assert len(data["audit_log_id"]) > 0

    def test_run_has_display_text(self, client):
        body = _make_request()
        resp = client.post("/api/modules/archive/run", json=body)
        data = resp.json()
        assert len(data["display_text"]) > 0
        assert "2026-W23" in data["display_text"]

    def test_run_machine_fields_has_stats(self, client):
        body = _make_request(include_summary=True)
        resp = client.post("/api/modules/archive/run", json=body)
        data = resp.json()
        mf = data["machine_fields"]
        assert mf["completion_rate"] > 0
        assert isinstance(mf["owner_load"], dict)
        assert isinstance(mf["blocked_tasks"], list)
        assert mf["summary"] is not None

    def test_run_no_summary(self, client):
        body = _make_request(include_summary=False)
        resp = client.post("/api/modules/archive/run", json=body)
        data = resp.json()
        assert data["machine_fields"]["summary"] is None


class TestRunArchiveErrors:
    def test_missing_week_id_400(self, client):
        body = _make_request()
        del body["payload"]["week_id"]
        resp = client.post("/api/modules/archive/run", json=body)
        assert resp.status_code == 400

    def test_no_data_returns_failed(self, client):
        body = _make_request(week_id="2099-W99")
        resp = client.post("/api/modules/archive/run", json=body)
        data = resp.json()
        assert data["status"] == "failed"
        assert any(e["code"] == "NO_DATA" for e in data["errors"])

    def test_already_archived_returns_failed(self, client):
        # 先确认一次归档
        run_body = _make_request()
        r1 = client.post("/api/modules/archive/run", json=run_body)
        token1 = r1.json()["confirmation"]["confirm_token"]
        client.post("/api/modules/archive/confirm", params={"confirm_token": token1})

        # 再运行（非 force）应失败
        r2 = client.post("/api/modules/archive/run", json=run_body)
        data = r2.json()
        assert data["status"] == "failed"
        assert any(e["code"] == "ALREADY_ARCHIVED" for e in data["errors"])

    def test_force_overrides_already_archived(self, client):
        # 先确认一次
        run_body = _make_request()
        r1 = client.post("/api/modules/archive/run", json=run_body)
        token = r1.json()["confirmation"]["confirm_token"]
        client.post("/api/modules/archive/confirm", params={"confirm_token": token})

        # 使用 force=True 应成功预览
        force_body = _make_request(force=True, include_summary=False)
        r2 = client.post("/api/modules/archive/run", json=force_body)
        data = r2.json()
        assert data["status"] == "needs_confirmation"


# ────────────────────────────────────────────────
# 确认归档 (POST /confirm)
# ────────────────────────────────────────────────

class TestConfirmArchive:
    def test_confirm_with_valid_token(self, client):
        run_body = _make_request()
        r = client.post("/api/modules/archive/run", json=run_body)
        token = r.json()["confirmation"]["confirm_token"]

        resp = client.post(
            "/api/modules/archive/confirm",
            params={"confirm_token": token},
        )
        data = resp.json()
        assert data["status"] == "success"
        assert "成功归档" in data["display_text"]
        assert len(data["machine_fields"]["archived_records"]) == 5

    def test_confirm_invalid_token(self, client):
        resp = client.post(
            "/api/modules/archive/confirm",
            params={"confirm_token": "confirm_nonexistent"},
        )
        data = resp.json()
        assert data["status"] == "failed"
        assert any(e["code"] == "INVALID_TOKEN" for e in data.get("errors", []))

    def test_confirm_writes_to_archive(self, client):
        run_body = _make_request(request_id="req-confirm-write")
        r = client.post("/api/modules/archive/run", json=run_body)
        token = r.json()["confirmation"]["confirm_token"]
        client.post("/api/modules/archive/confirm", params={"confirm_token": token})

        # 查审计日志
        audit_resp = client.get("/api/audit-logs")
        logs = audit_resp.json()["logs"]
        confirm_logs = [l for l in logs if l["action"] == "confirm"]
        assert len(confirm_logs) >= 1


# ────────────────────────────────────────────────
# 审计日志
# ────────────────────────────────────────────────

class TestAuditLogs:
    def test_get_audit_logs(self, client):
        client.post("/api/modules/archive/run", json=_make_request())
        resp = client.get("/api/audit-logs")
        data = resp.json()
        assert "logs" in data
        assert len(data["logs"]) >= 1

    def test_limit_param(self, client):
        for i in range(5):
            client.post(
                "/api/modules/archive/run",
                json=_make_request(request_id=f"req-limit-{i}"),
            )
        resp = client.get("/api/audit-logs?limit=3")
        data = resp.json()
        assert len(data["logs"]) <= 3

    def test_audit_log_structure(self, client):
        client.post("/api/modules/archive/run", json=_make_request())
        resp = client.get("/api/audit-logs")
        entry = resp.json()["logs"][0]
        assert "audit_log_id" in entry
        assert "request_id" in entry
        assert "module_id" in entry
        assert entry["module_id"] == "archive_weekly"
        assert "input_hash" in entry
        assert "created_at" in entry
