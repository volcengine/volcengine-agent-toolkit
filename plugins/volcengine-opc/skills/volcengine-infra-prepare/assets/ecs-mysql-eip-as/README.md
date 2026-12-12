# ECS + MySQL + EIP + AS 可替换参数模板

复制整个目录，每次新交付使用新目录、新 state 和唯一 `name_prefix`。修改 `terraform.tfvars`，向部署脚本提供已准备的业务包，一次调用完成 `init → 安全组创建/等待/查询 → 完整 apply → TOS 上传`。Terraform >= 1.5，provider 固定为 `volcengine/volcenginecc 0.0.79`，认证使用已有授权 `ve` CLI profile；模板不包含 AK/SK。

本示例随插件保存在 `skills/volcengine-infra-prepare/assets/ecs-mysql-eip-as`。资源规划仅从该目录复制完整示例并修改参数；部署脚本传 `--template ecs-mysql-eip-as --directory "<尚不存在的新目录>"` 也会自动复制，模板缺失时直接报错。已有任务保留原目录，不再传 --template。插件内示例调用脚本的相对路径为 `../../../volcengine-infra-deploy/scripts/terraform_apply.py`。

本例的 AS/启动模板/密钥对及启用继续由 Terraform 管理，保留这些定义。运行角色/权限及 ECS 绑定交给 [实例角色脚本](../../../volcengine-infra-deploy/references/scaling-role-script.md)，传入本例实际输出的 scaling_group_id；脚本不创建或修改 AS。后续新增成员执行 --reconcile 补绑。

安全组按“两个子网完成 → 创建不带业务规则的组 → 等待 10 秒 → 查询本组状态为 Available → 配置规则”执行。CC provider 0.0.79 没有独立规则资源，因此脚本先定向 apply 安全组（`security_group_rules_ready=false`），查询通过后完整 apply（`true`）。所有写操作仍为 Terraform，同模板/state；CLI 只查询状态。未就绪时停止，保留 state 重跑。已有 state 中的组不再次关闭规则，仍在本次配置前等待并查询。10 秒是本次恢复经验的等待值，不是平台保证的就绪时限。

通过部署脚本执行，不直接裸跑 terraform apply；`security_group_rules_ready` 默认 false，由脚本在状态确认后覆盖为 true，不能手工提前开启。适配时如更改安全组资源地址，给脚本传 `--security-group-resource "<实际地址>"`；不删除控制变量。

安全组默认出站由平台自动添加，模板不再显式声明同义的全部放行 `egress_permissions`；provider 以 Optional+Computed 回读保留默认规则，避免读回多出一条规则。应用入站继续由 Terraform 管理。若业务需要限制出站，应另按完整规则设计配置，不追加重复的默认规则，也不忽略整个安全组的变化。

## 创建范围

| 资源 | 默认值 |
|---|---|
| VPC / 子网 | 新建 1 个 VPC、应用及数据库各 1 个子网 |
| 安全组 | 新建；仅开放应用 TCP 80，出站允许，未开放 SSH |
| AS | 新建并启用，最小 0 / 期望 1 / 最大 10，无自动扩容规则 |
| 启动模板 | 新建，包含 ECS 规格、镜像、系统盘、安全组及 EIP 配置 |
| ECS 密钥对 | 同模板新建，满足实例登录凭据要求；未开放 SSH |
| ECS / EIP | AS 自动新建，按量 ECS，每台新建 BGP EIP，默认 5 Mbps 按流量计费 |
| MySQL | 默认新建单节点 MySQL 8.0，独立选区，示例 1C2G、100 GiB；高可用需显式选择 |
| MySQL 白名单 | 新建，仅允许应用子网 CIDR，未创建数据库公网地址 |
| TOS 制品桶 | 同模板新建 private 桶，默认名称为 name_prefix 加 -artifacts；apply 后脚本上传业务包 |

