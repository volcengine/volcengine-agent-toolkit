---
name: volcengine-vpc-quota-capacity
version: 1.3.8
description: >-
  Plan Volcengine VPC capacity and precheck resource growth using scoped inventories,
  object-level limits and actual subnet CIDRs. Use for concrete expansion plans,
  project/account/object usage reconciliation, historical capacity changes, and CIDR planning.
  用于VPC扩容计划预检、项目/账号/单对象用量口径核对、历史容量变化及真实网段规划。
  单纯查询配额、用量、余量、申请进度或告警交给volcengine-troubleshooting的billing-quota指南；
  单纯资源盘点使用volcengine-cli。
  不执行资源变更或提额申请。
license: MIT
user-invocable: true
allowed-tools: Bash, Read, Write
metadata:
  openclaw:
    requires:
      bins: [ve, python3]
  x-generated-from: plugins/volcengine-network/skills/volcengine-vpc-quota-capacity/SKILL.md
  x-generated: "true"
---

# VPC 容量规划与扩容预检

将具体资源清单、实际限制和用户计划对齐，判断扩容是否超限、网段是否冲突，并给出可追溯的计算。
本工作流只读；“余量足够”不代表已经创建成功、资源库存充足或获准执行变更。

## 触发范围与分工

- 使用本 Skill：需要结合具体扩容数量、单对象资源关系、项目/账号口径差异、历史对象变化，
  或现有与候选 CIDR 做业务判断。例如“这个 VPC 再建三个子网是否超限，候选网段是否冲突”。
- 仅查询配额值、用量、余量、申请进度、告警，或排查一般配额不足错误时，使用
  `volcengine-troubleshooting` 的 `billing-quota` 指南；不要为基础查询启动本流程。
  单纯列资源或计数使用 `volcengine-cli`，只有需要跨口径核对时才进入本 Skill。
- 扩容预检需要配额数据时，复用 core 已取得的同范围证据；缺少必要数据再查询。
  不重复查询已完整取得的数据，不在本 Skill 中处理申请进度或告警管理。
- 只核验用户计划涉及的对象和限制；CIDR 规划不要求顺带盘点所有配额，
  项目数量与账号余量核对也不要求额外排查流日志、镜像或网络连通性。

## 确定范围与身份

- 从请求和已有上下文取得地域、项目、目标对象与计划增量。项目用于筛选业务资源，
  不自动成为配额维度。未给项目时不要擅自限定为 `default`。
- 只澄清影响计算的缺失项。例如“加两条规则”缺方向/地址族时，可分别给条件计算，
  标明假设；不要替用户选择实际规则。新 VPC 的子网数从该新对象的计划计算。
- 按已安装的 `volcengine-cli` Skill 使用官方 `ve`。每次进程带上
  `VE_CALLER_TYPE=ai_agent`、实际宿主的 `VE_CALLER_NAME`，以及本 Skill 名称
  `VE_SKILL_NAME=volcengine-vpc-quota-capacity`。明确传入目标 `--region`。
- 若用户要求回放保存的快照，使用快照中的身份和时间，跳过实时 CLI/STS 核验；
  明确结果只代表快照时点。实时查询时，用 `ve version` 和 `ve sts GetCallerIdentity --region <region>` 核验工具与实际账号，
  与用户指定账号核对；只使用用户已选身份。遇到 403、过期或身份不符，报告具体失败动作，
  不改 IAM、不读取/打印凭据文件、不自行切换到其他账号或角色。

## 按计划获取必要配额与用量

仅在当前判断依赖配额时取数。基础配额查询流程遵循 core 的 billing-quota 指南；
以下约束用于将其结果绑定到 VPC 资源和计划。使用 CLI 帮助/官方 API 文档核对参数，
优先复用本轮已取得且范围相同的完整返回。

