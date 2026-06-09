# 移交说明 (HANDOFF)

## 项目状态

**当前版本**：v1.0.0
**状态**：开发完成，全部 64 个测试通过，可部署测试

## 已完成

- [x] 归档核心逻辑（`src/core/archive_service.py`）
- [x] dry-run / confirm 机制（两步式归档 + `confirm_token`）
- [x] Mock 飞书客户端（`src/clients/feishu_mock.py`）
- [x] Mock LLM 客户端（`src/clients/llm_mock.py`）
- [x] 审计日志（`src/core/audit_logger.py`，内存 + JSONL 双写）
- [x] FastAPI 应用框架和路由（`src/main.py`、`src/api/routes.py`）
- [x] Pydantic v2 数据校验（`src/api/models.py`）
- [x] 单元测试 + API 集成测试（64 个测试用例全部通过）
- [x] Mock 数据和 Seed 文件（`mock-data/weekly_tasks.json`）
- [x] 完整文档（README、MODULE_SPEC、CONTRACT、DECISIONS、HANDOFF、TEST_REPORT）

## 未完成 / 后续工作

### 短期（v1.1）

- [ ] 真实飞书 API 集成（替换 `MockFeishuClient`）
- [ ] 持久化存储（改用 PostgreSQL / MongoDB）
- [ ] 真实 LLM API 接入（替换 `MockLLMClient`）
- [ ] 添加认证/鉴权中间件
- [ ] 添加请求限流

### 中期（v1.2）

- [ ] 支持自定义归档周期（月度/季度）
- [ ] 复盘摘要导出为 PDF/Word
- [ ] 任务趋势分析和可视化
- [ ] 归档数据导出（CSV / Excel）

### 长期（v2.0）

- [ ] 多团队/多项目支持
- [ ] 实时推送归档结果（WebSocket）
- [ ] 与项目管理工具（Jira / Tapd）集成
- [ ] 定时触发（n8n 集成）

## 接入真实飞书

替换 `MockFeishuClient` 为官方 SDK，实现相同的接口方法：

- `list_records(table_name, query)` → `List[Dict]`
- `create_record(table_name, record)` → `Dict`
- `update_record(table_name, record_id, patch)` → `Dict`

在 `src/main.py` 和 `src/api/routes.py` 中替换客户端实例即可。

## 替换 Mock LLM

将 `MockLLMClient.generate_summary(tasks, week_id)` 改为调用真实 LLM API，并对输出进行 Pydantic 校验，确保返回结构包含：

```python
{
    "display_text": "面向用户的可读摘要",
    "machine_fields": {
        "total_tasks": int,
        "completed_count": int,
        "completion_rate": float,
        "blocked_tasks": list,
        "owner_load": dict,
        "week_id": str,
    }
}
```

## 关键文件说明

| 文件 | 说明 | 修改注意 |
|------|------|----------|
| `src/core/archive_service.py` | 核心业务逻辑 | 替换 Mock 客户端时需修改构造函数 |
| `src/clients/feishu_mock.py` | Mock 飞书客户端 | 替换为真实客户端需实现相同接口 |
| `src/clients/llm_mock.py` | Mock LLM 客户端 | 替换为真实 LLM 需实现相同接口 |
| `src/api/routes.py` | API 路由 | 新增接口在此添加 |
| `src/api/models.py` | Pydantic 模型 | 修改请求/响应结构时更新 |
| `src/core/audit_logger.py` | 审计日志 | 替换为数据库持久化时修改 |

## 风险点

- 当前幂等检查依赖内存，重启后可能重复归档
- 无并发锁，高并发下可能多次确认同一 week
- 审计日志仅写入本地 JSONL，无远程备份
- confirm_token 仅存储在内存中，服务重启后失效

## 测试

```bash
# 运行全部测试
pytest tests/ -v

# 运行指定测试
pytest tests/test_archive.py -v

# 查看测试覆盖率（需安装 pytest-cov）
pytest tests/ -v --cov=src --cov-report=term-missing
```

## 环境变量

当前 Mock 模式下无需真实凭证。生产环境需配置真实的飞书和 LLM 凭证。
