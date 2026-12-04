# NLB 资源 ID、TLS 安全策略与证书

## 查询 TLS 监听器证书、安全策略并保护私钥

1. **查询监听器绑定关系**：用 `DescribeNLBListenerAttributes`（`clb`，`2020-04-01`，传 `--ListenerId`）获取默认证书的 `CertificateSource` 和 `CertificateId` 或 `PCACertificateId`，以及 TLS 安全策略字段 `SecurityPolicyId` 和 `SecurityPolicyType`。同时可用 `DescribeNLBListenerCertificates` 按 `--ListenerId` 查询关联的服务器证书及默认标记。
2. **按证书来源分别查询证书中心**，核对返回的证书 ID 与监听器绑定值一致：
   - **SSL 证书**：使用 `CertificateGetInstanceList`（服务标识 `certificateservice`，版本 `2024-10-01`），在 POST 请求体（`--body`）的 `InstanceIds` 数组传入目标证书 ID。使用 CLI 的 `--query` 从 `Result.Instances[]` 投影所需字段，如 `InstanceId`、`CommonName`、`San`、`Issuer`、`NotBefore`、`NotAfter` 和 `Status`。
   - **私有 CA 叶证书**：优先使用 `ListLeafInstances`（服务标识 `pca`，版本 `2025-10-01`），以 `InstanceId` 筛选，从 `Result.Result[]` 投影所需字段，如 `InstanceId`、`CommonName`、`IssuedId`、`NotBefore`、`NotAfter` 和 `InstanceStatus`。有效期是秒级时间戳。文档的请求说明与请求示例列出的 HTTP 方法不同，先用当前 `ve` 帮助或 API Explorer 核对方法和参数位置。无法核对时，使用证书中心控制台的元数据视图。
3. **确认 TLS 安全策略类型（自定义 / 系统预置）**：
   - 依据 `DescribeNLBListenerAttributes` 返回的 `SecurityPolicyType`（`custom` 表示自定义安全策略，`system` 表示系统预置安全策略）或 `SecurityPolicyId` 前缀（`secp-` 为自定义，`tls_cipher_policy_` 为系统预置）判断策略类型。
   - 自定义策略调用 `DescribeNLBSecurityPolicies`（传 `--SecurityPolicyIds.1`）核对详情；系统预置策略调用 `DescribeNLBSystemSecurityPolicies`（传 `--SecurityPolicyIds.1`）核对详情。
4. **私钥与敏感信息保护**：查询绑定和有效期时避免调用证书详情、下载或导出接口。`GetLeafInstance` 的 `Certificate` 对象含 `Key` 和 `EncryptKey` 字段，SSL 详情接口（如 `CertificateGetInstance`）也可能含 `PrivateKey`。任何私钥字段、私钥 PEM 和可能包含私钥的归档都不可进入工具输出、对话、调试日志或落盘文件。关闭请求和响应体的调试回显，在输出前按字段白名单投影；调用证书接口出错时，只报告已核实的安全字段（如错误码和请求 ID），避免回显可能包含敏感信息的原始响应体。无法确认响应结构或无法在回显前过滤时，使用证书中心控制台的元数据视图。
5. **监听器不存在或查询无结果时的输出要求**：若 `DescribeNLBListenerAttributes` / `DescribeNLBListeners` 返回 `InvalidListener.NotFound` 或空结果，须如实报告错误码、请求 ID 及核查项（确认监听器 ID、地域、账号，或是否属于 CLB/ALB），不得编造证书或策略数据；同时仍应在回复中简要说明上述标准查询路径（含 SSL 证书与私有 CA 证书的不同查询接口、安全策略类型的确认方法，以及避免调用含私钥接口的安全注意事项），便于用户确认资源后直接复查。

