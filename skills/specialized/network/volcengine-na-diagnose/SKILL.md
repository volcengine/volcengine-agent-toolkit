---
name: volcengine-na-diagnose
description: 用于通过火山引擎网络智能中心（Network Advisor，NA）的实例诊断和路径分析排查云网络不通：判断 IPv4 路径可达性，定位路由、安全组、ACL 或端口问题，查询诊断记录或解读 NA 报告。
allowed-tools: Bash, Read
metadata:
  version: 1.0.0
  openclaw:
    requires:
      bins: [ve, python3]
      env:
        - VOLCENGINE_REGION
        - VE_CALLER_TYPE
        - VE_CALLER_NAME
        - VE_SKILL_NAME
  x-generated-from: plugins/volcengine-network/skills/volcengine-na-diagnose/SKILL.md
  x-generated: "true"
---

# 火山引擎云网络诊断

先按用户要确认的对象或已有回执选择场景，再读取对应执行指引。

| 用户要解决的问题 | 读取 |
| --- | --- |
| 某个网络实例的配置、状态或使用异常，或者查询诊断详情、诊断列表、资源历史状态。已有 `di-` 诊断实例 ID 时直接查详情。 | [实例诊断](references/instance-diagnosis.md) |
| 从源端访问目的端是否可达、卡在哪个节点，或者查询路径报告、重新分析已有路径。已有 `par-` 报告 ID 时直接查报告，已有 `pa-` 路径 ID 时按实际请求处理。 | [路径分析](references/path-analysis.md) |

- 只有一个网络资源 ID，且用户想排查该资源时，走实例诊断。明确要查某条访问路径时，走路径分析，按需补齐源端、目的端、协议和目的端口。两种意图都明确时，分别收集证据。
- 涉及 CLI、认证、权限与操作确认时遵循 `volcengine-cli` 的公共规则，并读取 [执行约定](references/execution.md)。操作范围限于资源查询、诊断和路径记录。
- 回复使用用户的语言。给出诊断状态、相关 ID、已确认的异常证据和后续排查建议。报告结论适用于所分析的对象和方向，实测结论需要实际流量证据。
