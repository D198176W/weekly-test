"""归档业务逻辑单元测试。"""

import pytest
from typing import Any

from src.clients.feishu_mock import MockFeishuClient
from src.clients.llm_mock import MockLLMClient
from src.core.audit_logger import AuditLogger
from src.core.archive_service import ArchiveService


def _build_request(**overrides: Any) -> dict[str, Any]:
    req: dict[str, Any] = {
        "request_id": "req-unit-001",
        "task_id": "task-unit-001",
        "employee_id": "emp-unit-001",
        "project_id": "proj-unit-001",
        "dry_run": True,
        "payload": {
            "week_id": "2026-W23",
            "archive_mode": "weekly",
            "include_summary": True,
        },
    }
    for k, v in overrides.items():
        if k == "payload":
            req["payload"].update(v)
        else:
            req[k] = v
    return req


@pytest.fixture
def svc():
    """创建归档服务实例，含测试数据。"""
    feishu = MockFeishuClient()
    llm = MockLLMClient()
    audit = AuditLogger(log_dir="test_logs")

    # 添加 10 条测试任务
    statuses = ["done", "done", "done", "done", "done", "done", "done",
               "in_progress", "in_progress", "blocked"]
    owners = ["emp_zhangsan", "emp_lisi", "emp_wangwu", "emp_zhaoliu", "emp_sunqi"]
    for i in range(10):
        feishu.add_weekly_task({
            "title": f"单元测试任务 {i}",
            "owner_id": owners[i % len(owners)],
            "priority": ["high", "medium", "low"][i % 3],
            "status": statuses[i],
            "due_date": "2026-06-10T00:00:00Z",
            "week_id": "2026-W23",
        })

    yield ArchiveService(feishu, llm, audit)

    import shutil
    from pathlib import Path
    d = Path("test_logs")
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)


# ══════════════════════════════════════════════
# prepare_archive — 正常路径
# ══════════════════════════════════════════════

class TestPrepareArchiveSuccess:
    def test_returns_needs_confirmation(self, svc):
        result = svc.prepare_archive(_build_request())
        assert result["status"] == "needs_confirmation"
        assert result["confirmation"]["required"] is True
        assert result["confirmation"]["confirm_token"].startswith("confirm_")
        assert result["confirmation"]["expires_in_seconds"] == 1800

    def test_has_display_text(self, svc):
        result = svc.prepare_archive(_build_request())
        assert len(result["display_text"]) > 0
        assert "2026-W23" in result["display_text"]

    def test_machine_fields(self, svc):
        result = svc.prepare_archive(_build_request())
        mf = result["machine_fields"]
        assert mf["week_id"] == "2026-W23"
        assert mf["archived_records_count"] == 10
        assert isinstance(mf["completion_rate"], float)
        assert isinstance(mf["owner_load"], dict)
        assert isinstance(mf["blocked_tasks"], list)
        assert mf["summary"] is not None
        assert mf["writeback_target"] == "task_archive"

    def test_no_errors(self, svc):
        result = svc.prepare_archive(_build_request())
        assert result["errors"] == []

    def test_has_audit_log_id(self, svc):
        result = svc.prepare_archive(_build_request())
        assert result["audit_log_id"].startswith("audit_")

    def test_stores_context_in_tokens(self, svc):
        result = svc.prepare_archive(_build_request())
        token = result["confirmation"]["confirm_token"]
        assert token in svc.confirm_tokens
        ctx = svc.confirm_tokens[token]
        assert "request" in ctx
        assert "tasks" in ctx
        assert len(ctx["tasks"]) == 10


class TestPrepareArchiveNoSummary:
    def test_no_summary_when_disabled(self, svc):
        result = svc.prepare_archive(
            _build_request(payload={"include_summary": False})
        )
        assert result["machine_fields"]["summary"] is None


# ══════════════════════════════════════════════
# prepare_archive — 错误场景
# ══════════════════════════════════════════════

