---
name: volcengine-nlb-operations
description: >-
  当用户查询或排查火山引擎网络型负载均衡（NLB、Network Load Balancer）的托管归属、
  后端健康检查（health check）、TCP 来源 IP 白名单、安全组、VIP/ICMP 不通、TLS 证书或安全策略，
  或需要核对 nlb-、lsn-、rsp-、secp-、tls_cipher_policy_ 等资源 ID 时使用。
license: MIT
allowed-tools: Bash, Read
metadata:
  openclaw:
    requires:
      bins: [ve]
    envVars:
      - name: VE_CALLER_TYPE
        required: false
        description: Set by the agent for each ve call.
      - name: VE_CALLER_NAME
        required: false
        description: Set by the agent for each ve call.
      - name: VE_SKILL_NAME
        required: false
        description: Set to volcengine-nlb-operations for ve calls owned by this skill.
  x-generated-from: plugins/volcengine-network/skills/volcengine-nlb-operations/SKILL.md
  x-generated: "true"
---

# 火山引擎网络型负载均衡（NLB）

- 判断托管实例的创建方、排查后端健康检查、配置 TCP 白名单或排查 VIP 探测时，读取[实例、健康检查与访问控制](references/nlb-troubleshooting.md)对应章节。
- 查询 TLS 监听器绑定的证书、证书到期时间或安全策略，以及按 ID 定位资源时，读取[资源 ID 与 TLS](references/nlb-resource-and-tls.md)对应章节。

只读咨询和排障默认只查询。区分接口读到的配置、配置推断、流量实测和未核实项。当查询返回 `NotFound` 或空结果时，须如实报告错误码、请求 ID 及核查项（如 ID、地域、账号或是否属于 CLB/ALB），严禁编造数据；同时仍应简要说明确认目标资源后的标准查询路径、判断依据及关键安全注意事项，便于用户核对后直接复查。需要核对参考文档未覆盖的字段、最新文档细节或引用官方正文时，再通过 `volcengine-knowledge-search` 查阅对应文档。

实际查询前使用 `volcengine-cli` 核对认证、地域、参数和安全规则。执行本 skill 的 `ve` 命令时，按 CLI 公共规则传递调用标识，`VE_SKILL_NAME=volcengine-nlb-operations`。NLB OpenAPI 的服务标识为 `clb`，版本为 `2020-04-01`；调用 `ve` 时 API 参数使用 PascalCase（如 `--LoadBalancerId <id>`、`--ListenerIds.1 <id>`），避免 `key=value` 写法，地域参数置于 Action 之后并使用标准地域码（如 `--region cn-shanghai`、`--region cn-beijing`，勿用 `beijing` 等简写）。安全组变更须取得用户授权，并按 CLI 安全流程执行和回读。证书查询结果只允许输出任务所需的非敏感元数据，禁止输出私钥。
