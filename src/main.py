"""FastAPI 应用入口 — 周期归档与复盘模块。"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Module B - Archive and Retrospective",
    description="周期归档与复盘模块：将 weekly_tasks 归档到 task_archive，生成复盘摘要。",
    version="1.0.0",
)

# 导入路由和组件
from src.api.routes import router, init_components  # noqa: E402
from src.api.routes import MockFeishuClient, AuditLogger  # noqa: E402

app.include_router(router)

# 加载 seed 数据并初始化组件
seed_path = Path(__file__).parent.parent / "mock-data" / "weekly_tasks.json"
init_components(
    feishu_client=MockFeishuClient(seed_file=seed_path),
    audit_logger=AuditLogger(),
)

logger.info("Application initialized with seed data from %s", seed_path)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