class TestPrepareArchiveErrors:
    def test_missing_week_id(self, svc):
        req = _build_request()
        del req["payload"]["week_id"]
        result = svc.prepare_archive(req)
        assert result["status"] == "failed"
        codes = [e["code"] for e in result["errors"]]
        assert "MISSING_WEEK_ID" in codes

    def test_no_data(self, svc):
        result = svc.prepare_archive(
            _build_request(payload={"week_id": "2099-W99"})
        )
        assert result["status"] == "failed"
        codes = [e["code"] for e in result["errors"]]
        assert "NO_DATA" in codes

    def test_already_archived(self, svc):
        # 先确认一次归档
        r1 = svc.prepare_archive(_build_request())
        svc.confirm_archive(r1["confirmation"]["confirm_token"])
        # 再运行
        r2 = svc.prepare_archive(_build_request())
        assert r2["status"] == "failed"
        codes = [e["code"] for e in r2["errors"]]
        assert "ALREADY_ARCHIVED" in codes

    def test_force_overrides_already_archived(self, svc):
        r1 = svc.prepare_archive(_build_request())
        svc.confirm_archive(r1["confirmation"]["confirm_token"])
        # 使用 force
        r2 = svc.prepare_archive(
            _build_request(payload={"force": True})
        )
        assert r2["status"] == "needs_confirmation"

    def test_error_response_has_all_fields(self, svc):
        result = svc.prepare_archive(
            _build_request(payload={"week_id": "2099-W99"})
        )
        assert result["status"] == "failed"
        assert "display_text" in result
        assert "machine_fields" in result
        assert result["confirmation"]["required"] is False
        assert "errors" in result
        assert "audit_log_id" in result


# ══════════════════════════════════════════════
# confirm_archive — 正常路径
# ══════════════════════════════════════════════

class TestConfirmArchive:
    def test_confirm_success(self, svc):
        r = svc.prepare_archive(_build_request())
        token = r["confirmation"]["confirm_token"]
        result = svc.confirm_archive(token)
        assert result["status"] == "success"
        assert "成功归档" in result["display_text"]
        assert len(result["machine_fields"]["archived_records"]) == 10
        assert result["confirmation"]["required"] is False

    def test_confirm_consumes_token(self, svc):
        r = svc.prepare_archive(_build_request())
        token = r["confirmation"]["confirm_token"]
        svc.confirm_archive(token)
        # token 已被消费
        assert token not in svc.confirm_tokens

    def test_confirm_writes_to_table(self, svc):
        r = svc.prepare_archive(_build_request(request_id="req-cf-table"))
        svc.confirm_archive(r["confirmation"]["confirm_token"])
        archived = svc.feishu.list_records("task_archive", {"week_id": "2026-W23"})
        assert len(archived) == 10

    def test_confirm_has_audit_log_id(self, svc):
        r = svc.prepare_archive(_build_request())
        result = svc.confirm_archive(r["confirmation"]["confirm_token"])
        assert result["audit_log_id"].startswith("audit_")


class TestConfirmArchiveErrors:
    def test_invalid_token(self, svc):
        result = svc.confirm_archive("confirm_nonexistent")
        assert result["status"] == "failed"
        assert "Invalid or expired" in result["display_text"]


# ══════════════════════════════════════════════
# 完整流程
# ══════════════════════════════════════════════

class TestFullFlow:
    def test_prepare_then_confirm_flow(self, svc):
        step1 = svc.prepare_archive(_build_request(request_id="req-flow"))
        assert step1["status"] == "needs_confirmation"

        step2 = svc.confirm_archive(step1["confirmation"]["confirm_token"])
        assert step2["status"] == "success"
        assert len(step2["machine_fields"]["archived_records"]) > 0

    def test_double_confirm_fails(self, svc):
        r = svc.prepare_archive(_build_request())
        token = r["confirmation"]["confirm_token"]
        svc.confirm_archive(token)
        # 第二次 confirm 失败（token 已消费）
        r2 = svc.confirm_archive(token)
        assert r2["status"] == "failed"

    def test_re_run_after_confirm_without_force(self, svc):
        req = _build_request(request_id="req-re-run")
        r1 = svc.prepare_archive(req)
        svc.confirm_archive(r1["confirmation"]["confirm_token"])
        # 再次 run 不带 force → failed
        r2 = svc.prepare_archive(req)
        assert r2["status"] == "failed"
        assert "ALREADY_ARCHIVED" in [e["code"] for e in r2["errors"]]
