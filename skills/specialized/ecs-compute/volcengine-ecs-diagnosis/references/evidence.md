# 证据与核验

## Table of Contents

- [调用约定](#调用约定)
- [Region 定位](#region-定位)
- [实例、事件与 console](#实例事件与-console)
- [按需取证](#按需取证)
- [证据记录](#证据记录)
- [结论准入](#结论准入)

## 调用约定

**云账号身份**：沿用既有凭证与认证上下文。用户指定 profile 时所有调用追加同一
`--profile`；未指定时沿用当前 CLI 的身份解析，不自行选 profile、换账号或扩权。

**调用来源标识**：由 Agent 为每个 `ve` 进程设置，包含帮助、重试、轮询和身份核验。
这些变量仅标记调用来源，不是凭证，不改变云账号、权限或授权范围，也不要求用户配置。
“设置调用来源”就是把下列三个值放入对应 `ve` 进程的环境；可以写在命令前，
也可以在包含该命令的同一 shell 中先 `export`，不是额外的 CLI 参数。

| 环境变量 | 取值 |
| --- | --- |
| VE_CALLER_TYPE | 固定为 ai_agent |
| VE_CALLER_NAME | 已确认的实际宿主标识；宿主已有效注入时复用 |
| VE_SKILL_NAME | 从当前负责该流程的 Skill frontmatter 的 name 取得；引用工具参考不改变流程归属 |

不要为了取得身份或 Region 扫描进程环境：禁止运行 `env`、`printenv`、`set`、`export -p`
或按 `AK/SK/TOKEN/VOLC` 关键词检索环境，也不要读取 CLI 配置文件。
首次调用前确认宿主，将确认值保存为 `caller_name`：

- 已有有效的 `VE_CALLER_NAME` 时复用，不覆盖为模型名称或自造名称。
- 否则先用会话提供的运行平台信息；仍不明确时，只定向检查
  `VE_CALLER_NAME` 或运行平台明确提供的宿主元数据，不猜平台专用变量或名称映射。
  只保留识别结果，不输出完整环境或路径，不使用固定默认值。
- CLI 自动识别依赖运行环境，通用 Agent 归因不能替代实际宿主确认。
  标识缺失或冲突时不猜值，记录归因缺口，继续分析已有证据，确认后再发起 `ve` 调用。

确认结果在同一任务内复用；新 Shell 显式传入已确认的 `caller_name` 并重新初始化，
不依赖变量残留，也不重复扫描。这些值不等于云账号身份或认证结果。

1. **认证与身份**：正常路径直接执行首个定向只读查询；成功即证明当前 `ve` 认证可用于
   该查询。仅在用户指定账号/profile、资源查询为空需排查账号范围、存在身份歧义，
   或结论确实依赖资源归属时，才执行 `ve sts GetCallerIdentity --output json`。
   该接口只确认账号上下文，不读取或返回 AK/SK、STS Token；完整响应通常不写入诊断产物，
   也不在报告展示账号或用户身份。
2. **版本检查**：仅在 `ve` 不可用、参数/Action 契约异常或出现版本兼容线索时，
   使用同一组调用来源执行一次 `ve version`；正常路径不把版本查询作为业务取证前置。
3. **Safety Policy 判定**：仅在即将创建云助手远程任务或执行其他需要策略判定的能力前，
   使用同一组调用来源执行一次 `ve configure safety-policy show`。该命令是 CLI 管理命令，
   必须直接调用，不能经过自动追加 `--output json` 或 Region 的 `diag_global_ve`，
   也不能手工追加 API 参数；普通控制面只读查询不以此为前置。

不先运行 `ve configure list` 枚举或自行选择 profile。认证失效时按当前运行环境提供的
登录流程处理，先读取对应登录说明并使用其登录辅助脚本；不要自行试探 `ve login`
或猜 STS 命令。

如果宿主沙箱阻止 `ve` 读取其既有认证配置，优先请求宿主授予该配置路径的会话级只读权限；
这不是要求用户提供云凭证。配置由 `ve` 自行读取，Agent 不直接读取、复制或转存配置内容，
也不索取 AK/SK。宿主只提供进程级 sandbox bypass 时，可以针对预先展示的明确只读
`ve` 命令或批次请求用户或宿主显式批准；该能力会放开整条进程，不得表述为“仅开放配置
文件”或“最小文件权限”，不得自行批准、扩大命令范围或复用于写操作、RunCommand 及其轮询。
宿主只能逐次授权时，尽量合并真实依赖允许的只读查询。

下文 `diag_caller_env` 保存本次已取得的调用来源；`diag_region/diag_instance`
来自已确认任务上下文。负责流程变化时重新初始化；每个工具 shell 使用前设置，
不依赖前一个 shell 的变量，不将示例值用于调用。
当前 shell 可定义此函数，后续表格的 `diag_ve` 均指它：

```bash
diag_skill="volcengine-ecs-diagnosis"
diag_caller_env=(
  VE_CALLER_TYPE=ai_agent
  VE_CALLER_NAME="${caller_name:?确认实际宿主后再调用}"
  VE_SKILL_NAME="$diag_skill"
)
export "${diag_caller_env[@]}"

diag_global_ve() {
  local flags=(--output json)
  if [[ -n "${diag_profile:-}" ]]; then
    flags+=(--profile "$diag_profile")
  fi
  (
    unset VE_CALLER_TYPE VE_CALLER_NAME VE_SKILL_NAME
    export "${diag_caller_env[@]}"
    ve "$@" "${flags[@]}"
  )
}

diag_ve() {
  diag_global_ve "$@" --region "${diag_region:?}"
}
```

直接使用运行时已知可写的临时目录，不先尝试工作区根目录或 `/artifacts`：

```bash
diag_tmp_root="${TMPDIR:-/tmp}"
diag_dir="$(mktemp -d "${diag_tmp_root%/}/volcengine-ecs-diagnosis.XXXXXX")"
```

所有请求、响应和错误文件都使用 `"$diag_dir/..."`；不要进入产物目录后继续拼接原相对
`diag_dir`，也不要因本地路径错误重发已经成功或结果未知的云请求。

跨 Shell 时直接复用首次创建并记录的绝对目录，例如：

```bash
diag_dir="${KNOWN_ABSOLUTE_DIAG_DIR:?}"
test -d "$diag_dir"
test -s "$diag_dir/region-search.json"
python3 - "$diag_dir/region-search.json" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
if not path.is_absolute() or not path.is_file():
    raise SystemExit(f"missing evidence file: {path}")
data = json.loads(path.read_text(encoding="utf-8"))
PY
```

不要使用 `/tmp/voe_dir.txt`、`/tmp/latest_diag_dir` 或其他临时文件间接传递目录；
读取失败不能把空变量拼成 `/region-search.json` 继续执行。

通过宿主执行工具为每次调用设置 30 秒超时，超时查询按入口规则有限重试；
RunCommand 超时不得直接重发。检查进程退出码、`ResponseMetadata.Error`，
再读 `Result`；缺字段是缺口，不补零值。`ResponseMetadata.RequestId` 留作追溯。

## Region 定位

实例 ID 字符串本身不能解析 Region，但资源中心可以按当前账号中的精确资源 ID 搜索。
已有可信 Region 时直接复用；仅有实例 ID 时，先在本次工作区产物目录执行：

```bash
diag_global_ve resourcecenter SearchResources \
  --Filter.1.Key ResourceID \
  --Filter.1.MatchType Equals \
  --Filter.1.Values.1 "${diag_instance:?}" \
  --MaxResults 100 > "$diag_dir/region-search.json"
```

检查完整响应的 API 错误和 `Result.NextToken`；有下一页时保留相同过滤条件继续查询。
仅接受 `Service=ecs`、`ResourceType=instance`、`ResourceID` 与目标精确相等且
`Region` 非空的记录。结果只有一个唯一 Region 时，将它作为候选 Region，
随后用该 Region 的 `DescribeInstances` 核对目标；不要使用 `ResponseMetadata.Region`
代替资源记录的 `Resources[].Region`。

资源中心只搜索当前身份可见的当前账号资源。接口未开通、权限不足、空结果、
多个 Region/账号候选或字段不完整时，一次补问 Region；不回退到 CLI 默认 Region，
也不枚举所有地域或账号。若用户明确给出的 Region 查询为空，可用同一精确搜索识别
Region 不一致，但在目标身份不明确时不要擅自换账号。

## 实例、事件与 console

| 证据与命令 | 参数来源及返回路径 | 判读 |
| --- | --- | --- |
| `diag_ve ecs DescribeInstances --InstanceIds.1 "$diag_instance" --MaxResults 20` | `Result.Instances` 按 InstanceId 匹配；`Status/OsType/OsName/InstanceTypeId/Cpus/MemorySize/ZoneId/CreatedAt/UpdatedAt/InstanceChargeType/ExpiredAt/StoppedMode/DeletionProtection`，内存 MiB；`Result.NextToken` | 状态和配置不等于 Guest 健康；不存在先核对已知身份/region |
| `diag_ve ecs DescribeSystemEvents --ResourceIds.1 "$diag_instance" --CreatedAtStart "$diag_event_start" --CreatedAtEnd "$diag_event_end" --MaxResults 20` | `Result.SystemEvents` 中 `Id/ResourceId/Type/Status/ImpactLevel/CreatedAt/UpdatedAt/OperatedStartAt/OperatedEndAt/ExtraInfo`；`Result.NextToken` | 时间用 RFC3339；OperatedStartAt/EndAt 是运维时间窗口，不是实际故障起止 |
| `diag_ve ecs GetConsoleOutput --InstanceId "$diag_instance"` | `Result.InstanceId/LastUpdateAt/Output`；Output 为 Base64；无分页 | 仅符合下文适用条件时调用；最近启动/重启/关机输出，不是完整运行日志 |

实例关联字段：`NetworkInterfaces[].NetworkInterfaceId/SecurityGroupIds/SubnetId/PrimaryIpAddress`、
`Volumes[].VolumeId`、`EipAddress.AllocationId/IpAddress`。
`Placement.DedicatedHostId` 仅是专有宿主机信息，不能当普通实例物理 host。
Region 由已有可信上下文或资源中心精确查询取得，再与实例响应交叉核对；
不从不透明 ID 字符串猜测，也不使用 CLI 默认 Region 冒充实例归属。

`InstanceChargeType` 只描述计费方式，不描述欠费状态。`ExpiredAt` 的公开契约仅对
`PrePaid` 有效，不能解释 `PostPaid` 响应中的 `2200` 等哨兵值。
`StoppedMode` 只描述停止后的资源与计费行为；`DeletionProtection` 只描述删除保护开关。
两者都不能单独判定实例健康或异常。

### 关联资源控制面状态

无特殊说明健康检查从目标实例响应提取关联 ID，只查询这些资源，不枚举账号内其他云盘、
安全组或 EIP。网络基线直接复用 `DescribeInstances` 返回的 `NetworkInterfaces[]`：
要求唯一主网卡 `Type=primary`，并确认 `VpcId/SubnetId` 非空及 `SecurityGroupIds`
至少一个，不额外调用网卡查询。对主网卡实际关联的每个安全组分别执行：

```bash
diag_ve vpc DescribeSecurityGroupAttributes \
  --SecurityGroupId "$diag_sg" \
  > "$diag_dir/security-group-${diag_sg_index}.json"
```

`diag_sg_index` 从 1 连续编号，`diag_sg` 必须来自主网卡关联；核对响应中的
`SecurityGroupId/Status/Type/ServiceManaged` 和 `Permissions[]`。规则摘要按
`Direction/Policy/Priority/Protocol/PortStart/PortEnd/CidrIp/SourceGroupId/
PrefixListCidrs` 解释，但在没有来源、协议、端口和预期服务时只报告规则已取得，
不将开放、拒绝或无入站规则单独判为实例异常，也不扫描其他安全组。

多个云盘在一次请求中按 `VolumeIds.1`、`VolumeIds.2` 继续编号：

```bash
diag_ve storageebs DescribeVolumes \
  --VolumeIds.1 "$diag_volume" --PageNumber 1 --PageSize 100 \
  > "$diag_dir/volumes.json"
```

核对 `Result.Volumes[]` 的 `VolumeId/InstanceId/Status/Size/Kind/VolumeType/ErrorDetail`，
并按 `Result.TotalCount` 完成页码分页。每个实例关联盘都必须在结果中唯一匹配；
缺失、重复、绑定实例不一致或异常状态均作为存储方向线索。`attached` 只说明控制面挂载，
不能证明 Guest 已识别设备、IO 正常或文件系统可用。

实例响应包含非空 `EipAddress.AllocationId` 时执行：

```bash
diag_ve vpc DescribeEipAddresses \
  --AllocationIds.1 "$diag_eip" --MaxResults 20 \
  > "$diag_dir/eip.json"
```

核对 `Result.EipAddresses[]` 的 `AllocationId/InstanceId/InstanceType/Status/
BusinessStatus/LockReason`，并按 `Result.NextToken` 分页。目标缺失、绑定对象不一致、
锁定或状态不符合当前使用预期时进入公网入口方向。无 EIP 时跳过该调用并记录“未绑定
直接 EIP”，不能把它单独判为异常；`Attached/Normal` 也不证明安全组、路由、端口或
应用可达。

目标实例有直接 EIP 时，从当前执行宿主对该 EIP 做一次有界 ICMP 探测：

```bash
python3 "${diag_skill_dir:?}/scripts/probe_network.py" \
  --target "$diag_eip_ip" \
  --count 2 \
  --timeout 6 \
  > "$diag_dir/network-probe.json"
```

`diag_eip_ip` 只来自已核对的目标实例 EIP，不能替换成其他地址。探测脚本不在输出中回显
目标 IP；脚本使用 Linux/macOS 的标准 `ping` 参数，适用性按实际执行宿主判断，
不根据目标 Guest OS 选择。Windows 或其他宿主返回 `unsupported_platform`；工具缺失返回
`tool_unavailable`，均为未覆盖，不是目标不可达。此适配仅针对 Python 网络探测脚本；
本页 Bash 调用示例仍需 Bash 环境。
其结果只代表当前执行宿主到该 EIP 的 ICMP 响应。无响应可能由 ICMP 策略、
安全组、路由、宿主网络或目标状态造成，不能直接判定 ECS 网络异常；收到响应也不证明
TCP/UDP、业务端口或用户实际来源可达。无直接 EIP 时不探测私网地址，记录
`no_direct_eip`；已有明确来源和服务端口的连接问题改按[连接与端口](connectivity.md)取证。

实例为 `RUNNING` 时固定查询云助手通道状态，但不因此提交远程任务：

```bash
diag_ve ecs DescribeCloudAssistantStatus \
  --InstanceIds.1 "$diag_instance" \
  --PageNumber 1 \
  --PageSize 100 \
  > "$diag_dir/cloud-assistant.json"
```

按目标 `InstanceId` 唯一匹配并核对 `Status/LastHeartbeatTime`，根据
`TotalCount/PageNumber/PageSize` 处理分页。`Running` 只说明通道当前可用；
其他状态说明通道不可用于当前 Guest 取证，不等于实例或业务异常，也不触发自动安装、
升级、重启或 RunCommand。

事件查询默认创建窗口只有最近 24 小时。本流程显式将 `diag_event_end` 设为查询时刻，
并使用 `scripts/build_event_window.py` 将 `diag_event_start` 计算为结束时间前恰好 7 天，
输出中的 `start_iso/end_iso` 是事件查询的首选字段，`start/end` 仅为兼容旧调用方保留；
以纳入提前通知和事后记录；这是初筛预算。实际请求前校验两者差值为 604800 秒。
调用脚本时必须同时传入 `--end "$diag_event_end_iso"` 和
`--output "$diag_dir/event-window.json"`；脚本失败或输出文件为空时只阻断事件查询，
不得继续解析空文件或使用无效窗口发起 `DescribeSystemEvents`。读取错误并修正参数后，
仅对该窗口步骤重试一次；仍失败时保留错误和事件证据缺口，继续其他独立取证。
如用户明确提供更早的历史窗口，才按用户窗口另行执行专项查询，不修改默认 7 天窗口。
分别记录事件创建时间、运维窗口和由用户观测、
指标/日志取得的实际异常时间。运维窗口与故障窗口交集仅用于选取候选事件，
不代表维护已执行或引起故障；结合 Type、Status 和独立证据核验。
Scheduled/Inquiring 等不能当成已执行，Canceled/Rejected 不能当成已完成维护；
即使 Succeeded 也不能由该窗口直接确定业务影响起止。
实际影响时间未知时明确缺口，不用 OperatedStartAt/EndAt 补造。
不把返回的所有事件当根因；
即使分页完成也只能说明所选创建窗口查全，不能排除更早创建的事件或内部平台事件。

不要用 `ecs DescribeTasks` 查询实例启停、重启或变配任务。当前契约的任务类型只覆盖
镜像导入/导出/创建/复制等异步任务；实例生命周期内部 workflow、操作者和完整 RequestId
链路不属于本公开入口。公开系统事件不足以回答时，形成控制面/审计升级材料。

### 生命周期操作审计

当前身份有操作审计只读权限且事件仍在留存范围内时，可在明确时间窗口查询 CloudTrail：

```bash
diag_ve cloudtrail LookupEvents \
  --StartTime "$diag_start_epoch" --EndTime "$diag_end_epoch" \
  --MaxResults 50
```

`StartTime/EndTime` 为 Unix 秒。按 `Result.NextToken` 分页后，在
`Result.Trails[]` 中结合 `EventName/EventTime/RequestID/Region/ErrorCode/
RelatedResources[].ResourceID` 和 `EventDetail` 匹配目标实例及相关生命周期 Action。
必要时查看 `UserName/SourceIPAddress` 辅助识别调用来源，但：

- 目标实例 ID 必须来自结构化关联资源或经脱敏解析的事件详情，不能仅按字符串近似匹配；
- `AccessKeyID`、事件详情中的请求参数和身份信息只保留诊断所需摘要，报告前脱敏；
- 审计空结果可能由权限、留存、过滤范围或非 API 操作造成，不能证明无人操作；
- CloudTrail 能补充公开调用事实，但不能替代内部控制面、执行组件、锁或内部任务状态。

如果权限不足或审计不可用，继续使用实例状态和 ECS 系统事件完成可见部分，
将具体操作者、内部任务卡点和代码级失败原因列为后续核查建议，而不是停止全部诊断。

Token 分页：保留全部原过滤条件，将返回的 `Result.NextToken` 传入 `--NextToken`，
直到为空；重复 token/下一页失败标记部分结果。
页码分页：从 1 起递增 `--PageNumber`，根据 `TotalCount` 和实际条数结束；
达到总数前空页、重复页或目标缺失均为缺口，不盲取数组第一项。

### console 适用条件

先从实例信息确认 OS、规格类型和状态：`GetConsoleOutput` 不支持 Windows、
弹性裸金属型实例，且仅支持运行中实例。条件不满足时跳过该接口，记录“接口不适用”，
按授权和通道读取对应 Guest/Windows 事件日志或用户已有材料；不为取日志启动或重启实例。
规格类型无法确认时先补齐元数据，不能仅凭规格名称猜测支持。

接口返回最近 64KB 系统命令行输出，可能不足以覆盖故障前日志。
官方建议两次请求间隔约10秒，本流程重试/续查至少间隔10秒，
不套用主入口通用的2秒、5秒退避；在截止时间内最多重试两次。
不支持的 OS/规格/状态错误不重试，不误报成认证错误或健康。

适用且成功取得的 console 响应保存为本次 `console.json` 后，可在产物目录严格解码：

```python
import base64
import json
from pathlib import Path

data = json.loads(Path("console.json").read_text())
result = data["Result"]
raw = base64.b64decode(result["Output"], validate=True)
Path("console.log").write_bytes(raw)
```

先确认响应成功、目标与 LastUpdateAt，再读日志。解码失败报告格式缺口；
日志为空或过旧不能写成“系统无异常”。

## 按需取证

- CPU/内存历史与采集连续性：读[监控查询](metrics.md)，含明确的维度和时间单位。
- Guest 状态/命令/结果：读[云助手执行](cloud-assistant.md)，无需额外 SDK。
- 网络关联与规则：读[连接与端口](connectivity.md)的云侧命令表。
- 云盘状态/容量、目标 SKU 当前可售：读[扩容](resize.md)的命令表。
- 日志按 Linux journal 或 Windows 事件的实际窗口、权限取证；不可得时保留缺口。
  宿主机诊断、内部控制面和存储后端工具不在公开执行路径中。

## 证据记录

为便于把报告结论追溯到具体查询结果，按证据首次使用顺序编号。
编号格式固定为 ASCII 字母 `E` 加正整数：`E1` 表示第一条证据，`E2` 表示第二条，
依此类推。每个编号在本次诊断中唯一；编号只用于引用，不表示严重程度、优先级或检查结果。
内部证据记录至少包含：

| 字段 | 内容 |
| --- | --- |
| 对象 | 实例及关联资源、region |
| 时间 | 查询时间、故障窗口、时区；采样区间或事件时间 |
| 来源 | 用户材料 / 官方查询 / Guest 任务；Action 或探测摘要 |
| 关联 | RequestId、InvocationId 等实际返回值，没有则写未提供 |
| 观察 | 原始值、单位、关键摘要与分项状态 |
| 完整性 | 完整 / 部分 / 不可得，含分页、截断、轮转或权限影响 |
| 位置 | 本次产物目录内的脱敏证据路径 |

主诊断窗口与各证据的查询/采样范围分别记录。无特殊说明异常诊断的主窗口保持最近 30 分钟；
系统事件为捕获提前创建的维护事件可以使用更宽检索范围，但该范围不扩大总体健康结论。
实例、主网卡、云盘和 EIP 的控制面状态属于查询时点快照。最终报告不能把这些不同范围合并写成
“覆盖实例创建以来”或“覆盖整个生命周期”。

保留原返回用于核对，不只留经模型加工的结论。敏感原文不进入共享报告。
API 错误与空结果分开处理；响应字段缺失时先确认 schema，不能当零值。
有工作区时先创建 `artifacts/volcengine-ecs-diagnosis/<run-id>/`。最终报告本身也必须写入该目录
（文件名含 `report` 或 `diagnosis`），不能只存在于对话里；只有原始证据没有报告，
后续无法复核当时的结论与证据对应关系。将
`region-search.json`、`instance.json`、`events.json`、`volumes.json`、
`eip.json`、`security-group-*.json`、`network-probe.json`、
`cloud-assistant.json`、`console.json` 和 `metric-*.json`
等完整原始响应写入该目录后再解析；不把 `head`、折叠终端输出或 `/tmp` 文件当正式证据。

原始 JSON 不打印到模型上下文，不运行 `cat "$diag_dir/"*.json`，也不依赖终端折叠内容。
固定基线完成后，使用当前 Skill 自带的结构化摘要脚本：

```bash
python3 "${diag_skill_dir:?}/scripts/summarize_healthcheck.py" \
  --artifact-dir "$diag_dir" \
  --instance-id "$diag_instance" \
  --region "$diag_region" \
  > "$diag_dir/health-summary.json"
```

`diag_skill_dir` 是当前加载的 `volcengine-ecs-diagnosis` Skill 目录。
脚本检查 API 错误、对象匹配、分页和指标连续性，并输出安全组方向/策略等通用摘要，
仅输出诊断所需字段，不输出 IP、
网卡/VPC/子网/安全组/EIP/云盘 ID；网络探测结果也不回显目标地址。
模型只读取 `health-summary.json`；
摘要失败时保留原始响应并报告对应证据不足，不回退为完整打印原始 JSON。

最终回答默认只保留结论所需的实例 ID、Region/AZ 和脱敏证据摘要。除非用户明确需要且
与结论直接相关，不输出完整账号 ID、IAM 用户名/TRN、EIP/私网 IP、KeyPair、标签值、
源地址、AccessKeyID、完整 RequestId 或本机绝对路径。产物使用相对工作区路径引用。
执行过程中无需逐个向用户展示产物文件。无特殊说明健康检查的最终报告按检查项直接给出
判定和依据，并在表格下统一说明共用边界；不向用户展示 E1/E2 编号或内部“质量/完整性”证据表。
专项诊断按需摘要关键证据。最终只用一行相对目录说明原始产物位置。
沙箱授权方式属于宿主执行细节，成功完成查询且不限制结论时默认不写入最终诊断报告；
只有授权失败、范围受限或因此产生证据缺口时才说明。

## 结论准入

1. 对象一致；批量不能串实例，入口转发不能混淆源端和后端。
2. 时间可比；瞬时快照只能支持当时事实，不能解释未覆盖的历史事件。
3. 单位与含义一致；CPU 累计时间、瞬时使用率和 load 分开。
4. 有足够区分性；日志/指标只相关时输出候选，而非确定根因。
5. 反证与缺口可见；存在冲突时先解释来源和时间，否则保留未知。

根因尚不能确认时仍交付已确认的故障层级、最可能方向、未排除项和下一探测。
不要求为“证据完整”无差别查询所有监控和日志，也不以静态手册代替当前实例事实。
