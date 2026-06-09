# 架构决策记录 (DECISIONS)

## ADR-001: 使用 FastAPI + Pydantic v2

**状态**：已采纳

**背景**：需要选择 Web 框架和数据校验方案。

**决策**：使用 FastAPI 作为 Web 框架，Pydantic v2 作为数据校验库。

**理由**：
- FastAPI 原生支持 async，性能优异
- 自动生成 OpenAPI 文档，降低 API 契约维护成本
- Pydantic v2 与 FastAPI 深度集成，类型提示即文档
- Python 3.10+ 的 `str | None` 语法比 `Optional[str]` 更简洁

---

## ADR-002: 内存字典模拟飞书多维表格

**状态**：已采纳

**背景**：需要模拟飞书多维表格的数据读写，但不依赖外部服务。

**决策**：使用内存字典（dict）模拟飞书多维表格，通过 `MockFeishuClient` 封装读写操作。

**理由**：
- 零外部依赖，无需网络连接
- 测试隔离性好，每个测试用例可独立初始化
- 可通过 JSON seed 文件预加载数据
- 生产环境只需替换为真实飞书 API 客户端，接口保持一致

**替代方案**：
- SQLite：更接近真实数据库，但增加复杂度
- 真实飞书 API：需要凭证和网络，不适合单元测试

---

## ADR-003: Mock LLM 生成复盘摘要

**状态**：已采纳

**背景**：复盘摘要需要 LLM 生成，但不应依赖外部 API。

**决策**：使用 `MockLLMClient` 基于模板规则生成摘要，不调用真实 LLM API。

**理由**：
- 确定性强，测试结果可预测
- 无需 API Key 和网络
- 生成逻辑基于任务统计数据，覆盖核心场景
- 后续替换为真实 LLM 只需实现相同接口

---

## ADR-004: dry_run / confirm 两步式归档

**状态**：已采纳

**背景**：归档操作具有不可逆性，需要预览机制防止误操作删除未完成周任务数据。

**决策**：采用 `run`（dry_run 预览）+ `confirm`（确认写入）两步式操作流程。

**理由**：
- 预览让用户确认归档范围，避免误操作
- `confirm` 才实际写入，保证数据安全
- `run` 和 `confirm` 共享核心逻辑，减少重复代码
- 符合用户对"先预览后执行"的操作预期
- 返回 `needs_confirmation` 状态 + `confirm_token`，便于异步确认

---

## ADR-005: 基于 week_id 的幂等机制

**状态**：已采纳

**背景**：网络不稳定或用户重复点击可能导致归档被多次调用。

**决策**：使用 `week_id` 作为幂等键，通过查询 `task_archive` 是否已存在相同 `week_id` 避免重复归档。

**理由**：
- 简单直观，容易理解和实现
- 与业务语义一致：每个周只能归档一次（除非 force）
- 重复调用返回 `ALREADY_ARCHIVED`，用户可感知幂等行为

**替代方案**：
- 基于 `request_id` 去重：需要额外的存储来记录已处理的 request_id
- 分布式锁：过度设计，当前规模不需要

---

## ADR-006: 审计日志双写（内存 + 文件）

**状态**：已采纳

**背景**：需要持久化审计日志，同时支持高效查询。

**决策**：审计日志同时写入内存列表和 JSONL 文件。

**理由**：
- 内存列表支持快速查询和过滤
- JSONL 文件提供持久化，便于日志分析和归档
- 双写不影响性能（文件 I/O 为追加模式）

---

## ADR-007: ID 生成策略

**状态**：已采纳

**背景**：各实体需要唯一 ID。

**决策**：采用 `{prefix}-{uuid_short}` 格式，prefix 区分实体类型。

| 实体 | prefix | 示例 |
|------|--------|------|
| 记录 | rec | rec_1 |
| 审计 | audit | audit_abc12345 |
| 确认令牌 | confirm | confirm_req-001 |

**理由**：
- prefix 便于识别实体类型
- uuid_short 保证唯一性
- 人类可读性优于纯 UUID

---

## ADR-008: 响应三态设计

**状态**：已采纳

**背景**：模块响应需要统一格式，支持成功、失败、待确认三种状态。

**决策**：采用 `ModuleResponse` 统一响应模型，含 `status`（`success` / `failed` / `needs_confirmation`）、`display_text`、`machine_fields`、`confirmation`、`errors`、`audit_log_id`。

**理由**：
- 统一格式便于前端/调用方处理
- `display_text` 面向用户，`machine_fields` 面向机器，职责分离
- `confirmation` 承载确认元数据，支持 dry_run → confirm 流程
- `audit_log_id` 便于问题追踪

---

## AI 辅助使用

- 使用 AI 生成初始代码框架和业务逻辑草稿
- 人工审查 Pydantic 模型和边界条件
- 补充边界测试用例（空数据、重复归档、无效 token 等）
