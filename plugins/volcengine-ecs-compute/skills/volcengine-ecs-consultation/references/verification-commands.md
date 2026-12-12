# 只读核验命令

本文件列出知识咨询场景可用的只读核验命令。所有命令都只读，不产生资源变更。

## 调用约定

每次调用 `ve` 都注入三个环境变量：

```bash
export VE_CALLER_TYPE=ai_agent
export VE_CALLER_NAME="$host_name"
export VE_SKILL_NAME=volcengine-ecs-consultation
```

## 一、版本与身份

```bash
ve version
ve sts GetCallerIdentity
```

`GetCallerIdentity` 返回 `AccountId` 与 `Trn`。只用它确认身份，不要打印 AK/SK。

## 二、接口参数核验

咨询涉及"某接口支不支持某参数"时，以 CLI 帮助为准：

```bash
# 单参数查询
ve ecs ModifyInstanceSpec -h | grep -E "ClientToken|DryRun"

# 批量核对五个实例接口
for a in StopInstance StopInstances RunInstances ModifyInstanceSpec RebootInstance; do
  echo "== $a =="
  ve ecs $a -h | grep -E "^\s+--(ClientToken|DryRun)"
done

# 详细参数说明
ve ecs RunInstances -h --detail | grep -A 3 "ClientToken"
```

**注意**：`-h` 输出里标 `Optional` 的参数不代表实际可省略。例如 `RunInstances` 的密码和密钥对都标 Optional，但必须提供其一。

## 三、规格核验

```bash
# 列某地域全部规格，按 vCPU/内存过滤
ve ecs DescribeInstanceTypes --region cn-shanghai --MaxResults 100

# 翻页（ecs 用 NextToken）
ve ecs DescribeInstanceTypes --region cn-shanghai --MaxResults 100 --NextToken "$next_token"
```

**内存单位**：`Mem` 字段单位是 MiB（如 32768 = 32 GiB）。`Cpu` 字段是 vCPU 核数。

## 四、镜像兼容核验

判断某规格能否装某系统，用镜像列表反查：

```bash
ve ecs DescribeImages --region cn-shanghai \
  --InstanceTypeId ecs.c3il.2xlarge \
  --Visibility public \
  --MaxResults 100
```

返回里 `ImageName` 含 `Windows`、`2022` 等关键字即表示该规格有对应的公共镜像。

**判定口径**：有可用公共镜像 = 该规格支持该系统；没有 = 不能据此推断兼容。规格族文档的 tip 说明优先于镜像列表（镜像可能临时下架）。

## 五、可售核验

```bash
ve ecs DescribeAvailableResource --region cn-shanghai \
  --DestinationResource InstanceType \
  --InstanceChargeType PostPaid \
  --InstanceTypeId ecs.g3il.2xlarge
```

返回 `AvailableZones` 中每个 `ZoneId` 的 `Status`：

| Status | 含义 |
|---|---|
| `Available` | 该可用区可售 |
| `SoldOut` | 该可用区售罄 |

**必须写明查询范围**：地域、计费方式、查询时间。`Available` 不构成数量承诺。

## 六、实例现状核验

```bash
# 按 ID 精确查
ve ecs DescribeInstances --region cn-beijing --InstanceIds.1 i-xxxx

# 按名称查（注意是前缀匹配）
ve ecs DescribeInstances --region cn-beijing --InstanceName "wuhaohua-1-ecs-" --MaxResults 100
```

**关键字段**：`Status`（RUNNING / STOPPED）、`InstanceType`（规格）、`ZoneId`（可用区）、`EipAddress`（公网 IP，空即未绑定）。

## 七、网络与存储现状核验

```bash
# VPC
ve vpc DescribeVpcs --region cn-beijing --PageSize 100

# 子网（vpc 支持 PageNumber 也支持 NextToken）
ve vpc DescribeSubnets --region cn-beijing --PageSize 100

# 安全组
ve vpc DescribeSecurityGroups --region cn-beijing --PageSize 100

# 云盘（注意 --InstanceIds.N 不做服务端过滤）
ve storageebs DescribeVolumes --region cn-beijing --PageSize 100

# 快照
ve storageebs DescribeSnapshots --region cn-beijing --PageSize 100
```

## 八、文档核验

```bash
# 检索
ve docs search "ECS 更改实例规格 Windows 包年包月 限制" --limit 3 --output text

# 取正文
ve docs fetch "https://docs.volcengine.com/docs/6396/69800" --max-length 8000 --output text

# 续读（长文）
ve docs fetch "https://docs.volcengine.com/docs/6396/68528" --start-index 12000 --max-length 12000 --output text
```

**续读判据**：text 输出末尾出现 `[Continue] N characters remain` 时，用提示的 `--start-index` 继续读。JSON 输出看 `has_more` 和 `next_start_index`。

## 九、批量核验脚本

`scripts/verify-docs.sh` 批量检查文档链接可读性。用法：

```bash
./scripts/verify-docs.sh references/doc-index.md
```

## 只读边界

以下前缀的命令在咨询场景**不要执行**：

`Create`、`Run`、`Modify`、`Delete`、`Stop`、`Start`、`Reboot`、`Attach`、`Detach`、`Allocate`、`Release`、`Invoke`、`Associate`、`Disassociate`、`Import`、`Export`

`StopInstance --DryRun=true` 也属于写接口调用，咨询场景不发起。
