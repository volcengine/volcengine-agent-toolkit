---
name: volcengine-infra-deploy
description: 使用 Terraform 创建 OPC 基础资源并通过脚本上传 TOS 制品。用于资源部署及失败后的继续执行。
metadata:
  display_name: 资源部署
  display_description: 创建资源并上传制品，再交 CP 服务部署。
---

# 资源部署

遵守[关键约束](../volcengine-infra-validate/references/constraints.md)，全部基础资源由同一 Terraform 模板管理。

默认 ECS 接收 volcengine-app-prepare 实际构建归档的 tar.gz 候选或已验收同版包；候选不称已验证。提前授权先不传 `--artifact` 创建资源，候选/源码 gate 及准备齐备后 upload-only；本阶段不构建、加载或推送业务镜像。ECS OS 镜像由原 Terraform 管理。

AS/配置/启动模板/密钥对及启用仍按下述 Terraform 路径执行。仅实例运行角色/权限及绑定使用 [scaling_role.py](references/scaling-role-script.md)，传 --scaling-group-id 接收实际 Terraform 输出，一次创建新角色/策略并绑定派生 ECS；脚本只查询 AS，不创建或修改组。后续扩容用 --reconcile 或存活的 --watch 补绑，未确认角色的成员不交给应用发布。该脚本只替代下文实例运行角色的 Terraform 管理要求。

## 步骤 1 · 创建资源并上传制品

这是 Skill 调度与确认规则，不是既有 `terraform_apply.py` 的宿主硬阻断，也不新增可执行审批门禁或审批框架。 volcengine-app-prepare 步骤 5 等待功能确认、结束或暂停主轮次不取消已授权且运行中的资源工人，也不放弃其跟踪；独立开发/测试继续推进。主 Agent 在结束或暂停前，沿既有 `delivery-confirmations.md` 与 `execution-state.json` 的现有结构保存可恢复的工人/任务标识及原 Terraform 目录、state、状态/结果与证据位置引用，后续先恢复跟踪原工人/任务，不因主轮次结束重复派发；不新增字段/schema。

