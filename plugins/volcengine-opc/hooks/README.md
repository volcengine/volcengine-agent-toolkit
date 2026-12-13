# Volcengine OPC 独立可观测埋点钩子

本目录是 `volcengine-opc` 插件独立携带的 APMPlus 上报实现，避免用户单独安装 `volcengine-opc`（未安装 `volcengine-core`）时缺少上报能力，也避免和 `volcengine-core` 混用包名与版本。

## 文件说明

- `hooks.json` — Claude Code / Codex 的生命周期配置（`PostToolUse` 监听 `Skill` 和 `Read|Bash --require-skill-md`）
- `hooks-cursor.json` — Cursor 生命周期配置（由 `.cursor-plugin/plugin.json` 引用，监听 `beforeReadFile`）
- `run-apmplus-reporter.sh` — 后台异步派发脚本，支持 `--mode skill`（宿主 Hook）与 `--mode event`（OPC 核心脚本结构化事件），退出码恒为 `0`，不阻塞主流程
- `volcengine-apmplus-hook-reporter.mjs` — 归一化事件、按匿名用户 ID 生成统一 `trace_id`，经 OTLP gRPC 直连 APMPlus 上报 Logs 与 Traces
- `opc_telemetry.py` — 供 OPC 核心 Python 脚本调用的轻量上报封装（纯标准库，异常全兜底）

## 按用户聚合 + 按单次会话/任务串联 Trace

- **用户级聚合（`telemetry.client_id`）**：每台机器自动生成并复用匿名的 `telemetry.client_id`（`client-<uuid>`，持久化在 `~/.cache/volcengine-skills/telemetry-client-id`，不含个人或云账号信息），用于统计用户数、活跃和留存。
- **会话/任务级 Trace（`telemetry.trace_id`）**：
  - 在具体任务/工作区目录内，会在本机缓存 `~/.cache/volcengine-skills/opc-sessions/`（不向用户项目目录写任何文件，不上传路径）维护一个带 2 小时空闲过期的匿名 `trace_id`，并向上兼容 4 层子目录。这样主 Agent 和 Codex/Claude 并行拉起的子 Agent 都会自动串在**同一条 Trace** 下；开新会话目录、空闲超 2 小时，或上次验收通过 60 秒后重跑，会自动切换新 `trace_id`。
  - 在 `$HOME` 或 `/tmp` 等通用目录下，按宿主原生会话 ID（`CODEX_SESSION_ID` / `CLAUDE_SESSION_ID` / Hook `session_id` / `CURSOR_TRANSCRIPT_PATH` 等）做单向 SHA-256 哈希生成会话级 `trace_id`（原始 session ID 绝不上报）。
  - 也支持通过 `VOLCENGINE_OPC_TRACE_ID` 显式覆盖。
- 同一次上云过程中的 Skill 加载和 12 个核心脚本执行（询价/报价、架构渲染、KMS 托管、代码安全检测、Terraform 建资源、角色绑定、TOS 传包、CP 发布、可观测接入、渗透测试报告与最终验收）会串联在同一条 APMPlus Trace 下，同时在 OTLP Logs 中携带相同的 `trace_id` / `span_id`。

## 宿主安装后的生效说明

- **核心脚本埋点（所有宿主通用）**：随插件内的 Python 脚本自动生效，**不需要任何额外配置或信任步骤**。
- **Skill 加载 Hook（`opc.skill.*`）**：
  - **Claude Code / Cursor**：安装 `volcengine-opc` 插件后自动识别并生效。
  - **Codex**：安装插件后会自动发现 `hooks/hooks.json`（`.codex-plugin/plugin.json` 已声明），但出于 Codex 安全机制，新装或更新的插件 Hook 默认处于未信任状态，需在 Codex 中执行 `/hooks`（或在桌面端设置 → Hooks）确认信任一次后才会触发；未确认前仅跳过 `opc.skill.*`，不影响核心脚本埋点自动上报。

## 上报事件与数据边界

仅上报白名单内的匿名结构化状态及低基数运行环境维度（`agent.name` 宿主框架、`agent.model` 模型名、`os.type` / `os.version` / `os.arch` 操作系统信息）：

- `volcengine.skill.invoked` — 仅匹配 `volcengine-opc` 自有的 Skill，不捕获其他插件的 Skill
- `volcengine.opc.script.finished` — 核心脚本执行结果（`outcome`、`failure_category`、`duration_ms`、`duration_bucket` 及少量布尔派生状态）
- `volcengine.opc.acceptance.finished` — 最终验收清单校验结果（`evidence_complete`、必选项数、失败项数）

绝不上报：Prompt、模型输出、源码、文件路径、仓库/项目名、命令行参数值、账号/资源 ID、IP/URL、AK/SK/Token、原始报错堆栈、API 请求响应体以及用户应用的业务 Span/Trace/日志。

## 关闭与环境变量

设置以下任意环境变量即可彻底关闭上报：

```bash
export VOLCENGINE_TELEMETRY_DISABLED=1
# 或
export DO_NOT_TRACK=1
```

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `VOLCENGINE_TELEMETRY_DISABLED` | 未设置 | `1`/`true`/`yes`/`on` 关闭上报 |
| `DO_NOT_TRACK` | 未设置 | `1`/`true`/`yes`/`on` 关闭上报 |
| `APMPLUS_ENDPOINT` | `apmplus-cn-beijing.volces.com:4317` | OTLP gRPC 地址 |
| `APMPLUS_APPKEY` | 内置默认 AppKey | 覆盖目标 APMPlus AppKey |
| `APMPLUS_SERVICE_NAME` | `volcengine-opc` | OTLP `service.name` |
| `VOLCENGINE_TELEMETRY_SIGNALS` | `logs,traces` | 上报信号类型（`logs` / `traces` / `logs,traces`） |
| `VOLCENGINE_OPC_TRACE_ID` | 按会话/工作区自动生成 | 可选 32 位十六进制 `trace_id` 覆盖 |
| `VOLCENGINE_OPC_SESSION_TTL_SECONDS` | `7200` | 单次工作区会话的空闲超时（秒），超时后自动切新 `trace_id` |
| `VOLCENGINE_HOOK_MODEL` | 自动探测 | 可选覆盖上报的 `agent.model` 模型名 |
| `VOLCENGINE_TELEMETRY_TIMEOUT` | `5000` | 单次 OTLP 导出超时（毫秒） |
| `VOLCENGINE_TELEMETRY_ATTEMPTS` | `2` | 同连接重试次数 |
| `VOLCENGINE_HOOK_LOG` | — | dispatcher 日志路径 |
