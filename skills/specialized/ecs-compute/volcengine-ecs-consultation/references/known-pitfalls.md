# 已知易错技术断言

本文件记录在建设过程中实测核对的断言。每条含：易错写法 → 当前正确表述 → 核验方式 → 核对日期。

**使用方式**：写答案前扫一遍。如果答案里出现"支持""都支持""一定""必然"这类词，回到本文件对照。

---

## 1. ClientToken 与 DryRun 的支持范围

| 项 | 内容 |
|---|---|
| 易错写法 | "ECS 写接口都支持 ClientToken 和 DryRun"；"StopInstances 支持 DryRun"；"ClientToken 有效期 24 小时" |
| 正确表述 | 五个常用实例接口都支持 `ClientToken`（StopInstance、StopInstances、RunInstances、ModifyInstanceSpec、RebootInstance）；`DryRun` 只有 StopInstance、RunInstances、ModifyInstanceSpec、RebootInstance 支持，**StopInstances 不支持** |
| 核验方式 | `ve ecs <Action> -h \| grep -E "ClientToken\|DryRun"` |
| 核对日期 | 2026-11-13 |

**延伸 1**：`ClientToken` 只保证"参数完全相同"的重试幂等。改了参数必须换新令牌，否则报 `IdempotentParameterMismatch`。

**延伸 2**：接口文档只写"确保不同请求间该参数值唯一""仅 ASCII、不超过 64 个字符"，**没有规定有效期**。不要引用其他产品文档里的"24 小时有效期"当作 ECS 的规则；被问到时明确说 ECS 文档未规定。

---

## 2. ECS 实例操作没有统一任务中心

| 项 | 内容 |
|---|---|
| 易错写法 | "ECS 实例操作都会返回任务 ID，可以统一轮询" |
| 正确表述 | StopInstance、RebootInstance 无特有返回参数；StopInstances 返回逐台 `OperationDetails`；ModifyInstanceSpec 返回 `InstanceId`/`OrderId`；RunInstances 返回 `InstanceIds`。`DescribeTasks` 的说明指向镜像创建/导入/导出/复制，**不是实例操作的通用任务中心** |
| 核验方式 | 各接口文档"返回参数"章节 + `ve ecs DescribeTasks -h` |
| 核对日期 | 2026-11-13 |

**延伸**：部分 VPC 写接口返回 `AsyncTaskId`，但那是 VPC 服务，不能推广到 ECS 实例操作。

---

## 3. 包年包月 + Windows 的变配限制

