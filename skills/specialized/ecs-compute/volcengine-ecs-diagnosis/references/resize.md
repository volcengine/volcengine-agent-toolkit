# 扩容与变配失败

## 前置分类

用户只说“扩容”“变大”“没生效”而没有明确对象时，先一次性询问以下类别之一，
并同时请求原始报错、失败时间和 RequestId（如有）：

- 实例规格升配；
- 云盘容量扩容；
- Guest 分区、LVM 或文件系统扩展。

这是本专项的前置门。类别和最小失败信息明确前只允许读取本地 Skill 文档，
不执行 `ve` 版本/安全策略、Region、实例、云盘、CloudTrail 或 Guest 查询，
也不根据“虚机扩容”自行推断为实例规格升配。类别明确后，再按下表选择证据。

| 操作 | 优先证据 | 必须区分 |
| --- | --- | --- |
| 新建 ECS / 规格升配 | 原 Action、错误码、RequestId、时间、实例状态、目标规格、region/AZ | 配额、库存、资格、兼容、请求格式和控制面失败 |
| 云盘扩容 | 云盘 ID、目标容量、原请求结果、当前容量/状态、关联实例 | 云盘控制面受理、实际容量变化、Guest 识别 |
| 分区/文件系统扩展 | Guest 块设备、分区/LVM、文件系统、挂载点和报错 | 每一层容量与用户实际观察的路径 |
| AS 未扩容 | 伸缩组、活动、期望/实际行为 | 主入口转 AS；有 ECS 创建错误才继续 ECS 下游诊断 |

## 定向查询

按[调用约定](evidence.md)使用 `diag_ve`。只有相应失败线索存在时才追加查询：

| 命令 | 参数来源 | 返回判据 |
| --- | --- | --- |
| `diag_ve storageebs DescribeVolumes --VolumeIds.1 "$diag_volume" --PageNumber 1 --PageSize 100` | 实例 Volumes[].VolumeId 或已确认目标盘；查询挂载盘集合可改用 `--InstanceId "$diag_instance"` | `Result.Volumes[]` 的 VolumeId/InstanceId/Status/Size/Kind/VolumeType/ErrorDetail；Size 单位 GiB，字符串转数值比较；Result.TotalCount 页码分页 |
| `diag_ve ecs DescribeInstanceTypes --InstanceTypeIds.1 "$diag_type" --MaxResults 20` | 失败请求中的目标 SKU | `Result.InstanceTypes[]`，规格约束；Result.NextToken 分页；规格存在不等于可售 |
| `diag_ve ecs DescribeAvailableResource --DestinationResource InstanceType --ZoneId "$diag_zone" --InstanceTypeId "$diag_type" --InstanceChargeType "$diag_charge"` | 原请求 AZ、SKU、计费方式，不擅自选默认 | `Result.AvailableZones[].AvailableResources[].SupportedResources[]` 的 Value/Status；无分页，逐层匹配目标 |

云盘状态查询过滤参数叫 VolumeStatus，返回状态字段叫 Status；
attached 不证明 IO 正常，extending 不证明已完成。`BaselinePerformance/TotalPerformance`
为性能配置，其中 IOPS 为次/秒、Throughput 为 MB/s，不当作实时监控。
ECS 可售判断必须读目标 SKU 的 SupportedResources.Status，
不能用 AZ 汇总 Status 代替；结果为空不直接等于 SoldOut。
查询保留原请求的计费与抢占条件，抢占请求追加其原 `SpotStrategy`；未给计费方式先补齐，
不沿用 API 的默认值来解释另一个计费方案。

## ECS 创建或规格变配

1. 从原请求与错误提取失败阶段；保留 RequestId，不主动重复创建或变配。
2. 参数/鉴权错误交上游处理；配额、余额、订单等线索按对应领域定向查询。
3. 核对实例状态与目标规格兼容性，涉及 OS/架构、本地盘、网卡/云盘限制时查当前官方文档。
   是否需停止实例依具体操作和规格确定，不能为了诊断先停机。
4. 有库存线索才查询目标 AZ、SKU、计费方式的可售资源。可售不保证数量、配额或锁定容量；
   当前有货不能否定历史请求曾售罄。
5. 有效查询仍无法定位控制面失败时，输出请求、时间、目标配置和公开错误，
   请求平台核查内部工作流；不猜内部组件的失败环节。

选择配额、库存、兼容性、权限/订单或控制面失败中的 2–5 个候选。
原请求的明确错误比当前库存更能解释历史失败；当前可售仅削弱“现在仍售罄”。
无法取得配额/订单或内部工作流证据时交相应领域，不把未查询写成已排除。

## 云盘到文件系统

1. 定向读取云盘控制面信息，确认已变更的容量和状态，记录查询时间。
2. 通过已授权[云助手](cloud-assistant.md)核对映射。Linux 可选 `lsblk -b`、`findmnt`、`df -hT`；
   有 LVM 时再读已有的 `pvs/vgs/lvs`；Windows 可选 `Get-Disk`、`Get-Partition`、
   `Get-Volume`。先对应目标盘和挂载点，不按盘符顺序猜云盘 ID。
3. 比较云盘 → 块设备 → 分区/LVM → 文件系统容量，单位统一，解释文件系统保留空间；
   仅 GB/GiB 或可用空间差异不能直接判定扩容失败。
4. 定位第一个未扩展的层，结合原操作错误给对应建议。存在只读、文件系统错误、
   设备映射不清时先补证和备份方案，不直接建议执行破坏性修复。
5. `growpart`、`resize2fs`、`xfs_growfs`、LVM 扩展、Windows Resize-Partition 等为变更，
   本 Skill 不执行。交付准确设备/文件系统、支持条件与备份注意事项等诊断依据，
   用户要求实施时交给对应扩容操作能力。

报告“控制面已扩容、Guest 分区尚未扩展”等分层状态。
不能因为云盘容量变大就报告整个扩容完成，也不能把一次诊断转成自动扩盘。
