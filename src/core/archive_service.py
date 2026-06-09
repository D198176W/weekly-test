"""归档服务核心业务逻辑。

实现：
  - dry_run / confirm 两步式归档
  - 幂等检查（ALREADY_ARCHIVED）
  - force 参数（强制覆盖已有归档）
  - NO_DATA 错误处理
  - 完成率、阻塞任务、员工负载统计

响应三态：needs_confirmation / success / failed
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict

from src.clients.feishu_mock import MockFeishuClient
from src.clients.llm_mock import MockLLMClient
from src.core.audit_logger import AuditLogger

logger = logging.getLogger(__name__)

# confirm_token 过期时间（秒）
CONFIRM_TOKEN_EXPIRES = 1800


class ArchiveService:
    """归档服务，核心业务逻辑入口。"""

    def __init__(
        self,
        feishu_client: MockFeishuClient,
        llm_client: MockLLMClient,
        audit_logger: AuditLogger,
    ):
        self.feishu = feishu_client
        self.llm = llm_client
        self.audit = audit_logger
        # 存储 confirm_token → {request, tasks, summary} 的映射
        self.confirm_tokens: Dict[str, Dict[str, Any]] = {}

    # ── 公开接口 ──────────────────────────────────────

    def prepare_archive(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """
        处理 run 请求（dry_run 或需要确认的状态）。

        流程：
          1. 查询 weekly_tasks 中该 week_id 的所有任务
          2. 无数据返回 NO_DATA 错误
          3. 幂等检查（已归档且非 force 返回 ALREADY_ARCHIVED）
          4. 计算完成率、阻塞任务、员工负载
          5. 调用 LLM 生成摘要
          6. 返回 needs_confirmation + confirm_token
        """
        payload = request.get("payload") or {}
        week_id = payload.get("week_id")
        if not week_id:
            return self._error_response(request, "MISSING_WEEK_ID", "Missing required field 'week_id' in payload")

        dry_run = request.get("dry_run", True)
        force = payload.get("force", False)
        include_summary = payload.get("include_summary", True)

        # 1. 查询周任务
        tasks = self.feishu.list_records("weekly_tasks", {"week_id": week_id})
        if not tasks:
            return self._error_response(
                request, "NO_DATA",
                f"Week {week_id} has no tasks to archive"
            )

        # 2. 幂等检查
        if not force:
            archived = self.feishu.list_records("task_archive", {"week_id": week_id})
            if archived:
                logger.info(
                    "Week %s already has %d archived records. Force=%s",
                    week_id, len(archived), force,
                )
                return self._error_response(
                    request, "ALREADY_ARCHIVED",
                    f"Week {week_id} already archived ({len(archived)} records). Use force=true to override."
                )

        # 3. 统计计算
        total = len(tasks)
        done_count = sum(1 for t in tasks if t.get("status") == "done")
        blocked = [t for t in tasks if t.get("status") == "blocked"]
        owner_load: Dict[str, int] = {}
        for t in tasks:
            owner = t.get("owner_id")
            if owner:
                owner_load[owner] = owner_load.get(owner, 0) + 1

        completion_rate = round(done_count / total, 2) if total else 0.0

        # 4. 生成摘要
        summary = None
        if include_summary:
            summary = self.llm.generate_summary(tasks, week_id)

        display_text = (
            summary["display_text"] if summary
            else f"已准备归档 week {week_id}，共 {total} 条记录。"
        )

        machine_fields = {
            "week_id": week_id,
            "archived_records_count": total,
            "completion_rate": completion_rate,
            "blocked_tasks": [
                {"title": t.get("title", ""), "owner": t.get("owner_id")}
                for t in blocked
            ],
            "owner_load": owner_load,
            "summary": summary["machine_fields"] if summary else None,
            "writeback_target": "task_archive",
        }

        # 5. 返回 needs_confirmation（无论 dry_run 都需要确认）
        return self._needs_confirmation_response(
            request, machine_fields, display_text, tasks, summary
        )

    def confirm_archive(self, confirm_token: str) -> Dict[str, Any]:
        """
        执行确认后的实际归档写入。

        将预览阶段缓存的任务批量写入 task_archive 表。
        """
        context = self.confirm_tokens.get(confirm_token)
        if not context:
            logger.warning("Invalid or expired confirm token: %s", confirm_token)
            return {
                "status": "failed",
                "display_text": "Invalid or expired confirm token.",
                "errors": [{"code": "INVALID_TOKEN", "message": "confirm_token 无效或已过期"}],
            }

        req = context["request"]
        tasks = context["tasks"]
        summary_context = context.get("summary")

        week_id = req["payload"]["week_id"]

        # 写入 task_archive
        archived_records = []
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for task in tasks:
            archive_record = {
                **task,
                "archived_at": now,
                "original_week_id": week_id,
            }
            # 移除 record_id 让 create_record 生成新的
            archive_record.pop("record_id", None)
            created = self.feishu.create_record("task_archive", archive_record)
            archived_records.append(created)

        # 记录审计日志
        audit_log_id = self.audit.log(
            request=req,
            action="confirm",
            status="success",
            writeback_target="task_archive",
        )

        # 清理 token
        del self.confirm_tokens[confirm_token]

        logger.info(
            "Archived %d records for week %s (audit=%s)",
            len(archived_records), week_id, audit_log_id,
        )

        return {
            "status": "success",
            "request_id": req["request_id"],
            "task_id": req["task_id"],
            "employee_id": req["employee_id"],
            "project_id": req["project_id"],
            "display_text": f"成功归档 week {week_id}，共 {len(archived_records)} 条记录。",
            "machine_fields": {
                "archived_records": archived_records,
                "summary": summary_context if summary_context else None,
                "week_id": week_id,
            },
            "confirmation": {
                "required": False,
                "confirm_token": None,
                "expires_in_seconds": None,
            },
            "errors": [],
            "audit_log_id": audit_log_id,
        }

    # ── 内部方法 ──────────────────────────────────────

    def _needs_confirmation_response(
        self,
        request: Dict[str, Any],
        machine_fields: Dict[str, Any],
        display_text: str,
        tasks: list[Dict[str, Any]] | None = None,
        summary: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """构建 needs_confirmation 响应。"""
        token = f"confirm_{request['request_id']}"
        self.confirm_tokens[token] = {
            "request": request,
            "tasks": tasks or self.feishu.list_records(
                "weekly_tasks",
                {"week_id": request["payload"]["week_id"]},
            ),
            "summary": machine_fields.get("summary"),
        }
        audit_log_id = self.audit.log(
            request=request,
            action="dry_run",
            status="needs_confirmation",
        )
        return {
            "status": "needs_confirmation",
            "request_id": request["request_id"],
            "task_id": request["task_id"],
            "employee_id": request["employee_id"],
            "project_id": request["project_id"],
            "display_text": display_text,
            "machine_fields": machine_fields,
            "confirmation": {
                "required": True,
                "confirm_token": token,
                "expires_in_seconds": CONFIRM_TOKEN_EXPIRES,
            },
            "errors": [],
            "audit_log_id": audit_log_id,
        }

    def _error_response(
        self, request: Dict[str, Any], code: str, message: str
    ) -> Dict[str, Any]:
        """构建 failed 响应。"""
        audit_log_id = self.audit.log(
            request=request,
            action="run",
            status="failed",
            error=message,
        )
        return {
            "status": "failed",
            "request_id": request["request_id"],
            "task_id": request["task_id"],
            "employee_id": request["employee_id"],
            "project_id": request["project_id"],
            "display_text": message,
            "machine_fields": {"error_code": code},
            "confirmation": {
                "required": False,
                "confirm_token": None,
                "expires_in_seconds": None,
            },
            "errors": [
                {"code": code, "message": message}
            ],
            "audit_log_id": audit_log_id,
        }

    # ── 审计日志查询 ──────────────────────────────────

    def get_audit_logs(self, **filters: Any) -> list[dict[str, Any]]:
        """查询审计日志。"""
        return self.audit.get_logs_filtered(**filters)
