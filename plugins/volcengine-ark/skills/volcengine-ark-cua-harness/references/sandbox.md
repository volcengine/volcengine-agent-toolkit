# 独立沙箱实例

将下表路径连接到宿主提供的 `MA_API_BASE_URL`，该地址以 `/api/v3` 结尾。所有请求使用 `Authorization: Bearer <ARK_API_KEY>`。有 JSON 请求体时设置 `Content-Type: application/json`。每次创建或恢复都提供 `Idempotency-Key`，取 1–128 个可打印 ASCII 字符。同一操作重试时保持键、请求体和目标一致。

| 动作 | 方法和相对路径 | 请求和回执 |
| --- | --- | --- |
| 查询当前实例 | `GET /sandbox_instances/{id}` | 使用当前 `sbi-` ID，读取顶层 `id`、`status`、`runtime_status`、`desktop_readiness.status` |
| 创建实例 | `POST /sandbox_instances` | 按下表配置。HTTP 202 表示受理。同键同参重试可返回 200，从响应顶层读取 `id` 并继续查询 |
| 恢复实例 | `POST /sandbox_instances/{id}/resume` | 使用该次恢复的幂等键，按需要提供 `ttl_seconds`。HTTP 202 表示恢复中，200 表示已运行。重新查询三项状态，待桌面就绪后使用 |
| 清理临时实例 | `DELETE /sandbox_instances/{id}` | 删除会清理实例及文件。按下文核对归属和授权，受理后查询状态确认释放 |
| 签发工作台链接 | `POST /sandbox_instances/{id}/connections/access-links` | 参见[工作台链接](#工作台链接) |

## 创建请求体

| 字段 | 填写方式 |
| --- | --- |
| `name` | 必填。使用本轮计划中用于识别实例的名称 |
| `environment_id` / `template_id` | 二选一。使用用户已授权、支持 CUA 的 Environment 或模板 |
| `template_version` | 可选。用户已选定模板版本时填写 |
| `ttl_seconds` | 可选。按确认的闲置时长配置，公开接口范围 60–604800 秒。按服务端回执记录实际生效值 |
| `expiration_policy` | 可选。`pause` 暂停并保留磁盘。支持 `delete` 的实例到期会删除，并清理文件。通过 `template_id` 创建的共享实例使用 `pause` |

创建或恢复属于云资源变更。按主 Skill 说明目标、用量或资料影响、时限和收尾方案，确认授权后再发送请求。恢复会重新启动运行服务，磁盘文件保留，工具连接和原进程需重新建立。

## 临时资源清理

1. 创建前确定实例为空闲时到期暂停还是删除、本轮何时结束，以及如何交付仍需保留的产物。需要删除本轮临时实例时，将删除及文件影响纳入用户确认的计划。
2. 创建受理后记录实际实例 ID、环境、资源类型、名称、归属和清理动作。删除前用同一 API 地址和项目的凭证查询该 ID，和本轮创建回执及记录核对。
3. 交付或保存需要保留的产物。按实际情况等待本轮任务终态或在已授权范围内取消，交还本轮桌面并关闭自己建立的 MCP 会话。
4. 对归属和授权均已确认的本轮临时实例调用 `DELETE /sandbox_instances/{id}`。受理后查询同一实例，确认 `status=deleted`，或在同一环境且已有受理证据时确认实例已不可查询。将终态或实际错误与请求 ID 写回本地记录。若服务报告占用或删除未完成，先检查绑定和任务状态，再向用户说明剩余资源。

## 工作台链接

用户要求登录或接管桌面时，核对当前实例和接收者，等当前控制方交还后，以同一 Bearer 鉴权签发链接。请求 JSON 为 `{"protocol":"cua-web","purposes":["Workspace","Desktop"]}`。读取顶层 `access_url` 和 `expires_at`，仅向本轮获授权的用户交付有效链接。问题排查使用请求 ID 和到期状态，链接中的访问凭证留在宿主。
