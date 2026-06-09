"""Pydantic v2 模型定义，用于请求/响应数据校验。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ── 通用请求结构 ──────────────────────────────────────────

class BaseRequest(BaseModel):
    """通用请求结构，所有模块共享。"""

    request_id: str = Field(description="请求唯一 ID，用于幂等与追踪")
    task_id: str = Field(description="任务 ID")
    employee_id: str = Field(description="员工 ID")
    project_id: str = Field(description="项目 ID")
    dry_run: bool = Field(default=True, description="是否为预览模式（dry_run）")
    payload: Dict[str, Any] = Field(default_factory=dict, description="模块专用 payload")


# ── 模块 B 专用 Payload ──────────────────────────────────

class ArchivePayload(BaseModel):
    """归档模块专用 Payload。"""

    week_id: str = Field(description="周标识，如 '2026-W23'")
    archive_mode: str = Field(default="weekly", description="归档模式，仅支持 'weekly'")
    include_summary: bool = Field(default=True, description="是否生成复盘摘要")


# ── 响应模型（三态）──────────────────────────────────────

class ConfirmationInfo(BaseModel):
    """确认信息。当 dry_run=True 时，返回确认令牌供后续 confirm 使用。"""

    required: bool = Field(description="是否需要确认")
    confirm_token: Optional[str] = Field(default=None, description="确认令牌")
    expires_in_seconds: Optional[int] = Field(default=None, description="令牌过期时间（秒）")


class ErrorDetail(BaseModel):
    """错误详情。"""

    code: str = Field(description="错误代码")
    message: str = Field(description="错误信息")


class ModuleResponse(BaseModel):
    """统一响应模型，支持三态：success / failed / needs_confirmation。"""

    status: str = Field(description="状态：success | failed | needs_confirmation")
    request_id: str = Field(description="请求 ID")
    task_id: str = Field(description="任务 ID")
    employee_id: str = Field(description="员工 ID")
    project_id: str = Field(description="项目 ID")
    display_text: str = Field(description="面向用户的展示文本")
    machine_fields: Dict[str, Any] = Field(
        default_factory=dict, description="面向机器的结构化数据"
    )
    confirmation: ConfirmationInfo = Field(
        default_factory=lambda: ConfirmationInfo(required=False), description="确认信息"
    )
    errors: List[ErrorDetail] = Field(default_factory=list, description="错误列表")
    audit_log_id: str = Field(default="", description="审计日志 ID")


# ── 保留的辅助模型（用于 machine_fields 内嵌和审计日志查询）──

class TaskItem(BaseModel):
    """任务项。"""

    task_id: str
    title: str = ""
    description: str = ""
    assignee: str = ""
    status: str = ""
    priority: str = ""
    category: str = ""
    week_key: str = ""
    created_at: str = ""
    updated_at: str = ""
    already_archived: bool = False


class ArchiveRecordItem(BaseModel):
    """归档记录项。"""

    archive_id: str
    task_id: str
    title: str = ""
    description: str = ""
    assignee: str = ""
    status: str = ""
    priority: str = ""
    category: str = ""
    week_key: str = ""
    archived_at: str = ""
    archive_request_id: str = ""


class AuditEntryItem(BaseModel):
    """审计日志条目。"""

    audit_id: str
    request_id: str
    action: str
    status: str
    week_key: str = ""
    task_count: int = 0
    archived_count: int = 0
    skipped_count: int = 0
    error_message: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: str = ""


# ── 审计日志查询（独立端点，不使用 BaseRequest）──────────

class AuditLogResponse(BaseModel):
    """审计日志查询响应。"""

    total: int
    entries: list[AuditEntryItem]


class HealthResponse(BaseModel):
    """健康检查响应。"""

    status: str = "ok"
    service: str = "weekly-archive"
    version: str = "1.0.0"
