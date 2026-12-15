# 费用估算

费用者在同方案完整报价及 `报价单.html` 就绪时立即返回引用，不等 Terraform 文件、测试或五类最终文档。完整上云由主 Agent 先实际展示可运行预览、规划架构 HTML、资源清单和逐项费用 HTML，再统一确认检测测试、资源创建及候选源码安全检查完成后的试部署，披露开发期计费、公网暴露及适用的文字测试费用；费用者返回引用不代表报价已展示。缺哪项只等待该项，其他准备继续。同意后测试与云工人并行，模板交接仅约束资源执行；异步确认一次、未明确同意不执行本轮检测测试或云写入，历史资源-only 授权不扩展为试部署，同范围不重复费用确认。独立询价/资源阶段沿原范围。沿[统一确认规则](../../volcengine-infra-validate/references/execution-contract.md#可选提前资源初始化默认-off)，不新增审批框架。

基础资源与其他少量费用资源按[计费资源分类查询表](../../volcengine-calculator-cost/references/product-routing.md#计费资源分类查询表)分类。推荐资源为全部新建的 ECS + MySQL + EIP + AS，KMS 作为凭据依赖，按费用 Skill 的[少量费用资源](../../volcengine-calculator-cost/SKILL.md#少量费用资源)规则展示。AS 方案核算派生 ECS/EBS/EIP 的实际数量，避免重复声明或计费；MySQL 按新建实例、存储、备份和实际用量核价。

MySQL 默认 SingleNode 单节点，计算规格数量为 1，存储/备份按单节点产品的实际计量项核价；不默认计入备用节点。明确选择 DoubleNode 高可用时才更新为 2 节点及对应官方存储计价，不将历史双节点报价沿用到默认方案。

1. 任务开始即由计费子 Agent 使用已知产品、数量、候选规格和容量并行询价，明确计费方式、运行时长及月度用量假设；不等待完整需求表、方案确认或本阶段开始。使用[费用 CLI](../../volcengine-calculator-cost/SKILL.md)查询官方价格与优惠，独立开发子 Agent 与独立测试子 Agent 按输入就绪并行推进，主 Agent 负责路由、调度、摘要、展示、确认与交接。进入本阶段后接收已取得报价，只补变化项和未决输入；缺价继续按费用 Skill 补查，确实受阻时说明原因，不填零或称为完整报价。
2. 按云产品及规格组记录数量、用量、单价、币种、地域、来源和时间。核对产品内计量项及平台附带的独立云产品，避免把组件和同一资源重复计价。节点计算与云盘分别归 ECS/EBS，负载均衡与公网地址分别归 CLB/EIP；数据库计入容量和备份；资源按分类查询表分别进入基础主表或费用提示折叠区，基础合计只汇总主表金额。报价已包含的产品内项目只计一次。
   新建 ECS 伸缩组的常态费用按初始期望 1 台及对应 EBS/EIP 计算；最大 10 仅用于上限场景，不按 10 台常驻计费。由伸缩组分配不改变 ECS/EBS/EIP 的产品计费归属，按实际成员及流量对账，不再重复计入独立创建的 ECS/EIP。

3. Prepare 基础资源表只列分类查询表中的基础类别，其余依赖记录在全量资源部署文档；分类不表示产品实际免费。费用子 Agent 根据当前项目源码、配置、架构和上云计划，执行报价 Skill 的[配套资源检查清单](../../volcengine-calculator-cost/references/product-routing.md#配套资源检查清单)，将涉及的其他资源交报价 Skill 在折叠区展示费用提示，不精确询价，也不以其缺价阻塞基础报价；基础资源合计只汇总主表数值。证书/DNS 保留用户已选的接入范围，费用提示按类别处理。汇总常态月费、弹性上限和一次性费用，与同一全量 Terraform 资源方案对应，不要求预检证据。
4. 费用计算及产出结果按 [火山引擎询价与预算](../../volcengine-calculator-cost/SKILL.md)进行。主 Agent 派发费用任务时按[火山引擎询价与预算](../../volcengine-calculator-cost/SKILL.md)执行。用该 Skill 的 `scripts/render_quote.py` 和固定 `assets/quote.html` 模板生成 `.runtime/docs/报价单.html`，随费用计划一并移交并按报告展示规则打开。

[Volcengine Sale 询价流程](https://github.com/volcengine/volcengine-agent-toolkit/blob/main/plugins/volcengine-service-support/skills/volcengine-sale/references/price/README.md)