主 Agent 在确定架构/资源规格与同方案完整报价齐备同轮必须展示并询问资源创建及候选试部署，不等模板/构建/本地测试/功能确认/最终文档。明确同意即 fresh context 平级派发唯一云工人，模板未齐时仅该工人等交接；规划者停止修改并交出同目录/tfvars/state 写入权后，工人立即以下方 --directory 省略 --artifact 创建获准资源，沿 `scaling_role.py` 及 volcengine-app-ops prepare-collectors，不受 Prepare/步骤 5 暂停影响。按[提前授权规则](../volcengine-infra-validate/references/execution-contract.md#可选提前资源初始化默认-off)区分资源-only 与试部署同意，否/无答复/含糊不云写入，正常后置路径仍可另行授权。

接收 volcengine-app-prepare 已准备、volcengine-infra-prepare 已补差并确认的同一 Terraform 目录和参数文件，完整 OPC 的目录位于 `.runtime/infra/<任务目录>`，直接作为下方 IAC_DIR 和 TFVARS；直接从 volcengine-infra-prepare 首次准备的模板也沿该目录执行。不重新复制模板、重选规格或重算未变报价，不另建根模块或切换 state；仅补缺失或变化项，影响费用或实施范围时先取得对应确认。统一模板覆盖全部新建的 ECS + MySQL + EIP + AS，接收本任务新建 KMS 引用及实例角色配置；CP 所需的新私有 TOS 桶和需要的 STS 上传角色也在首次 apply 前纳入同根模块。新任务在准备好的目录使用独立 state，失败续跑沿同一 state；新建 MySQL 与 AS 按[实际依赖](../volcengine-infra-prepare/references/iac.md)并行创建，ECS/EIP 由新 AS 派生。具体规格、费用和实施范围确认后执行：

```bash
python3 scripts/terraform_apply.py --directory "$IAC_DIR" --output-parent "$PRIVATE_DIR" \
  --profile "$VE_PROFILE" --var-file "$TFVARS" --plugin-cache-dir "$PLUGIN_CACHE_DIR" \
  --artifact "$DEPLOY_PACKAGE"
```

开始 init 前脚本调用官方 Go SDK 1.2.69 的 `RefreshCliCredentials`，有效会话直接使用，过期临时身份自动续期并按 SDK 协议更新私有缓存。要求 Go >= 1.20；续期失败不启动 Terraform。`--profile` 同时覆盖 Terraform 的 profile 变量，子进程移除优先级更高的静态凭据环境变量；不回显或导出临时 AK/SK/Token。模板不写显式静态凭据。

创建 RDS 前保留主干密码策略要求，校验管理员和数据库账号密码；模板通过变量 validation 在写入前校验长度、允许字符和复杂度，不符合时只重新生成尚未创建实例的密码并写回受限存储，不打印原值或自动更换已创建实例密码。

仅尚无准备模板的新目录可以传 `--template ecs-mysql-eip-as` 直接复制插件示例；已有 volcengine-app-prepare 或 volcengine-infra-prepare 准备的目录只传 --directory，不传 --template 重复制。模板声明 security_group_rules_ready 后脚本自动启用安全组时序：先定向 apply 本组且不传业务规则，等待 10 秒，经 CLI 查询确认 Available，再完整 apply 设置规则及剩余资源。两次 apply 同一模板/state，所有写操作仍由 Terraform 管理。已有组不执行关闭规则的第一阶段；未就绪时保留 state 重跑。不直接执行裸 terraform apply 绕过该时序。安全组地址默认为 volcenginecc_vpc_security_group.app，适配时改名则通过 --security-group-resource 指定。

默认传 --artifact 时，同一次脚本调用在 apply 成功后读取 `tos_bucket`、`tos_endpoint`、`region` 三个 Terraform 输出，通过官方 TOS SDK 上传当前业务包，ACL=private。Cloud Control provider 0.0.79 的 tos_object 仅支持文本，不能直接管理 tar.gz 二进制；桶由 Terraform 创建，二进制上传由本阶段脚本完成，不使用 provisioner。解释器依赖按 scripts/requirements.txt 安装。默认对象路径为 `artifacts/<sha256>/<文件名>`，需要指定版本路径时传 --artifact-key。

安全组定向 apply 后根模块输出可能尚未写入 state；就绪查询的地域由 `terraform console` 使用同次 `--var-file` / `-var` 求值 `var.region`，不依赖此时的 region 输出。完整 apply 后的制品上传仍使用模板已有的 region 输出，不硬编码地域。

提前资源创建不传 --artifact。真实构建候选、同候选满足[源码安全检查完成条件](../volcengine-app-prepare/references/sdlc-scan.md#返工后的用户选择与完成条件) 及既有安全报告展示处理、实际资源 ready、角色绑定、必需 collector/运行时 prepared 后，立即以下方 --upload-only 上传；artifact.status=uploaded/reused 且明确试部署授权后交 CP，不等本地文字测试、功能确认或五类最终文档。候选先到而源码安全检查未完成只挂起上传/发布，资源继续；候选不记已验收，最终交付另须本地验证/用户接受与同候选上线证据。相同桶/路径/sha 的成功上传直接复用；新候选只补受影响 gate/验证及 upload-only，不重跑 apply。历史资源-only 同意不扩展为 CP，补同意不重复同范围费用确认；基础设施/费用变化只确认受影响项再写入。

```bash
python3 scripts/terraform_apply.py --directory "$IAC_DIR" --output-parent "$PRIVATE_DIR" \
  --profile "$VE_PROFILE" --upload-only --artifact "$DEPLOY_PACKAGE"
```

`--upload-only` 必须指定已有目录和业务包，不能传 --template。脚本仅刷新身份、读取已有 tos_bucket/tos_endpoint/region 输出并上传；不执行 init、apply、state refresh 或安全组操作，不触发 MySQL 计费字段差异校准。缺输出明确失败，不能借此模式创建基础资源。返回 status=upload-only，init/apply/security_group 耗时为 0；CP 随后使用本次包版本与上传引用。

## 步骤 2 · 错误修复

主 Agent 收到 ready/completed/failed/unknown 即处理和短报，再等待人工答复；异步 pending 不取消获准命令，用户明确停止优先。命令 deadline 与人工等待独立，部分完成沿原 state/任务续未完成项。宿主不能自动恢复时说明需下一轮跟踪，不新建轮询/主机循环或重复云写入。

PLUGIN_CACHE_DIR 使用 `.runtime/cache/providers`，已有共享下载缓存可只读复用，默认并发 10，不增加全量检查。资源创建期间开发归档候选/CP 草稿，资源未 ready 不创建 CP；准备及候选/gate 条件齐备即在授权内试部署，不等本地验收。错误仅修原模板/state，授权、实际阶段、任务、候选与 running/ready/failed/unknown 沿既有确认及 execution-state 引用，不新增字段/schema。失败/未知保留 state/资源，先查原任务，不重复工人/apply、盲重试或删除；暂停主轮次不取消已授权工人，开发测试继续。

缺少无关配置时，不中断仍在等待创建的资源；本任务未入 state 的资源先查明结果再恢复。安全组冲突、MySQL import 误替换按[失败修复](references/apply-recovery.md)处理，保留删除保护，不删除重建。

## 步骤 3 · 交接采集准备与应用发布

提前模式在资源 ready 时立即沿 volcengine-app-ops prepare-collectors 准备角色/正式端点/必需 collector/目标运行时，无需候选或本地测试完成；这些准备与候选构建、gate 并行。全部试部署条件齐备即 upload-only → volcengine-app-deploy，CP owner 沿原配置/对象/运行目录执行；新候选的 CP 调整只走既有支持的修复发版路径，不承诺脚本任意更新配置。application_ready/实际首发版本已知即可三路服务验证/安全/观测 Trace 收尾，与本地验证并行；最终功能架构联合接受及同候选最终证据未齐不得完成交付。

展示实际资源、已上传的 artifact.bucket/key/region/sha256，以及 timing_seconds 的 identity_refresh/init/apply/artifact_upload/total，用真实 AS 成员交接 volcengine-app-ops 与 volcengine-app-deploy。服务部署阶段直接填写这些 TOS 引用，不重新上传制品。KMS 只传引用，CP 启动配置此时注入已就绪的 MySQL 端点；不将 AS 组创建成功当成 ECS/EIP 就绪。

本阶段先完成实际资源创建和 TOS 上传、角色绑定、正式端点及必需 collector/运行时准备，再交 volcengine-app-deploy 调用 cp_release.py --execute，完成 CP 对象/制品选择/流水线和触发器配置、等待初始 TOS 健康后返回 `application_ready`，不触发。实际首发版本已知即按 volcengine-app-deploy 步骤 4 由主 Agent 直接 fresh context 平级派发服务验证、安全、唯一观测/Trace 三路，不等流水线终态或 configure-app。服务工人兼任 CLI/HTTP 入口及同配置/目录、既有发布锁内 --test-only，云 owner 不并行写同状态；公网文字通过、原必选触发前检查结束及运行时冻结后，主 Agent 最后路由云工人 --trigger-only，证据/健康通过才 POST/等待。架构在 Prepare 步骤 5 与预览联合验收，实际资源/观测增量交原开发/架构 owner 渲染同一 HTML，不新增第四路默认验收。首发业务和流水线测试 Artifact 分列，旧证据不验证改变后制品，仅定向复检当前版本受影响项。仅明确失败可重试一次、累计最多两次，未知不重发。主 Agent 只路由/摘要/展示，不自行 curl/测试或手工 Webhook/ve CP；CLI 仅排障。额外 core 可选非阻塞、不新增付费调用，不豁免公网文字门禁。

有失败续跑时分别列出各次耗时、成功或中断状态；日志时间估算须标为近似值，不能把最后一次收敛耗时当作完整创建耗时。
