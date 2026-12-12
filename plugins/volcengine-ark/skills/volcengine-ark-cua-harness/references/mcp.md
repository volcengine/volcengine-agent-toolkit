# 桌面 MCP

桌面 MCP 使用同一资源路径 `/api/v3/sandbox_instances/{SANDBOX_ID}/cua`。将当前环境的 `MA_API_BASE_URL` 与 `/sandbox_instances/{SANDBOX_ID}/cua` 拼接成完整 URL。配置 Streamable HTTP 客户端时，传完整 URL 和 Bearer API Key，由客户端完成 JSON-RPC 握手。自实现客户端按下表发送 HTTP 请求。

| 方法 | 额外的 HTTP 请求头 | 请求与响应 |
| --- | --- | --- |
| `POST` | `Content-Type: application/json`、`Accept: application/json, text/event-stream`。从初始化通知起带协商后的 `MCP-Protocol-Version`，如返回过 `Mcp-Session-Id` 则一并携带 | 发送单个 JSON-RPC 消息，处理 JSON 或 SSE 回执。通知受理时可返回 HTTP 202 和空响应体 |
| `GET` | `Accept: text/event-stream`、`Mcp-Session-Id`、`MCP-Protocol-Version`，恢复流时可带 `Last-Event-ID` | 为已初始化的 MCP 会话打开 SSE 流 |
| `DELETE` | `Mcp-Session-Id`、`MCP-Protocol-Version` | 关闭当前 MCP 会话，读取 `ok` 回执或 HTTP 204 |

| JSON-RPC 方法 | 参数与返回值 |
| --- | --- |
| `initialize` | `params.protocolVersion` 填客户端支持的版本，`params.capabilities` 为能力对象，`params.clientInfo` 提供 `name` 和 `version`。读取回执的 `result.protocolVersion` 及响应头 `Mcp-Session-Id`（如有） |
| `notifications/initialized` | 握手后发送通知。从这条通知起，每个请求携带协商的 `MCP-Protocol-Version` 和上一步返回的 `Mcp-Session-Id`（如有） |
| `tools/list` | 首次无需游标。有 `nextCursor` 时将它作为下一页的 `params.cursor`。读取每个工具的 `name` 和 `inputSchema` |
| `tools/call` | `params.name` 为已发现的工具名，`params.arguments` 为按该工具 schema 填写的业务参数。按返回的内容和 `isError` 判断调用结果 |

用户授权查看桌面后，先用已发现的截图或控件检查工具确认当前状态。写入、发送或更改配置前按主 Skill 的写操作确认流程执行。页面、窗口或弹层变化后重新观察，再操作已确认的目标。

切换到任务委托、交给用户操作或结束本轮时，释放本轮取得的桌面控制权。按发现的 `inputSchema` 调用 `environment_release`（可用时），等到成功回执再切换控制方。结束本轮后关闭自己建立的 MCP 会话。桌面或会话变更时，对同一实例重新握手。