1. 通过 `quota ListProducts` 确认产品代码，按返回值保留大小写；通过
   `ListProductQuotaDimensions` 确认适用维度，再调用 `ListProductQuotas` 或
   `GetProductQuota` 查询目标地域/对象的实际配额。完整读取分页，保存原始响应、
   请求参数、查询时间和 RequestId。不要用 `head` 截断结果后宣称已查全。
2. 将每一项配额按 **ProviderCode + QuotaCode + Dimensions** 单独匹配，保留它自己的
   `Description`、`TotalQuota`、`TotalUsage`、`ApplicableType`、`ApplicableValue`。
   可调性和范围不能从相邻项、文档默认上限或另一种资源复制。
3. 按下面的对象口径查询真实用量。账号地域配额用量与单对象用量分别展示；
   `TotalUsage` 未明确指向目标对象时，不能套给任意 VPC、路由表或安全组。
4. 若实时配额不可用，明确缺失原因；官方默认限制只能作为标注清楚的条件参考，
   不将其写成账号实际配额，不据此给无条件“可创建”结论。

| 核对对象 | 用量与容易混淆的口径 |
| --- | --- |
| 项目 VPC 数量 / 账号地域 VPC 配额 | 用 `DescribeVpcs` 完整分页及 `ProjectName` 定位项目；以返回 `AccountId` 区分自有、其他账号可见、归属未知。账号可见条数不等于本账号配额用量。 |
| 单 VPC 子网 | 按目标 `VpcId` 读取子网；不要用账号所有子网之和减单 VPC 上限。新建 VPC 的子网配额按新对象计划计算。 |
| 路由表 / 路由条目 | 分别查 `DescribeRouteTableList`、`DescribeRouteEntryList`；使用实际类型字段区分系统/自定义，按配额说明决定计入项。无子网关联不意味着自定义表或可清理。每张表单独计算。 |
| 安全组 / 网络 ACL 规则 | 读取对象属性中的完整规则；按入/出方向及 IPv4/IPv6 分桶。系统兜底条目是否占额须核实；不确定时报告条件范围，不能把规则数、优先级最大值和配额混用。 |
| ENI / 私网 IP | 用 ECS 实例属性和 `DescribeInstanceTypes` 的实际规格限制，结合已挂 ENI 与地址列表；核对主网卡/主 IP 是否计入。实例规格限制和地域 ENI 配额是两项独立约束。 |
| 流日志 / 流量镜像 | 地域总量与单 ENI、单会话、目的或筛选器的限制分开；对象用量来自对应列表及关联关系。配额有余量不等于该规格支持镜像或已有采集配置。 |

具体字段核对及 CLI 示例按需读 [references/accounting.md](references/accounting.md)。

## 计算与差异解释

涉及现有VPC的子网网段规划时，先按指定地域、项目和VpcId，通过API核验VPC网段并完整查询
现有子网及CIDR（如DescribeVpcs/DescribeVpcAttributes、DescribeSubnets，参数以实际帮助为准）。
将现有网段、候选网段及用户给出的未来预留网段分别记录，再用addresses模式检查包含和重叠；
不能只比较题面候选与预留网段就声称“当前可用”。已有子网的网段不能作为可新建网段；
若建议复用，应明确复用对象并核验可用区等约束。查询不完整时保留未知；历史回放使用对应时点快照。

- 配额口径明确时：`当前余量 = 实际上限 − 同口径用量`；
  `计划后余量 = 实际上限 − 同口径用量 − 计划增量`。
  分别标清当前和计划后数值；负值表示超额，不截成零；缺失值不按零处理。
- **VPC 账号地域剩余额度采用匹配配额项的 TotalQuota 与 TotalUsage.Value。**
  清单计数用于交叉核验，不直接覆盖配额用量。先检查地域、账号归属、过滤条件、分页和采集时间。
  即使数值不同，也不能无证据归因于“最终一致性延迟”。无法解释就并列数据、保留未知。
