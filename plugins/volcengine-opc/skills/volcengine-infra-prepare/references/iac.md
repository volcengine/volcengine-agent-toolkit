# 全量 Terraform 编排

规划子 Agent 在架构/规格确定时立即返回最终范围/运行时摘要，不等模板文件全部写完；主 Agent 与完整同方案报价一起就绪的同轮展示/询问。授权即派发 fresh context 平级云工人，模板仍补齐时工人仅等待交接；规划者完成后停止修改并交出实际目录/tfvars/state 唯一写入权，工人立即执行，不得并发修改。running/failed/unknown 沿既有记录保存，保留 state，不重复工人/apply、盲重试或删除；范围/费用变更只在受影响写入前确认受影响项。

默认资源组合为 ECS + AS + EIP + TOS + MySQL + CP，沿统一模板和已有脚本执行。使用同一 Terraform 根模块和 state 管理网络、AS 组/配置/启用、MySQL 和 TOS 桶，ECS/EIP 由 AS 派生；terraform_apply.py 在 apply 后上传业务包，CP 对象与发布由 cp_release.py 管理。KMS 继续作为不询价的凭据依赖，由既有脚本配置，模板只引用非秘密标识；实例运行角色及绑定按下述脚本分工处理。

AS/配置/启动模板/密钥对及启用继续沿统一 Terraform；只有实例运行角色/权限及 ECS 绑定交给 [scaling_role.py](../../volcengine-infra-deploy/references/scaling-role-script.md)，覆盖下述同模板规则中的实例运行角色部分。保留 AS 定义，输出实际 scaling_group_id 后创建角色并绑定成员；脚本只查询 AS，不创建或修改组，不双重创建同一运行角色。

- 伸缩组模式由 Terraform 管理组、实例配置、激活和启用依赖，ECS/EIP 由控制器派生。初始 0/1/10、无伸缩策略仍沿默认方案。禁止基础网络 Terraform 加原生 ve 创建组/配置的混合方案。所选 provider 暂不支持某项时，修正受支持的模板/provider 方案或报告具体缺口，不能静默改走 CLI。
- 每次交付全部新建网络、MySQL、AS、存储和实例角色，使用新 state；禁止 data/已有 ID/import 接管历史云资源。ECS/EIP 由本任务 AS 新派生，不重复声明。仅同一任务失败续跑保留原 state 和本任务对象；volcengine-app-ops 管理后的容量不在资源重放时重置为初始值。
- MySQL 与 AS 仅依赖各自实际网络和权限，满足依赖后在同一次 apply 中并行创建。不要用模块级 depends_on 或在启动模板中引用未就绪的 MySQL 端点使整组实例等待；确实依赖数据库的业务启动保留在 CP 发布阶段。
- 使用 provider 0.0.79 时，安全组在本 VPC 两个子网完成后创建；子网依赖只解决并发 VPC 变更，不能替代安全组自身就绪等待。该 provider 无独立规则资源，部署脚本在同根模块/state 先定向 apply 安全组（security_group_rules_ready=false，不传业务规则），等待 10 秒后通过 ve vpc DescribeSecurityGroups 查询本组 Status=Available，再完整 apply（变量=true）配置规则及剩余资源。CLI 只读，不创建或修改安全组；未就绪阻止规则更新，保留 state 重跑。已有安全组不再次执行 false 阶段，避免撤回已配置规则。
- 同 VPC 应用子网先建、数据库子网再建；安全组、启动模板、AS 和 MySQL 等待全部子网完成。AS 登录密钥在同一模板新建，启动模板显式引用 key_pair_name、keep_image_credential=false，AS 依赖该密钥与启动模板；不依赖镜像内旧凭据或补开 SSH。
- 平台会自动添加默认出站规则。示例不显式声明 egress_permissions，使用 provider 的 Optional+Computed 回读保留平台规则，避免显式全部放行规则与默认规则冲突；不通过 ignore_changes=all 掩盖入站等配置差异。若需要限制出站，先按实际完整规则契约设计，不直接加一条同义的 allow-all 规则。
- MySQL super_account_password 的官方要求为 8–32 字符，至少包含大写、小写、数字、允许特殊字符中的三类；特殊字符为 !@#$%^&*()_+-=,.&?|/。模板以 variable validation 强制校验长度、字符集和类别，安全组前置条件引用该变量，确保首次定向 apply 也先校验密码。自动生成使用 24 位允许字符且覆盖四类；这是生成约定，平台长度上限仍是 32。密码不截断、不回显，不在已创建实例上自动更换。
- MySQL 默认 mysql_instance_type=SingleNode，只创建 1 个 Primary 节点，mysql_primary_zone_id 与 ECS/AS zone_id 独立。明确选择 DoubleNode 时才必填 mysql_secondary_zone_id 并增加 Secondary；数据库子网仍随主库区，保留全部子网依赖，不继承历史选区。
- 售罄是实时库存限制，C/D 只作为本次历史恢复样例，不代表永久可用。资源选型时沿当前官方规格/库存结果选择节点可用区；ListZones 只能列出地域可用区，不能证明目标规格有库存。不新增重复预检；apply 遇到明确售罄时，只调整尚未成功创建数据库的主备可用区和对应子网后沿原 state 重跑，保留已创建 ECS/AS。若数据库已创建，先按实际变更范围处理迁移/替换，不能将售罄恢复规则用于自动删库。
- 首次 apply 前补齐 CP 初始包的新私有 TOS 桶；需要 STS 上传时，同根模块创建新 IAM 策略和角色。桶级权限限定 `tos:HeadBucket` / `tos:ListBucket`，对象级权限限定本桶制品前缀的 `tos:PutObject` / `tos:GetObject`；信任策略使用本任务实际执行身份，不照搬历史账号或角色。provider 0.0.79 的 IAM role 通过 `policies` 中的 `policy_name` / `policy_type` 关联新策略。上传角色不替代业务实例的 KMS 角色。
- MySQL 默认新建单节点并等待真实就绪；已明确选择高可用或已有双节点实例时不为加速自动降级，也不因默认变化替换现有数据库。
- 使用官方基础镜像，准备阶段将实际 OS/架构及已知 Python 版本同步给后端，据此准备兼容依赖和启停脚本；image_id 不保证 Python 3.12。额外解释器沿原主机准备流程在 CP 首发前完成，不替换系统 Python；不依赖历史自定义镜像，不包含凭据。
- 沿用锁定 provider 与[授权 profile](provider-auth.md)，新任务使用独立 backend/state 和 workspace。首次生成所需资源定义时按官方契约写字段；部署失败再核对错误对应 schema，不为正常执行新增完整 schema 审计。
- 输出实际 region、VPC/子网、实例/组 ID、EIP 地址、MySQL 私网端点及非敏感存储引用。凭据原值不写源码、tfvars、报告或上下文；state 和执行日志在受限存储。
- CP 工作区、主机组、托管应用、流水线，以及主机安装和应用采集配置按各自发布/运维手册实施。它们不替代模板中的 ECS、数据库、网络、存储等基础资源。
- 正常后置部署可同脚本 apply/上传。提前授权先 --directory 省略 --artifact；资源 ready、角色/必需采集/运行时 prepared、真实候选及同版源码 gate/报告处理齐备后，同目录/state --upload-only --artifact，不再 apply/重建；uploaded/reused 且明确试部署同意后 CP 发布，不等本地测试/功能确认/五类最终文档。历史资源-only 授权不含 CP。模板输出 tos_bucket/tos_endpoint/region，原 SDK 上传私有 Binary，不以 content/base64 伪装 tar.gz 或引入 provisioner。
- 资源已就绪后仅更新包或重试上传，调用同一 terraform_apply.py --upload-only --artifact，读取同目录已有输出并上传，不再 init/apply 或刷新云端 state。基础设施有实际变化时才重新 apply；新包引用与 CP 版本同步。

