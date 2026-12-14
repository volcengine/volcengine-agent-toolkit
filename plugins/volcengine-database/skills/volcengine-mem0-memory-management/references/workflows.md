# 常见操作示例

以下相对路径以 Skill 根目录为基准。连接方式见 [环境变量配置](../SKILL.md#环境变量配置)，操作前确认业务目标及权限。

以下示例假定已配置 AK/SK、地域、`MEM0_PROJECT_ID` 和所需的 `MEM0_API_KEY_ID`。

### 1. 查看所有记忆项目

```bash
uv run ./scripts/call_mem0.py list-projects --all-pages
```

### 2. 按名称查找记忆项目

```bash
uv run ./scripts/call_mem0.py list-projects --memory-project-name memory-demo
```

### 3. 查看项目详情和已有 API Key 信息

```bash
uv run ./scripts/call_mem0.py describe-project
uv run ./scripts/call_mem0.py describe-api-key
```

### 4. 检查数据面连接并查看用户记忆

```bash
uv run ./scripts/call_mem0.py ping
uv run ./scripts/call_mem0.py list-memories --user-id user-001 --page 1 --page-size 100
```

### 5. 同步导入记忆

```bash
uv run ./scripts/call_mem0.py add-memories --user-id user-001 \
  --text '用户偏爱无糖绿茶。' --no-infer --no-async-mode \
  --metadata '{"source":"manual_import"}'
```

### 6. 从对话异步提取记忆

```bash
uv run ./scripts/call_mem0.py add-memories --user-id user-001 \
  --messages '[{"role":"user","content":"我喜欢绿茶，每周六跑步。"}]'

# 使用添加响应中 results[].event_id 查询任务
uv run ./scripts/call_mem0.py get-event --event-id evt-xxx
```

任务状态为 `PENDING`、`RUNNING` 时继续等待；状态为 `SUCCESS` / `SUCCEEDED` 且无错误后，再读取记忆。任务查询的 HTTP 200 不代表异步任务执行成功。

### 7. 搜索和读取记忆

```bash
uv run ./scripts/call_mem0.py search-memories --user-id user-001 \
  --query '用户喜欢喝什么？' --top-k 5

uv run ./scripts/call_mem0.py get-memory --memory-id mem-xxx
```

### 8. 更新或删除记忆

```bash
uv run ./scripts/call_mem0.py update-memory --memory-id mem-xxx \
  --text '用户偏爱无糖乌龙茶。'

uv run ./scripts/call_mem0.py delete-memory --memory-id mem-xxx

# 用户要求清空该用户的全部记忆时使用
uv run ./scripts/call_mem0.py delete-memories --user-id user-001 --confirm
```

### 9. 创建记忆项目

```bash
uv run ./scripts/call_mem0.py create-project \
  --memory-project-name memory-demo --resource-project default \
  --long-term-memory-strategies '[{"Source":"System","StrategyType":"UserPreferenceMemoryStrategy","StrategyName":"preference"}]' \
  --description '用户偏好记忆项目' --tags '[{"Key":"team","Value":"dev"}]' \
  --client-token create-memory-demo-001
```

项目类型默认 `LongTermMemory`，计费类型默认 `PostPaid`。需要 VPC 访问时，增加 `--enable-vpc --vpc-id vpc-xxx --subnet-id subnet-xxx`。保存响应中的 `MemoryProjectId`，通过 `describe-project --project-id mp-xxx` 查看状态，不能将请求受理视为项目已就绪。

### 10. 修改长期记忆提取策略

```bash
# 先查看当前完整策略列表
uv run ./scripts/call_mem0.py describe-project

# 提交修改后的完整列表，包含所有需要保留的策略
uv run ./scripts/call_mem0.py modify-project-strategies \
  --long-term-memory-strategies @/path/to/strategies.json \
  --client-token modify-memory-strategies-001
```

`strategies.json` 内容为 `LongTermMemoryStrategies` 数组，不包含外层项目对象。修改采用覆盖方式，未包含在新列表中的旧策略不会保留。

### 11. 创建或删除 API Key、删除项目

```bash
uv run ./scripts/call_mem0.py create-api-key \
  --api-key-name memory-demo-key --description '记忆访问凭证' \
  --client-token create-memory-key-001

# 用户明确要求删除目标 Key 或项目时使用
uv run ./scripts/call_mem0.py delete-api-key \
  --project-id mp-xxx --api-key-id apikey-xxx --client-token delete-memory-key-001

uv run ./scripts/call_mem0.py delete-project \
  --project-id mp-xxx --client-token delete-memory-project-001
```

创建 Key 返回 `APIKeyId` 后，通过项目详情确认该 Key 为 `Ready`，再用于数据面自动发现。删除 Key 会影响使用该凭证的调用；删除项目前需核对目标项目及其记忆数据。
