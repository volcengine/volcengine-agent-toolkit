# 能力范围与入口

本 Skill 使用 VE 原生点播 OpenAPI，不使用 `vodcli` 产品代理。业务 Reference 中的接口说明来自 VE 2.0.6 的实际帮助，不代表全部接口已经线上实测或账号已经具备权限。

## 已收录入口

| 服务命令 | 接口条目数 |
| --- | ---: |
| `ve vod` | 12 |
| `ve vod20180101` | 24 |
| `ve vod20200801` | 26 |
| `ve vod20210101` | 11 |
| `ve vod20211201` | 1 |
| `ve vod20221201` | 8 |
| `ve vod20230101` | 1 |
| `ve vod20230201` | 2 |
| `ve vod20230701` | 20 |
| `ve vod20250101` | 25 |
| `ve vod20250303` | 7 |
| `ve vod20260101` | 14 |

共 151 个版本化接口条目、149 个不同 Action 名称。`GetMediaInfos` 和 `AddCallbackSubscription` 各有两个版本，须保留版本差异。

## 使用能力清单

按顶层路由读取对应业务 Reference，按 service、Action 或用户意图筛选。每个条目记录命令、版本、保守风险及关键参数；完整描述、枚举、范围及依赖关系使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对。

业务文档用于发现接口，不是执行时的唯一依据。当前帮助与业务文档不一致时使用当前正式定义；新的 Action 只有在参数、功能和风险都核实后才进入执行流程。

## 不支持或不能自动完成的范围

- BytePlus、直播、RTC 及其他产品不属于本 Skill。
- 不提供控制台专属前端选择组件或下载卡片。
- 不提供工作流模板管理、实时日志投递配置、质量告警、License 或交易能力；不能用相邻查询替代。
- 这里的 Aideo 任务接口不等于 Agent 对话或 SSE 会话。
- 写接口先核对参数、目标资源和影响，满足授权及必要确认后执行；服务端未提供 DryRun 不阻止执行。
- 不把未收录服务、未知参数、没有账号权限或服务端业务拒绝混为同一个原因。

## ProxyCLI 边界

`ve vodcli` 是产品 CLI 代理，保留其自身鉴权、参数、输出、版本和确认规则；VE 原生的登录态、`--query`、`--output`、`--force`、`--DryRun` 和安全策略不能直接套用。

需要了解代理能力时可读取官方 ProxyCLI 文档；本 Skill 不自动转换到代理路径执行同一个任务，也不通过代理绕过原生策略。

## 官方依据

- https://github.com/volcengine/volcengine-cli/blob/master/docs/4-Usage-zh.md
- https://github.com/volcengine/volcengine-cli/blob/master/docs/3-Configuration-zh.md
- https://github.com/volcengine/volcengine-cli/blob/master/docs/7-ProxyCLI-zh.md
- https://github.com/volcengine/volcengine-skills/blob/main/skills/core/volcengine-cli/SKILL.md
