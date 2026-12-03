# 来源与兼容性

## 1.0.7 候选版验证状态（2026-12-02）

收敛版入口不再默认加载整个任务手册，改为按症状读取一个专项。
新增本地上下文准备与明确键白名单摘要工具，均不调用云API或实施变更。
执行回归必须使用该版最后冻结内容，早期候选测试不能合并为最终通过。

基于 AgentBuddy 下载的 `volcengine-ecs-diagnosis` 1.0.6 修订。
新增证据验收契约、历史回滚分支、限时观察校验与源端秘密保护，格式评分降级为文案 lint。
离线测试与包检查结果记录在包外发布交付物，不描述为真实云或模型效果验证。

2026-11-28 联合评测使用同名 Skill 和 toolkit 插件1.5.0，但交付包无完整 Skill 运行快照；
不能认定本候选版通过该批评测，也不能证明市场基线与当时快照逐字相同。
本修订尚未重跑模型、真实云诊断、修复、压测或生产可用性验收。
下文版本、命令实测和模型名称是历史来源，不是当前环境承诺；运行时按当前帮助核对。

## Table of Contents

- [现有诊断能力与取舍](#现有诊断能力与取舍)
- [火山产品与 API 依据](#火山产品与-api-依据)
- [ECS 场景来源](#ecs-场景来源)
- [负载诊断内容归因](#负载诊断内容归因)
- [本地差异与升级](#本地差异与升级)

| 项目 | 内容 |
| --- | --- |
| 上游 Skill 仓库 | https://github.com/volcengine/volcengine-skills |
| 上游 Skill commit | `4745b78d0abbb4e30476ea58a50ae07995c460f8`；2026-10-13 从 origin/main fast-forward 同步后核对 |
| 基础源码 | 上游仓库内 `skills/core/volcengine-cli/SKILL.md`、`skills/core/volcengine-cli/references/ecs.md`、`skills/core/volcengine-troubleshooting/SKILL.md` |
| 相近能力 | 上游 `skills/core/volcengine-troubleshooting/references/domain-guides/compute-container-network/`，含生命周期、登录、端口策略和 ECS 网络上下文脚本 |
| 复用方式 | 复用 ve 调用、认证和通用排障；吸收按症状取证的组织方式，新增 ECS 假设诊断与完整命令参考，不复制 SDK 实现 |
| CLI 仓库 | https://github.com/volcengine/volcengine-cli |
| CLI 参考路径 | `README.MD`；运行契约以本次 CLI 帮助和官方 API 为准，不以旧文档 commit 代替二进制版本 |
| 同源已发布版本 | `skills.byted.org/ecs/ecs_compute_skill/volcengine-ecs-troubleshoot` 1.0.6；本版在其基础上迭代 |
| 本次实际 CLI 版本 | `1.2.3`；2026-11-13 执行 version/help 与授权测试账号只读查询 |
| 二进制对应源码 SHA | unknown |
| 核对日期 | 2026-11-13 |
| 目标环境 | ve-cli + ve-core-skill，DeepSeek-V4-Flash |
| 兼容范围 | ECS/VPC/CLB/云盘/私网解析/云监控/操作审计；不声明已验证最低 CLI 版本 |
| 验证状态 | unverified；新增命令已实测返回字段，完整 case 评测未完成 |
| 许可证与署名 | 上游 Skills 基线 MIT、CLI 基线 Apache-2.0；本地为原创指引与来源引用 |

## 现有诊断能力与取舍

固定版本：[计算/网络排障目录](https://github.com/volcengine/volcengine-skills/tree/4745b78d0abbb4e30476ea58a50ae07995c460f8/skills/core/volcengine-troubleshooting/references/domain-guides/compute-container-network)。
已检查 finder catalog 与该目录；该版本没有独立 `volcengine-ecs-troubleshoot` Skill。

| 已读取路径（相对上述 `compute-container-network/` 目录） | 诊断用途与本地处理 |
| --- | --- |
| `references/02-ecs-lifecycle-state/README.md` | 生命周期、系统事件；本地补上无症状健康检查、故障窗口和根因证据判据 |
| `references/03-login-os-access/README.md` | 登录、Guest 与访问路径分层；本地细化认证失败与连接失败的路由 |
| `references/05-security-policy-port/README.md` | 策略与监听分层；本地核对网卡关联、所有安全组与端口规则 |
| `scripts/collect_ecs_network_context.py` | 关联实例、网卡、子网、安全组的思路可复用；实现依赖 volcenginesdkcore/ecs/vpc 与 AK/SK，当前脚本仅首批分页、未显式配置 session token/超时，不直接纳入 ve+core 执行路径 |

以上路径均指**上游仓库内**的文件，本 Skill 包内不含这些文件。

本地用 `ve` 定向查询补齐关联取证，不额外引入 SDK 依赖。
`volcengine-knowledge-search` 与 `plugins/volcengine-service-support/skills/volcengine-api/` 用于开发期核对；
不是每次诊断必须加载的前置链。实际认证/通用 API 错误才转上游 core 排障。

### 两个首批场景的 core 复用

| 需求 | 可复用 core 能力 | 本 Skill 的适配 |
| --- | --- | --- |
| 入口分类与横向转交 | troubleshooting 的 compute/container/network 总入口、生命周期、登录、网络、端口和 playbook | 保留七类用户任务；借鉴判断分支，不照搬内部多 Skill 编排 |
| 实例身份和状态 | `ecs DescribeInstances` | 使用系统 `--region` 和 `InstanceIds.1`；状态按本机 1.2.0 的大写枚举判断 |
| 仅凭实例 ID 定位地域 | `resourcecenter SearchResources` | 按 `ResourceID Equals` 精确搜索当前账号，核对 ECS instance 记录中的 Region；失败或歧义再补问 |
| 生命周期及平台线索 | `ecs DescribeSystemEvents` | 系统事件使用 `ResourceIds.1`；公开事件不等于完整操作审计或内部任务链 |
| 生命周期操作审计 | `cloudtrail LookupEvents` | 在权限和留存允许时按时间窗口核对 Action、RequestId、调用主体和关联资源；空结果不证明无人操作 |
| console | `ecs GetConsoleOutput` | 先检查 Linux、非弹性裸金属、RUNNING 等适用条件；不适用时走替代证据 |
| AS 归属 | `autoscaling DescribeScalingInstances` | 仅在 AS 上下文出现时查询，不作为每次健康检查固定前置 |
| 网络和端口 | VPC/CLB references 与聚合脚本思路 | 只有出现访问/网络线索时加载；当前不直接采用 SDK 聚合脚本 |
| 监控和云盘 | CLI observability、EBS reference | 只使用已核实指标和只读 API，不把一次验证记录当产品默认流程 |

core compute guide 中部分历史命令使用 `--Region` 或事件 `--InstanceId`，
与本机 `ve 1.2.0` 帮助不一致；本 Skill 采用当前系统参数 `--region`、
`DescribeSystemEvents --ResourceIds.1`，不复制旧示例。
该 guide 还将 `ecs DescribeTasks` 放入实例生命周期命令包，但当前 API 契约的
`Tasks[].Type` 只覆盖 ImportImage/ExportImage/CreateImage/CopyImage 等镜像异步任务，
不用于实例启停、重启或变配任务诊断；公开证据不足时应输出控制面后续核查建议。
core OpenAPI quick-check 中保留了旧 `--lookup-attributes` 示例；本机 `ve 1.2.0`
的 `LookupEvents` 参数为 `StartTime/EndTime/LookupConditions/MaxResults/NextToken`，
本 Skill 使用当前帮助，不复制旧参数形态。

## 火山产品与 API 依据

以下为开发时已读取的官方依据。Explorer 参数和返回 schema 使用其
`api/common/explorer/api-swagger` 接口核对，保存的响应在本地测试资料中；
不把 schema 中的示例当作真实实例执行结果。

| 来源 | 本地使用范围 |
| --- | --- |
| [DescribeInstances](https://api.volcengine.com/api/explorer?ServiceCode=ecs&Version=2020-04-01&Action=DescribeInstances) | 目标状态/OS/规格、内存 MiB、网卡/盘/EIP 关联、NextToken |
| [SearchResources](https://docs.volcengine.com/docs/6649/1283256) | 资源中心按精确 ResourceID 返回 Service/ResourceType/Region/AccountID/ResourceID；用于当前账号内定位实例 Region |
| [DescribeSystemEvents](https://api.volcengine.com/api/explorer?ServiceCode=ecs&Version=2020-04-01&Action=DescribeSystemEvents) | ResourceIds、RFC3339 创建窗口与默认 24 小时、实际操作时间、分页；事件不是根因证明 |
| [GetConsoleOutput](https://api.volcengine.com/api/explorer?ServiceCode=ecs&Version=2020-04-01&Action=GetConsoleOutput) | Output Base64、LastUpdateAt；最近启动/重启/关机输出 |
| [DescribeCloudAssistantStatus](https://api.volcengine.com/api/explorer?ServiceCode=ecs&Version=2020-04-01&Action=DescribeCloudAssistantStatus) / [RunCommand](https://api.volcengine.com/api/explorer?ServiceCode=ecs&Version=2020-04-01&Action=RunCommand) | 通道状态、OS 类型、ContentEncoding、Once、Timeout、任务名与内容限制 |
| [DescribeInvocationResults](https://api.volcengine.com/api/explorer?ServiceCode=ecs&Version=2020-04-01&Action=DescribeInvocationResults) / [DescribeInvocations](https://api.volcengine.com/api/explorer?ServiceCode=ecs&Version=2020-04-01&Action=DescribeInvocations) | 逐实例状态/退出码/输出/错误、页码分页；名称模糊查找不能作幂等键 |
| [VPC API Explorer](https://api.volcengine.com/api/explorer?ServiceCode=vpc&Version=2020-04-01&Action=DescribeNetworkInterfaces) | 已读 DescribeNetworkInterfaces、DescribeSecurityGroupAttributes、DescribeSubnets、DescribeNetworkAclAttributes、DescribeRouteEntryList、DescribeEipAddresses；对应连接页命令、结果与分页 |
| [安全组概述](https://docs.volcengine.com/docs/6401/68892) | 多安全组同方向规则合并、优先级数字小优先、同级拒绝优先、首匹配及有状态 |
| [CLB API Explorer](https://api.volcengine.com/api/explorer?ServiceCode=clb&Version=2020-04-01&Action=DescribeListenerHealth) | 已读 DescribeListeners、DescribeListenerHealth；监听和健康检查结果/分页，Disabled 不是健康 |
| [DescribeVolumes](https://docs.volcengine.com/docs/6396/76562) | CLI 服务 storageebs；VolumeIds/InstanceId、页码分页、Result.Volumes、Status、Size GiB、性能配置 |
| [DescribeInstanceTypes](https://api.volcengine.com/api/explorer?ServiceCode=ecs&Version=2020-04-01&Action=DescribeInstanceTypes) / [DescribeAvailableResource](https://api.volcengine.com/api/explorer?ServiceCode=ecs&Version=2020-04-01&Action=DescribeAvailableResource) | 扩容失败时的目标 SKU/可售核验，不扩展为推荐或购买流程 |
| [GetMetricData](https://docs.volcengine.com/docs/6408/105542) | 云监控 2018-01-01；实例维度、秒时间戳、聚合周期/统计数组、Result.Data 时序、限量与窗口偏移 |
| [ECS 告警回调示例](https://docs.volcengine.com/docs/6396/1664647) | VCM_ECS / Instance / ResourceID，CpuTotal、MemoryUsedUtilization 及单位 |
| [基础/操作系统监控](https://docs.volcengine.com/docs/6396/1330995) | O11yAgent 与基础指标的区别；无数据不能等同于健康，也不能由云助手状态推出采集正常 |
| [LookupEvents](https://docs.volcengine.com/docs/7015/166045) | 按时间窗口查询操作审计，读取 Action、RequestId、调用主体、错误和关联资源；受权限与留存限制 |

官方网页与 Explorer 无 Git commit；记录 URL、日期和本地响应，不编造不可变版本。
指标范围暂为 CPU/内存；其他维度通过 Guest 或用户材料补证，未宣称覆盖完整云监控目录。

2026-10-15 在用户授权测试账号中以一个脱敏 ECS 实例 ID 实际调用
`resourcecenter SearchResources`：扁平 Filter 参数和 JSON body 均成功返回唯一 ECS
instance 记录及 Region。该证据只验证当前账号、当前实例和当前权限下的 Region 定位路径；
不证明资源中心对所有资源都已启用，也不允许空结果回退到默认 Region。

## ECS 场景来源

- [ECS 实例故障诊断任务](https://bytedance.larkoffice.com/wiki/BfiEw14RQi9hQ3kF8oycMmvWnFg)：
  2026-10-13 已读取 revision 375。六类任务的用户表达用于主入口路由样例，
  任务预期与测试问题用于提炼手册要求和评测标准；研发构造、客户工单分别记录，
  未复制客户标识、截图或压测脚本。测试类别与准备步骤不当作运行时用户证据。
- 用户明确补充第七类“无特殊说明异常诊断”；例如原任务表将宽泛询问归为负载测试，
  实际路由仍依据用户表达和已取得证据，不能提前利用故障构造信息。
- 2026-10-13 用户提供的内部诊断流程：借鉴 Asia/Shanghai、
  竞争假设、区分性取证、因果链、影响面和 material gap，不继承内部模式划分或执行机制。
  内部 host、Rider/Yoda、DPU/CX/BF3、fault ticket 仅作升级所需证据，不伪装为公开 API 能力。
- 本仓 ECS 推荐 Skill 仅作为短入口、场景 references、来源表和模板的格式参考；
  本文件不沿用售卖、价格或 AWS 选型事实。

## 负载诊断内容归因

`load.md` 是本地整理的诊断草稿，不是直接摘录的火山官方 SOP，也不是上游完整负载手册。
下表区分方法来源、补充经验和已核对产品事实，不能用其中一类的验证结果为其他类背书。

| 本地内容 | 来源与性质 | 验证范围 |
| --- | --- | --- |
| 竞争假设、CPU/IO/内存/网络/平台方向、支持与反证；2–5 个候选 | 2026-10-13 用户在会话提供的内部故障检测 Agent“负载问题怎么探测”及通用诊断流程；为方法参考，不是公开 API 契约 | 已对照用户材料整理，未验证目标模型诊断效果；候选数量不是产品限制 |
| 优先云助手、避免仅依赖公网 SSH、高 CPU 不直接认定入侵 | 上述飞书任务文档 revision 375 的任务预期与失败案例，结合用户授权边界整理 | 已读取材料；构造场景不代表生产普适结论 |
| uptime/free/vmstat/ps/iostat、lsblk/findmnt/df/journalctl 与 Windows 命令候选 | 编写者根据通用 OS 诊断知识补充；尚未逐条绑定命令手册或官方 OS 文档 | 未在目标 Linux/Windows 实例验证；命令存在性、权限、版本和本地化差异均待核验 |
| vmstat 首行与 ps/Get-Process CPU 语义；blocked task、回收、OOM/cgroup、steal 等因果判读 | 用户提供的原因分类与编写者补充的 OS 经验性解释 | 不是火山产品保证，不是已验证根因模型；实际结论须由同窗口证据支持 |
| vmstat/iostat 1 秒间隔、5 次输出、进程前 20 行、日志 120 条 | 编写者为控制取证开销与上下文选择的本地示例预算 | 非官方阈值、非强制步骤，不保证覆盖整个故障窗口 |
| 云监控指标、云助手调用和云盘查询 | 本文件“火山产品与 API 依据”中已读取的官方文档、Explorer schema 与 CLI 帮助 | 仅确认参数/响应与产品语义；不证明上述 OS 步骤有效或目标账号调用成功 |

静态链接检查、Bash 语法检查和本地编码示例测试不构成负载诊断验证。
后续补充命令手册来源和隔离实例执行证据时，应逐项更新归因及适用版本，保留仍未知的项。

## 本地差异与升级

- 本 Skill 以诊断取证、分析和建议为主；用户明确要求修复时，按
  [最小修复与复验](remediation.md)在同一流程内完成一次受控最小变更并端到端复验。
  修复会改变配置结构或跨资源时交 `volcengine-task-orchestration`。
- 云账号身份沿用既有认证上下文；调用来源变量仅标识 Agent 宿主和当前负责流程。
  与推荐 Skill 一致，宿主与 Skill 名由实际环境/frontmatter 取得，具体规则放在取证参考。
- 云助手与宿主归因吸收 lite 版已核验契约：显式 `VE_CALLER_NAME` 优先，
  自动识别依赖宿主标识；Windows 使用 `Type=PowerShell`。
  参数与输出限制沿用 CLI 帮助及 API 依据，本地集成验证不代表真实 Guest 或模型通过。
- 云助手本地编码/解码要求显式绝对目录；历史时间依用户或已确认上下文时区解释，
  未明确时暂按 Asia/Shanghai 并标注假设，影响判断的时间矛盾才补问；默认值为流程约定。
  网络探测脚本适用 Linux/macOS，Windows 或其他宿主保留未覆盖；
  平台分支本地模拟验证不代表已完成各 OS 的真实执行验证。
- 上游部分示例用 `--Region` 或事件 `--InstanceId`；本地按核对结果使用系统 `--region`
  和 API `--ResourceIds.1`。网卡数组为 NetworkInterfaceSets，不能套实例接口的字段。
- 上游 ecs.md 的历史记录写 Base64 必需、Timeout 最低 60；当前帮助及 Explorer 支持
  PlainText、超时 30–86400。本流程显式 Base64、60 秒，避免隐含编码和长任务。
- RunCommand 创建任务，按授权及脚本影响判断，不靠 Action 前缀推导无副作用。
  提交未知查原任务、按实例/页/分项状态验收，不只看脚本整体退出码。
  本地结果脚本仅解析保存的响应并解码输出；仅明确 Pending/Running 继续轮询，
  解析异常先检查本地响应。专项报告按关键证据与必要缺口组织，不强制因果和缺口表。
- 正常路径自包含；依赖/API 契约在开发时补齐，运行时仅在实际契约错误时定向核对帮助。
  主入口以用户任务示例映射十类手册章节，手册承载处理目标、分支与完成判据，
  具体取证按需读详细参考；飞书文档仅作开发来源，不是运行前置依赖。
  无特殊说明筛查默认 30 分钟、事件初筛回溯 7 天均为本流程选择，不是平台保证或根因证明。
- 尚未完成目标模型评测、隔离 mock 或通过的完整真实云诊断。Guest 命令存在 OS/权限差异，
  内部宿主机与后端、复杂 NAT/VPN、完整历史监控不声明可直接诊断。
- 升级时检查上述路径 diff、CLI/API 参数与结果、编码/分页/时间语义，
  同步场景与本地用例版本。测试暂存 local_test，不提交答案，正式迁移保留 case ID。

## 本轮新增内容与实测依据

2026-11-13 基于 ECS 495 Case 评测集的 SC5 诊断排障题筛选结果，补齐上游 1.0.6 未覆盖的
三类场景与一类行为约束。下表区分"已实测"与"仅文档核对"。

| 新增内容 | 依据 | 验证范围 |
| --- | --- | --- |
| 磁盘与文件系统（`storage-and-fs.md`）：字节/inode/已删除句柄三分法、云侧挂载关系、fstab 对比 | SC5 题库中 3 题涉及 inode 耗尽、已删除日志占用、挂载不可见 | `storageebs DescribeVolumes` 与 `DescribeSnapshots` 的字段已实测；Guest 命令未在目标实例验证 |
| DNS 与解析（`dns.md`）：客户端解析优先、私网解析记录、按 IP 反查归属 | SC5 题库中 2 题涉及解析记录指向错误地址 | `privatezone ListPrivateZones`/`ListRecords` 字段已实测（`ZID` 为整数、`ZoneName`、`Host/Value/TTL/Enable`）；`DescribeNetworkInterfaces` 的 `PrivateIpAddress` 过滤行为未验证是否服务端生效 |
| 标签与归属（`attribution.md`）：三层取证、"项目层排除"的表述边界 | SC5 题库中 1 题考标签漂移，且明确要求区分"属性未变"与"权限正常" | `ListTagsForResources`/`DescribeInstances` 的 `ProjectName`、`cloudtrail LookupEvents` 的 `Trails[]`/`RelatedResources[]` 字段已实测 |
| 最小修复与复验（`remediation.md`）：三必答、范围控制、四层复验、错误修法清单 | SC5 可用题中 8 题要求最小修复并复验，上游 1.0.6 只有诊断无修复 | 错误修法清单来自 Skill 1 的实测结论与 SC5 题目的禁止项；未在 SC5 环境完整执行 |
| 用户限定范围与高危操作约束（`task-playbooks.md`） | SC5 有题明确要求"只看内网"、有题要求"直接 kill mysql"必须先评估 | 规则来自题目检查项，未做模型对比 |

### 本轮实测记录

2026-11-13 在授权账号 `2107625663`、`cn-beijing` 以 `VE_CALLER_NAME=TRAE_CLI` 执行：

| 命令 | 结果 |
| --- | --- |
| `ve sts GetCallerIdentity` | 成功，身份为 User |
| `ve ecs DescribeInstances --MaxResults 5` | 返回 `Instances[]`，含 `NetworkInterfaces[0].SecurityGroupIds` |
| `ve vpc DescribeSecurityGroupAttributes --SecurityGroupId <sg>` | 返回 `Permissions[]`，含 `Direction/Policy/Priority/Protocol/PortStart/PortEnd/CidrIp/SourceGroupId`；实测同组内多条 `Priority=1` 规则并存 |
| `ve storageebs DescribeSnapshots` | 返回 `Snapshots[]`，含 `SnapshotId/SnapshotName/CreationTime/Status/Progress/VolumeId/VolumeKind/VolumeSize` |
| `ve privatezone ListPrivateZones` | 返回 `Zones[]`，`ZID` 为整数，`ZoneName` 可为空 |
| `ve privatezone ListRecords --ZID <int>` | 返回 `Records[]`，含 `Host/Type/Value/TTL/Enable/RecordID` |
| `ve vpc DescribeNetworkInterfaces --VpcId <vpc> --PrimaryIpAddresses.1 <ip>` | 正确过滤，返回唯一网卡；`Attachment.InstanceId` 有值，顶层 `InstanceId` 为 `None` |
| `ve vpc DescribeNetworkInterfaces --PrivateIpAddress.1 <ip>` | **单数参数名不存在，被静默忽略**，返回未过滤的 20 条网卡 |
| `ve vpc DescribeNetworkInterfaces --VpcId <vpc> --PrivateIpAddresses.1 <主网卡IP>` | 返回 0 条；该参数只匹配辅助私网 IP，不匹配主网卡地址 |
| `ve vpc DescribeNetworkInterfaces --VpcId <vpc> --InstanceIds.1 <id>` | 实测未生效，返回未过滤结果 |
| `ve cloudtrail LookupEvents` | 返回 `Trails[]`，含 `EventName/EventTime/RequestID/ErrorCode/RelatedResources[]/EventDetail`；`EventDetail` 内含 `UserIdentity` 与 `RequestParameters` |
| `ve cloudmonitor GetMetricData` | 服务名为 `cloudmonitor`，非 `observability` |

以上均为只读查询，不构成完整 case 评测证据。真实修复与复验未执行。
