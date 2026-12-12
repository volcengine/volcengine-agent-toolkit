# DNS 与地址解析诊断

## Table of Contents

- [先区分解析错、路径错、服务错](#先区分解析错路径错服务错)
- [客户端侧取证](#客户端侧取证)
- [私网解析记录查询](#私网解析记录查询)
- [按 IP 反查归属](#按-ip-反查归属)
- [定位后的验证](#定位后的验证)

## 先区分解析错、路径错、服务错

"域名连不上"至少三种成因，必须先用一次解析把范围切开：

| 现象 | 判断依据 | 后续方向 |
| --- | --- | --- |
| 解析结果不对 | 域名解析出的 IP 不是服务所在地址 | 查私网解析记录 |
| 解析对但连不上 | 解析 IP 正确，连接超时或被拒 | 转[连接与端口](connectivity.md) |
| 解析对、端口通、业务失败 | TCP 可建连，应用返回错误 | 查应用层 |

第一步永远是：在**客户端**执行解析，拿到实际解析结果，再与"服务真实地址"对比。
不要在服务端或本地宿主解析后代替客户端结论。

## 客户端侧取证

通过[云助手](cloud-assistant.md)在客户端实例内执行，只取当前判断需要的项：

| 项目 | 命令 | 判读 |
| --- | --- | --- |
| 解析结果 | `getent hosts <domain>`、`dig +short <domain>` 或 `nslookup <domain>` | 拿到 A 记录实际 IP 与 TTL；`getent` 走系统 NSS 链路，更贴近应用行为 |
| 使用的 DNS 服务器 | `cat /etc/resolv.conf` | 确认走的是 VPC 默认 DNS 还是自建 DNS |
| 本地覆盖 | `cat /etc/hosts` | hosts 覆盖会掩盖真实解析，必须先排除 |
| 目标连通 | `timeout 5 bash -c "</dev/tcp/<ip>/<port>"` 或 `nc -zv -w 3 <ip> <port>` | 用解析出的 IP 直连，与域名连接结果对比 |
| 同端口直连正确目标 | 对找到的正确实例 IP 做同端口连接 | 证明"服务在别处正常"，是定位错误记录的关键反证 |

`getent hosts` 与 `dig` 结果不一致时，优先信 `getent`——应用实际走的是 NSS 链路。
`/etc/hosts` 有覆盖时先记录，再判断解析记录本身，不要把 hosts 结论当成 DNS 结论。

## 私网解析记录查询

火山私网解析服务名是 `privatezone`，注意不是 `dns`。

| 步骤 | 命令 | 关键字段 |
| --- | --- | --- |
| 列私有域 | `diag_ve privatezone ListPrivateZones --PageNumber 1 --PageSize 100` | `Result.Zones[]` 的 `ZID/ZoneName/ProjectName/RecordCount/Region`；按 `Result.Total` 翻页 |
| 查域详情 | `diag_ve privatezone QueryPrivateZone --ZID "$diag_zid"` | 域属性与关联信息 |
| 查域绑定的 VPC | `diag_ve privatezone ListBindVPC --ZID "$diag_zid"` | 确认客户端 VPC 是否在该域生效范围内 |
| 列解析记录 | `diag_ve privatezone ListRecords --ZID "$diag_zid" --PageNumber 1 --PageSize 100` | `Result.Records[]` 的 `Host/Type/Value/TTL/Enable/Line/RecordID` |
| 按主机名过滤 | `diag_ve privatezone ListRecords --ZID "$diag_zid" --Host "<host>" --PageNumber 1 --PageSize 100` | 精确定位目标记录，避免翻全量 |
| 单条记录 | `diag_ve privatezone QueryRecord --RecordID "$diag_record"` | 单条记录完整属性 |

`ZID` 是整数，不是字符串。`ListRecords` 的 `PageSize` 参数类型是 string，
传数字会被 CLI 接受但要在帮助里确认当前版本行为。

判读要点：

- `Enable=false` 的记录不生效，等价于没有这条记录
- `Line` 不是 `default` 时，只有匹配线路的客户端才拿到该值
- 域未绑定客户端 VPC 时，客户端根本不会走这个私网域
- 记录指向的 IP **不属于 VPC 内任何网卡**时，基本可以判定是记录写错

## 按 IP 反查归属

拿到解析出的 IP 后，必须确认这个 IP 上到底有没有服务：

| 检查 | 命令 | 判读 |
| --- | --- | --- |
| 该 IP 是否被网卡占用 | `diag_ve vpc DescribeNetworkInterfaces --VpcId "$diag_vpc" --PrimaryIpAddresses.1 "$diag_ip" --MaxResults 20` | 返回 0 条说明该地址没有主网卡占用 |
| 该 IP 归属哪个实例 | 上一条返回的 `NetworkInterfaceSets[].Attachment.InstanceId` | 与预期服务实例对比 |
| 子网范围核对 | `diag_ve vpc DescribeSubnets --SubnetIds.1 "$diag_subnet"` | 确认该 IP 是否落在某子网内、是否为保留地址 |
| 找真正的服务实例 | `diag_ve ecs DescribeInstances --InstanceName "<name>"` 或按标签查 | 用服务名标签（如 `service=inventory`）定位正确目标 |

**这一组参数有实测确认的陷阱，必须按下面的写法用**（2026-11-13 在 `cn-beijing` 实测）：

| 写法 | 实测行为 |
| --- | --- |
| `--PrimaryIpAddresses.1 <ip>` | 正确过滤，返回唯一匹配网卡；查不到时返回空数组 |
| `--PrivateIpAddresses.1 <ip>` | **只匹配辅助私网 IP，不匹配主网卡地址**；用主网卡 IP 查会返回 0 条 |
| `--PrivateIpAddress.1 <ip>`（单数） | 参数名不存在，被静默忽略，返回未过滤的 20 条无关网卡 |
| `--InstanceIds.1 <id>` | 实测同样未生效，返回未过滤结果 |

因此：

- 反查主网卡地址必须用 `--PrimaryIpAddresses.N`
- 必须同时传 `--VpcId`，否则可能报 `MissingParameter`
- 返回条数等于默认 `MaxResults`（20）时，基本可判定过滤没生效，必须停下来核对参数名，
  不能拿这批结果当"该 IP 归属"

实例 ID 在返回里有两个位置：`Attachment.InstanceId` 和顶层 `InstanceId`。
实测按 IP 过滤时顶层 `InstanceId` 可能为 `None`，**必须读 `Attachment.InstanceId`**。

地址"空闲"是强证据：私网 IP 未被任何网卡占用，说明该地址上不可能有服务在监听。
但"查到 0 条"只有在过滤参数确认生效时才成立——先用一个已知存在的 IP 验证过滤行为，
再判定目标 IP 为空闲。

## 定位后的验证

找到正确的服务实例后，做两步验证，缺一步结论都不完整：

1. **同端口直连验证**：从客户端对正确实例 IP 的同一端口建连，成功才说明"服务在别处正常"
2. **域名仍失败**：再次用域名连接，确认仍超时/失败，证明问题在解析而非服务

两步都成立时，结论是"解析记录指向错误地址"，而不是"服务故障"或"安全组阻断"。

只查不改时，建议要写清：改哪条记录、改成什么值、TTL 影响多久生效、
是否需要清理客户端缓存。不要建议改 hosts 绕过——那是掩盖问题，不是修复。

## ARP 不能作为可达性证据

在虚拟网络里，**未使用的 IP 也可能返回 ARP 应答**。实测（2026-11-13，`cn-beijing`）：

| 目标 | ARP 状态 | 实际 |
| --- | --- | --- |
| 已使用目标地址 | REACHABLE | 有服务 |
| 未使用对照地址 A | **REACHABLE** | 无任何网卡占用 |
| 未使用对照地址 B | **REACHABLE** | 无任何网卡占用 |

虚拟化网关会对未分配地址做代理 ARP 应答，所以 `ip neigh` 显示 REACHABLE 不代表目标主机存在。
判断地址是否有服务，只能用 TCP/UDP 探测结果或控制面网卡查询，不能用 ARP。

## 解析正确但连接超时，先区分「黑洞」与「拒绝」

| 现象 | 含义 | 判据 |
| --- | --- | --- |
| connection refused（RST） | 目标主机在，但端口没监听 | 说明地址有效、服务未起 |
| timeout（无响应） | 目标地址上没有主机，或策略静默丢弃 | 需进一步区分 |

区分方法：看客户端 `/proc/net/snmp` 的 `ActiveOpens` 与 `RetransSegs`。
若 `ActiveOpens` 增长且 `RetransSegs` 同步增长，说明 SYN 已发出并重传但无任何应答——黑洞。
若很快收到 RST，则 `ActiveOpens` 增长但无重传。

对照组实验：用一个已知空闲的地址做同样探测，若现象完全一致，说明是「目标地址无主机」的通用表现，
而不是该地址有什么特殊策略。