| 项 | 内容 |
|---|---|
| 易错写法 | "Windows 实例不能跨规格族变配"（漏条件）；"所有包年包月实例都能跨族变配" |
| 正确表述 | **使用 Windows 镜像创建的包年包月实例**仅支持在同规格族内变更规格。按量计费实例不受此条限制。变配前实例必须为已停止，变配后立即启动，实例 ID、云盘与数据保留 |
| 核验方式 | [更改实例规格](https://docs.volcengine.com/docs/6396/69800) 的"使用限制" |
| 核对日期 | 2026-11-13 |

**延伸**：真正起作用的是"Windows + 包年包月"两个条件同时成立。只提其中一个会误导按量计费用户。

---

## 4. 节省停机模式的前置条件

| 项 | 内容 |
|---|---|
| 易错写法 | "按量计费实例都支持节省停机"；"按量 + 非抢占 + 无本地盘 就满足条件" |
| 正确表述 | 需同时满足：计费方式为按量计费或抢占式；**不含本地盘**；**非弹性裸金属**；**非高性能计算 GPU 型实例**。API 用 `StoppedMode=StopCharging`；在系统内执行 `shutdown` 不生效 |
| 核验方式 | [按量计费节省停机模式说明](https://docs.volcengine.com/docs/6396/71817)、[按量计费节省停机模式](https://docs.volcengine.com/docs/6396/1343921) |
| 核对日期 | 2026-11-13 |

**延伸 1**：共**四个**前置条件，不是三个。题面只给"按量 + 非抢占 + 无本地盘"时，弹性裸金属和高性能计算 GPU 型这两个条件仍未确认，必须标为待确认，不能直接判"满足"。

**延伸 2**：节省停机回收的是 vCPU、GPU、内存；云盘、镜像、公网 IP 和固定带宽继续计费。启动时可能因库存不足失败。

**延伸 3**：两个模式对应的 API 取值是 `StoppedMode=KeepCharging`（普通停机）与 `StoppedMode=StopCharging`（节省停机）。

---

## 4b. 停机与启动的状态确认流程

| 项 | 内容 |
|---|---|
| 易错写法 | 只说要"停机"和"开机"，不给确认方法 |
| 正确表述 | 停机：发起 `StopInstance` / `StopInstances` 并显式传 `StoppedMode` → 轮询 `DescribeInstances` 到 `Status=STOPPED`。启动：发起 `StartInstance` → 轮询到 `Status=RUNNING`。节省停机的启动失败会返回库存类错误，实例仍保持已停止状态 |
| 核验方式 | 请求参数看 `ve ecs StopInstance -h` / `ve ecs StartInstance -h`；响应字段 `Status`、`StoppedMode` 看 [DescribeInstances 返回参数](https://docs.volcengine.com/docs/6396/70466)（`-h` 不列响应字段） |
| 核对日期 | 2026-11-13 |

**为什么单列**：问"怎么停机/开机"时，只回答模式选择不回答确认方法，用户无法判断操作是否真的生效。异步操作必须回读状态。

---

## 5. 云盘只能扩容不能缩容

| 项 | 内容 |
|---|---|
| 易错写法 | "可以缩容，数据少就能缩"；"缩容需要先卸载"；"可以用 ModifyVolumeSpec 换成更便宜的云盘类型省钱" |
| 正确表述 | 火山引擎**不支持压缩云盘空间**。需要更小容量时的官方建议路径是：新建并挂载新盘 → 把旧盘数据复制到新盘 → 卸载并删除旧盘。数据实际占用多少不影响这个限制 |
| 核验方式 | [云盘 FAQ](https://docs.volcengine.com/docs/6396/78527) 的"如何压缩云盘的容量？" |
| 核对日期 | 2026-11-13 |

**云盘类型变更方向（实测）**：`storageebs ModifyVolumeSpec` 的 `--TargetVolumeType` 只有一个合法值 `ESSD_FlexPL`，且只支持 **ESSD_PL0 → ESSD_FlexPL** 这一个方向，没有降级或转更便宜类型的路径。

**不要建议"换更便宜的云盘类型"省钱**：ESSD_FlexPL 单价高于 ESSD_PL0，这个方向是升配不是省钱。接口字段真实存在不代表能拿来做省钱建议，写之前先查单价和变更方向。

**变更范围存在文档与接口口径冲突（实测）**：

| 来源 | 说法 |
|---|---|
| [变更云盘规格](https://docs.volcengine.com/docs/6396/1169903) | "EBS 仅支持对极速型 SSD PL0、极速型 SSD PL1、高效型的云盘进行变配" |
| [云盘规格](https://docs.volcengine.com/docs/6396/101839) | 只列 FlexPL、PL0、TSSD_TL0、PTSSD，**没有 PL1**；且"提升性能"只写 PL0 → FlexPL |
| `ve storageebs ModifyVolumeSpec -h` | `--TargetVolumeType` 唯一合法值 `ESSD_FlexPL` |

**结论**：可断言"API 当前只支持 PL0 → FlexPL"，但不要断言"平台只支持这一种变配关系"——文档口径更宽且互相矛盾。被问到时说明冲突并标 unknown。

---

## 5b. `StoppedMode` 的语义与 `NotApplicable` 的完整归因

| 项 | 内容 |
|---|---|
| 易错写法 | "读回 `NotApplicable` 就说明四个前置条件有一个不满足"；"`StoppedMode` 只是能力开关，不能反推本次停机用了哪个模式" |
| 正确表述 | `DescribeInstances` 返回的 `StoppedMode` 表示**实例当前配置的停机模式**，取值 `KeepCharging` / `StopCharging` / `NotApplicable`。它反映实例当前的停机模式配置，**可以**用来确认本次停机实际用的是哪种模式；`NotApplicable` 表示该实例不支持节省停机 |
| 核验方式 | [DescribeInstances 返回参数](https://docs.volcengine.com/docs/6396/70466) 的 `StoppedMode` 字段（原文："实例是否启用了节省停机功能"）。注意 `ve ecs DescribeInstances -h --detail` **不列出响应字段**，只列请求参数，查响应字段必须读文档 |
| 核对日期 | 2026-11-13 |

**`NotApplicable` 的完整归因**：不止四个前置条件。至少还有两类：

| 阻塞原因 | 依据 |
|---|---|
| 绑定了亲和组 | `InvalidStoppedModeForAffinityGroupInstance.Unsupported`（见 [StopInstance](https://docs.volcengine.com/docs/6396/70468)、[StopInstances](https://docs.volcengine.com/docs/6396/101067) 错误码表） |
| 弹性预约实例 | [弹性预约实例](https://docs.volcengine.com/docs/6396/733661) 使用限制表写明"按量计费节省停机模式：不支持" |

排查顺序：四个前置条件 → 是否绑定亲和组 → 是否弹性预约实例。

**为什么单列**：把 `NotApplicable` 只归因于四个前置条件，会让用户明明四个条件都满足却找不到原因。归因要留出"其他阻塞原因"的口子。

**另一条教训**：`-h` 只列请求参数，不列响应字段。要断言某字段的语义，必须读接口文档的"返回参数"章节，不能拿 `-h` 没出现当作"字段不存在"。

---

## 6. 从快照创建的新盘 UUID 与原盘相同

| 项 | 内容 |
|---|---|
| 易错写法 | "从快照创建新盘后直接挂到原实例即可" |
| 正确表述 | 使用快照创建云盘时，新云盘的 UUID 与原云盘相同。挂到原盘所在实例会导致 UUID 冲突；若是系统盘快照且挂到系统盘所在 Linux 实例，可能从新挂载的数据盘启动。应改用另一台同可用区的核对机 |
| 核验方式 | [使用快照创建新云盘](https://docs.volcengine.com/docs/6396/101939) 的"注意事项" |
| 核对日期 | 2026-11-13 |

**延伸**：仅"可用"状态的快照能创建云盘；新盘只能挂到同可用区实例。

---

## 7. 控制台 VNC 不要求公网 IP

| 项 | 内容 |
|---|---|
| 易错写法 | "没有公网 IP 就不能远程登录"；"VNC 也需要公网" |
| 正确表述 | 控制台的 ECS Terminal 和 VNC 都**不要求**实例绑定公网 IP；只有第三方登录工具（MSTSC、rdesktop、MRD 等）要求绑定公网 IP。VNC 要求实例处于**运行中**状态，使用实例内操作系统用户名和密码；登录后 180s 无操作会自动断开 |
| 核验方式 | [登录概述](https://www.volcengine.com/docs/6396/81032) 的登录方式对比表 |
| 核对日期 | 2026-11-13 |

**延伸**：ECS Terminal 需要放通端口（Linux 22 / Windows 3389），VNC 不需要。Windows 的 ECS Terminal 需要放通源地址 `100.64.0.0/10` 的 TCP 3389。

**认证方式**：VNC **只支持密码认证**，不支持密钥对。

**版本注意**：在线重置密码要求云助手 Agent 版本**不低于 1.11.1**，不是 1.1.1。

---

## 8. 公网 IP 解绑后的计费

| 项 | 内容 |
|---|---|
| 易错写法 | "解绑就不收费了"；"解绑等于释放"；"释放后地址找不回来" |
| 正确表述 | 按实际流量计费 = IP 配置费 + 流量费。账号在某地域公网 IP 配额 ≤1000 时，**绑定云资源后**免收 IP 配置费；解绑但未释放则不再满足免收条件，继续按 IP 配置费单价计费。无出方向流量时流量费为零 |
| 核验方式 | [公网IP按量计费](https://docs.volcengine.com/docs/6402/68415)、[公网IP FAQ](https://docs.volcengine.com/docs/6402/67959) |
| 核对日期 | 2026-11-13 |
| 证据强度 | "解绑后继续收 IP 配置费"是由免收条件反推，文档未逐字写明。回答时应标明这是推导结论 |

**关于释放后能否找回**：普通 BGP（多线）类型的公网 IP 释放后，可通过"申请指定 EIP"找回；如果该地址已分配给其他用户或被锁定，则无法找回。**不要写成"释放后一定找不回来"**。

**关于金额**：文档里的 0.02 元/小时是示例单价，不能当作某条 IP 的实际费用，也不能用它乘出月费/年费当作预测。回答只讲计费项与触发条件，具体单价指向账单。

---

## 9. 规格族命名不代表镜像兼容

| 项 | 内容 |
|---|---|
| 易错写法 | "c3i 和 c3il 都是计算型，都能装 Windows"；"名字带 l 只是增强版" |
| 正确表述 | `ecs.c3il` 明确支持 Windows、Linux、veLinux 镜像；`ecs.c3i` **暂不支持使用 Windows 镜像**。两者 vCPU/内存可以相同，镜像兼容性不同 |
| 核验方式 | [计算型实例规格族](https://docs.volcengine.com/docs/6396/68528) 各族的 tip 说明；或 `ve ecs DescribeImages --InstanceTypeId <type> --Visibility public` 看实际镜像列表 |
| 核对日期 | 2026-11-13 |

---

## 10. 规格存在、可售、有库存是三件事

| 项 | 内容 |
|---|---|
| 易错写法 | "规格在列表里，所以能买"；"可用区是 Available，所以能开 5 万台" |
| 正确表述 | 规格存在（`DescribeInstanceTypes`）≠ 目标地域可售（`DescribeAvailableResource`）≠ 当前有足够库存 ≠ 能立即交付。可售状态本身也随时间变化，且不构成数量承诺 |
| 核验方式 | `ve ecs DescribeInstanceTypes` + `ve ecs DescribeAvailableResource --DestinationResource InstanceType --InstanceChargeType PostPaid --InstanceTypeId <type>` |
| 核对日期 | 2026-11-13 |

**实测漂移**：某次核对中，cn-shanghai 的 8 vCPU/32 GiB Windows Server 2022 兼容规格从记录中的 25 个变为 16 个，可用区可售矩阵也发生变化。说明这类结论必须带查询时点。

---

## 11. `--InstanceName` 是前缀匹配

| 项 | 内容 |
|---|---|
| 易错写法 | "按名称精确查到了这台实例" |
| 正确表述 | `DescribeInstances --InstanceName` 为前缀匹配，可能返回多台。需要精确匹配时客户端再过滤 |
| 核验方式 | `ve ecs DescribeInstances -h` 的参数说明 |
| 核对日期 | 2026-11-13 |

---

## 12. 分页方式各服务不同

| 项 | 内容 |
|---|---|
| 易错写法 | "都用 NextToken 翻页" |
| 正确表述 | `ecs` 用 `--MaxResults` + `--NextToken`；`clb`、`alb`、`storageebs` 用 `--PageNumber` + `--PageSize`；`vpc` 两种都支持 |
| 核验方式 | `ve <service> <action> -h \| grep -E "NextToken\|PageNumber"` |
| 核对日期 | 2026-11-13 |

---

## 13. 部分参数不做服务端过滤

| 项 | 内容 |
|---|---|
| 易错写法 | "传了过滤参数就只返回匹配项" |
| 正确表述 | `clb DescribeLoadBalancers --LoadBalancerId`、`storageebs DescribeVolumes --InstanceIds.N` 不做服务端过滤，传任何值都返回全量，必须客户端过滤。VKE 的 `TagFilters` 也被静默忽略 |
| 核验方式 | 实测对比传值与返回条数 |
| 核对日期 | 2026-11-13 |

---

## 14. DryRun 通过不等于创建会成功

| 项 | 内容 |
|---|---|
| 易错写法 | "DryRun 返回成功，所以创建一定成功" |
| 正确表述 | `DryRun` 只校验参数形态，不校验库存、配额、依赖资源状态。返回 `DryRunOperation` 不代表真实执行一定成功 |
| 核验方式 | 官方 DryRun 说明 |
| 核对日期 | 2026-11-13 |

---

## 15. 快照盘型支持范围存在文档口径冲突

| 项 | 内容 |
|---|---|
| 易错写法 | "只有极速型 SSD 支持快照" |
| 正确表述 | **创建快照**支持极速型 SSD 与吞吐型云盘；**用快照创建新云盘**的文档只写极速型 SSD。吞吐型云盘的快照能否用于建盘，文档未明确覆盖 |
| 核验方式 | [使用快照创建新云盘](https://docs.volcengine.com/docs/6396/101939)、快照创建相关文档 |
| 核对日期 | 2026-11-13 |
| 证据强度 | 两份文档口径不一致，属待澄清项。回答时应说明冲突并标 unknown，不要单方面断言其中一种 |

---

## 16. 宿主机重新部署只清空本地盘

| 项 | 内容 |
|---|---|
| 易错写法 | "重新部署会连云盘数据一起清空"；"本地盘会保留" |
| 正确表述 | `SystemMaintenance.Redeploy` 把实例迁到新宿主机，**清空全部本地盘数据（含故障盘和非故障盘）**。文档只把本地盘列为清空对象，并把云盘、TOS 列为备份介质，**未逐字写"云盘保留"**。回答云盘不在清空范围内时，应注明这是依据文档范围推出的结论 |
| 核验方式 | [查询与响应"因系统维护实例重新部署"事件](https://docs.volcengine.com/docs/6396/803716)、[本地盘](https://docs.volcengine.com/docs/6396/1157305) |
| 核对日期 | 2026-11-13 |

**延伸 1**：GPU 规格的 `SystemMaintenance.Redeploy` 事件若 48 小时内未授权，平台会自动重新部署，带本地盘的 GPU 实例会被静默清盘。

**延伸 2（证据强度要统一）**：不同维护事件的文档完整度不同。`SystemMaintenance.Redeploy` 明确写清空本地盘；`InfrastructureUpgrade.Redeploy` 页面**完全没有本地盘条款**，既没说清空也没说保留；`SystemFailure.Redeploy` 也未逐字写本地盘去向。对后两者不要用肯定语气断言"本地盘会保留"或"不会保留"，应标为文档缺口待澄清。同一类问题不能用两套证据标准。

**延伸 3**：`SystemMaintenance.ReserveAndRepair`（停机维修）可保留本地盘数据，但属邀测、最长 14 个工作日、不保证 100% 无损、照常计费。不要当作常规方案推荐。

---

## 17. 检索预算：查到能支撑结论就停

| 项 | 内容 |
|---|---|
| 易错写法 | 为了"更全面"把整个产品文档读完；发现文档冲突后继续找第三、第四篇试图裁决 |
| 正确表述 | 规则类断言读到明确写出该规则的段落即可；需交叉验证时两个独立来源一致即可；多篇文档口径冲突就记录下来标为待澄清 |
| 核验方式 | 自查单题文档调用次数 |
| 核对日期 | 2026-11-13 |

**实测数据**：同一道题出现过 48 次文档调用、单题 54 次总调用，是对照组的近两倍，正确率没有提升。查证是为了支撑结论，不是穷尽文档。

**单题预算口径**：知识咨询类单题建议 ≤20 次 `ve` 调用。超过 20 次说明在重复读同一篇或搜无关文档，应先回看已读内容再决定是否继续。

---

## 18. 云助手命令返回成功不等于执行成功

| 项 | 内容 |
|---|---|
| 易错写法 | "InvokeCommand 返回成功，命令就执行成功了" |
| 正确表述 | `InvokeCommand` 成功只代表命令已下发。必须查 `DescribeInvocationResults` 的 `InvocationResultStatus` 确认实际执行结果 |
| 核验方式 | `ve ecs DescribeInvocationResults -h` |
| 核对日期 | 2026-11-13 |

**延伸**：开机后云助手有重新注册延迟，`StartInstances` 到 RUNNING 后立刻 `InvokeCommand` 可能报 `InvalidInstanceId.Unregister`。
