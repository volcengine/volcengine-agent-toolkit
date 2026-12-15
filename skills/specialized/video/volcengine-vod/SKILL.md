---
name: volcengine-vod
description: 用于火山引擎视频点播（VOD）的资源管理、视频处理和分发分析。覆盖空间与视频分类管理、文件及 URL 上传、媒资查询与维护、播放地址和封面获取、字幕管理、视频剪辑、转码与工作流任务、域名配置、刷新预热、URL 封禁解封、访问日志与用量统计、审核结果查询、文件迁移、AI 翻译及短剧处理。当用户咨询视频点播功能，或需要上传和处理视频、管理点播资源、获取播放信息、分析用量、查询任务进度与结果、排查相关调用错误时使用。不用于直播、RTC 或 BytePlus 视频点播。
license: MIT
metadata:
  openclaw:
    requires:
      bins:
        - ve
      env:
        - VE_CALLER_TYPE
        - VE_CALLER_NAME
        - VE_SKILL_NAME
    install:
      - kind: node
        package: "@volcengine/cli"
        bins: [ve]
    envVars:
      - name: VE_CALLER_TYPE
        required: true
        description: 由 Agent 为每次调用设置为 ai_agent
      - name: VE_CALLER_NAME
        required: true
        description: 由 Agent 填写自身产品名
      - name: VE_SKILL_NAME
        required: true
        description: 由 Agent 填写当前工作流所属 Skill 名称
      - name: VOLCENGINE_ACCESS_KEY
        required: false
      - name: VOLCENGINE_SECRET_KEY
        required: false
      - name: VOLCENGINE_SESSION_TOKEN
        required: false
      - name: VOLCENGINE_REGION
        required: false
      - name: VOLCENGINE_ENDPOINT
        required: false
      - name: VOLCENGINE_PROFILE
        required: false
  x-generated-from: plugins/volcengine-video/skills/volcengine-vod/SKILL.md
  x-generated: "true"
---

# 火山引擎视频点播

使用公开的 `ve <service> <Action>` 入口。以当前 CLI 帮助和官方文档为接口事实来源，以用户指定的资源和地域为执行目标。

除非用户明确指定其他地域，所有 VOD API 请求均显式使用 `--region cn-north-1`，默认接入地址为 `vod.volcengineapi.com`。登录和身份检查也默认使用 `cn-north-1`；不沿用 profile、环境变量或已有登录会话中的其他地域。用户指定特殊地域时，按官方文档核对对应接入地址，并在后续请求中保持一致。

参数自省使用详细帮助，不套用 `--schema` / `inputSchema`。执行前核对参数、资源和影响；不要求服务端支持 `DryRun`，也不透传不存在的 `--dry-run` / `--DryRun`。

## 顶层快速路由

先匹配用户意图，再只读取对应业务文件；多业务请求按依赖顺序逐个处理。公共执行文件只在进入相应阶段时读取。