完整上云由 volcengine-app-prepare 的独立 Terraform 子 Agent 仅从插件内 `volcengine-infra-prepare/assets/ecs-mysql-eip-as` 首次复制到 `.runtime/infra/<任务目录>` 并适配；不要只按文字重新生成。volcengine-infra-prepare 接收同一目录，只补缺失或变化项，volcengine-infra-deploy 直接传 `--directory` 执行，不传 `--template` 再复制。直接进入资源规划且没有任务模板时才从同源复制；已有目录续跑不覆盖，插件模板缺失时直接报错。

模板可以在确认前生成，但文件完成不是提前提问前置。架构/规格和完整报价就绪即按[提前规则](../../volcengine-infra-validate/references/execution-contract.md#可选提前资源初始化默认-off)询问，授权即派发工人；模板交接后才调用 [terraform_apply.py](../../volcengine-infra-deploy/scripts/terraform_apply.py) 显式传 --profile、省略 --artifact，沿身份刷新 → init → 安全组时序 → 完整 apply；候选/gate/资源准备齐备后 upload-only 与 CP 试部署并行本地测试。未获提前授权则沿正常后置确认。安全组等待仍为必要时序，不追加独立预检，失败保留同 state。

使用 `.runtime/cache/providers` 插件缓存目录，通过 --plugin-cache-dir 复用 provider 下载；保留锁文件和已有 provider 版本，同一缓存不要并发执行多个 init。并发默认 10，仅有实际证据时调整 --parallelism，不同时运行多个 apply 操作同一 state。脚本返回身份刷新、init、apply、TOS 上传和总耗时，云端资源创建仍需等待真实就绪。

按本任务 tfvars 的 region/profile 显式查询实际 AS 成员、ECS/EIP 和 MySQL，避免默认地域导致空结果。原生 ecs/vpc/autoscaling/sts 命令按 `--help` 使用 PascalCase 参数；RDS/CP 等支持 JSON body 的接口沿各自契约，不把 `--body` 通用于所有服务。

[Terraform 并发](https://developer.hashicorp.com/terraform/cli/commands/apply#parallelism-n) · [依赖关系](https://developer.hashicorp.com/terraform/language/meta-arguments/depends_on)
