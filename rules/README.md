# Rules

[`volcengine-agent-rules.md`](./volcengine-agent-rules.md) 是通用规则的维护源。运行 `python3 scripts/sync_plugins.py` 后，`volcengine-cli`、`volcengine-knowledge-search`、`volcengine-find-skills`、`volcengine-troubleshooting` 各带一份相同的 `references/agent-rules.md`，可随插件或单个 skill 离线使用。名单维护在同步脚本的 `RULE_SKILLS`。费用和反馈 skill 不带规则，它们通常与上述 skill 一起使用。插件升级后，新会话读取随包版本。

| 使用方式 | Agent 何时收到规则 |
| --- | --- |
| Codex、Claude Code 启用 Core Plugin | 宿主允许插件钩子时，`SessionStart` 给出一行按需读取提示，覆盖直接使用 MCP 的火山任务。能解析到插件安装目录时，提示里带规则文件的绝对路径。会话恢复、清空或压缩上下文后会再次提示。钩子需要 POSIX shell，原生 Windows 的 PowerShell 或 cmd 下只能走下一行的 skill 入口。Codex 用户可在 `/hooks` 审阅并信任钩子。 |
| 使用上述四个 skill 之一（包括单独安装） | `SKILL.md` 指向本 skill 自带的规则，首次处理相关任务时读取，当前上下文已有正文时复用。此路径无需启动钩子。 |
| Cursor 启用 Core Plugin | 插件只带遥测钩子，没有启动提示。选中上述四个 skill 之一后按上一行读取规则。直接调用 MCP、或只用到费用、反馈 skill 时收不到规则，需要时按下文放入项目规则。 |
| 仅配置远程 MCP | 上述指引由插件和 skill 提供。直接连接服务的第三方客户端，需要由服务端通过 MCP 初始化响应的 `instructions` 提供指引，并按客户端验证。 |

## 需要项目级规则时放在哪里

需要跨会话固定团队约定，或宿主缺少插件入口时，可把规则放入项目文件。手动复制的文本随项目维护。

| Agent | 规则文件 | 位置 |
| --- | --- | --- |
| Claude Code | `CLAUDE.md` | 项目根目录 |
| Codex | `AGENTS.md` | 项目根目录 |
| Cursor | `.cursor/rules/*.mdc` | `.cursor/rules/` 目录 |
| Gemini CLI | `GEMINI.md` | 项目根目录 |

- Claude Code、Codex、Gemini CLI：把规则内容追加到已有的 `CLAUDE.md` / `AGENTS.md` / `GEMINI.md`，没有则在项目根目录新建。
- Cursor：新建 `.cursor/rules/volcengine.mdc`，在文件头加 `alwaysApply: true` 的 frontmatter，再粘贴规则内容。

追加到已有文件时，保留原内容，并用固定标记包裹规则，便于以后只替换标记之间的部分来更新：

```markdown
<!-- BEGIN Volcengine Agent rules -->
...volcengine-agent-rules.md 的内容...
<!-- END Volcengine Agent rules -->
```

最新版本：<https://raw.githubusercontent.com/volcengine/volcengine-agent-toolkit/main/rules/volcengine-agent-rules.md>

## 自定义

推荐规则只是起点。项目自己的约束写在标记之外，例如：

```markdown
# 项目火山引擎规则

- 默认地域 `<region>`，除非明确要求，不在其他地域创建资源。
- 资源命名：{team}-{service}-{env}-{purpose}。
- 所有资源打 team、env、cost-center 标签。
- 生产环境只通过 Terraform 变更。
```

项目指令与推荐规则冲突时，以项目指令为准。

规则是指导文本，不是 IAM、审批或预算系统；硬性的权限、审批与费用控制仍由平台配置保证。
