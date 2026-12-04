# 实例诊断

<!-- 已适配 Volcengine Agent Toolkit。 -->

先执行 [执行约定](execution.md) 的 CLI 和账号检查。按用户意图选择操作，权限为对应的 `na:<Action>`。以下命令均使用本 skill 的调用标记。

## 创建诊断

1. 必须有资源实例 ID。只有 ID 时，按下表识别可由前缀确定的类型；已知类型和真实地域时直接执行创建。
2. 类型或真实地域缺失时，使用资源中心按精确 ID 查询，优先自动补齐。资源中心调用地域沿用本场景的默认值 `cn-beijing`。按 `Result.NextToken` 将游标填入下一页请求的 `NextToken`，直到游标为空。对照精确 ID，按下面的映射转换类型，核对地域。查询失败、无匹配、存在多个候选或仍有缺失时，只补问未确认的字段。资源类型或真实地域缺失时停止创建。
3. 用已核实的资源真实地域作为 `--ResourceRegion` 和本次 `--region`，按 [操作确认规则](execution.md#操作确认与结果) 发起诊断。保留 `Result.DiagnosisInstanceId`，随后用相同调用地域查看详情。若为 `Running`，按需继续查详情至终态或等待预算耗尽，再返回已有状态和诊断 ID。遇到近期重复诊断限制时查现有记录。

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  ve resourcecenter SearchResources --region cn-beijing --output json \
  --body '{"Filter":[{"Key":"ResourceID","MatchType":"Equals","Values":["<InstanceId>"]}]}'

VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  ve na CreateDiagnosisInstance --region "<ResourceRegion>" --output json \
  --ResourceInstanceId "<InstanceId>" --ResourceType "<ResourceType>" --ResourceRegion "<ResourceRegion>"
```

| 实例 ID 前缀 | 资源中心类型 | 诊断 `ResourceType` |
| --- | --- | --- |
| `eip-` | `eip` | `EIP` |
| `ngw-` | `ngw` | `NAT` |
| `clb-` | `clb` | `CLB` |
| `vgw-` | `vpngateway` | `VPN` |
| `tr-` | `transitrouter`、`transitrouterroutetable`、`transitrouterbandwidthpackage` | `TR` |
| `ep-` | `endpoint`、`endpointservice`、`gatewayendpoint` | `PL` |
| `dcc-`、`dcg-` | `connection`、`directconnectgateway` | `DC` |
| `cen-` | `cen`、`cenbandwidthpackage` | `CEN` |
| `plb-` | `nlb` | `PLB` |
| 通过资源信息确认是 TR 类型 IPsec 连接 | `vpnconnection` | `TRIPsec` |

- 前缀用于初步选类型。如果资源中心返回的产品和前缀指向不同对象，先核对目标。资源中心的通用 `instance` 类型可能指多个产品。对 `i-` 云服务器且已知访问目的端的请求，按 [路径分析](path-analysis.md) 处理。
- `CEN`、`PLB`、`TRIPsec` 的可用性以账号和地域实际 API 回执为准。`InvalidDiagResourceType.NotSupported` 表示目标类型不受支持，停止创建并说明结果。`PL` 是实例诊断对私网连接的 API 值。

## 详情、列表与历史状态

已知原请求的调用地域时使用该地域。否则用用户指定或已确认的环境地域，报告找不到时先核对地域与账号。

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  ve na DescribeDiagnosisInstanceDetail --region "<Region>" --output json \
  --DiagnosisInstanceId "<DiagnosisInstanceId>"

VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  ve na DescribeDiagnosisInstances --region "<Region>" --output json \
  [--ResourceInstanceId "<InstanceId>"] [--ResourceType "<ResourceType>"] \
  [--PageNumber "<PageNumber>"] [--PageSize "<PageSize>"]

VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  ve na DescribeHistoryDiagnosis --region "<Region>" --output json \
  --ResourceInstanceId "<InstanceId>"
```

方括号为可选参数，执行时去掉方括号。缺少详情或历史状态所需 ID 时，只补问相应的 ID。

- 详情从 `DiagnosisInstanceStatus`、`DiagnosisCategoryItems[].DiagnosisItems[]` 提取状态、异常项、`AbnormalResult` 和 `Recommendation`。
- 列表默认用服务端分页。用户要求更多记录时按 `PageNumber` 递增，保留同一组过滤条件和 `PageSize`，达到要求条数、`TotalCount` 或遇到空页即停止。按 `DiagnosisInstances` 汇总范围、时间、状态和诊断 ID。
- 历史状态直接读取 `HistoryDiagnosis` 数组，返回创建时间、诊断 ID 和状态，无分页入参。

参考 [创建实例诊断](https://docs.volcengine.com/docs/NetworkAdvisor/CreateDiagnosisInstance-Creatinganinstancediagnosis?lang=zh)、[实例诊断列表](https://docs.volcengine.com/docs/network-advisor/describe-diagnosis-instances-getting-a-diagnosis-instance-list?lang=zh)。
