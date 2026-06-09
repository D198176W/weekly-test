"""Mock 飞书多维表格客户端，使用内存表模拟数据读写。

提供 list_records / create_record / update_record 接口，
模拟飞书多维表格的 CRUD 操作。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class MockFeishuClient:
    """用内存表模拟飞书多维表格。

    内部维护两个表：
      - weekly_tasks：周任务表，字段含 record_id, week_id, title, owner_id, priority, status, due_date
      - task_archive：归档记录表，字段含 record_id + 原始字段 + archived_at, original_week_id
    """

    def __init__(self, seed_file: str | Path | None = None):
        # 初始化两个表，从 mock-data/weekly_tasks.json 加载初始数据
        self.tables: Dict[str, List[Dict[str, Any]]] = {
            "weekly_tasks": [],
            "task_archive": [],
        }
        self._next_id = 1

        if seed_file:
            self._load_seed(seed_file)

    # ── 数据加载 ──────────────────────────────────────

    def _load_seed(self, path: str | Path) -> None:
        """从 JSON 文件加载初始数据到 weekly_tasks 表。"""
        p = Path(path)
        if not p.exists():
            logger.warning("Seed file not found: %s", p)
            return
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            for item in data:
                if "record_id" not in item:
                    item["record_id"] = f"rec_{self._next_id}"
                    self._next_id += 1
                self.tables.setdefault("weekly_tasks", []).append(item)
            logger.info(
                "Loaded %d records from seed file: %s", len(data), p
            )
        except json.JSONDecodeError:
            logger.error("Invalid JSON in seed file: %s", p)

    # ── 核心接口 ──────────────────────────────────────

    def list_records(
        self, table_name: str, query: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """返回符合 query 条件的记录列表。

        支持的过滤条件：
          - week_id: 等值匹配
          - record_id: 等值匹配
        """
        records = list(self.tables.get(table_name, []))
        if query:
            if "week_id" in query:
                records = [
                    r for r in records if r.get("week_id") == query["week_id"]
                ]
            if "record_id" in query:
                records = [
                    r for r in records if r.get("record_id") == query["record_id"]
                ]
            if "owner_id" in query:
                records = [
                    r for r in records if r.get("owner_id") == query["owner_id"]
                ]
        return records

    def create_record(self, table_name: str, record: Dict[str, Any]) -> Dict[str, Any]:
        """创建记录，返回包含 record_id 的完整记录。"""
        new_record = {**record, "record_id": f"rec_{self._next_id}"}
        self._next_id += 1
        # 添加创建时间
        if "created_at" not in new_record:
            new_record["created_at"] = datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
        self.tables.setdefault(table_name, []).append(new_record)
        logger.debug("Created record in %s: %s", table_name, new_record["record_id"])
        return new_record

    def update_record(
        self, table_name: str, record_id: str, patch: Dict[str, Any]
    ) -> Dict[str, Any]:
        """更新记录，返回更新后的记录。"""
        for rec in self.tables.get(table_name, []):
            if rec.get("record_id") == record_id:
                rec.update(patch)
                logger.debug("Updated record: %s", record_id)
                return rec
        raise ValueError(f"Record {record_id} not found in {table_name}")

    # ── 便捷查询方法 ──────────────────────────────────

    def get_weekly_tasks(self, week_id: str) -> List[Dict[str, Any]]:
        """按周 ID 查询所有周任务。"""
        return self.list_records("weekly_tasks", {"week_id": week_id})

    def get_archived_by_week(self, week_id: str) -> List[Dict[str, Any]]:
        """按周 ID 查询已归档的记录。"""
        return self.list_records("task_archive", {"week_id": week_id})

    @property
    def weekly_task_count(self) -> int:
        return len(self.tables.get("weekly_tasks", []))

    @property
    def archive_count(self) -> int:
        return len(self.tables.get("task_archive", []))

    # ── 辅助方法（测试用）──

    def add_weekly_task(self, task: Dict[str, Any]) -> None:
        """手动添加一条周任务（用于测试）。"""
        if "record_id" not in task:
            task["record_id"] = f"rec_{self._next_id}"
            self._next_id += 1
        self.tables.setdefault("weekly_tasks", []).append(task)

    def add_archived_task(self, task: Dict[str, Any]) -> None:
        """手动添加一条归档记录（用于测试）。"""
        if "record_id" not in task:
            task["record_id"] = f"rec_{self._next_id}"
            self._next_id += 1
        self.tables.setdefault("task_archive", []).append(task)

    def clear(self) -> None:
        """清空所有表（用于测试）。"""
        self.tables["weekly_tasks"].clear()
        self.tables["task_archive"].clear()
