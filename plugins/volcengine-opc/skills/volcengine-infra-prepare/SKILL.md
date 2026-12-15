---
name: volcengine-infra-prepare
description: 通过独立费用子 Agent 并行询价，与选型和 Terraform 准备同步推进；接收 volcengine-app-prepare 已有模板及报价，仅补缺失或变化项。用于资源规划、询价或部署准备。
metadata:
  display_name: 资源规划
  display_description: 并行询价与模板准备，复用已有结果，展示资源和费用并确认部署方案。
---

# 资源规划

遵守[关键约束](../volcengine-infra-validate/references/constraints.md)。

询价与资源选型、Terraform 模板准备并行执行。已有 volcengine-app-prepare 的费用和 Terraform 子 Agent 时沿用原分工，不重复启动同范围任务；尚未启动时立即派发独立费用子 Agent，主 Agent 同时调度独立 Terraform 规划子 Agent 推进选型与模板准备。按[并行分工](../volcengine-app-prepare/references/parallel-development.md)划定文件范围，费用只读查询，不创建资源、下单或支付。宿主无子 Agent 能力时说明限制并请求切换支持环境，不由主 Agent 接管模板准备或假称并行。

**主调度优先**：完整 OPC 上云沿 volcengine-app-prepare，先实际展示可运行预览、规划架构 HTML、资源清单和同方案完整报价 HTML，再统一确认检测测试、按量创建资源及候选源码安全检查完成后的试部署；不以规格/报价就绪通知代替实际展示。披露开发期计费、公网暴露及适用的文字测试费用，不等本地测试通过或五类最终文档。缺哪项只等待该项，独立准备继续；异步提问只发一次。明确同意后测试与唯一云工人并行，云工人仅等模板交接后接管同目录/state 执行。独立资源规划任务按步骤 3/4 展示和确认，不强制应用预览。按[统一确认规则](../volcengine-infra-validate/references/execution-contract.md#可选提前资源初始化默认-off)，不是新增审批运行时。

## 步骤 1 · 接收或启动并行询价

资源选型及补差按[资源选型](references/advisor.md)执行。

沿用已确定的项目根目录和项目根目录下的 `.runtime`，接收 volcengine-app-prepare 的独立 Terraform 子 Agent 已准备的任务目录、参数和资源依赖，以及从任务开始已并行询价的独立费用子 Agent 和当前报价。默认沿 ECS + AS + EIP + TOS + MySQL + CP 方案，基础资源新建，CP 制品实例/仓库优先复用；只补缺失或变化的规格、参数、依赖和报价，不重新选型、不重算未变化的报价。TOS/CP 配置进入部署文档，沿原规则不纳入预算合计；KMS 仍是凭据依赖，报价展示沿[少量费用资源](../volcengine-calculator-cost/SKILL.md#少量费用资源)规则处理。变化项交原费用子 Agent 使用[费用 CLI](../volcengine-calculator-cost/SKILL.md)更新，AS 派生 ECS/EIP 不重复计价。

直接进入本 Skill、尚无准备结果时，立即启动独立费用子 Agent，使用[费用 CLI](../volcengine-calculator-cost/SKILL.md)按已知地域、产品、数量、候选规格、计费方式和用量假设核价；主 Agent 同时调度独立 Terraform 规划子 Agent 完善选型并推进步骤 2，不等待报价返回才准备模板，也不等待方案确认或完整参数才询价。输入不足先查已知候选和计费规则，标明假设、缺失项及缺价，不捏造金额或填零。只有模板或报价缺失时补该项，不重做另一项；候选规格和费用尚未确认不授权资源创建。

规格、数量、地域或用量变化时，立即交原费用子 Agent 只更新受影响项，并同步 Terraform 子 Agent 或模板维护者；未变化报价直接沿用。费用子 Agent 返回逐项费用、合计、官方来源、报价时间、假设、未决项和实际报价文件位置，按[费用规范](references/pricing.md)保存；主 Agent 持续推进模板，不等待每轮报价再处理独立工作。

## 步骤 2 · 复用或准备 Terraform

已有 volcengine-app-prepare 准备的模板时，直接使用同一任务目录，仅适配缺失或变化项，不再复制示例、不重建根模块或另建部署目录。模板尚未准备时，仅从插件内 `assets/ecs-mysql-eip-as` 复制完整示例到 `.runtime/infra/<任务目录>`；没有应用项目的独立规划沿用户指定目录，再按当前方案修改参数和补充所需依赖。仅尚无模板的新目录可给部署脚本传 `--template ecs-mysql-eip-as` 自动复制；插件模板缺失时直接报错。不要脱离示例重新生成基础资源定义；已有任务沿原目录/state 修复，不覆盖模板。

AS/配置/启动模板/密钥对及启用保留在 Terraform 中；实例运行角色/权限与 ECS 绑定使用 [scaling_role.py](../volcengine-infra-deploy/references/scaling-role-script.md)，只将对应角色定义交给脚本，避免同一角色双重创建。模板输出实际 scaling_group_id，交给脚本等待成员并绑定；不因绑定能力缺口移除 AS 定义或改用 CLI 创建 AS。

同一模板新建网络、AS 组/配置/启用、MySQL和存储；运行角色按上述脚本创建，不在 Terraform 中重复声明。新任务使用独立 state，ECS/EIP 由新 AS 派生。MySQL 与 AS 按[实际依赖](references/iac.md)并行；数据库端点在部署时注入，KMS 只引用本任务凭据脚本结果。

MySQL 默认单节点 SingleNode，只选 mysql_primary_zone_id，数据库子网随该区，计算费用按 1 个节点；不默认双节点或要求备用区。ECS 可用区独立选定，历史 A/B 或 C/D 不代表当前库存。仅明确选择高可用 DoubleNode 时补齐 mysql_secondary_zone_id 并按 2 节点更新报价；不将已有双节点实例自动降级。

保留示例的 `security_group_rules_ready` 控制变量与子网依赖。部署脚本自动先以 false 定向创建安全组，等待 10 秒并查询本组 `Status=Available`，然后以 true 执行完整 apply 配置规则；已有 state 中的安全组只等待和查询，不回退或清空原规则。未就绪时保留 state，修复后重跑。

保留平台自动添加的默认出站规则，不再显式声明一条全部放行的 egress_permissions，避免额外默认规则导致读回不一致；业务入站仍由 Terraform 管理。MySQL 密码按官方约束校验 8–32 字符、允许字符集及至少三类字符；生成时使用 24 位允许字符且覆盖四类，不沿用不限长的通用密钥。模板保留变量 validation 和安全组对密码的前置引用，使首次定向 apply 也能在创建资源前拦截非法密码；错误不显示密码原值。

CP 首发所需的新私有 TOS 桶在首次 apply 前补齐到同一根模块，输出 tos_bucket/tos_endpoint/region，供 volcengine-infra-deploy 在 apply 后直接上传业务包；需要独立 STS 上传角色时，限定路径策略及角色也纳入同根模块，与业务读取 KMS 的实例角色分开配置。

## 步骤 3 · 展示资源方案与费用清单

展示默认 ECS + AS + EIP + TOS + MySQL + CP 完整方案及 KMS 依赖，明确基础资源新建和 CP 制品复用范围；TOS/CP 作为部署依赖，按[配套资源检查清单](../volcengine-calculator-cost/references/product-routing.md#配套资源检查清单)核对折叠展示，不计入基础资源合计。AS 初始 0/1/10，常态按 1 台派生 ECS/EIP 核价，最大 10 仅列扩容上限。基础资源报价按[费用规范](references/pricing.md)保留规格、数量、按量 / 包月 / 当前账号最优惠 / 新客优惠四列及合计，每格使用“金额 + 小标签”；适用的少量费用资源在默认折叠区展示，费用清单使用计费 Skill 固定模板生成的 `报价单.html`。主 Agent 的派发与展示要求沿用计费 Skill 的报价口径和交付契约。在浏览器打开费用清单后确认。

使用并行询价的已有结果，保证展示报价对应当前拟实施模板；缺价或查询受阻时明确列出，不将部分报价称为完整费用。只补未决或变化项，不为展示重新整单询价。

## 步骤 4 · 方案与费用确认

完整上云在预览、规划架构和资源费用实际展示后统一确认；已有同范围明确同意时本步骤直接沿用，不重复提问。否/无答复/含糊不授权本轮检测测试或云写入，开发、规划、询价和测试环境准备继续。历史仅资源同意不扩展为 CP，补充试部署同意即可，不重复同范围费用确认。答复与实际展示、方案/报价、任务和状态沿既有确认及 execution-state 结构引用；变更仅在受影响写入前确认受影响项。功能接受保留为完整交付条件，不阻塞已授权真实候选/gate/资源/角色/采集就绪的试部署。

费用清单展示后等待具体规格、部署范围和计费费用及实施确认，再将 volcengine-app-prepare 准备并在本阶段补差的同一 Terraform 目录、参数文件、KMS 引用和实际配置交给 volcengine-infra-deploy，不新增交接契约或 schema。已选架构和自动凭据策略不重复确认；已有确认覆盖当前范围时沿用，变化超出原确认范围时确认受影响项。准备完成或已有报价不等于获准部署，确认前不创建资源。
