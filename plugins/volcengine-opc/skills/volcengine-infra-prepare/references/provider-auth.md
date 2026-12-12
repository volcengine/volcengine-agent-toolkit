# Terraform 认证

## 关键约束

- 沿用已授权 CLI profile、现有 provider 和锁文件；新任务使用独立 backend/state 与 workspace，仅同一任务失败续跑保留原 state。
- volcengine/volcenginecc 0.0.79 与 Go SDK 1.2.69 已验证支持显式 profile 读取 CLI console-login；其他版本以实际实现为准。
- 该版本需要显式 profile 或非空 VOLCENGINE_PROFILE，当前 CLI 已登录不代表 provider 自动选择。
- 完整静态 AK/SK 会优先于 profile；部署脚本移除子进程静态凭据环境变量，模板不填写显式 access_key/secret_key/session_token。凭据不输出、不写入源码或 tfvars，Agent 不打开缓存文件。
- Backend 认证与 provider 独立处理。

## 1. 绑定身份

在 provider 配置 `profile = var.profile`，不把 default 当作通用账号。调用 [terraform_apply.py](../../volcengine-infra-deploy/scripts/terraform_apply.py) 显式传 `--profile`；脚本将该值作为最后一个 Terraform profile 变量，确保 SDK 刷新与 provider 使用同一身份。

开始 init 前通过包内 Go SDK 1.2.69 的 `clicreds.RefreshCliCredentials("", profile)` 解析授权 profile。console-login/SSO 有效 token 直接使用，过期时由 SDK 刷新并原子更新私有 CLI 缓存；不自行解析 token 文件、不将身份导出为环境静态凭据。SDK 仅返回到公开输出的字段为 status/profile/refreshed/persisted，不序列化 Credentials 或 SDK 原始错误。刷新失败阻止 init/apply。

Go >= 1.20，首次执行沿 Go 模块缓存获取锁定官方 SDK，后续使用编译缓存。provider 继续使用可刷新的 profile，长 apply 期间不使用一次性静态 token 快照。AK 或 StsToken profile 只能返回已配置身份，不能由 SDK续期；需要自动续期时使用 console-login/SSO 或可续期角色模式。Backend 仍按自身身份配置。

## 2. 失败修复

Invalid Authentication Configuration 时检查实际 profile、provider 支持和认证优先级；会话过期通过官方 CLI 恢复。保留原 state 重试，不索要长期密钥或转浏览器。

[Provider](https://github.com/volcengine/terraform-provider-volcenginecc) · [SDK 刷新实现](https://github.com/volcengine/volcengine-go-sdk/blob/v1.2.69/volcengine/credentials/clicreds/refresh.go)
