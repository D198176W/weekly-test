"""API 路由定义。

路由：
  POST /api/modules/archive/run     — 归档准备/预览
  POST /api/modules/archive/confirm — 确认归档
  GET  /api/audit-logs              — 查询审计日志
  GET  /health                      — 健康检查
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from src.api.models import BaseRequest, ModuleResponse
from src.clients.feishu_mock import MockFeishuClient
from src.clients.llm_mock import MockLLMClient
from src.core.archive_service import ArchiveService
from src.core.audit_logger import AuditLogger

router = APIRouter()

# ── 延迟初始化 ──────────────────────────────────

_feishu: MockFeishuClient | None = None
_llm: MockLLMClient | None = None
_audit: AuditLogger | None = None
_svc: ArchiveService | None = None


def _ensure_svc() -> ArchiveService:
    global _svc
    if _svc is None and _feishu and _llm and _audit:
        _svc = ArchiveService(_feishu, _llm, _audit)
    if _svc is None:
        raise RuntimeError("Components not initialized")
    return _svc


def init_components(
    feishu_client: MockFeishuClient,
    audit_logger: AuditLogger,
    llm_client: MockLLMClient | None = None,
) -> None:
    """初始化所有组件（由 main.py 在启动时调用）。"""
    global _feishu, _llm, _audit, _svc
    _feishu = feishu_client
    _llm = llm_client or MockLLMClient()
    _audit = audit_logger
    _svc = None


def set_feishu_client(client: MockFeishuClient) -> None:
    """替换飞书客户端（测试用）。兼容旧接口。"""
    init_components(client, _audit or AuditLogger())


def set_audit_logger(logger_obj: AuditLogger) -> None:
    """替换审计日志器（测试用）。兼容旧接口。"""
    if _feishu:
        init_components(_feishu, logger_obj)


# ══════════════════════════════════════════════
# 路由
# ══════════════════════════════════════════════

@router.post("/api/modules/archive/run", response_model=ModuleResponse)
async def run_archive(request: BaseRequest):
    """归档入口：查询任务并返回 needs_confirmation + confirm_token。"""
    if "week_id" not in request.payload:
        raise HTTPException(400, "Missing required field 'week_id' in payload")
    return _ensure_svc().prepare_archive(request.model_dump())


@router.post("/api/modules/archive/confirm")
async def confirm_archive(confirm_token: str = Query(...)):
    """使用确认令牌执行实际归档写入。"""
    return _ensure_svc().confirm_archive(confirm_token)


@router.get("/api/audit-logs")
async def get_audit_logs(limit: int = Query(100, ge=1, le=1000)):
    """查询审计日志。"""
    logs = _audit.get_logs(limit=limit) if _audit else []
    return {"logs": logs}


@router.get("/health")
async def health():
    return {"status": "ok"}
