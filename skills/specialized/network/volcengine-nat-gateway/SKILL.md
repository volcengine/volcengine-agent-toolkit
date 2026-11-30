---
name: volcengine-nat-gateway
description: 处理火山引擎公网 NAT 网关和私网 NAT 网关问题，包括产品咨询、模式与切换、计费与性能、配额、SNAT/DNAT、路由、创建删除和连通性排查。用户询问 NAT 能力、限制或运维时使用，即使只需查官方文档或不需要执行云资源操作。
version: 1.0.0
user-invocable: true
allowed-tools: Bash, Read, Write
metadata:
  openclaw:
    requires:
      bins: [ve]
    envVars:
      - name: VOLCENGINE_REGION
        required: false
        description: Default region for Volcengine CLI requests.
      - name: VE_CALLER_TYPE
        required: false
        description: CLI caller type used for attribution.
      - name: VE_CALLER_NAME
        required: false
        description: CLI caller name used for attribution.
      - name: VE_SKILL_NAME
        required: false
        description: CLI skill name used for attribution.
---

# 火山引擎 NAT 网关

按用户要求处理 NAT 咨询或运维。涉及 CLI、认证、权限和实际变更时继续遵循已安装的 `volcengine-cli` 公共规则；文档检索使用 `volcengine-knowledge-search`。只读咨询或排障不是执行变更的授权。

先阅读 [NAT 服务指引](references/natgateway.md)，按具体问题选择相关章节；公网出口或私网 SNAT/DNAT 不通时再读取 [NAT 排障指引](references/nat-troubleshooting.md)。这些参考文件帮助定位资料，不表示其中链接的官方正文已被读取。

## 资料与结果

- 产品事实、限制、性能、价格、错误码及建议影响：通过文档检索读取适用官方正文，在相应结论旁引用实际读取的来源；保留公网/私网、计费方式、方向、架构和适用条件。不同来源对同一事实有差异时分别呈现并说明尚待核实，不选择其中一个作为所有场景的确定值。
- 查询结果：使用用户或环境明确的地域；查询对象归属、分页范围和关联配置，保留 ID 与完整字段。将已查证配置、基于配置的推断、文档规则和未核实项分开说明；失败、无权限、截断、未查询、成功空结果分别处理。
- 异步变更只有在用户授权后执行；回读同一资源终态并核验相关依赖。请求受理、配置存在和流量实测是不同结果，不能混为一谈。
- 排查类问题优先取得地域、可定位对象、现象与必要访问目标；有足够定位条件后自行查资源，不让用户抄录整套内部路由和规则。缺少流量实测时只报告配置风险与待验证项。

## 按问题取证

- **模式或切换**：区分 `DirectMode`、计费方式和公网/私网类型。读取 [NAT FAQ](https://docs.volcengine.com/docs/6404/68008)、[修改 NAT 网关 API](https://docs.volcengine.com/docs/6404/79663) 和需要时的[创建说明](https://docs.volcengine.com/docs/6404/69468)；对照各正文和切换方向，存在表述差异时如实列出。不得因未检索到参数就断定没有接口，也不得把单向能力扩成双向能力。
- **性能和按使用量计费**：先辨认公网或私网及计费方式。与问题相关时分别读取[公网按使用量计费](https://docs.volcengine.com/docs/6404/1141190)、[私网计费](https://docs.volcengine.com/docs/6404/1158668)及[产品性能](https://docs.volcengine.com/docs/6404/68457)；不要把一篇的指标归到另一篇，数值或范围冲突时标注差异和来源。只回答有来源支持的弹性与业务影响，不凭初始值或上限自行推断具体机制。
- **配额和资源盘点**：实际额度来自指定地域及配额项的查询回执，产品默认值和共享作用域来自已读取的[约束限制](https://docs.volcengine.com/docs/6404/67987)，实际占用来自完整同作用域资源清单；三者逐项关联。查询与分页方法见 NAT 服务指引。
- **SNAT/DNAT**：先确定公网或私网及实际规则归属。说明私网 SNAT 中转 IP 修改影响时读取[管理私网 SNAT](https://docs.volcengine.com/docs/6404/1144278)；说明私网 DNAT 两侧端口要求时读取[管理私网 DNAT](https://docs.volcengine.com/docs/6404/1144279)。仅将文档说明应用于其适用场景，不把潜在风险说成已观察到的故障。