MySQL 与 AS 没有相互依赖，网络就绪后在同一次 apply 中按各自依赖并行创建。ECS/EIP 不独立重复声明。同 VPC 应用子网先建、数据库子网再建；安全组、启动模板、AS 与 MySQL 显式等待两个子网完成，避免并行 VPC 变更。启动模板引用新 key_pair_name，AS 显式等待密钥和启动模板。TOS 桶不依赖数据库或 AS，可并行创建。CP 制品实例及仓库可在后续发布中复用；需要的 IAM 等依赖补充在同一 Terraform 根模块，CP、采集端和应用发布沿原阶段脚本执行。

## 修改参数

```bash
cp terraform.tfvars.example terraform.tfvars
```

必须替换 `name_prefix`、`profile`、`image_id`，并按目标地域调整 `region` 与 ECS/AS 的 `zone_id`。MySQL 默认 `mysql_instance_type=SingleNode`，只需独立指定 `mysql_primary_zone_id`，数据库子网随该区。明确选择高可用时设置 `DoubleNode` 并填写 `mysql_secondary_zone_id`；模板才创建备用节点，费用随之按 2 节点核价。镜像、规格及可用区以当轮官方资源为准；示例规格不代表实时库存。新建 MySQL 在目标主可用区当前可售、满足数据需求的套餐中选择最小规格并写入 `mysql_node_spec`；ECS 系统盘按所选镜像、实例规格和盘型限制选择满足运行需求的最小可用容量并写入 `ecs_system_disk_gib`。已有双节点实例沿原类型及配置恢复，不因新默认值自动降级或替换。

样例 C 区及可选备用 D 区只源于历史恢复，不保证当前库存。ListZones 不能确认节点规格库存。新交付按单节点方案独立选区；旧双节点任务保留原主备区和显式 DoubleNode 配置。数据库尚未创建时，售罄仅修复其选区和对应子网，不将 ECS/AS 一并迁区；已创建数据库的迁移或替换按实际数据与授权范围处理。

选择 `image_id` 时同步官方操作系统和 CPU 架构给后端，按实际 Python 版本准备依赖；本模板不安装或保证 Python 3.12。Ubuntu 24.04/Python 3.12 是可选组合；CentOS 9/Python 3.9 需使用兼容依赖，或提前在原主机准备流程安装独立的目标解释器。启动脚本先核对解释器版本再离线安装依赖，不替换系统 Python。未知运行时不能当作已具备。

公网计费参数是 **启动模板的数值枚举**：`eip_billing_type=2` 为按带宽，`3` 为按流量。两者均产生费用，Mbps 是带宽上限。数据库密码不写入 tfvars，由 Terraform 隐藏输入或受控进程环境提供；密码要求 8–32 字符，至少包含大写、小写、数字、特殊字符中的三类。