[NLB 监听器详情](https://docs.volcengine.com/docs/LoadBalancer/DescribeNLBListenerAttributes-Viewingthelistenerdetails?lang=zh) · [查询监听器的关联证书](https://docs.volcengine.com/docs/LoadBalancer/DescribeNLBListenerCertificates-QueryingthecertificateinformationforaspecifiedTLSlistener?lang=zh) · [SSL 证书实例列表](https://docs.volcengine.com/docs/certificate-center/certificate-get-instance-list-getting-the-certificate-instance-list?lang=zh) · [私有证书列表](https://docs.volcengine.com/docs/certificate-center/list-leaf-instances-queryingtheprivatecertificatelist?lang=zh) · [私有证书详情](https://docs.volcengine.com/docs/certificate-center/get-leaf-instance-queryingthedetailsofprivatecertificateinstance?lang=zh)

## 按资源 ID 判断类型和归属

先根据前缀选择对应的只读查询，再在资源所在的账号和地域核对返回的精确 ID。NLB 的以下 OpenAPI 使用服务标识 `clb`，版本为 `2020-04-01`。

| ID 示例 | 资源类型 | 查询方式 |
| --- | --- | --- |
| `nlb-<id>` | NLB 实例 | `DescribeNetworkLoadBalancerAttributes` 传 `LoadBalancerId`，核对实例名称和状态。 |
| `lsn-<id>` | 监听器 | `DescribeNLBListeners` 传 `ListenerIds.1`。已知父实例时同时传 `LoadBalancerId`。核对返回的 `ListenerId`、`LoadBalancerId` 和 `ServerGroupId`。 |
| `rsp-<id>` | 后端服务器组 | `DescribeNLBServerGroups` 传 `ServerGroupIds.1`，核对 `ServerGroupId` 和 `RelatedLoadBalancerIds`。服务器组可以尚未绑定实例，也可以关联多个实例。 |
| `secp-<id>` | TLS 自定义安全策略 | `DescribeNLBSecurityPolicies` 传 `SecurityPolicyIds.1`，核对 `SecurityPolicyId`，并通过 `RelatedListenerIds` 查看关联的监听器。 |
| `tls_cipher_policy_<name>` | TLS 系统预置安全策略 | `DescribeNLBSystemSecurityPolicies` 传 `SecurityPolicyIds.1`，核对返回的 `SecurityPolicyId`。 |

`DescribeNLBListenerAttributes` 传 `ListenerId`，用返回的 `SecurityPolicyId` 确认该 TLS 监听器实际绑定的策略。若返回 `SecurityPolicyType`，`custom` 对应自定义策略，`system` 对应系统预置策略。

`lsn-` 和 `rsp-` 可出现在其他负载均衡产品中，须通过 NLB 查询结果确认归属。`sg-` 是安全组 ID，须和实例详情中的托管、非托管安全组字段核对。`cert-` 或 `pca_leaf_` 指向证书中心资源，须和监听器上的证书关联核对。若给出的是后端 ECS、网卡或 IP，按已知服务器组查询 `DescribeNLBServerGroupAttributes` 并核对 `Servers`。只有 VIP 地址时，核对实例详情的 `ZoneMappings` 地址。查询无匹配时先核对账号、地域、权限和 ID 的完整性，再报告能确认的范围。

[查询 NLB 实例详情](https://docs.volcengine.com/docs/load-balancer/describe-network-load-balancer-attributes-viewing-the-details-of-nl-binstances?lang=zh) · [查询 NLB 监听器](https://docs.volcengine.com/docs/LoadBalancer/DescribeNLBListeners-Queryingthequalifiedlisteners?lang=zh) · [查询 NLB 后端服务器组](https://docs.volcengine.com/docs/LoadBalancer/DescribeNLBServerGroups-Queryingthequalifiedservergroups?lang=zh) · [查看服务器组详情](https://docs.volcengine.com/docs/load-balancer/describe-nlb-server-group-attributes-viewing-the-server-group-details?lang=zh)

[查看 TLS 监听器详情](https://docs.volcengine.com/docs/load-balancer/describe-nlb-listener-attributes-viewing-the-listener-details?lang=zh) · [查询自定义安全策略](https://docs.volcengine.com/docs/load-balancer/describe-nlb-security-policies-queryingthequalified-tls-custom-security-policy?lang=zh) · [查询系统预置安全策略](https://docs.volcengine.com/docs/load-balancer/describe-nlb-system-security-policies-queryingthe-tls-system-security-policy?lang=zh)