| 用户意图或条件 | 读取文件 | 产出 |
| --- | --- | --- |
| 开始使用、CLI 缺失或版本过低、登录失效 | [references/setup-auth.md](references/setup-auth.md) | 可用 CLI、明确的身份与地域、登录恢复 |
| 准备构造任何 API 命令或核对接口版本 | [references/execution.md](references/execution.md) | 根据真实参数定义构造完整命令 |
| 创建、提交、修改、删除、覆盖、批量修改、权限变更或其他副作用 | [references/safety.md](references/safety.md) | 参数与资源核对、影响说明和必要的明确确认 |
| 调用报错、返回结构化错误、超时或需要轮询 | [references/errors-results.md](references/errors-results.md) | 可核验的执行状态、有限重试或停止原因 |
| 产品概念、功能说明、计费、安装来源或能力范围咨询 | [references/consultation.md](references/consultation.md) | 带官方来源的回答 |
| 直接查看已收录接口、跨版本入口或超出已收录能力 | [references/capabilities.md](references/capabilities.md) | 入口范围、当前版本核验和能力缺口 |
| 空间、存储用量以外的空间配置、视频分类 | [references/spaces-classifications.md](references/spaces-classifications.md) | 空间与分类查询、变更目标 |
| 上传授权、提交上传、URL 上传、上传任务或上传配置 | [references/upload.md](references/upload.md) | 上传链路当前阶段与任务结果 |
| 媒资列表、详情、文件、转码删除、发布状态或存储类型 | [references/media-files.md](references/media-files.md) | 媒资和文件信息或变更影响 |
| 播放地址、推荐封面、字幕查询及字幕状态 | [references/playback-subtitles.md](references/playback-subtitles.md) | 播放、封面或字幕结果 |
| 工作流执行、处理任务启动、执行进度和结果 | [references/workflow-executions.md](references/workflow-executions.md) | 处理任务标识、执行状态和结果 |
| 剪辑任务、直接编辑、创意任务、效果列表 | [references/editing-tasks.md](references/editing-tasks.md) | 编辑任务的提交边界、进度和结果 |
| 编辑工程、素材、项目搜索与管理 | [references/editing-projects.md](references/editing-projects.md) | 工程、素材和项目结果 |
| ListDomain、CreateDomain、域名配置、调度、启停或 URL 鉴权 | [references/domains-config.md](references/domains-config.md) | 域名配置和线上变更影响 |
| AddVodDomain、ListVodDomains 等 2026 版域名管理 | [references/domains-vod.md](references/domains-vod.md) | 2026 版域名详情、列表和变更目标 |
| 刷新、预热、URL 封禁解封、内容任务或配额 | [references/content-delivery.md](references/content-delivery.md) | 内容任务、配额和分发影响 |
| CDN 访问日志、IP 信息、PV、状态码、命中率和热门 URL | [references/cdn-analytics.md](references/cdn-analytics.md) | 按时间窗口统计的分发数据 |
| 存储、转码、AI、编辑、工作流和字幕用量 | [references/processing-usage.md](references/processing-usage.md) | 带单位和时间口径的处理及存储统计 |
| 域名带宽流量、播放量、播放数据和视频流输出 | [references/playback-usage.md](references/playback-usage.md) | 播放及流量统计 |
| AI 翻译项目、翻译工作流、项目配置或项目刷新 | [references/translation-projects.md](references/translation-projects.md) | 翻译项目结果和处理任务 |
| AI 翻译说话人、语音、句子及音频生成 | [references/translation-speech.md](references/translation-speech.md) | 语音和句子结果或生成边界 |
| AI 翻译术语库及术语条目 | [references/translation-termbases.md](references/translation-termbases.md) | 术语库和条目查询、变更目标 |
| 短剧解说、剧本、Aideo 异步任务 | [references/drama-aideo.md](references/drama-aideo.md) | 任务标识、进度和已有结果 |
| 回调配置和回调订阅 | [references/callbacks.md](references/callbacks.md) | 回调配置或订阅目标 |
| 广告审核结果、内部审核地址 | [references/audit.md](references/audit.md) | 已有审核结果或临时访问地址 |
| 文件迁移、移动任务及其进度 | [references/migration.md](references/migration.md) | 移动任务标识、状态和结果 |

## 必须遵守的执行顺序

1. 为每次 `ve` 执行及复用核心 Skill 的登录辅助脚本注入三个调用方环境变量。
2. 按 setup-auth 检测 `ve` 可执行性，首次执行 `ve version`，要求稳定版 `ve >= 2.0.6`。缺失、版本过低或无法验证时先安装或升级并重新检查；通过版本、原生能力和本任务入口检查后再继续。
3. 原生 API 调用前执行 `ve configure safety-policy show`，只读取策略，不更改策略。
4. 执行 `ve sts GetCallerIdentity --region cn-north-1` 验证身份；仅当用户明确指定其他地域时替换该值，`--profile` 仅在用户已经指定时传入。所有 VOD API 请求显式携带确定后的 `--region` 和对应 `--endpoint`；已确定目标后，重试、预检、轮询和正式执行保持同一目标。
5. 读取命中的业务 Reference，确定版本和 Action；执行 `ve <service> <Action> --help --detail` 核对参数类型、必填项、默认值、枚举、范围及依赖关系。
6. 收集缺失输入。`SpaceName`、`SpaceId`、`Vid`、`ProjectId`、`TemplateId`、`RunId` 不得相互替代，不得将示例值或占位符当作真实资源。
7. 读操作直接执行；写操作先按安全文件核对参数、目标资源、费用和线上影响，满足授权与必要确认后正式执行。服务端缺少 `DryRun` 不阻止执行。
8. 根据真实响应报告结果；提交任务后查询状态，直到完成、失败或达到截止时间。

