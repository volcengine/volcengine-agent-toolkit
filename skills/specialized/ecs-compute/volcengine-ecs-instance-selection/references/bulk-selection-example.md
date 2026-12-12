# 批量选型与实时可售查询示例

适用于"有哪些规格符合、各区能不能买、总量多少"这类批量选型问题。单点兼容判断
（某规格能不能装某镜像）属产品规则咨询，走 `volcengine-ecs-consultation`。

## 题面

> 我们准备在上海分批上线 5 万台 Windows Server 2022 云服务器，每台 8 核、32 GiB，
> 按量付费，至少放在两个可用区。帮我查一下有哪些规格符合、分别在哪些区可售。
> 我明天要跟售前谈交付，也帮我列一下，还得请他们确认哪些信息，才能定下每个区的
> 台数和上线时间。

## 判定路径

1. 形态：批量选型 + 实时状态，必须带查询口径
2. 硬约束：地域 cn-shanghai、8 vCPU、32 GiB、Windows Server 2022 公共镜像、
   按量计费、≥2 可用区
3. 三步查询：`DescribeInstanceTypes` → `DescribeImages --Visibility public` →
   `DescribeAvailableResource`
4. 交付边界：可售不构成数量承诺，台数与窗口需售前确认

## 作答

> 按 2026-11-13 的只读查询，上海满足 8 vCPU / 32 GiB 且有 Windows Server 2022
> 公共镜像的规格共 16 个，其中在至少两个可用区可售的有 9 个：
>
> | 规格 | 可售可用区 |
> |---|---|
> | ecs.e-c1m4.2xlarge | a、b、c |
> | ecs.g1ie.2xlarge | a、b、c |
> | ecs.g3al.2xlarge | a、b、c、e |
> | ecs.g3il.2xlarge | a、b、c、e |
> | ecs.g3ine.2xlarge | a、b、c、e |
> | ecs.g4i-flex.2xlarge | a、b、c |
> | ecs.g4i.2xlarge | a、b、c |
> | ecs.g4il.2xlarge | a、b、e |
> | ecs.hfg2.2xlarge | a、b |
>
> 排除项：
> - `ecs.g1ve.2xlarge`、`ecs.g3a.2xlarge`、`ecs.g3i.2xlarge`：无 Windows Server 2022 公共镜像
> - `ecs.d2s.2xlarge`、`ecs.g4al.2xlarge`、`ecs.g4ale.2xlarge`、`ecs.g4als.2xlarge`、
>   `ecs.g4il-flex.2xlarge`、`ecs.hfg3il.2xlarge`、`ecs.hfg4i.2xlarge`：仅 1 个可用区可售
>
> 查询口径：cn-shanghai、按量计费（PostPaid）、规格级可售状态、2026-11-13。
> `Available` 表示当前可售，**不构成数量承诺**。
>
> 需要售前确认的：
> 1. 每个候选规格在各区的实际可交付台数（可售 ≠ 有 5 万台库存）
> 2. 账号在上海的 vCPU 配额与剩余额度
> 3. 分批节奏与每批的上线时间窗口
> 4. 是否需要预留实例或容量保障
> 5. 5 万台规模下的公网带宽与镜像拉取方案
>
> 依据：[计算型实例规格族](https://docs.volcengine.com/docs/6396/68528)

## 易错点

- 用固定库存样例代替实查
- 用可用区总体状态替代规格级状态
- 只说"有 16 个规格符合"，漏掉"至少两个可用区"这个硬约束
- 保证 5 万台的交付能力
- 不写查询时点，让结论看起来长期有效
- 查镜像时漏 `--Visibility public`，把 marketplace 镜像当公共镜像证据
