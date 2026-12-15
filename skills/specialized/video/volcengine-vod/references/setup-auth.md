# CLI 准备与认证

## 安装与版本

优先使用官方最新稳定版，最低依赖为稳定版 `ve >= 2.0.6`。按以下顺序检查，不把元数据声明当作实际检测完成：

1. 用 `command -v ve` 检查可执行入口，不扫描安装目录或打印环境变量。
2. 带三个调用方标识执行 `ve version`，解析 CLI 二进制版本，而不是 API 版本。按主、次、补丁版本的数值比较，`2.0.6` 满足下限。不存在、执行失败、版本无法识别、预发布版本不满足稳定版要求或低于 `2.0.6` 时，不执行其他 `ve` 命令，先安装或升级。
3. 用 `ve login --help` 核对 `--no-browser`；用 `ve ecs DescribeInstances --help` 核对系统参数 `--output`。这些是无业务请求的原生能力检查，不代替版本检查。
4. 用 `ve <目标 VOD service> --help` 和 `ve <目标 VOD service> <Action> --help --detail` 检查当前任务入口及参数。最低版本不保证所有较新的 VOD Action 都已收录。
5. 所有检查通过后再进入安全策略和身份验证。帮助或版本检查失败不触发登录，也不证明凭证失效。

```bash
command -v ve
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME=trae VE_SKILL_NAME=volcengine-vod \
  ve version
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME=trae VE_SKILL_NAME=volcengine-vod \
  ve login --help
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME=trae VE_SKILL_NAME=volcengine-vod \
  ve ecs DescribeInstances --help
```

示例仅适用于 TRAE，其他 Agent 使用自身产品名；如果前一步未通过，停止后续命令。

## 缺失或升级处理

- 已有 npm 时用官方包 `npm install -g @volcengine/cli@latest`；不要求为了查询 VOD 安装 npx 或其他产品 CLI。仅在安装时检查 `command -v npm`。
- npm 不可用或不可达时，可使用官方 CDN 安装器或 GitHub Releases 的对应操作系统、架构预编译包，不要求安装 Node.js 或 Go。
- 使用 CDN 安装器时，先读取官方脚本核对当前安装行为，并关闭其附带的 Skill 安装；安装阶段的进程设置 `VOLCENGINE_CLI_SKIP_SKILLS=1`。本 Skill 不安装其他 Skill。
- 已有可验证版本时也可使用带调用方标识的 `ve upgrade`；版本无法验证时不继续执行该入口，使用官方包或预编译安装方式。
- npm 安装后版本仍过低时说明可能存在镜像滞后，换官方 CDN 或 Releases 后重新核对；同一失败安装方式不循环执行。
- 安装或升级后重新执行版本、原生能力和目标 Action 检查。平台不支持、下载失败或无法安装时报告缺失项并停止业务调用。

不下载或安装其他 Skill，不使用私有包源，不要求用户具备控制台内部开发环境。

## 依赖声明与运行时检测

frontmatter 使用官方 `metadata.openclaw.requires`、`install` 和 `envVars` 格式。`ve` 是本 Skill 的 API 调用依赖；三个 `VE_*` 值由 Agent 注入，不需要用户手动配置。

登录复用核心 `volcengine-cli` Skill 的认证流程及其辅助脚本，相关依赖检测遵循核心 Skill 的说明。本 Skill 不提供独立登录脚本。

AK/SK、session token、profile、region 和 endpoint 是可选的用户输入，允许复用控制台登录或其他 CLI 凭证来源，不能要求用户必须提供 AK/SK。未指定地域时，Skill 为登录和 API 请求显式设置 `cn-north-1`，VOD API 接入地址默认设置为 `vod.volcengineapi.com`。依赖检查只检查命令与公开帮助；身份检查使用 `ve sts GetCallerIdentity --region cn-north-1`，用户明确指定其他地域时替换该值。

## 原生 API 身份

以 `ve sts GetCallerIdentity --region cn-north-1` 为默认凭证可用性检查，用户明确指定其他地域时替换该值，不打印环境变量或读取凭证缓存。

