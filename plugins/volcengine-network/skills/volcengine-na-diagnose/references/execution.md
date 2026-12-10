# 执行约定

<!-- 已适配 Volcengine Agent Toolkit。 -->

## 工具与凭据

按 `volcengine-cli` 的版本门槛、认证与安全流程检查 CLI。直接调用和 Python 辅助脚本均带上以下三项调用标记，`VE_CALLER_NAME` 用实际的 Agent 应用名。

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose ve version
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose ve configure safety-policy show
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose ve sts GetCallerIdentity --output json
```

- 按 `volcengine-cli` 的 OpenAPI 查找流程核对所需 Action 和参数。路径分析辅助脚本使用 Python 3.9+，仅依赖标准库。
- `ve sts GetCallerIdentity` 是唯一的凭据检查。失败时按 `volcengine-cli` 的认证指引处理。用户指定 profile 时，身份验证、直接调用及联网脚本使用同一 `--profile "<Profile>"`。账号存在歧义时先核实身份。
- 区分资源真实地域和 `--region` 调用地域，保留用户选定的配置。实例诊断按场景传入已经确认的资源地域，已有诊断和路径记录使用原调用地域。
- 参考中的脚本路径相对于包含 `SKILL.md` 的目录。执行前从已加载 skill 定位其绝对路径，用 `<skill-root>` 替换占位符。

## 操作确认与结果

- 创建实例诊断、发起或重新发起路径分析、删除路径记录均按 `volcengine-cli` 的写入或删除规则处理。内置模式展示完整命令并等待确认，支持 `DryRun` 时先预检。启用且配置了规则的 CLI 安全策略负责拦截，首次请求不带 `--yes`，仅在用户批准该次拦截后给相同调用追加一次 `--yes`。安全策略拒绝时停止。
- 原生 OpenAPI 使用 `--output json`，先检查 `ResponseMetadata.Error`，再读取 `Result`。保留可用的请求 ID 和业务 ID。脚本输出 JSON 时提取用户需要的字段，文本输出保留关键事实和拓扑。
- 读取分页接口时保持账号、过滤条件和地域一致，按场景定义的游标或页码继续。用户指定条数或页码时按其范围停止。
- 区分任务已受理、运行中、结果已完成、无权限、成功但无数据和查询失败。创建或重新分析超时时，先用已有业务 ID 查询结果，避免重复发起。
- 仅在场景需要时请求对应 RAM 权限。使用资源中心补齐字段时需要 `resourcecenter:SearchResources`。若 API 返回 `ServiceRoleUnauthorized`，提示用户在控制台核对对应服务角色授权。
