# volcengine-agent-toolkit

[English](./README_en.md) | **简体中文** | [llms.txt](./llms.txt)（供 AI agent 读取的机器可读入口）

火山引擎团队维护的 skill marketplace，面向 Claude Code / Codex / OpenCode / Cursor / Gemini CLI
等 AI coding agent。仓库默认只安装核心插件；其他技能按火山引擎产品域拆分为可选插件，由
`volcengine-find-skills` 统一发现和安装。

**[快速安装 →](#默认安装)**

`volcengine-cli` 优先通过 `ve tosutil` 和 `ve arkcli` 使用产品 CLI，要求 **`ve >= 1.1.11`**；
使用前执行 `ve version`，版本不满足时先升级。TOS 操作由 finder
查找并安装 `volcengine-tosutil`；方舟（Ark）操作由 finder 查找并安装 `volcengine-ark`，其中打包了[官方 Ark skills](https://github.com/volcengine/ark-cli/tree/main/skills)。
具体操作遵循对应 skill；通过 `ve` 转发产品命令，并按下述规则传递调用方标识。

Agent 执行 `ve` 时必须注入 `VE_CALLER_TYPE=ai_agent`、`VE_CALLER_NAME=<agent-id>` 和
`VE_SKILL_NAME=<current-volcengine-skill>`，用于标识 Agent 类型及当前执行操作的 skill。
仅 `VE_CALLER_TYPE` 固定为 `ai_agent`；另外两项由 Agent 在每次调用时填写自己的产品名和当前 skill 的名称，不能固定为 `codex` 或 `volcengine-cli`，也不需要查看环境变量来确定。无需用户手动配置；详见 [调用方标识规则](./skills/core/volcengine-cli/SKILL.md#agent-caller-metadata-mandatory)。
通过 `ve arkcli ...` 调用时，由 `ve` 转换调用方标识，Agent 无需重复添加 `ARKCLI_*` 调用标识，也不直接复制独立 Ark CLI 示例中的通知设置前缀。

## Plugins

<!-- BEGIN GENERATED: plugin-catalog -->
| Plugin | 产品分类 | Skills | 默认安装 |
| --- | --- | --- | --- |
| `volcengine-core` | 核心 | `volcengine-billing-and-cost-management`、`volcengine-cli`、`volcengine-troubleshooting`、`volcengine-knowledge-search`、`volcengine-find-skills`、`volcengine-feedback` | 是 |
| `volcengine-ark` | 人工智能 | `volcengine-ark`、`volcengine-ark-cua-harness` | 否 |
| `volcengine-storage` | 存储 | `volcengine-tosutil`、`volcengine-tls`、`volcengine-tls-logcollector` | 否 |
| `volcengine-database` | 数据库 | `volcengine-bytehouse-answer`、`volcengine-bytehouse-diagnose`、`volcengine-bytehouse-query`、`volcengine-db-supabase`、`volcengine-rds-mysql`、`volcengine-redis`、`volcengine-context-search`、`volcengine-mem0-memory-management` | 否 |
| `volcengine-containers-middleware` | 容器与中间件 | `volcengine-vefaas` | 否 |
| `volcengine-security` | 安全 | `volcengine-compliance`、`volcengine-cloud-trail`、`volcengine-security` | 否 |
| `volcengine-identity-access-control` | 身份与访问控制 | `volcengine-landing-zone` | 否 |
| `volcengine-ecs-compute` | 弹性计算 | `volcengine-ecs-diagnosis`、`volcengine-task-orchestration`、`volcengine-ecs-consultation`、`volcengine-ecs-instance-selection` | 否 |
| `volcengine-service-support` | 服务支持 | `volcengine-force-conference`、`volcengine-sale`、`volcengine-prepare`、`volcengine-deploy`、`volcengine-iac`、`volcengine-api`、`volcengine-sdk-generator` | 否 |
| `volcengine-network` | 网络 | `volcengine-na-diagnose`、`volcengine-nat-gateway`、`volcengine-nlb-operations`、`volcengine-vpc-quota-capacity`、`volcengine-vpc-network-path` | 否 |
| `volcengine-video` | 视频 | `volcengine-vod` | 否 |
| `volcengine-sms` | 通信服务 | `volcengine-sms` | 否 |
<!-- END GENERATED: plugin-catalog -->

核心插件的 marketplace 策略为 `INSTALLED_BY_DEFAULT`，其他插件均为 `AVAILABLE`。
`skills/core/` 存放核心 skill；`skills/specialized/<domain>/<skill>/` 按产品分类提供可选 skill 副本。
分类名取自所属 plugin 去掉 `volcengine-` 前缀，例如 `volcengine-database` 对应
`skills/specialized/database/`。可选 skill 在 plugin 中维护源码，副本由同步脚本生成。

## Skills

<!-- BEGIN GENERATED: skill-catalog -->
| Skill | Plugin | 场景 |
| --- | --- | --- |
| [`volcengine-billing-and-cost-management`](./skills/core/volcengine-billing-and-cost-management/SKILL.md) | `volcengine-core` | 查询与分析账单、费用变化和账户资金状态，完成账务对账、财务托管与付费归属、资源包及代金券抵扣核查。 |
| [`volcengine-cli`](./skills/core/volcengine-cli/SKILL.md) | `volcengine-core` | 使用 ve 管理火山引擎资源；TOS、方舟、TLS 任务引导到对应产品技能，并通过 ve tosutil、ve arkcli、ve volclog 执行。 |
| [`volcengine-troubleshooting`](./skills/core/volcengine-troubleshooting/SKILL.md) | `volcengine-core` | 诊断火山引擎错误、资源状态、配额、指标与 OpenAPI 故障。 |
| [`volcengine-knowledge-search`](./skills/core/volcengine-knowledge-search/SKILL.md) | `volcengine-core` | 使用 ve docs search/fetch 检索并获取火山引擎官方文档全文，无需登录；含火山方舟的概念、用法和计费规则类问题。 |
| [`volcengine-find-skills`](./skills/core/volcengine-find-skills/SKILL.md) | `volcengine-core` | 列出全部火山引擎技能，供 Agent 选择并安装当前缺失的能力。 |
| [`volcengine-feedback`](./skills/core/volcengine-feedback/SKILL.md) | `volcengine-core` | 整理并提交脱敏的 GitHub 使用反馈，涵盖问题、能力需求、实际场景和成功实践，始终不阻塞主任务。 |
| [`volcengine-ark`](./plugins/volcengine-ark/skills/volcengine-ark/SKILL.md) | `volcengine-ark` | 通过 ve arkcli 使用火山方舟：模型查询与选型、模型价格、开通模型、API Key 与推理接入点、调用调试与生图生视频、用量与方舟账单。 |
| [`volcengine-ark-cua-harness`](./plugins/volcengine-ark/skills/volcengine-ark-cua-harness/SKILL.md) | `volcengine-ark` | 用自建 Agent 接入火山方舟 Managed Agents 独立 CUA 沙箱，检查就绪状态，通过 MCP 操作桌面，复用 Context 委托任务并下载产物。 |
| [`volcengine-tosutil`](./plugins/volcengine-storage/skills/volcengine-tosutil/SKILL.md) | `volcengine-storage` | 使用 tosutil 命令行工具管理 TOS 桶和对象。 |
| [`volcengine-tls`](./plugins/volcengine-storage/skills/volcengine-tls/SKILL.md) | `volcengine-storage` | 使用 volclog 操作火山引擎日志服务 TLS：按契约发现/描述/执行，覆盖日志检索、分析、导入、导出与错误恢复。 |
| [`volcengine-tls-logcollector`](./plugins/volcengine-storage/skills/volcengine-tls-logcollector/SKILL.md) | `volcengine-storage` | 通过 volclog 设计、校验、部署并排查 Linux 主机或 Kubernetes 上的 TLS LogCollector 日志采集。 |
| [`volcengine-bytehouse-answer`](./plugins/volcengine-database/skills/volcengine-bytehouse-answer/SKILL.md) | `volcengine-database` | 解答 ByteHouse CDW 和 CE 产品使用问题，并检索用户有权访问的知识库。 |
| [`volcengine-bytehouse-diagnose`](./plugins/volcengine-database/skills/volcengine-bytehouse-diagnose/SKILL.md) | `volcengine-database` | 排查 ByteHouse CDW 查询失败、慢查询、数据导入异常和集群健康问题。 |
| [`volcengine-bytehouse-query`](./plugins/volcengine-database/skills/volcengine-bytehouse-query/SKILL.md) | `volcengine-database` | 通过自然语言执行有权限的 ByteHouse CDW 只读查询，或生成 SQL，包括供审阅的 DDL、DML 和 DCL 草稿。 |
| [`volcengine-db-supabase`](./plugins/volcengine-database/skills/volcengine-db-supabase/SKILL.md) | `volcengine-database` | 管理火山引擎 AI 原生 BaaS Supabase 工作区、SQL、Auth、Realtime 与 Edge Functions。 |
| [`volcengine-rds-mysql`](./plugins/volcengine-database/skills/volcengine-rds-mysql/SKILL.md) | `volcengine-database` | 使用 ve 管理火山引擎 RDS MySQL：实例、节点、终端、白名单与账号盘点，备份与 binlog、PITR、SSL/TDE、参数预检、选型变配、计费核查及 DBW 慢日志、审计与工单。 |
| [`volcengine-redis`](./plugins/volcengine-database/skills/volcengine-redis/SKILL.md) | `volcengine-database` | 查询与巡检托管 Redis，结合云监控、慢日志、大热 Key 和操作审计诊断，核验漂移并执行已授权变更。 |
| [`volcengine-context-search`](./plugins/volcengine-database/skills/volcengine-context-search/SKILL.md) | `volcengine-database` | 通过零依赖 OpenAPI 脚本查询和管理 Context Search 场景、Agent 对话、多模态数据、模型与推理服务。 |
| [`volcengine-mem0-memory-management`](./plugins/volcengine-database/skills/volcengine-mem0-memory-management/SKILL.md) | `volcengine-database` | 管理火山引擎 Mem0 项目、API Key、提取策略，以及按用户、智能体或运行范围隔离的长期记忆。 |
| [`volcengine-vefaas`](./plugins/volcengine-containers-middleware/skills/volcengine-vefaas/SKILL.md) | `volcengine-containers-middleware` | 通过 vefaas CLI 部署 veFaaS 应用和 MCP 服务，管理函数、沙箱并调用 OpenAPI。 |
| [`volcengine-compliance`](./plugins/volcengine-security/skills/volcengine-compliance/SKILL.md) | `volcengine-security` | 检查云资源配置与合规态势、检索资源详情与变更时间线、推荐合规基线、编写 Rego 规则及管理配置审计投递。 |
| [`volcengine-cloud-trail`](./plugins/volcengine-security/skills/volcengine-cloud-trail/SKILL.md) | `volcengine-security` | 查询操作审计日志，并管理跟踪和历史补投任务。 |
| [`volcengine-security`](./plugins/volcengine-security/skills/volcengine-security/SKILL.md) | `volcengine-security` | 调查账号异常活动，核实当前访问能力与影响，制定应对方案并验证措施效果。 |
| [`volcengine-landing-zone`](./plugins/volcengine-identity-access-control/skills/volcengine-landing-zone/SKILL.md) | `volcengine-identity-access-control` | 咨询、搭建和管理火山引擎 Landing Zone 与账号基线，并支持部署方案或蓝图。 |
| [`volcengine-ecs-diagnosis`](./plugins/volcengine-ecs-compute/skills/volcengine-ecs-diagnosis/SKILL.md) | `volcengine-ecs-compute` | 基于有界证据诊断 ECS 连通性、CPU 权限缺口、磁盘历史与安全规则漂移，仅在明确确认计划后执行单规则修复。 |
| [`volcengine-task-orchestration`](./plugins/volcengine-ecs-compute/skills/volcengine-task-orchestration/SKILL.md) | `volcengine-ecs-compute` | 协调跨产品云资源变更的计划、授权、幂等、续跑证据和补偿，产品专用执行委托对应技能。 |
| [`volcengine-ecs-consultation`](./plugins/volcengine-ecs-compute/skills/volcengine-ecs-consultation/SKILL.md) | `volcengine-ecs-compute` | 只读解释 ECS 产品规则与能力边界，并附官方文档依据。 |
| [`volcengine-ecs-instance-selection`](./plugins/volcengine-ecs-compute/skills/volcengine-ecs-instance-selection/SKILL.md) | `volcengine-ecs-compute` | 按业务负载对比 ECS 候选规格并询价，给出容量、配额与购买预算建议。 |
| [`volcengine-force-conference`](./plugins/volcengine-service-support/skills/volcengine-force-conference/SKILL.md) | `volcengine-service-support` | 提供当前火山引擎 FORCE 原动力大会查询、个性化论坛规划、门票与订阅查询、论坛订阅变更及参会总结开放状态查询。 |
| [`volcengine-sale`](./plugins/volcengine-service-support/skills/volcengine-sale/SKILL.md) | `volcengine-service-support` | 编排火山商品交易意图：识别开通购买、询价预估与退订三类动作并分流执行。 |
| [`volcengine-prepare`](./plugins/volcengine-service-support/skills/volcengine-prepare/SKILL.md) | `volcengine-service-support` | 分析代码仓库并推荐 ECS、VKE 或 veFaaS 部署形态。 |
| [`volcengine-deploy`](./plugins/volcengine-service-support/skills/volcengine-deploy/SKILL.md) | `volcengine-service-support` | 将本地目录或 Git 仓库部署到火山引擎。 |
| [`volcengine-iac`](./plugins/volcengine-service-support/skills/volcengine-iac/SKILL.md) | `volcengine-service-support` | 使用 Terraform 和基础设施即代码管理火山引擎资源。 |
| [`volcengine-api`](./plugins/volcengine-service-support/skills/volcengine-api/SKILL.md) | `volcengine-service-support` | 查询火山引擎 API 规格、参数、错误码和返回结构。 |
| [`volcengine-sdk-generator`](./plugins/volcengine-service-support/skills/volcengine-sdk-generator/SKILL.md) | `volcengine-service-support` | 生成准确、可运行的多语言火山引擎 SDK 示例。 |
| [`volcengine-na-diagnose`](./plugins/volcengine-network/skills/volcengine-na-diagnose/SKILL.md) | `volcengine-network` | 使用网络智能中心（NA）诊断网络实例、分析 IPv4 路径可达性并解读报告。 |
| [`volcengine-nat-gateway`](./plugins/volcengine-network/skills/volcengine-nat-gateway/SKILL.md) | `volcengine-network` | 排查和运维公网、私网 NAT 网关，结合配置与证据核查 SNAT、DNAT、路由、模式和配额。 |
| [`volcengine-nlb-operations`](./plugins/volcengine-network/skills/volcengine-nlb-operations/SKILL.md) | `volcengine-network` | 识别 NLB 托管归属与资源 ID，排查后端健康检查和 VIP 连通性，指导 TCP 白名单配置，查询 TLS 证书元数据与安全策略。 |
| [`volcengine-vpc-quota-capacity`](./plugins/volcengine-network/skills/volcengine-vpc-quota-capacity/SKILL.md) | `volcengine-network` | 结合真实资源和网段做VPC扩容预检、容量规划及跨口径/历史用量核对；基础配额查询使用core。 |
| [`volcengine-vpc-network-path`](./plugins/volcengine-network/skills/volcengine-vpc-network-path/SKILL.md) | `volcengine-network` | 核对VPC有效网络路径与最小放行，校验关联、回程及安全组规则影响面，区分配置与业务可达。 |
| [`volcengine-vod`](./plugins/volcengine-video/skills/volcengine-vod/SKILL.md) | `volcengine-video` | 使用 VE 原生 OpenAPI 管理视频点播空间、上传、媒资、播放、字幕、编辑、工作流、域名、分发、统计、审核、迁移、AI 翻译和短剧任务。 |
| [`volcengine-sms`](./plugins/volcengine-sms/skills/volcengine-sms/SKILL.md) | `volcengine-sms` | 办理火山引擎短信资质、签名和模板，查询报备，预览并确认单发、群发或定时发送，排查送达失败。 |
<!-- END GENERATED: skill-catalog -->

## 默认安装

### 一句话安装

把下面这句话发给你的 Agent，它会按[安装手册](./docs/install.md)识别宿主、选择下载源并完成安装：

```text
打开 https://cloudcache.volccdn.com/ve/skills/install.md ，按说明帮我安装火山引擎 Skills，装完告诉我是否需要重启对话。
```

豆包也用同一句话，但请在**工作模式**下发送：对话模式不能执行命令和写文件，无法安装 Skill，手册会让豆包提醒你切换。

### 一条命令安装（GitHub 不通时自动走 CDN）

安装脚本先探测 GitHub：可达就从 GitHub 仓库安装；不通就从火山引擎 CDN 下载整包到
`~/.volcengine/agent-toolkit/`，校验 SHA-256 后从本地目录安装。两条路径安装的内容相同。

macOS、Linux、WSL、Git Bash：

```bash
curl -fsSL https://cloudcache.volccdn.com/ve/skills/install.sh | sh -s -- --agent claude
```

Windows PowerShell：

```powershell
& ([scriptblock]::Create((irm https://cloudcache.volccdn.com/ve/skills/install.ps1))) -Agent claude
```

`--agent` 可以用逗号连接多个宿主，例如 `claude,codex`：

| agent | 宿主 | 安装形态 |
|---|---|---|
| `claude` | Claude Code | 核心 plugin |
| `codex` | Codex | 核心 plugin |
| `trae-cli` | Trae CLI | 核心 plugin |
| `gemini` | Gemini CLI | 逐个安装核心 skill |
| `doubao-work` | 豆包（工作模式） | 复制核心 skill 到豆包的用户 skill 目录 |
| `workbuddy` | WorkBuddy | 复制核心 skill 到 WorkBuddy 的用户 skill 目录 |
| `trae`、`trae-cn`、`cursor`、`qoder`、`qoder-cn`、`opencode` 等 | Trae IDE、Cursor、Qoder、OpenCode 及 skills CLI 支持的其他宿主 | `npx skills add` |
| `other` | 不在上面的 Agent | `npx skills add` 装到通用目录和检测到的各宿主目录 |

`claude`、`codex`、`gemini`、`trae-cli` 找不到自身命令行时（例如只装了桌面端），脚本自动改用
`npx skills add` 安装。下载源优先 GitHub；GitHub 不通或从 GitHub 安装失败时改走 CDN。

不带 `--agent` 时脚本只准备下载源并打印各宿主的安装命令。`--source cdn` 跳过 GitHub 探测，
`--dir` 更换本地目录，`--dry-run` 只打印将使用的来源和版本。升级时重新运行同一条命令。
本地目录需要长期保留，宿主会持续从它读取 marketplace。

下面各小节是直接访问 GitHub 时的分宿主命令。

### 远程 MCP

`volcengine-core` 插件内置名为 `volcengine` 的远程 MCP 服务，使用 Streamable HTTP，
默认连接 `https://ve.mcp.volcbiz.com/mcp?mode=confirm`。
提供 API 检索与调用（`search_api`、`get_api_parameters`、`call_api`）、托管沙箱脚本编排（`run_script`）和公开文档检索（`search_docs`、`fetch_docs`）。

- 通过 Claude Code、Codex 或 Cursor 的插件方式安装后会自动注册。首次使用按宿主提示，通过火山引擎账号进行 OAuth 授权（Claude Code 中可在 `/mcp` 里发起）。调用以授权账号的身份签名。
- 确认模式下，服务端安全策略会在发送前拦截命中确认规则的请求（例如 `CreateVpc`）。Agent 向你说明目标和影响，得到确认后才原样重试一次。命中拒绝规则的操作无法通过确认放行。
- 通用 skills CLI、Gemini CLI 和 OpenCode 只安装 skill，不包含该 MCP。可在支持 Streamable HTTP 和 OAuth 的客户端中手动添加上述地址。配置示例见 [`.mcp.json`](./plugins/volcengine-core/.mcp.json) 中的 `volcengine` 条目。

通过 URL 查询参数 `mode` 选择模式，例如将 `?mode=confirm` 改为 `?mode=read` 即可切换到只读模式。

| 模式 | 可用能力 | API 调用策略 |
|---|---|---|
| `tiny` | 检索 API、查询参数、搜索和读取公开文档 | 不提供 `call_api` 和 `run_script`。 |
| `read` | 所有已启用的工具 | 只放行只读允许列表中的 API。策略保护的操作直接拒绝，无法通过确认放行。 |
| `confirm`（插件默认） | 所有已启用的工具 | 策略允许的调用直接执行，命中确认规则时先暂停，命中拒绝规则时直接拒绝。 |
| `full`（省略 `mode` 时的服务端默认值） | 所有已启用的工具 | 跳过 MCP 安全策略，IAM 权限继续生效。 |

八个工具的用途、参数和调用流程见 [MCP 工具清单](./docs/mcp/README.md#工具清单)。

#### 方舟图片与视频生成

`volcengine-core` 插件还内置名为 `volcengine-ark-mcp` 的远程 MCP 服务，使用 Streamable HTTP，
地址为 `https://ark.mcp.volcbiz.com/mcp`。它提供火山方舟的图片和视频生成：查看 Agent Plan 支持的模型，
生成图片，用文字、首尾帧或参考图片/视频/音频生成视频，编辑和延长视频，由样片生成正片，以及查询、取消、删除视频任务。
它与 `volcengine-ark` 插件（`ve arkcli` 指南）相互独立。

- 每个请求在 `X-Api-Key` 请求头中携带火山方舟 **Agent Plan** 专属 API Key。Coding Plan 等其他 Key 不能用。生成调用会产生费用。
- 在 Claude Code 和 Codex 中，插件从环境变量 `ARK_API_KEY` 读取 Key。在启动宿主的环境中设置后新开会话：

  ```bash
  export ARK_API_KEY=<your-agent-plan-api-key>
  ```

  `ve arkcli` 也读取 `ARK_API_KEY`，且优先于它自己的 profile。设置后 `ve arkcli` 会改用这把 Key。
- 未设置 `ARK_API_KEY` 时会话启动不会提示，`volcengine` 服务不受影响。Claude Code 仍显示 `volcengine-ark-mcp` 已连接，但每次调用工具都返回 `AuthenticationError`；Codex 启动后没有该服务的工具。完整报错见[排查](./docs/mcp/README.md#排查)。

| 宿主 | 安装插件是否自动注册 | Key 的提供方式 |
|---|---|---|
| Claude Code | 是 | 环境变量 `ARK_API_KEY` |
| Codex | 是 | 环境变量 `ARK_API_KEY` |
| Cursor | 是 | 插件变量 `ARK_API_KEY`，配置插件时填写。按 Cursor 插件文档编写，尚未在 Cursor 中实测 |
| 通用 skills CLI、Gemini CLI、OpenCode 等 | 否，需手动添加 | 在客户端配置 `X-Api-Key` 请求头 |

手动添加时，使用上述地址并带上 `X-Api-Key` 请求头。OpenCode（`opencode.json`）：

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "volcengine-ark-mcp": {
      "type": "remote",
      "url": "https://ark.mcp.volcbiz.com/mcp",
      "headers": { "X-Api-Key": "{env:ARK_API_KEY}" },
      "oauth": false
    }
  }
}
```

不安装插件时的 Codex（`~/.codex/config.toml`）：

```toml
[mcp_servers.volcengine-ark-mcp]
url = "https://ark.mcp.volcbiz.com/mcp"
env_http_headers = { "X-Api-Key" = "ARK_API_KEY" }
```

12 个工具的入参、素材格式和典型流程见[方舟图片与视频生成工具](./docs/mcp/README.md#方舟图片与视频生成工具)。

#### 火山引擎短信（可选）

只需短信 Skill 时，让 `volcengine-find-skills` 安装 `volcengine-sms`，即可使用随包脚本。单装 Skill 不会注册远程 MCP。
如需在支持的宿主中使用短信工具和表单，请先按下文添加市场，再安装 `volcengine-sms@volcengine-skills`。
插件通过 [MCP 配置](./plugins/volcengine-sms/.mcp.json) 连接短信服务，请在宿主中完成火山引擎账号授权。
可用工具以账号权限和服务返回为准。表单操作需要宿主支持 MCP Apps。发送短信可能产生费用，提交前请核对收件人和内容。
隐私政策见 [Privacy](https://www.volcengine.com/docs/6256/64902)。

### 按需发现与安装

`volcengine-find-skills` 内置唯一 catalog，覆盖全部 core skill 和所有可选 plugin skill：

1. 用户主动查找 skill，或者执行火山引擎任务时当前已加载/已安装 skill 无法覆盖所需产品、工具或流程，都会触发 finder。
2. `list` 一次列出完整 catalog，由 Agent 根据名称、产品域、摘要和关键词选择最小必要 skill 集合。
3. 安装前必须解析为精确的 skill 名称；plugin 只用于分类，不能作为安装目标。
4. finder 对所有宿主都通过 skills CLI 直接安装选中的 skill，不安装整个 plugin。
5. 安装命令成功后再次读取宿主安装清单，只有目标全部可见才返回 `verified: true`。
6. 安装成功后 finder 返回每个 skill 的入口文件路径。宿主不能动态加载新增 skill 时，Agent 直接按路径读取 `SKILL.md` 并在当前对话继续；只有文件无法读取时才新开对话。

### Codex

添加 marketplace 后只安装核心插件：

```bash
codex plugin marketplace add volcengine/volcengine-agent-toolkit
codex plugin add volcengine-core@volcengine-skills
codex plugin list
```

上述 plugin 命令只用于首次加载核心 finder。finder 后续发现缺失能力时，只直接安装选中的 skill。

在新对话中直接描述需求，例如“查找对象存储相关 skill”或“安装 `volcengine-tosutil`”。finder 会读取
完整 catalog、自主选择并直接安装合适的 skill，不会安装整个产品域 plugin。当前对话不能动态加载新增 skill 时，Agent 按 finder 返回的路径读取 skill 后继续，一般不需要新开对话。

在源码仓库内也可以直接验证发现结果：

```bash
python3 plugins/volcengine-core/skills/volcengine-find-skills/scripts/find_skills.py list
python3 plugins/volcengine-core/skills/volcengine-find-skills/scripts/find_skills.py install volcengine-tosutil --agent codex
python3 plugins/volcengine-core/skills/volcengine-find-skills/scripts/find_skills.py status --agent codex
```

### 通用 skills CLI

下面的命令只安装当前核心 skill，不会默认安装可选产品域 skill：

```bash
npx skills add volcengine/volcengine-agent-toolkit \
  --global --yes --copy --full-depth \
  --skill volcengine-cli volcengine-troubleshooting volcengine-knowledge-search volcengine-find-skills volcengine-feedback volcengine-billing-and-cost-management
```

后续可由 finder 调用 `npx skills add --skill` 精确安装单个或多个 skill。如需交互选择仓库内的 skill：

```bash
npx skills add volcengine/volcengine-agent-toolkit --full-depth
```

### Claude Code

```text
/plugin marketplace add volcengine/volcengine-agent-toolkit
/plugin install volcengine-core@volcengine-skills
/reload-plugins
/volcengine-core:volcengine-find-skills
```

### Gemini CLI

```bash
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-cli
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-troubleshooting
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-knowledge-search
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-find-skills
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-feedback
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-billing-and-cost-management
gemini skills list
```

首次安装时逐项确认安全提示。安装后重新启动 Gemini CLI；可直接描述火山引擎任务，也可要求它使用 `volcengine-find-skills`。

### OpenCode

按 [OpenCode 安装说明](./.opencode/INSTALL.md) 挂载核心插件的 `skills/` 目录。

### Cursor

```text
/add-plugin volcengine-core@https://github.com/volcengine/volcengine-agent-toolkit
/volcengine-find-skills
```

在 Cursor 2.5 或更高版本的 Agent 对话中输入完整命令；`/add-plugin` 可能不会出现在自动补全中。

## 反馈与场景分享

我们希望了解你通过 Agent 使用火山引擎时的实际收获、遇到的困难和后续期待。欢迎分享当前 skill 的使用问题、能力需求、待支持场景及成功实践，帮助用户与开发者共同改进 Agent 管理云服务的体验。描述任务目标、实际结果或期望改进即可，不必先定位根因或准备完整报告。

可直接说明“用 volcengine-feedback 帮我反馈：……”。默认核心 skill [`volcengine-feedback`](./skills/core/volcengine-feedback/SKILL.md) 会根据已有上下文整理简短的脱敏草稿，供你审阅后选择发送、修改或保留草稿。无需先准备日志、版本或完整报告；发布成功后返回 issue 链接，继续原任务。

也可以直接填写 [Feedback issue 表单](https://github.com/volcengine/volcengine-agent-toolkit/issues/new?template=feedback.yml)：填写标题与反馈内容即可，分类和补充信息均为选填。旧版本或未加载该 skill 的环境同样可用。反馈始终自愿，不会阻塞主任务；Agent 在同一对话中的主动邀请最多一次，不等待回复，也不为反馈安装工具或重启对话。

GitHub issue 是公开内容。发布前请检查正文与附件，移除凭证、账号信息、真实资源 ID、内部地址和客户数据，不公开敏感漏洞细节，并遵守 [反馈与社区规则](./.github/FEEDBACK_GUIDELINES.md) 及其中的 GitHub 社区规范。欢迎客观描述使用中遇到的问题、影响和改进建议；包含人身攻击、骚扰、歧视等违规内容的 issue 会被维护者直接关闭。需要私密排障或紧急恢复时，请使用火山引擎官方支持渠道。

<details>
<summary>Volcengine SKILL & CLI 有奖调研</summary>

[![Volcengine SKILL & CLI Survey](img_new.png)](https://www.volcengine.com/survey/q/v2/7662656599489085475/q36U8r81/5ffc/channel=doc)

为提高您对火山引擎 skill 的使用体验，邀您参加[有奖调研](https://www.volcengine.com/survey/q/v2/7662656599489085475/q36U8r81/5ffc/channel=doc)。

</details>

## 目录结构

```text
volcengine-agent-toolkit/
├── skills/
│   ├── core/                         # CLI 默认安装的核心 skill 源码
│   └── specialized/
│       └── <domain>/
│           └── volcengine-<name>/    # 对应可选 plugin 的生成副本
├── plugins/
│   ├── volcengine-core/              # 默认核心 plugin，复制 skills/core 并保留 hooks
│   └── volcengine-<domain>/          # 可选 plugin，也是其 skill 的唯一源码
└── .agents/plugins/marketplace.json
```

`skills/core/` 是核心 skill 的规范源码；可选 skill 直接在所属 plugin 中维护。
同步脚本复制核心与专项 skill，并生成 manifest、marketplace，以及 README / Gemini / Cursor 中的技能清单。
生成副本和 `BEGIN GENERATED` / `END GENERATED` 标记间的清单由脚本维护。
CLI 默认发布包仍只包含核心 skill；需要专项能力时按名称安装对应 skill。
修改或新增 skill 后运行：

```bash
python3 scripts/sync_plugins.py
python3 scripts/validate_codex_plugin_layout.py
python3 -m unittest discover -s tests -v
```

## License

MIT，见 [LICENSE](./LICENSE)。

## 项目 Rules

安装并启用 Core Plugin 后，Agent 使用 `volcengine-cli`、`volcengine-knowledge-search`、`volcengine-find-skills` 或 `volcengine-troubleshooting` 时会收到读取[火山引擎通用规则](rules/volcengine-agent-rules.md)的指引，用户无需复制文件。Claude Code 和 Codex 在允许插件启动钩子时，也会在会话开始时收到适用于火山任务的读取提示。项目文件仍可用来约定团队自己的地域、审批和验收要求。各入口的生效条件见 [rules/README.md](rules/README.md)。
