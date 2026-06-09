"""Mock 客户端单元测试。"""

import json
import pytest
from pathlib import Path
import shutil

from src.clients.feishu_mock import MockFeishuClient
from src.clients.llm_mock import MockLLMClient
from src.core.audit_logger import AuditLogger
from typing import Any


# ══════════════════════════════════════════════
# MockFeishuClient
# ══════════════════════════════════════════════

class TestMockFeishuClientInit:
    def test_empty_client(self):
        c = MockFeishuClient()
        assert c.weekly_task_count == 0
        assert c.archive_count == 0

    def test_load_seed_file(self, tmp_path):
        seed = tmp_path / "seed.json"
        seed.write_text(json.dumps([
            {
                "record_id": "rec_seed_1",
                "title": "种子任务",
                "owner_id": "emp_a",
                "status": "done",
                "priority": "high",
                "week_id": "2026-W23",
            },
        ]), encoding="utf-8")
        c = MockFeishuClient(seed_file=str(seed))
        assert c.weekly_task_count == 1

    def test_load_nonexistent_seed(self):
        c = MockFeishuClient(seed_file="/nonexistent/path.json")
        assert c.weekly_task_count == 0

    def test_load_generates_record_id_if_missing(self, tmp_path):
        seed = tmp_path / "seed.json"
        seed.write_text(json.dumps([{"title": "无 ID"}]), encoding="utf-8")
        c = MockFeishuClient(seed_file=str(seed))
        recs = c.list_records("weekly_tasks")
        assert len(recs) == 1
        assert recs[0]["record_id"].startswith("rec_")


class TestMockFeishuClientListRecords:
    c: MockFeishuClient | None = None

    def setup_method(self):
        self.c = MockFeishuClient()
        for i in range(4):
            self.c.add_weekly_task({
                "record_id": f"rec_{i}",
                "title": f"T{i}",
                "owner_id": f"owner_{i % 2}",
                "status": "done",
                "week_id": f"2026-W{20 + i // 2}",
            })

    def test_list_all(self):
        recs = self.c.list_records("weekly_tasks")
        assert len(recs) == 4

    def test_filter_by_week_id(self):
        recs = self.c.list_records("weekly_tasks", {"week_id": "2026-W21"})
        assert len(recs) == 2

    def test_empty_result_for_missing_week(self):
        recs = self.c.list_records("weekly_tasks", {"week_id": "2099-W99"})
        assert recs == []

    def test_filter_by_owner_id(self):
        recs = self.c.list_records("weekly_tasks", {"owner_id": "owner_0"})
        assert len(recs) == 2

    def test_list_unknown_table(self):
        assert self.c.list_records("nonexistent") == []


class TestMockFeishuClientCreateRecord:
    c: MockFeishuClient | None = None

    def setup_method(self):
        self.c = MockFeishuClient()

    def test_create_generates_id(self):
        rec = self.c.create_record("task_archive", {"title": "A", "week_id": "W23"})
        assert rec["record_id"] == "rec_1"
        assert rec["title"] == "A"

    def test_create_auto_increments_id(self):
        _ = self.c.create_record("task_archive", {})
        rec2 = self.c.create_record("task_archive", {})
        assert rec2["record_id"] == "rec_2"

    def test_create_adds_created_at(self):
        rec = self.c.create_record("task_archive", {"x": 1})
        assert "created_at" in rec

    def test_create_appends_to_table(self):
        self.c.create_record("task_archive", {"w": "W23"})
        self.c.create_record("task_archive", {"w": "W24"})
        assert self.c.archive_count == 2

    def test_create_new_table(self):
        rec = self.c.create_record("custom_table", {"k": "v"})
        assert rec["record_id"] == "rec_1"


class TestMockFeishuClientUpdateRecord:
    c: MockFeishuClient | None = None

    def setup_method(self):
        self.c = MockFeishuClient()
        self.c.add_weekly_task({"record_id": "rec_u1", "title": "旧标题", "status": "pending"})

    def test_update_success(self):
        rec = self.c.update_record("weekly_tasks", "rec_u1", {"title": "新标题"})
        assert rec["title"] == "新标题"

    def test_update_not_found_raises(self):
        with pytest.raises(ValueError, match="not found"):
            self.c.update_record("weekly_tasks", "rec_nonexist", {})


class TestMockFeishuClientHelpers:
    def test_clear(self):
        c = MockFeishuClient()
        c.add_weekly_task({"record_id": "r1"})
        c.clear()
        assert c.weekly_task_count == 0
        assert c.archive_count == 0


# ══════════════════════════════════════════════
# MockLLMClient
# ══════════════════════════════════════════════

