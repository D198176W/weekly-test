# 模块规格说明 (MODULE_SPEC)

## 模块名称

周期归档与复盘模块 (Weekly Archive & Review Module)

## 模块目标

将 `weekly_tasks` 表中指定周的任务归档到 `task_archive` 表，并生成可用于月度/季度总结的复盘摘要。

## 负责

- 归档指定周的任务到历史表（`task_archive`）
- 生成完成率、阻塞任务列表、员工负载统计
- 调用 LLM 生成可读摘要（`display_text` + `machine_fields`）
- 提供 dry_run 预览机制
- 提供 confirm 确认机制，防止误操作
- 记录完整审计日志

## 不负责

- 真实飞书集成（由 Mock 替代，后续替换）
- 用户鉴权与权限管理
- 任务创建和更新（由模块 A 负责）
- 持久化存储（当前为内存存储，仅供演示）

## 输入来源

- HTTP API 接收 `BaseRequest`，其中 `payload` 包含：
  - `week_id` (string, required): 周标识，如 `"2026-W23"`
  - `archive_mode` (string, default `"weekly"`): 归档模式
  - `include_summary` (bool, default `true`): 是否生成复盘摘要
  - `force` (bool, default `false`): 是否强制覆盖已归档记录

## 输出去向

- Mock Feishu 的 `task_archive` 表（内存字典）
- 审计日志（内存列表 + `logs/audit.jsonl` 文件）
- HTTP 响应：`ModuleResponse`（三态：success / failed / needs_confirmation）

## 功能规格

### F1: dry_run 预览（POST /api/modules/archive/run）

- **输入**：`week_id`、`dry_run`（默认 true）、`include_summary`、`force`
- **处理**：
  1. 从 `weekly_tasks` 读取指定周的任务
  2. 无数据时返回 `NO_DATA` 错误
  3. 幂等检查：若 `task_archive` 中已存在该周记录且 `force=false`，返回 `ALREADY_ARCHIVED`
  4. 计算完成率、阻塞任务、员工负载
  5. 若 `include_summary=true`，调用 LLM 生成摘要
  6. 返回 `needs_confirmation` + `confirm_token`
- **输出**：`ModuleResponse`（status=`needs_confirmation`）

### F2: confirm 确认归档（POST /api/modules/archive/confirm）

- **输入**：`confirm_token`（查询参数）
- **处理**：
  1. 验证 token 有效性
  2. 将缓存的任务批量写入 `task_archive`（添加 `archived_at` 和 `original_week_id`）
  3. 记录审计日志（action=`confirm`）
  4. 消费（删除）token
- **输出**：`ModuleResponse`（status=`success` 或 `failed`）

### F3: 复盘摘要生成

- **输入**：周标识 + 任务列表
- **处理**：
  1. 统计任务总数、完成数、阻塞数
  2. 按人员分组统计负载
  3. Mock LLM 生成 `display_text`（可读文本）和 `machine_fields`（结构化数据）
- **输出**：`{"display_text": "...", "machine_fields": {...}}`

### F4: 审计日志

- **记录内容**：
  - `audit_log_id`：审计条目唯一 ID
  - `request_id` / `task_id` / `employee_id` / `project_id`：关联信息
  - `module_id`：模块标识（`archive_weekly`）
  - `action`：操作类型（`dry_run` / `run` / `confirm`）
  - `status`：操作结果（`success` / `failed` / `needs_confirmation`）
  - `input_hash`：输入 payload 的 MD5 哈希（用于幂等追踪）
  - `writeback_target`：写回目标表
  - `created_at`：UTC ISO 8601 时间戳
  - `error`：错误信息（如有）
- **存储**：内存列表 + JSONL 文件（`logs/audit.jsonl`）

### F5: 幂等处理

- 同一 `week_id` 在未设置 `force=true` 时只能归档一次
- 重复调用 `run`（非 force）返回 `ALREADY_ARCHIVED`
- 重复调用 `confirm`（同一 token）第二次会失败（token 已消费）

## 关键状态

| 状态 | 说明 |
|------|------|
| `needs_confirmation` | 预览成功，等待用户确认 |
| `success` | 确认归档成功 |
| `failed` | 操作失败（含具体错误码） |

## 人工确认点

- 归档前需通过 `confirm_token` 确认（主管/操作员二次确认）
- 若已存在归档记录且未设置 `force=true`，返回失败（防止误覆盖）

## 数据模型

### weekly_tasks 表

| 字段 | 类型 | 说明 |
|------|------|------|
| record_id | string | 记录唯一 ID（由 MockClient 生成） |
| title | string | 任务标题 |
| description | string | 任务描述 |
| owner_id | string | 负责人 ID |
| status | string | 状态：`done` / `in_progress` / `blocked` / ... |
| priority | string | 优先级：`high` / `medium` / `low` |
| week_id | string | 周标识（如 `2026-W23`） |
| due_date | string | 截止日期（ISO 8601） |

### task_archive 表

| 字段 | 类型 | 说明 |
|------|------|------|
| record_id | string | 归档记录唯一 ID |
| title / description / owner_id / status / priority | string | 原始任务字段 |
| archived_at | string | 归档时间（UTC ISO 8601） |
| original_week_id | string | 原始周标识 |

## 错误处理

| 错误码 | 场景 | HTTP 状态 |
|--------|------|-----------|
| `MISSING_WEEK_ID` | payload 中缺少 `week_id` | 400 |
| `NO_DATA` | 指定周没有任务可归档 | 200 (status: failed) |
| `ALREADY_ARCHIVED` | 该周已归档且未设置 `force=true` | 200 (status: failed) |
| `INVALID_TOKEN` | `confirm_token` 无效或已过期 | 200 (status: failed) |

## 约束

- 所有 ID 使用 `{prefix}-{uuid_short}` 或 `{prefix}-{uuid4}` 格式
- `week_id` 使用 ISO 周格式 `YYYY-WXX`
- 时间戳使用 UTC ISO 8601 格式

## 后续扩展

- 支持按月/季度归档
- 接入真实 LLM 生成更丰富的摘要
- 接入真实飞书 API（替换 `MockFeishuClient`）
- 持久化存储（PostgreSQL / MongoDB）
- 定时触发（n8n 集成）
- 复盘摘要导出为 PDF/Word
- 多团队/多项目支持
