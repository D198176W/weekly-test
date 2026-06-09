"""复盘摘要生成器，基于归档数据构建上下文并调用 Mock LLM 生成摘要。"""

from __future__ import annotations

from collections import Counter
from typing import Any

from src.clients.feishu_mock import ArchiveRecord
from src.clients.llm_mock import LLMMockClient


class SummaryGenerator:
    """复盘摘要生成器。"""

    def __init__(self, llm_client: LLMMockClient | None = None):
        self._llm = llm_client or LLMMockClient()

    def generate(
        self,
        week_key: str,
        records: list[ArchiveRecord],
        extra_context: dict[str, Any] | None = None,
    ) -> str:
        """
        根据归档记录生成复盘摘要。

        Args:
            week_key: 周标识
            records: 归档记录列表
            extra_context: 额外上下文信息

        Returns:
            Markdown 格式的复盘摘要
        """
        context = self._build_context(week_key, records)
        if extra_context:
            context.update(extra_context)
        return self._llm.generate_summary(context)

    def _build_context(
        self, week_key: str, records: list[ArchiveRecord]
    ) -> dict[str, Any]:
        """从归档记录中提取统计上下文。"""
        total = len(records)
        by_category = Counter(r.category for r in records if r.category)
        by_assignee = Counter(r.assignee for r in records if r.assignee)
        by_priority = Counter(r.priority for r in records if r.priority)
        by_status = Counter(r.status for r in records if r.status)

        completed = by_status.get("completed", 0) + by_status.get("done", 0)
        overdue = by_status.get("overdue", 0)
        pending = total - completed - overdue

        return {
            "week_key": week_key,
            "total_tasks": total,
            "completed_tasks": completed,
            "pending_tasks": pending,
            "overdue_tasks": overdue,
            "by_category": dict(by_category),
            "by_assignee": dict(by_assignee),
            "by_priority": dict(by_priority),
        }
