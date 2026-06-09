"""审计日志模块，记录归档操作的完整审计轨迹。

审计日志条目包含：
- audit_log_id: 审计日志唯一 ID
- request_id / task_id / employee_id / project_id: 关联信息
- module_id: 模块标识（默认 "archive_weekly"）
- action / status: 操作类型与结果
- input_hash: 输入 payload 的哈希值（用于幂等追踪）
- writeback_target: 写回目标表
- created_at: 创建时间
- error: 错误信息（如有）
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import uuid4

logger = logging.getLogger(__name__)


class AuditLogger:
    """审计日志管理器。

    支持两种 log 方式：
      1. log(request_dict, ...) — 接收完整请求字典（新接口）
      2. log_legacy(...) — 接收分离参数（兼容旧接口）
    """

    def __init__(self, log_dir: str | Path = "logs"):
        self.logs: list[dict[str, Any]] = []
        self.last_log_id: str = ""
        self._log_dir = Path(log_dir)
        self._log_dir.mkdir(parents=True, exist_ok=True)

    def log(
        self,
        request: dict[str, Any],
        action: str,
        status: str,
        writeback_target: Optional[str] = None,
        error: Optional[str] = None,
    ) -> str:
        """
        记录一条审计日志（新接口，接收完整 request 字典）。

        Returns:
            audit_log_id: 审计日志唯一 ID
        """
        log_id = f"audit_{uuid4().hex[:8]}"

        # 计算 input_hash
        payload_str = json.dumps(request.get("payload", {}), sort_keys=True, ensure_ascii=False)
        input_hash = hashlib.md5(payload_str.encode()).hexdigest()

        entry: dict[str, Any] = {
            "audit_log_id": log_id,
            "request_id": request.get("request_id", ""),
            "module_id": "archive_weekly",
            "task_id": request.get("task_id", ""),
            "employee_id": request.get("employee_id", ""),
            "project_id": request.get("project_id", ""),
            "action": action,
            "status": status,
            "input_hash": input_hash,
            "writeback_target": writeback_target,
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "error": error,
        }

        self.logs.append(entry)
        self.last_log_id = log_id
        self._write_to_file(entry)

        logger.info(
            "Audit[%s]: req=%s action=%s status=%s target=%s",
            log_id, entry["request_id"], action, status, writeback_target,
        )
        return log_id

    # ── 兼容旧接口（供内部使用）────────────────────────

    def log_legacy(
        self,
        request_id: str = "",
        action: str = "",
        status: str = "",
        week_key: str = "",
        task_count: int = 0,
        archived_count: int = 0,
        skipped_count: int = 0,
        error_message: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """旧式日志记录（兼容性保留）。"""
        log_id = f"audit_{uuid4().hex[:8]}"
        entry: dict[str, Any] = {
            "audit_log_id": log_id,
            "request_id": request_id,
            "module_id": "archive_weekly",
            "action": action,
            "status": status,
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "error": error_message,
            "_legacy": True,
        }
        self.logs.append(entry)
        self.last_log_id = log_id
        self._write_to_file(entry)
        return log_id

    # ── 查询 ─────────────────────────────────────────

    def get_logs(self, limit: int = 100) -> list[dict[str, Any]]:
        """获取最近的 N 条审计日志。"""
        return list(reversed(self.logs[-limit:]))

    def get_logs_filtered(
        self,
        request_id: str | None = None,
        action: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        """按条件过滤审计日志。"""
        results = list(self.logs)
        if request_id:
            results = [e for e in results if e.get("request_id") == request_id]
        if action:
            results = [e for e in results if e.get("action") == action]
        if status:
            results = [e for e in results if e.get("status") == status]
        return results

    # ── 持久化 ──────────────────────────────────────

    def _write_to_file(self, entry: dict[str, Any]) -> None:
        log_file = self._log_dir / "audit.jsonl"
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def clear(self) -> None:
        self.logs.clear()

    @property
    def entry_count(self) -> int:
        return len(self.logs)
