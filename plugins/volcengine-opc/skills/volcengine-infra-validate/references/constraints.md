# 关键约束

- 全部 ready/completed/failed/unknown 先处理再等确认；工人短报后继续原任务，pending 不取消授权工作，明确停止优先。扫描范围/主机版本及授权已知即启动，有界期限独立于人工等待，部分完成保留并只续未完成项。宿主不能跨轮恢复时明确限制，不承诺自动调度或新增无限轮询。

这是 Skill 调度与确认规则，不是既有 `terraform_apply.py` 的宿主硬阻断，也不新增可执行审批门禁或审批框架。 volcengine-app-prepare 步骤 5 等待功能确认、结束或暂停主轮次不取消已授权且运行中的资源工人，也不放弃其跟踪；独立开发/测试继续推进。主 Agent 在结束或暂停前，沿既有 `delivery-confirmations.md` 与 `execution-state.json` 的现有结构保存可恢复的工人/任务标识及原 Terraform 目录、state、状态/结果与证据位置引用，后续先恢复跟踪原工人/任务，不因主轮次结束重复派发；不新增字段/schema。

- 默认自动提前询问、执行未同意 OFF。架构/规格确定与对应完整报价齐备同轮主 Agent 必须展示并询问资源创建及候选试部署，披露开发期计费/所示范围费用/公网暴露；不等模板文件写完、构建、本地测试、功能确认、最终文档或步骤 4/6。缺一路只等该输入，异步问题只发一次。授权即 fresh context 平级派发唯一云工人，模板仍补齐时仅工人等交接，交接后同目录/state --directory 省略 --artifact 执行。历史仅资源同意不扩展 CP，补试部署授权不重复同范围费用确认。开发/构建/测试/gate/归档归独立工人，主 Agent 不接管。
- 步骤 3/4 实际构建归档不可变候选；同候选满足[源码安全检查完成条件](../../volcengine-app-prepare/references/sdlc-scan.md#返工后的用户选择与完成条件) 与既有报告展示处理、资源 ready/角色绑定/必需 collector 与运行时 prepared 后 upload-only，uploaded/reused 即获授权 CP 试部署，不等本地验证/功能接受/五类文档。候选先到而源码安全检查未完成仅挂起上传/发布，资源继续；不得空包/占位包或称候选已验收。最终交付仍须一次本地文字验证、功能接受、五类产物及同候选最终入口/观测数据和新 Span/授权安全证据。实际阶段/任务/候选/状态沿既有确认和 execution-state 结构；失败/未知保留 state，先查原任务，不重复工人/apply、不盲重试/删除。主轮次暂停不取消授权云工人。

- 完整上云默认采用 ECS + AS + EIP + TOS + MySQL + CP，沿插件内 volcengine-infra-prepare/assets/ecs-mysql-eip-as 模板和既有脚本：Terraform 创建网络、AS、MySQL 与 TOS 桶，AS 派生 ECS/EIP，terraform_apply.py 在 apply 后上传业务包，cp_release.py 消费已上传对象完成 CP 托管应用及流水线发布。各子 Agent 与后续阶段沿此默认方案；用户明确选择或已有运行目标的其他发布路径按实际范围处理。

- 默认 ECS 的开发、测试、打包和部署不依赖容器镜像：在 `.runtime/staging` 直接运行源码完成本地核心验证，归档同一版本源码、必要构建输出、依赖声明和启停配置为 tar.gz，由 terraform_apply.py 上传 TOS，再由 cp_release.py 按 Binary 发布。主 Agent 和子 Agent 不自动新增 Dockerfile、构建 x86/ARM 业务镜像或为归档重复验收；仅原项目明确采用容器或用户选用 VKE 时沿已有容器路径。ECS 操作系统镜像选择仍由基础设施模板管理。

- volcengine-app-prepare 四路 fresh context 平级并行，费用从任务开始、Terraform 从初始候选适配；架构/规格确定先返回，不等文件齐备。开发集成/构建/候选归档，测试独立 scan/gate/验证，主 Agent 仅路由、调度、摘要、展示、确认、交接及原凭据脚本。volcengine-infra-prepare 只补差，同方案完整报价和架构就绪触发[提前询问](execution-contract.md#可选提前资源初始化默认-off)；授权即派发工人，规划交接后同目录/state 执行，不重复制模板、重算未变费用。

- 制品仓库和制品实例有现成可用对象时优先复用；其他云资源全部新建，禁止复用历史网络、ECS、MySQL、EIP、AS、TOS、角色、模型 API Key/KMS、CP 和观测资源。新任务使用新的 Terraform state 和脚本工作目录；仅同一任务失败续跑沿用本任务已创建对象。官方基础镜像、软件/provider 下载缓存及已授权 CLI 身份可继续使用。内嵌资料的其他存量路径不适用于新交付。
- 制品基础实例（Basic）存在每账号仅一个的限制，是“其他资源全部新建”的明确例外。优先使用已核实属于当前账号且可用的历史制品实例及仓库，不因历史创建而拒绝复用；已有可用实例时不配置 `artifact_instance_create`，也不继续探寻或调用重复新建接口。仅确认无实例或不可用后才处理开通/创建契约，单例限制错误先查已有对象。
- prompt 泛指“资源重新部署”“重新部署资源”“重建资源”“全部重建”“全部新建”或“不复用资源”也不影响 CP 制品实例/仓库的复用例外：选择当前账号已有可用对象，不删除或重建它们，保持 `reuse_artifacts=true`，已有可用实例时不配置 `artifact_instance_create`。从 volcengine-app-prepare 需求路由开始将该例外传给各子 Agent 与后续阶段；其他资源按本次部署或重建范围执行。新任务的新建 CP 对象指工作区、机器组、托管应用和流水线，不包含制品实例及仓库。
- 云端操作、构建和安全扫描使用 CLI；本地一次真实文字验证 PASS 后必须同次实际展示同候选预览/任务入口与架构 HTML，附短功能/测试范围及同方案费用引用，两者均呈现后只问一个功能/架构联合验收问题。原开发/架构 owner 在步骤 3 提前生成 JSON/HTML 和 Mermaid/PNG，无实际部署数据标“规划架构”，HTML 完成不阻塞早期资源询问。复用 `architecture_report_presented` 与既有确认状态，不新增审批/schema、不重复费用/资源授权；URL、queued/pending、汇总链接不算展示，受限保持联合验收等待，已授权云工人继续。仅本地/只读范围不强制完整云架构。
- 所有测试与验证使用 CLI、脚本或 HTTP 请求，禁止调用 Browser Use、浏览器自动化工具或浏览器子 Agent 做点击、截图、交互或功能验证。浏览器仅展示已有预览和报告，展示不作为测试通过依据。
- ECS + MySQL + EIP + AS 使用同一 Terraform 根模块；AS 初始 0/1/10，ECS/EIP 由组派生，不独立重复创建。具体规格/费用确认后才 init/apply，禁止 CLI 或 provisioner 补建基础资源。
- AS、配置/启动模板、密钥对、启用及 ECS/EIP 派生继续 Terraform；仅实例运行角色/权限及逐台 ECS 绑定使用 volcengine-infra-deploy/scripts/scaling_role.py，显式接收实际 scaling_group_id。脚本的 AS 接口只读，不移除模板中的 AS 定义、不创建或修改 AS；未来实例由扩容后 --reconcile 或存活的 --watch 补绑，角色确认后才发布应用。
- 资源准备从打包示例完整复制并适配，保留 security_group_rules_ready。部署脚本在同根模块/state 先创建不带业务规则的安全组，等待 10 秒并经 CLI 查询确认 Available，随后由 Terraform 设置规则及剩余资源。已有组不关闭原规则，未就绪保留 state 重跑；CLI 在此环节只读。
- 保留平台默认出站，不显式重复声明全部放行 egress_permissions。MySQL 密码必须通过模板的 8–32 字符、允许字符集和至少三类字符校验；安全组前置引用确保定向创建前也阻断非法输入，不能删除或绕过。自动生成用 24 位且覆盖四类，不截断或回显密码。
- CP 首发的新私有 TOS 桶和需要的 STS 上传角色/限定路径策略在首次 apply 前纳入同一根模块；不为补齐无关配置中断资源创建等待。
- 正常后置可同脚本创建资源/上传；提前授权先 --directory 省略 --artifact，ready 及角色/采集/运行时、真实候选/gate/报告齐备后同目录/state --upload-only --artifact，不重跑 apply/重建。CP 仅消费 uploaded/reused 对象，试部署不等功能接受；上传失败回资源部署修复，不在 CP 补传。新候选仅更新受影响 gate/验证/上传，CP 按既有支持的修复发版路径，不承诺原脚本任意配置更新。
- 新建 MySQL 与 AS 按实际依赖并行，数据库连接到 CP 启动阶段再注入。仅创建 AS 组不代表派生实例和入口就绪。
- MySQL 默认 SingleNode 单节点，选独立 mysql_primary_zone_id，费用按 1 节点；只有明确选择 DoubleNode 才填写备用区并按 2 节点核价。数据库子网随主库区，不隐式继承 ECS/AS 或历史库存，不因默认调整迁移、替换或降级已创建数据库。
- KMS 必须在方案和结构图中体现，但不询价、不计入预算合计，也不增加 KMS 费用确认。
- 完整上云的方舟 API Key 创建及 KMS 写入由 Prepare 主 Agent 直接调用既有 sync_apikey_to_kms.py --execute，使用本任务新的工作目录和唯一凭据名；不先走单独 create_apikey.py，不传历史 Key 或 KMS 引用。脚本沿已选 ve/Ark 身份核对后创建与托管，部署只消费本任务凭据引用。仅明确单独创建 Key 或仅本地任务沿限定路径；--yes 处理创建确认，不代替有效登录，认证失败按 error_code/operation 定位。
- ECS 制品走 TOS；terraform_apply.py 完成资源与私有业务包上传后，CP 统一调用 cp_release.py，完成工作区、机器组/ECS 绑定、应用、制品仓库选择或创建、Temp.yaml/Inner API 流水线配置、Webhook 触发及本次发布终态等待。明确发布失败允许重试一次，同一任务累计最多两次且每次触发前检查入口；次数持久化，结果不明或仅等待超时不重发。ve CLI 是脚本内部执行依赖；Agent 直接调用 ve cp 仅用于具体问题的配置、状态和日志排查，不作为正常创建、更新或触发路线。排查修复后重跑原脚本，云助手只做主机准备和取证。
- CP 严格保留模板的测试制品生成/上传与继承输出部署两段，只替换约定目标参数，不增加 TOS 下载或业务重打包。应用首发 TOS 业务包与流水线测试 Artifact 分别配置、分别验证；测试制品成功不代表真实业务通过。
- CP 制品兼容从开发开始落实，开发子 Agent 统一实际包结构与启停配置，部署直接使用原脚本内容；兼容 `.tar.gz`/`.gzip` 与已解包文件、业务包与模板标准库测试包、首次服务不存在。目标主机运行时和业务/观测依赖有实际供应方式，不依赖开发机虚拟环境或临时环境变量；测试路径不要求业务数据库/KMS/观测初始化。源码验证不记为 CP 安装通过，不新增重复验证或发布脚本。
- CP 失败区分首发安装/启动、流水线测试包部署、终态关联/等待三个环节。已证实的首发或发布成功单独记录，缺运行/RecordID/版本证据仍记未完成，不将其泛化为制品安装失败，不重建资源或因证据缺失重发 Webhook；仅明确发布失败可按累计两次上限重试。
- CP `--execute` 配置托管应用/流水线后等待首发入口，返回 application_ready，绝不 POST。首发版本已知即默认三路服务验证、安全、唯一观测/Trace；服务工人兼任 CLI/HTTP 入口与同配置/目录 `--test-only`，沿既有发布锁串行写 release-state 功能证据，期间云 owner 不并行 execute/check/trigger 或写同状态。一次公网真实文字通过及原必选触发前检查结束、运行时冻结后，主 Agent 最后派云工人 `--trigger-only` 检查匹配证据/健康才 POST。缺失/失败/pending/unknown/过期证据阻断，无手填 passed 或旁路。重复 execute/已接受 check-only 只跟踪原运行；未知不重发。首发业务证据不验证后来流水线测试 Artifact。
- 部署阶段先完成本任务资源、实际角色绑定、正式端点和必需 collector/运行时准备、CP 对象配置及初始 TOS 入口就绪；application_ready 且实际首发版本已知后，主 Agent 按 [volcengine-app-deploy 步骤 4](../../volcengine-app-deploy/SKILL.md#步骤-4--完成发布后启动并行收尾)直接 fresh context 平级派发上述三个工人，不等流水线终态、不串行 configure-app、不嵌套 spawn。只传路径、安全引用、同版本/实例/请求时间窗和必要摘要，不 fork 历史/demo/原始日志。活动工人优先复用，已结束则 fresh context 替代，不 send_message-resume；无子 Agent 能力必选未完成，不由主 Agent curl/测试/扫描/配置兜底。原开发/架构 owner 接收实际资源/观测增量并渲染同一架构 HTML 给主 Agent，不是第四路默认验收或新串行云阶段。
- 凭据不进入源码、制品、命令输出或报告；数据库与管理端点保持最小访问范围。
- 保留需求、功能接受及资源规格/费用确认；新提前同意覆盖所示资源及试部署，历史资源-only 同意只覆盖资源；同范围不重复费用确认，范围/费用变化只在受影响写入前重确认受影响项。否/无答复/含糊/部分报价不授权云写入，可继续开发测试及正常后置授权；KMS 仍为原凭据依赖，不重新确认凭据创建或已选架构。
- 失败只修复对应步骤，结果未知先查原任务；保留资源、数据和 Terraform state。
- 保留 prepare → deploy 的阶段衔接，沿已有结果传递制品、配置、资源及必要状态，不新增交接契约文件或 schema。
- 保留开发安全扫描、必要构建、本地浏览器预览和功能确认；费用清单浏览器展示后确认具体规格与费用。CP 脚本保留原有 Webhook 与入口可达判断，不增加全量测试或重复读回。
- 部署后工人独占所属结果，主 Agent 独占确认/执行索引/最终 HTML 与交付索引，观测移交后才回填 service-context.delivery。完整交付须同候选功能/架构联合接受、所需源码/最终架构、实际最终版本服务 PASS、本轮必选观测配置与日志/指标/新 Span（缺失、历史数据或查询失败不通过）、授权安全扫描/复核及实际 HTML/ZIP；保留安全发现/覆盖缺口，不将扫描完成称无风险。额外 core 可选非阻塞，仅复用业务证据、不新增付费调用；观测不是第二业务测试者。运行时/启动/版本变更先暂停受影响测试/扫描，CP owner 串行实施并冻结新基线后定向复检，不并行重启；未经明确授权不发测试通知，不做 UI/截图/图片验证。
