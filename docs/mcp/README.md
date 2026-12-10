# 火山引擎 MCP 工具

[English](./README_en.md)

## 工具清单

线上连接、OAuth 授权和四种模式见[远程 MCP](../../README.md#远程-mcp)。

| 工具 | 用途 | 主要入参 |
|---|---|---|
| `search_api` | 用关键词或自然语言检索官方公开 API 目录。结果包含 action、service、version、描述与评分。用结果中的 `NextOffset` 翻页。 | 必填 `query`。可选 `limit`、`offset`。 |
| `list_services` | 列出 CLI 支持的产品及其 service code。搜索无结果时可用它浏览产品。 | 无需入参。 |
| `list_apis` | 列出指定产品在 CLI 中支持的 API action。 | 必填 `service`。 |
| `get_api_parameters` | 查询 CLI 所支持 API 的请求参数、类型、必填项和示例。 | 必填 `service`、`api`。 |
| `call_api` | 使用授权身份执行一次受支持的 OpenAPI 调用。调用受 IAM 和所选模式约束。 | 必填 `service`、`api`。按需传入 `parameters` 对象和 `region`。 |
| `run_script` | 在托管沙箱中运行 Python，编排多个 OpenAPI 调用，支持循环、分支、分页、结果处理和有限并发。返回脚本结果和逐次调用日志。服务端启用后可用。 | 必填 `code`。可选 `args`、`max_calls`、`max_concurrency`、`timeout_seconds`、`call_timeout_seconds`。 |
| `search_docs` | 搜索火山引擎公开文档，返回标题、URL、service code 和正文摘要。 | 必填 `query`。可选 `limit`、`service_codes`、`snippet_length`。 |
| `fetch_docs` | 读取 `search_docs` 返回的文档链接。长文可按 Unicode 字符索引分段获取，使用 `next_start_index` 作为下一段的 `start_index`。 | 必填 `url`。可选 `start_index`、`max_length`。 |

### 调用流程

1. 先用 `search_api` 找到 service code 和 action。搜索失败或未找到合适结果时，用 `list_services` 和 `list_apis`。
2. 用 `get_api_parameters` 核对请求参数和必填项。`call_api` 使用 CLI 内置的服务版本，公开目录可能列出其他版本。
3. 单次调用用 `call_api`。需要分页、批量调用或汇总结果时，可用 `run_script`。脚本用标准库，支持顶层 `await`，通过 `await call_api(service, api, parameters, region)` 调用 API，把可序列化为 JSON 的结果赋给 `result`。

在 `confirm` 模式下，`call_api` 和 `run_script` 都支持可选的 `yes` 参数。Agent 首次发起操作时省略它，
仅在操作触发确认规则且得到本次批准后，才加上 `yes: true` 原样重试一次。
脚本遇到首个须确认的调用会停止。批准范围是整个脚本，重跑前应检查调用日志中已成功和结果未知的操作，
因为它们可能再次执行。

## 方舟图片与视频生成工具

`volcengine-core` 插件内置的 `volcengine-ark-mcp` 服务提供以下工具。连接方式、API Key 和各宿主的配置见[方舟图片与视频生成](../../README.md#方舟图片与视频生成)。

图片生成同步返回结果。视频工具都创建异步任务并返回 `task_id`，用 `get_task` 查询。入参沿用方舟生成接口的请求字段，
`content`、`role`、`resolution`、`ratio`、`duration` 的含义与方舟 API 一致。

| 工具 | 用途 | 主要入参 |
|---|---|---|
| `list_available_models` | 返回 Agent Plan 支持的图片和视频模型及其能力：任务类型、参考素材上限、分辨率、宽高比、时长、输出格式和抵扣系数。内容取自方舟官方文档，当前 Key 能否调用某个模型以提交时的响应为准。 | 可选 `modality`。 |
| `generate_image` | 文生图和图生图（改风格、多图融合、标记后局部编辑），以及模型支持时的图层拆分、透明背景、组图和联网搜索。同步返回图片链接。 | 必填 `model`。通常传 `prompt`；可选 `image`、`size`、`output_format`、`sequential_image_generation` 等方舟图片接口字段。 |
| `generate_video` | 仅凭文字提示词生成视频，不接受图片、视频或音频素材。 | 必填 `model`、`content`（一个 `text`）。可选 `resolution`、`ratio`、`duration`、`generate_audio`、`seed`、`return_last_frame`、`draft` 等。 |
| `generate_video_from_frames` | 以一张图作为严格首帧生成视频，或从首帧演变到尾帧。首尾图是画面约束，不是外观参考。 | 必填 `model`、`content`：`text` 加一个 `role=first_frame` 的 `image_url`，可再加一个 `role=last_frame`。可选项同上。 |
| `generate_video_from_reference` | 参考图片、视频、音频的外观、动作、镜头、风格或节奏，另创一条新视频。提示词按传入顺序用“图片1”“视频1”“音频1”指代素材。 | 必填 `model`、`content`：`text` 加 `role=reference_image`、`reference_video` 或 `reference_audio` 的素材。可选项同上。 |
| `edit_video` | 修改一条已有视频：替换主体、增删物体、改风格、改或删声音。输出画幅和时长大体跟随原片。 | 必填 `model`、`content`：写明改动的提示词，以及放在首位、`role=reference_video` 的原片（4–30 秒）。可加参考图片和音频。 |
| `extend_video` | 在原片之后（或之前）生成新片段。结果通常只含新片段，`duration` 是新片段的秒数。 | 必填 `model`、`content`：写明方向和内容的提示词，以及 `role=reference_video` 的原片（4–30 秒）。可选 `duration`。 |
| `generate_video_from_draft` | 样片模式的第二步：基于已确认的 480p 样片任务（`draft=true` 创建且已成功）生成 1080p 或 4k 正片，提示词、素材、时长和比例沿用样片。 | 必填 `content`（一个 `draft_task`，带样片的 `task_id`）、`resolution`。可选 `model`、`output_format` 等。 |
| `get_task` | 返回视频任务的状态，成功后返回视频链接、尾帧链接、时长、分辨率和比例。 | 必填 `task_id`。可选 `wait_seconds`（最多 50），等待状态变化后再返回。 |
| `list_tasks` | 列出当前 API Key 下的视频任务，从新到旧。用于找回 `task_id`，或确认超时的提交是否已创建任务。 | 可选 `page_num`、`page_size`、`status`、`task_ids`、`model`。 |
| `cancel_task` | 取消仍在排队（`queued`）的任务，取消后不计费。运行中的任务无法取消。 | 必填 `task_id`。 |
| `delete_task` | 删除已结束任务（`succeeded`、`failed`、`expired`、`cancelled`）的记录。不可恢复，删除后无法再查询该任务及其链接。 | 必填 `task_id`。 |

### 素材

- 图片：公网 URL 或 `data:image/<format>;base64,…`；视频工具的图片素材还可用素材 ID（`asset://…`）。
- 视频：公网 URL 或素材 ID（`asset://…`），不接受 Base64。
- 音频：公网 URL、`data:audio/<format>;base64,…` 或素材 ID。

URL 由方舟下载，有效期内的对象存储预签名链接可用，本地文件路径不可用。

### 典型流程

1. 调用 `list_available_models`，选定模型并核对它支持的分辨率、比例、时长和参考素材上限。
2. 图片调用 `generate_image`。视频按意图选工具：纯文字、严格首尾帧、参考素材、编辑或延长。
3. 用 `get_task` 加 `wait_seconds` 轮询视频任务，直到 `succeeded` 或 `failed`。
4. 及时下载结果，图片和视频链接 24 小时后失效。

方舟在提交时校验参数，被拒绝的请求不创建任务，也不计费。生成调用没有幂等保证，
超时后先用 `list_tasks` 确认任务是否已创建，再决定是否重试。

### 排查

服务只接受火山方舟 **Agent Plan** 专属 API Key。服务前的网关只检查是否带有 `X-Api-Key` 请求头，
所以 Key 错误通常在第一次调用工具时才暴露，连接阶段不会报错。

| 现象 | 原因 | 处理 |
|---|---|---|
| 服务显示已连接，调用工具返回 `AuthenticationError：The API key format is incorrect.`，后附“必须用 Agent Plan 专属 API Key”的提示 | 客户端发出的不是有效 Key。未设置变量时，Claude Code 会把字面量 `${ARK_API_KEY}` 当作 Key 发出。Coding Plan 等其他 Key 同样被拒绝。 | 在启动宿主的环境中把 `ARK_API_KEY` 设为 Agent Plan 专属 Key，然后新开会话。 |
| Codex 中没有 `volcengine-ark-mcp` 的工具，也没有指明该服务的报错 | 未设置 `ARK_API_KEY`，Codex 不发送请求头，网关以 HTTP 401 拒绝连接。 | 设置 `ARK_API_KEY` 后新开 Codex 会话。 |
| 不带请求头的请求得到 HTTP 401 `{"error":"invalid_api_key","error_description":"请配置 X-Api-Key"}` | 客户端没有发送 `X-Api-Key`。 | 按 README 配置请求头。 |
