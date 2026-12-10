# 资源类型识别与确认指南

<!-- 已适配 Volcengine Agent Toolkit。 -->

本文件用于用户输入不完整或叫法不明确时，帮助识别路径分析资源类型，并说明如何用资源中心 `SearchResources` 做只读查询补齐字段。

## 1. 适用范围与入口判断

只有以下情况才需要读取本文件：

- 用户输入的资源类型不在 NA API 枚举内。
- 用户只给资源名、展示名、IP 或不完整 ID。
- 存在多个候选资源，需要列出候选并请用户确认。
- 不确定 `SourceId`、`TargetId` 应填资源 ID 还是 IPv4。
- 需要发现资源真实 region、IP 或资源名称。

如果用户已明确提供 `SourceType`、`SourceId`、`TargetType`、`TargetId`、协议、端口以及资源类型要求的 `SourceIP` / `TargetIP`，可以直接运行 `normalize` 做本地校验，不必读取本文件。

## 2. 资源类型归一化

资源类型按三层模型理解：

1. 用户/产品侧名字：例如 EIP、公网 IP、Public IP、传统负载均衡、SLB。
2. Skill 内部标准对象：例如 `PublicIP`、`CLB`、`ECS`、`PrivateIP`。
3. NA API 入参：最终必须映射成 `CreatePathAnalysis` 支持的入参。`SourceType` 仅支持 `ECS`、`PublicIP`、`DCG`、`TRIPSec`、`VGW`；`TargetType` 仅支持 `ECS`、`CLB`、`PublicIP`、`DCG`、`TRIPSec`、`VGW`、`PrivateIP`；`Protocol` 仅支持 `TCP`、`UDP`、`ICMP`。`SourceId`、`TargetId`、`SourceIP`、`TargetIP` 的填写规则见第 3 节主表。

资源中心类型只用于 `SearchResources` 查询过滤和候选筛选，不是 `CreatePathAnalysis` 入参。`SearchResources` 的 `ResourceType` 过滤值格式为 `$Service:$ResourceType`，例如 `ecs:instance`；不能拆成 `Service=ecs` 和 `ResourceType=instance` 两个过滤条件。资源中心类型映射按静态表维护。

常见叫法、NA API 类型和资源中心类型映射：

| 用户常见叫法 | 内部标准对象 | NA API 类型 | 资源中心 Service | 资源中心 ResourceType | `SearchResources` 的 `ResourceType` 过滤值 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| 云服务器、ECS、实例 | `ECS` | `ECS` | `ecs` | `instance` | `ecs:instance` | 源端和目的端均支持 |
| EIP、公网 IP、Public IP、Elastic IP | `PublicIP` | `PublicIP` | `vpc` | `eip` | `vpc:eip` | 路径分析的 `SourceId` / `TargetId` 使用公网 IPv4，不使用 EIP ID |
| 传统负载均衡、负载均衡、SLB、CLB | `CLB` | `CLB`，仅目的端支持 | `clb` | `clb` | `clb:clb` | 不要把 `SLB` 作为 NA API 类型 |
| 私网 IP、内网 IP、Private IP | `PrivateIP` | `PrivateIP`，仅目的端支持 | 不适用 | 不适用 | 不适用 | 本地校验即可，不调用资源中心 |
| 专线网关、Direct Connect Gateway | `DCG` | `DCG` | `directconnect` | `directconnectgateway` | `directconnect:directconnectgateway` | 云下或对端私网 IPv4 仍需用户提供或确认 |
| TR IPsec、TR 类型 IPsec 连接、IPsec | `TRIPSec` | `TRIPSec` | `vpn` | `vpnconnection` | `vpn:vpnconnection` | 使用 TR 类型 IPsec 的 ID；云下或对端私网 IPv4 仍需用户提供或确认 |
| VPN 网关、VGW | `VGW` | `VGW` | `vpn` | `vpngateway` | `vpn:vpngateway` | 云下或对端私网 IPv4 仍需用户提供或确认 |

常见错误示例：

- 不要把 `EIP`、`internetIp`、`public_ip` 直接传给 `SourceType` 或 `TargetType`。
- 不要把 `SLB` 传给 `TargetType`；火山 NA API 应使用 `CLB`。
- 不要把 `PrivateIP` 作为源资源类型；当前官方 OpenAPI 只在目的资源中列出 `PrivateIP`。
- 不能仅凭 IP 是公网或私网就自动认定资源类型。