支持控制台 OAuth 登录、AK/SK、临时 STS、SSO、OIDC 和 ECS 实例角色；具体配置遵循官方认证文档。密钥由用户的安全环境或 CLI 配置提供，Skill 不获取或回显密钥。

显式 `--profile` 优先，其次 current，再按 CLI 的 profile 和默认凭证链规则解析。已选择 profile 时，AK/SK 环境变量不保证覆盖它。

地域由用户明确指定值优先，否则统一使用 `cn-north-1`。每次 API 请求显式传入 `--region`，覆盖 profile 的 region 和 `VOLCENGINE_REGION`；VOD API 同时传入对应 `--endpoint`，默认 `vod.volcengineapi.com`。特殊地域的接入地址先按官方文档核对，不靠切换地域试探资源。不要自行选择账号或切换 profile；需要用户选择时只展示脱敏的候选名称。

## Agent 中的控制台登录

加载核心 `volcengine-cli` Skill，完整读取该核心 Skill 的 `references/auth.md` 和 `references/console-login.md`，使用其随附登录辅助脚本保持 OAuth 进程。脚本路径相对于核心 Skill 的根目录解析，不相对于本 Skill 解析；不要直接启动会随工具调用结束的登录进程。

1. 如果已有可用身份，直接复用，不重新登录。
2. 登录地域采用用户明确指定值，否则使用 `cn-north-1`。复用已有登录身份时，后续 API 仍显式使用确定后的地域，不从登录会话推断或继承其他地域。
3. 显式 profile 仅在用户已指定时传入。未指定且登录目标与 current 不一致时，收集选择，不自行切换默认账号。
4. 按核心 Skill 的登录流程执行 `start <region> [profile]`，取脚本输出的 `LINK`；启动调用超时不代表登录失败，另一次工具调用执行 `url` 和 `status` 核对存活。
5. 将 `LINK` 交给用户，`URL` 和 `CODE` 作为备用。说明实际有效期，结束当前轮次等待用户授权。不要让用户复制 token 或授权码回来。
6. 用户表示完成后执行 `verify [profile]`，使用与 start 相同的 profile。

复用核心脚本时仍注入 `VE_CALLER_TYPE=ai_agent`、当前 Agent 的 `VE_CALLER_NAME` 和 `VE_SKILL_NAME=volcengine-vod`。登录地域和身份检查默认显式采用 `cn-north-1`，不沿用核心登录示例或环境变量中的其他地域；仅在用户明确指定时替换。start 和 verify 使用相同的用户指定 profile，首次调用前已经读取安全策略。

| 脚本结果 | 处理 |
| --- | --- |
| verify 退出 0 | 本次登录完成，身份查询成功 |
| verify 退出 11 | 仍等待授权；保留进程，不重复 start |
| verify 退出 13 | 本次登录成功但 API 验证失败；核对连通性，不重新登录 |
| verify 退出 10 | 进程结束但未完成登录；核对超时或拒绝原因，必要时 abort 后重新 start |
| url/status 退出 3 | 无存活进程；不要使用旧链接 |

用户取消时按核心 Skill 的流程执行 `abort` 清理对应登录进程和临时文件。核心 Skill 尚未加载时先通过仓库的 `volcengine-find-skills` 查找并安装，不复制或重新生成登录脚本。

## 官方来源

- https://github.com/volcengine/volcengine-cli/blob/master/docs/2-Authentication-zh.md
- https://github.com/volcengine/volcengine-cli/blob/master/README.md
- https://github.com/volcengine/volcengine-cli/releases
- https://cloudcache.volccdn.com/ve/install.sh
- https://github.com/volcengine/volcengine-agent-toolkit/blob/main/skills/core/volcengine-cli/SKILL.md
- https://github.com/volcengine/volcengine-agent-toolkit/blob/main/skills/core/volcengine-cli/references/install.md
- https://www.volcengine.com/docs/4/4357
- https://www.volcengine.com/docs/4/1215505