class TestMockLLMClient:
    client: MockLLMClient | None = None

    def setup_method(self):
        self.client = MockLLMClient()

    def test_generate_returns_both_fields(self):
        tasks = [
            {"title": "T1", "status": "done", "owner_id": "a"},
            {"title": "T2", "status": "blocked", "owner_id": "b"},
            {"title": "T3", "status": "done", "owner_id": "a"},
        ]
        result = self.client.generate_summary(tasks, "2026-W23")
        assert "display_text" in result
        assert "machine_fields" in result

    def test_display_text_content(self):
        tasks = [{"status": "done"}] * 7 + [{"status": "blocked"}] * 1
        tasks += [{"status": "in_progress"}] * 2
        result = self.client.generate_summary(tasks, "2026-W23")
        dt = result["display_text"]
        assert "2026-W23" in dt
        assert "10" in dt
        assert "7" in dt  # done count
        assert "70" in dt  # completion rate

    def test_machine_fields_stats(self):
        tasks = [
            {"title": "A", "status": "done", "owner_id": "o1"},
            {"title": "B", "status": "blocked", "owner_id": "o2"},
            {"title": "C", "status": "done", "owner_id": "o1"},
        ]
        mf = self.client.generate_summary(tasks, "W01")["machine_fields"]
        assert mf["total_tasks"] == 3
        assert mf["completed_count"] == 2
        assert abs(mf["completion_rate"] - 0.67) < 0.02
        assert len(mf["blocked_tasks"]) == 1
        assert mf["blocked_tasks"][0]["title"] == "B"
        assert mf["owner_load"] == {"o1": 2, "o2": 1}
        assert mf["week_id"] == "W01"

    def test_empty_tasks(self):
        result = self.client.generate_summary([], "W01")
        assert result["machine_fields"]["total_tasks"] == 0
        assert result["machine_fields"]["completion_rate"] == 0

    def test_call_count(self):
        assert self.client.call_count == 0
        self.client.generate_summary([], "W01")
        self.client.generate_summary([], "W02")
        assert self.client.call_count == 2

    def test_reset(self):
        self.client.generate_summary([], "W01")
        self.client.reset()
        assert self.client.call_count == 0


# ══════════════════════════════════════════════
# AuditLogger
# ══════════════════════════════════════════════

class TestAuditLogger:
    log_dir: Path | None = None
    logger: AuditLogger | None = None

    def setup_method(self):
        self.log_dir = Path("test_logs")
        self.logger = AuditLogger(log_dir=self.log_dir)

    def teardown_method(self):
        if self.log_dir is not None and self.log_dir.exists():
            shutil.rmtree(self.log_dir, ignore_errors=True)

    def test_log_returns_id(self):
        req = {"request_id": "req-audit-1", "task_id": "t1", "employee_id": "e1",
               "project_id": "p1", "dry_run": True, "payload": {"week_id": "W23"}}
        aid = self.logger.log(req, "run", "success")
        assert aid.startswith("audit_")
        assert self.logger.last_log_id == aid

    def test_log_entry_structure(self):
        req = {"request_id": "r1", "task_id": "t1", "employee_id": "e1",
               "project_id": "p1", "dry_run": False, "payload": {"week_id": "W23"}}
        self.logger.log(req, "confirm", "success", writeback_target="task_archive")
        entry = self.logs[-1]
        assert entry["audit_log_id"].startswith("audit_")
        assert entry["request_id"] == "r1"
        assert entry["module_id"] == "archive_weekly"
        assert entry["task_id"] == "t1"
        assert entry["employee_id"] == "e1"
        assert entry["project_id"] == "p1"
        assert entry["action"] == "confirm"
        assert entry["status"] == "success"
        assert "input_hash" in entry
        assert entry["writeback_target"] == "task_archive"
        assert "created_at" in entry
        assert entry["error"] is None

    def test_log_with_error(self):
        req = {"request_id": "r_err", "task_id": "t1", "employee_id": "e1",
               "project_id": "p1", "dry_run": True, "payload": {}}
        aid = self.logger.log(req, "run", "failed", error="some error")
        entry = self.logger.get_logs()[-1]
        assert entry["error"] == "some error"

    def test_input_hash_deterministic(self):
        req = {"request_id": "r_hash", "task_id": "t1", "employee_id": "e1",
               "project_id": "p1", "dry_run": True, "payload": {"week_id": "W23"}}
        audit_id1 = self.logger.log(req, "run", "success")
        audit_id2 = self.logger.log(req, "run", "success")
        h1 = next(l["input_hash"] for l in self.logger.get_logs() if l["audit_log_id"] == audit_id1)
        h2 = next(l["input_hash"] for l in self.logger.get_logs() if l["audit_log_id"] == audit_id2)
        assert h1 == h2  # 相同 payload → 相同 hash

    def test_get_logs(self):
        for i in range(5):
            req = {"request_id": f"r_{i}", "task_id": "t1", "employee_id": "e1",
                   "project_id": "p1", "dry_run": True, "payload": {"week_id": "W23"}}
            self.logger.log(req, "run", "success")
        logs = self.logger.get_logs(limit=3)
        assert len(logs) == 3

    def test_get_logs_filtered(self):
        req_a = {"request_id": "ra", "task_id": "t1", "employee_id": "e1",
                 "project_id": "p1", "dry_run": True, "payload": {"week_id": "W23"}}
        req_b = {"request_id": "rb", "task_id": "t1", "employee_id": "e1",
                 "project_id": "p1", "dry_run": True, "payload": {"week_id": "W24"}}
        self.logger.log(req_a, "run", "success")
        self.logger.log(req_b, "confirm", "success")
        filtered = self.logger.get_logs_filtered(action="run")
        assert len(filtered) == 1
        filtered = self.logger.get_logs_filtered(request_id="rb")
        assert len(filtered) == 1

    @property
    def logs(self) -> list[dict[str, Any]]:
        if self.logger is None:
            return []
        return self.logger.logs