- `ApplicableType` 表示可申请的方式，不是已获批。`ApplicableValue` 缺失、格式不明，
  或范围与当前特殊配额相矛盾时，只报告原值和待核实项，不承诺一定能调到某值。
- 巡检按用户阈值或已读取规则标记风险；没有阈值时报告用量/余量和数据缺口。
  不因为资源带测试标签、未绑定或没有告警规则就判定必须删除/整改。

历史对比先按对象ID及相同项目/VPC范围对齐，再比较同一字段。历史配额最大值未注明所属对象时，
不能与当前某个VPC用量相减，或断言该VPC新增了哪些资源。对象不再出现只表示该查询范围未观测到，
不直接称已删除、业务无影响或风险改善；改名按ID视为同一对象。查询参数不保证过滤成功，
须核对返回的ProjectName等字段；项目外对象不能混入项目清单。

## 选择离线校验

按证据形状选择下面的入口；适配时运行对应校验，不因只涉及单对象而跳过。
参数及字段映射按需读 [references/calculations.md](references/calculations.md)，
原始回执保存方式见 [references/evidence.md](references/evidence.md)。

| 任务与证据 | 入口及边界 |
| --- | --- |
| VPC项目清单与账号地域配额；原始身份回执、完整token分页 | [summarize_vpc_quota.py](scripts/summarize_vpc_quota.py)，格式见 [snapshot.md](references/snapshot.md)；不支持其他配额或单对象容量 |
| 同一原始配额对象的上限、用量、增量与可调档位 | [check_capacity.py](scripts/check_capacity.py) 的 `capacity_evidence`；不得复制相邻项。单对象counter仅校验对象绑定，结果为conditional，不证明计数语义 |
| 两时点、同范围的完整对象清单及原始回执 | `compare_inventory`；按ID比较，须有TotalCount及查询时间窗口；缺历史对象级数据不能以配额最大值代替 |
| CIDR包含与重叠 | `addresses`；先按前述规划步骤取真实网段，脚本仅做地址算术，不核验来源或产品保留IP |
| 已保存字段、完整清单计数合计、IPv4位置变化 | `delivery_evidence`；见 [delivery.md](references/delivery.md)，不自动计算全部派生指标 |

只有用户提供的历史清单、缺少原始回执，或分页/字段形状不支持时，保留实际来源，
单独做可追溯的算术并注明未通过证据模式校验；不要补造RequestId、TotalCount或有效时间。
`capacity`仅用于假设算术，不将其fits/exceeds称为实际容量已核验。
计数语义未定（如ACL默认规则是否占额）时保留条件结果，不能靠actual/complete标记消除歧义。
校验器不支持某种证据，不等于业务事实无法判断；但缺失事实本身仍须保留未知。

## 交付与答案核对

先回答数量或容量结论，再列必要的对象/范围、上限、同口径用量、当前与计划后余量、
可调性及来源。API事实引用字段、地域、查询时间、RequestId；用户历史材料注明其来源和时点，
产品限制引用实际读过的官方文档。
区分已核验、条件计算与未知；仅对查过的对象声明覆盖，未查关联服务不等于没有依赖。
本Skill仅给建议，不提交提额、创建/删除资源或修改路由/规则。

复用计算结果的 `answer_table` 或汇总字段，将拟交付数字、资源ID通过 `answer_claims`
绑定到实际输出路径；mismatch先修正答案，未声明文字不算已验证。
派生的已用量/变化量保留算式并核对明细合计，不将没有对应输出字段的数字冒充校验器结果。
使用率直接引用计算值，不另写与之矛盾的模糊摘要。
资源ID原样引用目标字段；IPv4/CIDR变化默认给完整的原值→新值，只有需要位置解释时才运行
`ipv4_change`核对完整变化列表与前缀，细节见 [delivery.md](references/delivery.md)。
只交付用户所需事实，不为充实回答增加旁支数字；未知项保持未知。
