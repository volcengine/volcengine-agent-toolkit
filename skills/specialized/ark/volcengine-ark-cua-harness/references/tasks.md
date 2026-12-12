# CUA Task 与 Context

以下是从域名后开始的 REST 资源路径，已经包含 `/api/v3`。在实际环境的 MA REST 域名后接上该路径，使用同一实例及 Bearer API Key。JSON 请求设置 `Content-Type: application/json`。CUA Task 和 Context 的成功 JSON 回执为 `ok: true`、`request_id`、`data` 与 `error: null`。实例查询的 `id` 在响应顶层。

提交任务、答复、取消或写 Context 前，按主 Skill 确认当前实例、操作范围和影响。涉及桌面写入时，把已授权的目标、允许的动作、停止条件和交付物写入 `objective`。直接控制桌面后切换到任务委托时，先完成[桌面交还](mcp.md)。

## 任务接口

| 动作 | 方法与路径 | 请求参数 | 回执与下一步 |
| --- | --- | --- | --- |
| 提交任务 | `POST /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/tasks` | JSON 按下表填写 | 保存 `data.invocation_id` 为 `task_id`，查看 `data.outcome` |
| 查状态 | `GET /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/tasks/{task_id}` | 路径中的 `task_id` 必填，来自原提交回执 | 读取原任务的状态 |
| 等待更新 | `POST /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/tasks/{task_id}/watch` | `task_id` 同上。请求体可用 `{}` 或 `{"wait_ms":5000}`。`wait_ms` 的范围为 1–60000 毫秒 | 等到本次回执后再按状态决定下一步 |
| 回答追问 | `POST /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/tasks/{task_id}/answer` | `answer` 必填，传用户的实际答复字符串。用 `Idempotency-Key` 请求头或 `idempotency_key` 字段传本次答复的幂等键，两处都传时须一致。`wait_ms` 可选，为 0–60000 的整数 | 查看原任务返回的状态 |
| 取消任务 | `POST /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/tasks/{task_id}/cancel` | 路径中的 `task_id` 必填，请求体留空 | `data.cancel_requested` 表示取消请求的受理情况，用 `data.outcome` 核对终态 |
| 读取结果 | `GET /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/tasks/{task_id}/result` | 路径中的 `task_id` 必填 | 核对 `data.outcome` 和 `data.result`，有 `data.result.text` 时读取实际产出 |
| 列出产物 | `GET /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/tasks/{task_id}/artifacts` | 路径中的 `task_id` 必填 | 从 `data.artifacts` 取 `id`、`content_url`，`name` 和 `mime_type` 可按回执使用 |
| 下载文件 | `GET /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/artifacts/{artifact_id}/content?task_id={task_id}` | `artifact_id` 来自原任务的产物清单，`task_id` 为同一任务 ID。可传 `Accept: application/octet-stream` | 沿用当前 MA API 地址请求产物。如使用回执中的 `content_url`，先确认它属于同一 API 地址。成功回执为文件字节，检查内容后交付 |

## 提交请求体

| 字段 | 必填 | 类型和填写方式 |
| --- | --- | --- |
| `objective` | 是 | 非空字符串，写清要做的事、停止条件和交付物 |
| `idempotency_key` | 请求头与请求体至少提供一处 | 通过 `Idempotency-Key` 请求头或此 JSON 字段传本次操作的稳定键。去掉首尾空白后为 1–128 个 UTF-8 字节，键中排除 CR 和 LF。两处都提供时，其去空白后的值须一致 |
| `wait_ms` | 否 | 整数，单位毫秒，范围 0–60000。填 0 可异步获得任务回执 |
| `title` | 否 | 字符串，给任务一个便于识别的标题 |
| `model_ref` | 否 | 1–256 字符的模型引用。省略时使用沙箱默认模型。用户指定时，按同一鉴权调用 `GET /api/v3/sandbox_instances/{SANDBOX_ID}/models`，从响应顶层选取 `items[].model_ref` |
| `context_id` | 否 | 可传同一沙箱已有的 Context ID。也可通过下文的 Context 路径提交 |
| `artifact_checks` | 否 | 最多 8 个 `{path, sha256}` 对象，路径各不相同。`path` 是 1–4096 字符的输出路径，`sha256` 为 64 位小写十六进制摘要。产物校验失败时任务失败 |
| `disable_ask_user` | 否 | 布尔值。需要按正常追问流程运行时省略该字段 |