## 3. 路径分析字段规则

`SourceId` 和 `TargetId` 是和资源类型对应的资源标识，不是用户原始叫法。不确定 `SourceId` 或 `TargetId` 应填什么时，先运行 `resolve` 或请用户确认，不要猜。

| 标准资源类型 | 源端是否支持 | 目的端是否支持 | NA API 类型 | `SourceId` / `TargetId` 填写规则 | `SourceIP` / `TargetIP` 填写规则 | 常见缺失或查询场景 |
| --- | --- | --- | --- | --- | --- | --- |
| `ECS` | 是 | 是 | `ECS` | 使用 ECS 实例 ID | 只有 1 张主网卡且只有 1 个私网 IPv4 时，默认使用该私网 IPv4；有多张网卡或辅助私网 IP 时，必须请用户确认使用的私网 IP | 只给名称、展示名、IP，或缺实例 ID / 私网 IPv4 |
| `PublicIP` | 是 | 是 | `PublicIP` | 使用已确认的公网 IPv4；用户只给 EIP ID 或资源名称时，先查询并确认对应公网 IPv4 后再填入 | 不传 `SourceIP` / `TargetIP` | 只给 EIP ID、名称，或不确定公网 IPv4 |
| `CLB` | 否 | 是 | `CLB` | `TargetId` 使用 CLB 实例 ID | 不传 `TargetIP` | 只给 CLB 名称、VIP、公网 IP，或缺 CLB 实例 ID |
| `PrivateIP` | 否 | 是 | `PrivateIP` | `TargetId` 使用私网 IPv4 | 不传 `TargetIP` | 缺 IPv4 时请用户补充 |
| `DCG` | 是 | 是 | `DCG` | 使用专线网关 ID | 使用用户确认的云下或对端私网 IPv4 | 缺资源 ID 或名称不明确时可查询；缺云下/对端私网 IPv4 时请用户提供或确认 |
| `TRIPSec` | 是 | 是 | `TRIPSec` | 使用 TR 类型 IPsec 的 ID | 使用用户确认的云下或对端私网 IPv4 | 缺资源 ID 或名称不明确时可查询；缺云下/对端私网 IPv4 时请用户提供或确认 |
| `VGW` | 是 | 是 | `VGW` | 使用 VPN 网关 ID | 使用用户确认的云下或对端私网 IPv4 | 缺资源 ID 或名称不明确时可查询；缺云下/对端私网 IPv4 时请用户提供或确认 |

## 4. 缺字段处理流程

