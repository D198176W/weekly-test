# API 契约 (CONTRACT)

## Base URL

```
http://localhost:8000
```

## 通用请求模型

所有模块入口使用 `BaseRequest`：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| request_id | string | 是 | 请求唯一 ID，用于幂等与追踪 |
| task_id | string | 是 | 任务 ID |
| employee_id | string | 是 | 员工 ID |
| project_id | string | 是 | 项目 ID |
| dry_run | bool | 否 | 是否为预览模式，默认 true |
| payload | object | 否 | 模块专用 payload |

### Payload 字段（归档模块）

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| week_id | string | 是 | 周标识，如 `"2026-W23"` |
| archive_mode | string | 否 | 归档模式，仅支持 `"weekly"`，默认 `"weekly"` |
| include_summary | bool | 否 | 是否生成复盘摘要，默认 true |
| force | bool | 否 | 是否强制覆盖已归档记录，默认 false |

## 通用响应模型

响应为 `ModuleResponse`，支持三态：

| 字段 | 类型 | 说明 |
|------|------|------|
| status | string | `success` / `failed` / `needs_confirmation` |
| request_id | string | 请求 ID |
| task_id | string | 任务 ID |
| employee_id | string | 员工 ID |
| project_id | string | 项目 ID |
| display_text | string | 面向用户的展示文本 |
| machine_fields | object | 面向机器的结构化数据 |
| confirmation | object | 确认信息（含 `required`、`confirm_token`、`expires_in_seconds`） |
| errors | array | 错误列表（`[{code, message}]`） |
| audit_log_id | string | 审计日志 ID |

---

## 1. 健康检查

### GET /health

**响应 200**：

```json
{
  "status": "ok"
}
```

---

## 2. 归档运行（POST /api/modules/archive/run）

处理 `run` 请求，支持 `dry_run` 预览或准备确认状态。

**请求体**：`BaseRequest`，`payload` 中必须包含 `week_id`

```json
{
  "request_id": "req-001",
  "task_id": "task-001",
  "employee_id": "emp-001",
  "project_id": "proj-001",
  "dry_run": true,
  "payload": {
    "week_id": "2026-W23",
    "archive_mode": "weekly",
    "include_summary": true
  }
}
```

**响应 200（needs_confirmation）**：

```json
{
  "status": "needs_confirmation",
  "request_id": "req-001",
  "task_id": "task-001",
  "employee_id": "emp-001",
  "project_id": "proj-001",
  "display_text": "本周（2026-W23）共 10 个任务，完成 7 个，完成率 70.0%。阻塞任务 1 个...",
  "machine_fields": {
    "week_id": "2026-W23",
    "archived_records_count": 10,
    "completion_rate": 0.7,
    "blocked_tasks": [{"title": "...", "owner": "..."}],
    "owner_load": {"emp_zhangsan": 3, "emp_lisi": 2},
    "summary": {
      "total_tasks": 10,
      "completed_count": 7,
      "completion_rate": 0.7,
      "blocked_tasks": [...],
      "owner_load": {...},
      "week_id": "2026-W23"
    },
    "writeback_target": "task_archive"
  },
  "confirmation": {
    "required": true,
    "confirm_token": "confirm_req-001",
    "expires_in_seconds": 1800
  },
  "errors": [],
  "audit_log_id": "audit_abc12345"
}
```

**响应 200（failed — NO_DATA）**：

```json
{
  "status": "failed",
  "request_id": "req-001",
  "task_id": "task-001",
  "employee_id": "emp-001",
  "project_id": "proj-001",
  "display_text": "Week 2099-W99 has no tasks to archive",
  "machine_fields": {"error_code": "NO_DATA"},
  "confirmation": {"required": false, "confirm_token": null, "expires_in_seconds": null},
  "errors": [{"code": "NO_DATA", "message": "Week 2099-W99 has no tasks to archive"}],
  "audit_log_id": "audit_def67890"
}
```

**响应 200（failed — ALREADY_ARCHIVED）**：

```json
{
  "status": "failed",
  "display_text": "Week 2026-W23 already archived (10 records). Use force=true to override.",
  "machine_fields": {"error_code": "ALREADY_ARCHIVED"},
  "errors": [{"code": "ALREADY_ARCHIVED", "message": "..."}]
}
```

**响应 400（Missing week_id）**：

```json
{"detail": "Missing required field 'week_id' in payload"}
```

---

## 3. 确认归档（POST /api/modules/archive/confirm）

使用确认令牌执行实际归档写入。

**查询参数**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| confirm_token | string | 是 | 由 `/run` 返回的确认令牌 |

```bash
curl -X POST "http://localhost:8000/api/modules/archive/confirm?confirm_token=confirm_req-001"
```

**响应 200（success）**：

```json
{
  "status": "success",
  "request_id": "req-001",
  "task_id": "task-001",
  "employee_id": "emp-001",
  "project_id": "proj-001",
  "display_text": "成功归档 week 2026-W23，共 10 条记录。",
  "machine_fields": {
    "archived_records": [
      {
        "record_id": "rec_11",
        "title": "...",
        "owner_id": "...",
        "archived_at": "2026-06-09T08:00:00Z",
        "original_week_id": "2026-W23"
      }
    ],
    "summary": {...},
    "week_id": "2026-W23"
  },
  "confirmation": {"required": false, "confirm_token": null, "expires_in_seconds": null},
  "errors": [],
  "audit_log_id": "audit_def67890"
}
```

**响应 200（failed — INVALID_TOKEN）**：

```json
{
  "status": "failed",
  "display_text": "Invalid or expired confirm token.",
  "errors": [{"code": "INVALID_TOKEN", "message": "confirm_token 无效或已过期"}]
}
```

---

## 4. 查询审计日志（GET /api/audit-logs）

**查询参数**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| limit | int | 否 | 返回条数上限，默认 100，范围 1-1000 |

**响应 200**：

```json
{
  "logs": [
    {
      "audit_log_id": "audit_abc12345",
      "request_id": "req-001",
      "module_id": "archive_weekly",
      "task_id": "task-001",
      "employee_id": "emp-001",
      "project_id": "proj-001",
      "action": "dry_run",
      "status": "needs_confirmation",
      "input_hash": "a1b2c3d4...",
      "writeback_target": null,
      "created_at": "2026-06-09T08:00:00Z",
      "error": null
    }
  ]
}
```

---

## 错误码汇总

| 错误码 | 场景 | HTTP 状态 |
|--------|------|-----------|
| `MISSING_WEEK_ID` | payload 中缺少 `week_id` | 400 |
| `NO_DATA` | 指定周没有任务可归档 | 200 (status: failed) |
| `ALREADY_ARCHIVED` | 该周已归档且未设置 `force=true` | 200 (status: failed) |
| `INVALID_TOKEN` | `confirm_token` 无效或已过期 | 200 (status: failed) |

## 幂等行为

- 重复调用 `/run`（同一 `week_id`，非 force）：返回 `ALREADY_ARCHIVED`
- 重复调用 `/confirm`（同一 `confirm_token`）：第二次返回 `INVALID_TOKEN`（token 已消费）
- 使用 `force=true` 可绕过 `ALREADY_ARCHIVED` 检查，重新生成预览