提交、向 Context 提交和答复各生成自己的幂等键。宿主保存请求体和原键，重试同一次操作时同时复用它们。键可用 UUID 或类似 `run-001-submit` 的短字符串。收到任务 ID 后按该 ID 继续。

## 跟进回执

| `data.outcome` | 操作 |
| --- | --- |
| `in_progress` | 用原 `task_id` 查状态或等待更新，向用户报告真实进度 |
| `needs_input` | 转达 `data.input_request.question`，收到用户答复后调用 `answer`。回执要求登录或人工操作时，按[工作台链接](sandbox.md#工作台链接)交给用户操作，再按原任务回执继续 |
| `completed` | 按用户约定核对 `data.result` 和实际产物后交付 |
| `failed` / `cancelled` | 记录真实终态、错误和已完成的步骤 |

保存回执中的 `request_id` 或响应头 `X-Request-Id` 便于定位。提交连接超时且结果未知时，沿用原请求与幂等键重试。答复结果未知或返回 HTTP 409 时，先查询原 `task_id`。若原任务已推进，按查询回执继续。若确认仍在等待同一个答复且答复未受理，用原请求和幂等键重试。遇到桌面占用或活动任务冲突时，告知用户当前状态，等控制权交还再继续。

## 一次最小任务的调用示例

实例查询确认 `status=ready`、`runtime_status=running`、`desktop_readiness.status=ready` 且用户已确认提交任务后，可用观察桌面的目标验证链路。提交会占用桌面并产生任务用量。宿主从密钥配置提供 `ARK_API_KEY`，为此次提交生成并保存 `MA_CUA_OPERATION_KEY`，请求重试时复用。

```sh
MA_API_BASE_URL="${MA_API_BASE_URL:?请配置当前环境的 MA REST 地址，包含 /api/v3}"
curl -q --fail --silent --show-error --proto '=https' \
  --request POST "${MA_API_BASE_URL%/}/sandbox_instances/${MA_CUA_SANDBOX_ID:?请配置当前 MA 沙箱 ID}/cua/v1/tasks" \
  --header "Authorization: Bearer ${ARK_API_KEY:?请先在宿主侧配置方舟 API Key}" \
  --header "Idempotency-Key: ${MA_CUA_OPERATION_KEY:?请先配置本次提交的幂等键}" \
  --header 'Content-Type: application/json' \
  --data-binary '{"objective":"观察当前桌面。若有打开的浏览器页面，返回当前页面标题；若没有，返回“当前无打开的浏览器页面”。观察后停止。","wait_ms":0}'
```

1. 从提交回执保存 `data.invocation_id`。
2. 向 `POST /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/tasks/{task_id}/watch` 发送 `{"wait_ms":5000}`。如果需要回答追问，获取用户答复并对 `POST /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/tasks/{task_id}/answer` 发送带 `answer` 的 JSON，附本次答复的幂等键。
3. 任务完成后请求 `GET /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/tasks/{task_id}/result`。从实际完成回执读取页面标题或无已打开页面的结果，有文件时再列出并下载对应产物。

## 在同一实例上复用 Context

| 动作 | 方法与路径 | 参数和返回值 |
| --- | --- | --- |
| 创建 | `POST /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/contexts` | JSON 可传 `title`（字符串），也可传空对象。保存 `data.context_id` 或 `data.context.context_id` |
| 列出 | `GET /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/contexts` | 在当前沙箱查询 `data.contexts` |
| 读取 | `GET /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/contexts/{context_id}` | `context_id` 是当前沙箱上的真实 Context ID，读取 `data.context` |
| 新任务 | `POST /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/contexts/{context_id}/tasks` | 在路径里指定原 Context。请求体按任务提交规则填写，传本次提交的幂等键并保存新的 `data.invocation_id` |
| 写背景 | `POST /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/contexts/{context_id}/notes` | JSON 的 `text` 必填，为非空字符串 |
| 查历史 | `GET /api/v3/sandbox_instances/{SANDBOX_ID}/cua/v1/contexts/{context_id}/timeline` | 用同一 `context_id` 读取 `data.items` |

`context_id` 用于关联一组连续任务，`task_id` 用于跟进、答复或取消其中一次任务。宿主校验实例、Context 与任务的归属。
