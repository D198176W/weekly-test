"""Mock LLM 客户端，模拟生成复盘摘要。

输出结构：
{
    "display_text": "...",       // 面向用户的可读摘要文本
    "machine_fields": {...}      // 面向机器的结构化统计数据
}
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


class MockLLMClient:
    """模拟 LLM 客户端，基于任务列表统计生成复盘摘要。"""

    def __init__(self):
        self._call_count: int = 0

    def generate_summary(self, tasks: List[Dict[str, Any]], week_id: str) -> Dict[str, Any]:
        """
        模拟 LLM 生成周报摘要。

        Args:
            tasks: 任务字典列表，每条含 status / owner_id / title 等字段
            week_id: 周标识，如 "2026-W23"

        Returns:
            {
                "display_text": "本周（2026-W23）共 10 个任务...",
                "machine_fields": {
                    "total_tasks": 10,
                    "completed_count": 7,
                    "completion_rate": 0.70,
                    "blocked_tasks": [...],
                    "owner_load": {...},
                    "week_id": "2026-W23"
                }
            }
        """
        self._call_count += 1

        total = len(tasks)
        done = sum(1 for t in tasks if t.get("status") == "done")
        blocked = [t for t in tasks if t.get("status") == "blocked"]

        owner_load: Dict[str, int] = {}
        for t in tasks:
            owner = t.get("owner_id") or t.get("assignee")
            if owner:
                owner_load[owner] = owner_load.get(owner, 0) + 1

        completion_rate = round(done / total, 2) if total else 0.0

        display_text = (
            f"本周（{week_id}）共 {total} 个任务，完成 {done} 个，"
            f"完成率 {completion_rate:.1%}。"
            f"阻塞任务 {len(blocked)} 个，员工负载分布：{owner_load}。"
        )

        machine_fields = {
            "total_tasks": total,
            "completed_count": done,
            "completion_rate": completion_rate,
            "blocked_tasks": [
                {"title": t.get("title", ""), "owner": t.get("owner_id") or t.get("assignee")}
                for t in blocked
            ],
            "owner_load": owner_load,
            "week_id": week_id,
        }

        result = {"display_text": display_text, "machine_fields": machine_fields}
        logger.info(
            "LLM summary generated: total=%d done=%d rate=%.2f",
            total, done, completion_rate,
        )
        return result

    @property
    def call_count(self) -> int:
        return self._call_count

    def reset(self):
        self._call_count = 0