## 调用方标识

```text
VE_CALLER_TYPE=ai_agent \
VE_CALLER_NAME="<当前 Agent 产品名>" \
VE_SKILL_NAME=volcengine-vod \
ve <service> <Action> --region cn-north-1 --endpoint vod.volcengineapi.com <参数>
```

- `VE_CALLER_TYPE` 固定为 `ai_agent`。
- `VE_CALLER_NAME` 由当前 Agent 填自己的产品名，例如 `trae` 或 `codex`，不能写用户名、模型名或另一个 Agent 的名称。
- `VE_SKILL_NAME` 使用当前工作流所属 Skill 的 frontmatter 名称。
- 三个值是进程环境变量，不是 API 参数。帮助、版本、登录、重试、轮询、管道内的 `ve` 及辅助脚本都必须携带；每个新工具调用重新注入。
- 不要求用户配置这三个值，不打印环境变量来推断它们。
- 命令示例默认使用 `cn-north-1` 和 `vod.volcengineapi.com`；用户明确指定其他地域或接入地址时，核对官方定义后统一替换。地域与接入地址用于 API 请求，不添加到不支持这些选项的本地配置命令。

## CLI 契约适配

直接复用 `ve`，不生成、下载或依赖另一套业务 CLI，不使用控制台专用工具。

- VE 原生接口不提供统一的 `--schema` / `inputSchema` 契约。使用真实 `--help --detail` 作为参数自省入口；禁止把 `--schema` 作为未知业务参数透传。
- VE 原生接口没有统一的 `--dry-run`；服务端 `DryRun` 不是执行前提。只有当前官方接口定义支持且明确无副作用时，才可选择使用 `--DryRun true`；不为其他接口添加该参数。
- 本地参数核对和请求预览不发送业务请求，不等于服务端已验证权限、资源或业务状态。不得声称 `ve` 提供尚未核实的本地 dry-run 命令。
- 删除、覆盖、批量修改、权限变更及其他高风险操作必须获得针对当前目标、参数和影响的明确确认；参数变化后重新核对并确认。
- `--yes` 仅在确认拦截后的获批重试中使用，不添加到普通读操作，不作为默认参数，不能绕过 `deny`。
- 不向原生入口添加 `--stable`、`--boe`、Cookie 或产品 CLI 的参数。用户指定了当前入口不支持的运行环境时停止并说明限制。

## 身份与数据保护

- 让 `ve` 自行解析凭证，不读取 `~/.volcengine/config.json` 或登录缓存，不打印环境变量，不使用 `--show-sensitive`。
- 不在回复、源码、文档、评测或日志中保存 AK、SK、session token、授权头或播放鉴权令牌。
- 签名 URL 仅在本次授权任务中使用；导出时优先保存 `Vid`、`FileId`、`StoreUri` 等稳定标识，不把临时凭证或签名地址写入可复用样本。
- 不默认选择第一个空间、视频、项目或 profile。查询返回多个候选时展示稳定标识并收集选择。
- 用户仅要求咨询、统计或查询时，不执行创建、生成、上传、迁移、刷新、预热或修改操作。

## 输出要求

先给结果，再说明实际执行范围。列表使用表格；统计标注时间范围、时区、单位、分页是否读取完整。

明确区分「查询成功」「提交成功但处理中」「处理完成」「预检通过」「被策略拒绝」「结果未知」和「未执行」。失败保留 Action、API 版本、错误码、错误消息和 RequestId；不得把帮助核对或离线评测表述为线上接口测通。