模板已将密码规则落实为变量 validation，包括允许字符集 `!@#$%^&*()_+-=,.&?|/`，不允许空格、中文或其他特殊字符。安全组前置条件引用密码变量，因此首次定向创建阶段也会在云端写入前报错；错误不显示密码原值。自动生成约定为 24 位允许字符并覆盖四类，不能直接沿用超长 API Key/Token 的生成结果，也不能截断密码或自动更换已创建实例密码。官方要求见 [Provider 0.0.79 的 super_account_password](https://github.com/volcengine/terraform-provider-volcenginecc/blob/v0.0.79/docs/resources/rdsmysql_instance.md)。

Terraform state 会保存数据库密码和云端生成的密钥对私钥；它们不在模板输出中展示。执行目录、state 与完整日志必须限制访问，不上传到报告或仓库。首次云端执行补齐了新建密钥对依赖，避免 AS 因没有 ECS 登录凭据而无法创建成员。

## 直接执行

在复制后的模板目录调用已有 OPC 脚本；执行会创建收费资源，规格和费用按最终确认的参数。在受控终端提供 `TF_VAR_mysql_password`，避免命令行或文件包含密码；bash/macOS 示例：

```bash
umask 077
read -r -s -p "MySQL password: " TF_VAR_mysql_password
export TF_VAR_mysql_password
python3 ../../../volcengine-infra-deploy/scripts/terraform_apply.py \
  --directory "$PWD" --output-parent /tmp \
  --profile "<与 terraform.tfvars 中一致的已授权 profile>" \
  --var-file "$PWD/terraform.tfvars" \
  --plugin-cache-dir "$HOME/.cache/opc-terraform-providers" \
  --artifact "<已准备好的业务部署包绝对路径>"
unset TF_VAR_mysql_password
```

上述相对脚本路径适用于插件内示例目录；复制到其他位置时替换为插件脚本的绝对路径。要求 Go >= 1.20，包内 helper 锁定官方 Go SDK 1.2.69，执行 `RefreshCliCredentials → init → apply -auto-approve`。有效会话直接使用，过期的 console-login/SSO 身份由 SDK 续期并更新私有缓存；不导出临时 AK/SK/Token。刷新失败不启动 Terraform。`--profile` 同时覆盖 tfvars 的 profile，子进程移除优先级更高的静态凭据环境变量，provider 仍通过该 profile 在长操作期间自动续期。脚本记录 identity_refresh/init/apply/total 耗时，输入参数即应为已确认的部署规格与范围。

完整交付使用 `--artifact`，脚本在 apply 后读取 tos_bucket/tos_endpoint/region，通过官方 TOS SDK 完成 private 上传；默认路径为 artifacts/sha256/文件名，也可传 --artifact-key 指定版本路径。解释器先按 volcengine-infra-deploy/scripts/requirements.txt 安装依赖。当前 CC provider 的 tos_object 仅支持文本，二进制上传由同一部署脚本完成，不写入 Terraform state。相同桶、路径与摘要的成功上传记录在同任务恢复时直接沿用，不重复上传。

脚本输出 artifact.bucket/key/region/sha256 和 artifact_upload 耗时；服务部署直接将 Region/Bucket/Path 填入 CP 的 CustomTos 配置，再通过 CP 脚本创建应用与流水线，最后验证入口并触发。省略 --artifact 只适用于独立资源创建。

资源已成功创建，仅修正业务包或重试上传时，用同一个脚本跳过基础设施操作：

```bash
python3 ../../../volcengine-infra-deploy/scripts/terraform_apply.py \
  --directory "$PWD" --output-parent /tmp --profile "<已授权 profile>" \
  --upload-only --artifact "<修正后的业务部署包绝对路径>"
```

此模式要求同目录已有 `tos_bucket/tos_endpoint/region` 输出，不执行 init、apply、state refresh 或安全组等待，也不需要数据库密码。仍刷新上传身份、复用摘要记录并返回上传结果；新包使用新摘要路径，CP 同步新版本和对象引用。缺输出时先处理本任务真实资源状态，不能用此模式创建资源；基础设施本身有变更时才沿原 apply 路径。

provider 下载慢时可临时使用目录中的官方镜像配置：

```bash
export TF_CLI_CONFIG_FILE="$PWD/terraformrc.example"
```

设置后重跑上述 OPC 脚本，仍先刷新身份再执行 init/apply，无需单独 plan、预检或分步创建。

同一 state 不同时运行多个 apply；失败时保留当前目录和 state，修复对应参数后再执行 apply。新交付使用新目录，不能通过仅修改前缀来复用历史 state。

已创建但未写入 state 的 MySQL 必须先核实本任务归属再 import。Provider 0.0.79 导入时不回读部分创建字段，包括超级账号/密码、端口、白名单 ID 和 `charge_detail.number`，直接沿原配置 apply 可能误判需要替换。保留删除保护；仅在这些实际值已核实后，为该恢复目录添加限定字段的 lifecycle override 与 `prevent_destroy`，不将恢复例外用于新任务或关闭删除保护来通过部署。

## 输出与边界

`terraform output` 提供 VPC、子网、安全组、启动模板、伸缩组、MySQL ID 和私网连接地址，不输出密码。AS 为异步控制器，伸缩组创建成功不等于 ECS/EIP 已全部就绪；实际成员与公网地址通过官方 CLI 查询本次 `scaling_group_id`，后续 CP 仅关联实际新成员。AS 期望容量在创建后忽略外部变更，避免运维扩容被下次 apply 重置；如需由 Terraform 调整容量，先移除 `ignore_changes` 中该项。

需要查看实际 AS 成员时，将参数替换为本次输出：

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME=trae VE_SKILL_NAME=volcengine-cli \
  ve autoscaling DescribeScalingInstances \
  --profile "<与tfvars一致的profile>" --region "<与tfvars一致的region>" \
  --ScalingGroupId "<terraform output -raw scaling_group_id的结果>" \
  --PageNumber 1 --PageSize 100 --output json
```

成员的 ECS ID 可再通过 `ve ecs DescribeInstances` 查询实际 EIP；这是按需查看资源的命令，不是模板额外执行的创建步骤。

本阶段准备资源并上传制品，不安装业务服务或创建应用数据库/schema；开放应用端口不代表入口已有服务。选择支持云助手的官方镜像，后续主机准备使用云助手，应用安装交给 CP。默认开启 MySQL 删除保护；释放该实例前需明确关闭保护并确认数据处理方式。

2026-12-07 已在北京 A 区完成真实创建：当时模板单次 apply 新增 9 个 Terraform 资源，AS 进一步派生 1 台 RUNNING ECS 和 Attached EIP，MySQL 达到 Running；该记录不含本次新增的 TOS 桶和上传集成。使用 `default` profile、官方 veLinux 2 镜像 `image-yd6lmt386vgqef1r7xpu`、`ecs.g4i.large` 和双节点 `rds.mysql.c.s.1c2g`。缓存 init 0.233 秒，apply 231.569 秒；MySQL 创建 197 秒、AS 创建并启用 126 秒，二者按实际依赖并行。该次结果不代表其他地域、镜像、库存或账号权限已验证。

压缩包不包含平台专用缓存、lock、state 或凭据，首次 init 会生成所用平台的锁文件。官方 IaC 的旧 AS 样例验证的是停用零容量组；本模板的启用 0/1/10、ECS/EIP 派生已在上述本次环境单独验证。

## 官方依据

- [Provider 0.0.79 源码及认证](https://github.com/volcengine/terraform-provider-volcenginecc/tree/v0.0.79)
- [TOS 桶](https://github.com/volcengine/terraform-provider-volcenginecc/blob/v0.0.79/docs/resources/tos_bucket.md) · [CC TOS 对象二进制限制](https://github.com/volcengine/terraform-provider-volcenginecc/blob/v0.0.79/docs/resources/tos_object.md) · [官方 Python TOS SDK](https://github.com/volcengine/ve-tos-python-sdk)
- [AS 伸缩组与启用字段](https://github.com/volcengine/terraform-provider-volcenginecc/blob/v0.0.79/docs/resources/autoscaling_scaling_group.md)
- [ECS 启动模板及 EIP 数值枚举](https://github.com/volcengine/terraform-provider-volcenginecc/blob/v0.0.79/docs/resources/ecs_launch_template.md)
- [MySQL 实例字段](https://github.com/volcengine/terraform-provider-volcenginecc/blob/v0.0.79/docs/resources/rdsmysql_instance.md)
- [MySQL 白名单](https://github.com/volcengine/terraform-provider-volcenginecc/blob/v0.0.79/docs/resources/rdsmysql_allow_list.md)
- [官方 IaC 样例与限制](https://github.com/volcengine/volcengine-agent-toolkit/tree/main/plugins/volcengine-service-support/skills/volcengine-iac)
