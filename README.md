# 周期归档与复盘模块

## 模块目标

将 `weekly_tasks` 表中的本周任务归档到 `task_archive` 表，并生成可用于月度/季度总结的复盘摘要。

## 功能特性

- **dry_run 预览**：归档前预览本周任务与预期归档结果，不写入归档表
- **confirm 确认**：确认后写入归档表，支持幂等（重复请求自动跳过已归档任务）
- **force 覆盖**：已归档的周任务可通过 `force=true` 重新归档
- **复盘摘要**：自动生成包含完成率、阻塞任务、员工负载的复盘摘要
- **审计日志**：完整记录每次归档操作的审计轨迹（内存 + JSONL 文件）
- **Mock 数据**：内置飞书多维表格和 LLM 的 Mock 客户端，无需外部依赖

## 技术栈

- Python 3.10+
- FastAPI
- Pydantic v2
- pytest

## 快速开始

### 1. 安装依赖

```bash
cd weekly_tasks
pip install -r requirements.txt
```

### 2. 启动服务

```bash
python -m src.main
```

服务将在 `http://0.0.0.0:8000` 启动，访问 `http://localhost:8000/docs` 查看 API 文档。

### 3. 运行测试

```bash
pytest tests/ -v
```

## API 概览

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 健康检查 |
| POST | `/api/modules/archive/run` | 归档准备/预览（dry_run） |
| POST | `/api/modules/archive/confirm` | 使用 confirm_token 确认归档 |
| GET | `/api/audit-logs` | 查询审计日志 |

### dry-run / confirm 使用流程

```
1. POST /api/modules/archive/run   →  传入 week_id，dry_run=true 预览
2. 若返回 needs_confirmation，检查 display_text 和 machine_fields
3. POST /api/modules/archive/confirm?confirm_token=xxx  →  执行归档写入
4. GET  /api/audit-logs            →  查看审计日志
```

详见 `docs/api-examples.md`

## 项目结构

```
project/
├── README.md
├── MODULE_SPEC.md
├── CONTRACT.md
├── DECISIONS.md
├── HANDOFF.md
├── TEST_REPORT.md
├── requirements.txt
├── src/
│   ├── main.py              # FastAPI 应用入口
│   ├── api/
│   │   ├── routes.py        # 路由定义
│   │   └── models.py        # Pydantic 模型（BaseRequest / ModuleResponse）
│   ├── core/
│   │   ├── archive_service.py   # 归档业务逻辑（幂等、dry_run、confirm）
│   │   └── audit_logger.py      # 审计日志
│   ├── clients/
│   │   ├── feishu_mock.py   # Mock 飞书多维表格客户端
│   │   └── llm_mock.py      # Mock LLM 客户端
│   └── utils/
├── tests/
│   ├── test_api.py
│   ├── test_archive.py
│   └── test_mock_clients.py
├── mock-data/
│   ├── weekly_tasks.json    # 示例数据
│   └── archive_output.json  # 预期归档输出样例
└── docs/
    └── api-examples.md
```

## 已知限制

- 只支持 `weekly` 归档模式（`archive_mode` 仅支持 `weekly`）
- 使用内存存储，重启后数据丢失（仅供演示）
- 无并发锁，高并发下可能多次确认同一 week
- 当前幂等检查依赖内存，重启后可能重复归档

## 配置

Mock 模式下无需真实凭证。生产环境需替换 Mock 客户端为真实 SDK。

## 后续扩展

- 支持按月/季度归档
- 接入真实 LLM 生成更丰富的摘要
- 接入真实飞书 API
- 持久化存储（数据库）
- 定时触发（n8n 集成）