当路径分析必需的资源字段仍缺少时，先按 [路径分析执行指引](path-analysis.md#补齐路径输入)运行 `prompt missing-input`，让脚本生成固定提示语。不要手写缺参提示。

`prompt missing-input` 的资源类型传参规则：

- 已确认资源类型：仅当用户明确说明、资源 ID 前缀能够明确判断，或 `resolve` 查询结果已经确认时，才把对应 `--source-type` / `--target-type` 与 `--source-type-confirmed` / `--target-type-confirmed` 一起传给脚本。
- 已确认字段：如果某一侧资源 ID、IP 或协议已经由用户提供或只读查询确认，同时传入对应 `--source-id`、`--source-ip`、`--target-id`、`--target-ip`、`--protocol` 或 `--target-port`，让脚本标记为已确认，不要让用户重复提供。
- 未确认资源类型：仅凭 IP 地址形态不能确认资源类型；两个私网 IP 场景不得传 `PublicIP`。某一侧资源类型不能完全确认时，省略该侧类型，让脚本展示该侧所有可选资源类型。
- 展示脚本输出：脚本返回 `assistant_response` 或 `user_prompt` 时直接展示；完整入参提示用于说明最终路径分析入参需要哪些字段，只读查询提示用于说明自动补齐资源字段需要哪些查询条件。

执行规则：

- 信息已完整：用户补充的信息已经足够组成完整路径分析入参时，进入 `normalize`，不运行 `resolve`。资源类型已明确时，只收集该类型需要的 ID/IP 字段；资源类型不明确时，展示该侧支持的所有资源类型及所需信息。
- 可查询补齐：最终路径分析入参仍不完整，但已知资源 ID、IP 或名称且定位条件足够时，进入 `resolve`，并说明将根据已有信息只读查询缺失字段。查询规则和结果处理见第 5 节。
- 信息仍不足：最终路径分析入参不完整，且只读查询条件也不足时，继续展示脚本提示，让用户补充完整路径分析入参，或补充只读查询所需信息。

特殊场景：两个私网 IP 询问“通吗”时，两个 IP 不能直接作为源/目的完整入参，也不能仅凭 IP 判断资源类型；必须继续展示脚本提示，让用户补充资源类型、资源所在 region 或完整路径分析入参。

## 5. 资源查询与 resolve 规则

当最终路径分析入参不完整，但只读查询条件已具备，或用户明确要求查询、校验、补齐资源字段时，使用 `resolve` 只读查询资源候选。`resolve` 只使用资源中心 `SearchResources`，不会调用单产品查询接口，也不会修改云资源。

### 5.1 资源真实 region

`source_region` / `target_region` 是源资源和目的资源的真实地域，只在资源查询、资源校验、候选过滤和结果说明中使用，不是 `CreatePathAnalysis` 入参。

- 如果路径分析 API 必需入参已经齐全，不要为了发起 `analyze` 单独收集资源真实 region。
- 需要 `resolve` 查询资源时，能确认资源真实 region 就作为 `--resource-region` 传入；不能确认时，可以先用已知 ID/IP/名称查询，返回多候选后再请用户确认。
- `--resource-region` 可以使用官方 RegionID，也可以使用脚本支持的中文地域名或别名；遇到歧义简称或未识别输入时，按脚本错误提示请用户确认官方 RegionID。
- 资源真实 region 不能自动等同于 NA API 调用 region，也不能自动改变 `api_call_region`。

### 5.2 SearchResources 查询规则

NA 资源类型到资源中心类型的映射见第 2 节。NA 的 `ECS`、`CLB`、`PublicIP` 等是路径分析资源类型，不能直接传给 `SearchResources` 的 `ResourceType` 过滤器。脚本会按第 2 节映射表转换为 `ecs:instance`、`vpc:eip`、`clb:clb` 这类资源中心过滤值；`PrivateIP` 使用本地规则，不调用资源中心。

`SearchResources` 过滤条件只使用资源中心支持的 Key：`ResourceType`、`Region`、`ResourceID`、`ResourceName`、`ProjectName`、`Tags`、`PrivateIpAddress`、`PublicIpAddress`。不要传 `Service`，也不要传 `VpcId` 作为过滤条件。

官方文档：

- [SearchResources](https://docs.volcengine.com/docs/resource-management/search-resources?lang=zh)

命令骨架见 [补齐路径输入](path-analysis.md#补齐路径输入)。

查询参数：

| 已知信息 | 参数 | 用途 |
| --- | --- | --- |
| 资源类型 | `--resource-type` | 表示 NA 路径分析资源类型；用于源/目的端校验、映射资源中心过滤条件和本地筛选候选 |
| 资源真实 region | `--resource-region` | 限定候选地域，减少多候选 |
| 资源 ID | `--id` | 按资源标识查询 |
| 公网或私网 IPv4 | `--ip` | 按资源中心 IP 字段查询。对 DCG、TRIPSec、VGW，此值是云下或对端 IP，资源按 ID 或名称查询 |
| 资源名称 | `--name` | 按资源名称查询 |
资源中心返回字段可能包括 `ResourceID`、`ResourceName`、`ResourceType`、`Region`、`TypeName`、`Identifier`、`PrivateIpAddress`、`PublicIpAddress`、`Service`、`ProjectName`。实际返回字段以资源中心为准。

如果 `SearchResources` 返回唯一候选但缺少路径分析必需字段，只能请用户补齐缺少字段，不能猜测。

### 5.3 resolve 结果处理

所有 `resolve` 输出都会包含 `query_attempts`，最终回复必须展示查询过程摘要。

- `resolved`：进入 `normalize` 核对最终入参，然后按路径分析的操作确认规则处理。
- `multiple_candidates`：列出候选的 ID、名称、IP、region 等信息，请用户确认一个。
- `needs_user_confirmation`：只询问缺少字段，例如 ECS 私网 IP、云下或对端私网 IP。
- `not_found`：表示查询正常完成但无候选；请用户检查资源 ID/IP/名称、region 或权限。
- `query_error`：表示查询未完成；必须展示错误码和错误信息，不能写成资源不存在。
- `error`：按脚本输出的输入、CLI、权限或 API 错误处理。

候选状态异常时可以提示配置风险。取得分析报告后再判定路径可达性。
