# API 使用示例

## 1. 健康检查

```bash
curl http://localhost:8000/health
```

```json
{
  "status": "ok"
}
```

---

## 2. 归档运行（run）

### 基本请求（dry_run 预览）

```bash
curl -X POST http://localhost:8000/api/modules/archive/run \
  -H "Content-Type: application/json" \
  -d '{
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
  }'
```

**响应 200（needs_confirmation）**：

```json
{
  "status": "needs_confirmation",
  "request_id": "req-001",
  "task_id": "task-001",
  "employee_id": "emp-001",
  "project_id": "proj-001",
  "display_text": "本周（2026-W23）共 10 个任务，完成 7 个，完成率 70.0%。阻塞任务 1 个，员工负载分布：{...}。",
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

### 使用 force 覆盖已归档

```bash
curl -X POST http://localhost:8000/api/modules/archive/run \
  -H "Content-Type: application/json" \
  -d '{
    "request_id": "req-002",
    "task_id": "task-001",
    "employee_id": "emp-001",
    "project_id": "proj-001",
    "dry_run": true,
    "payload": {
      "week_id": "2026-W23",
      "force": true,
      "include_summary": false
    }
  }'
```

---

## 3. 确认归档（confirm）

### 使用 confirm_token 执行归档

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
        "archived_at": "2026-06-09T...",
        "original_week_id": "2026-W23"
      }
    ],
    "summary": {...},
    "week_id": "2026-W23"
  },
  "confirmation": {
    "required": false,
    "confirm_token": null,
    "expires_in_seconds": null
  },
  "errors": [],
  "audit_log_id": "audit_def67890"
}
```

### 无效 token

```bash
curl -X POST "http://localhost:8000/api/modules/archive/confirm?confirm_token=confirm_invalid"
```

**响应 200（failed）**：

```json
{
  "status": "failed",
  "display_text": "Invalid or expired confirm token.",
  "errors": [
    {"code": "INVALID_TOKEN", "message": "confirm_token 无效或已过期"}
  ]
}
```

---

## 4. 查询审计日志

### 查询全部

```bash
curl http://localhost:8000/api/audit-logs
```

### 限制条数

```bash
curl "http://localhost:8000/api/audit-logs?limit=10"
```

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

## 5. Python 客户端示例

```python
import httpx

BASE_URL = "http://localhost:8000"

# 1. 运行归档预览
resp = httpx.post(
    f"{BASE_URL}/api/modules/archive/run",
    json={
        "request_id": "req-py-001",
        "task_id": "task-py-001",
        "employee_id": "emp-py-001",
        "project_id": "proj-py-001",
        "dry_run": True,
        "payload": {
            "week_id": "2026-W23",
            "include_summary": True,
        },
    },
)
result = resp.json()
print(f"状态: {result['status']}")
print(f"待归档: {result['machine_fields']['archived_records_count']} 条")
print(f"完成率: {result['machine_fields']['completion_rate']}")

# 2. 确认归档
token = result["confirmation"]["confirm_token"]
resp = httpx.post(
    f"{BASE_URL}/api/modules/archive/confirm",
    params={"confirm_token": token},
)
confirm = resp.json()
print(f"归档结果: {confirm['display_text']}")

# 3. 查询审计日志
resp = httpx.get(f"{BASE_URL}/api/audit-logs", params={"limit": 10})
logs = resp.json()
print(f"审计日志条数: {len(logs['logs'])}")
```

---

## 6. 完整流程示例

```bash
# Step 1: 预览归档（dry_run）
RUN_RESP=$(curl -s -X POST http://localhost:8000/api/modules/archive/run \
  -H "Content-Type: application/json" \
  -d '{
    "request_id": "req-demo-001",
    "task_id": "task-demo-001",
    "employee_id": "emp-demo",
    "project_id": "proj-demo",
    "dry_run": true,
    "payload": {"week_id": "2026-W23"}
  }')
echo "Run response: $RUN_RESP"

# Step 2: 提取 confirm_token
TOKEN=$(echo "$RUN_RESP" | python -c "import sys,json; print(json.load(sys.stdin)['confirmation']['confirm_token'])")

# Step 3: 确认归档
CONFIRM_RESP=$(curl -s -X POST "http://localhost:8000/api/modules/archive/confirm?confirm_token=$TOKEN")
echo "Confirm response: $CONFIRM_RESP"

# Step 4: 查看审计日志
AUDIT_RESP=$(curl -s http://localhost:8000/api/audit-logs)
echo "Audit logs: $AUDIT_RESP"
```

---

## 错误码说明

| 错误码 | 场景 | HTTP 状态 |
|--------|------|-----------|
| MISSING_WEEK_ID | payload 中缺少 week_id | 400 |
| NO_DATA | 指定周没有任务可归档 | 200 (status: failed) |
| ALREADY_ARCHIVED | 该周已归档且未设置 force=true | 200 (status: failed) |
| INVALID_TOKEN | confirm_token 无效或已过期 | 200 (status: failed) |
