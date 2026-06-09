"""ID 生成器模块，用于生成 request_id、task_id、archive_id 等唯一标识符。"""

import uuid
from datetime import datetime, timezone


def generate_request_id() -> str:
    """生成请求唯一 ID，格式：req-{timestamp}-{uuid_short}"""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    short = uuid.uuid4().hex[:8]
    return f"req-{ts}-{short}"


def generate_task_id() -> str:
    """生成任务唯一 ID，格式：task-{uuid4}"""
    return f"task-{uuid.uuid4().hex}"


def generate_archive_id() -> str:
    """生成归档记录唯一 ID，格式：arch-{timestamp}-{uuid_short}"""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    short = uuid.uuid4().hex[:8]
    return f"arch-{ts}-{short}"


def generate_audit_id() -> str:
    """生成审计日志唯一 ID，格式：aud-{uuid4}"""
    return f"aud-{uuid.uuid4().hex}"


def generate_week_key(date: datetime | None = None) -> str:
    """生成周标识键，格式：YYYY-WXX（ISO 周）"""
    d = date or datetime.now(timezone.utc)
    iso_cal = d.isocalendar()
    return f"{iso_cal[0]}-W{iso_cal[1]:02d}"


def generate_confirm_token() -> str:
    """生成确认令牌，格式：cfm-{timestamp}-{uuid_short}"""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    short = uuid.uuid4().hex[:8]
    return f"cfm-{ts}-{short}"
