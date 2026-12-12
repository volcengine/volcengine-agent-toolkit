---
name: volcengine-task-orchestration
user-invocable: true
allowed-tools: Bash, Read, Write
description: 当用户要求创建、变更、挂载、批量执行或中断续跑火山引擎云资源任务时使用；orchestrate cross-product cloud changes with explicit plans, approval boundaries, idempotency, async state checks, evidence, compensation and cleanup. 不承担产品深度排障、选型、成本分析或纯查询；产品参数与专用流程委托对应 Skill。
license: MIT
metadata:
  version: "1.1.0"
  openclaw:
    requires:
      bins: [ve, python3]
    envVars:
      - name: VE_CALLER_TYPE
        required: true
        description: Set to ai_agent for every ve process.
      - name: VE_CALLER_NAME
        required: true
        description: Preserve the actual host identity; do not hardcode a test host.
      - name: VE_SKILL_NAME
        required: true
        description: Use volcengine-task-orchestration for this skill's own calls.
  x-generated-from: plugins/volcengine-ecs-compute/skills/volcengine-task-orchestration/SKILL.md
  x-generated: "true"
---

# 火山引擎通用任务编排

负责把已明确目标的云资源变更串成可审阅、可续跑、可核验的任务。
不自带某个产品的部署、迁移或回滚配方，不把所有产品操作都强制串成相同顺序。

## 入口与职责

创建、配置结构变更、挂载、批量和中断续跑适用，即使只创建一个对象。
只读排障交通用排障入口；产品深度问题通过能力发现交对应产品 Skill。
咨询、选型、账单和原生 CLI 用法不由本 Skill 重复解释。
单动作修复按实际产品能力路由，不强制依赖未安装的 ECS Skill。

遵循宿主和 CLI 的授权策略，用户的目标描述不等于任意删除、覆盖数据或改变生产流量的许可。
产品 Skill 提供参数、异步状态、分页、备份和验收契约；本 Skill 负责跨步骤安全边界。
产品执行调用保留宿主身份，使用实际执行 Skill 名称，不冒充编排入口或测试宿主。

## 开工前：计划和范围

先确认目标账号/profile、地域、对象范围、预算和不可改变的业务约束。
不读取凭据文件或打印账号标识来证明身份。
仅在缺少已验证 CLI/身份上下文时运行预检；预检通过不证明目标权限或写授权。

```bash
python3 "$skill_dir/scripts/preflight.py" --region "$region"
```

在用户工作区 `.volcengine/tasks/` 创建任务卡，模板见 [任务合同](references/task-contract.md)。
目标必须是具体可观察的终态，而不是“所有命令成功”。
为每一步记录产品、对象、依赖、预期变化、确认点、备份类别和验收方法。
备份类别区分 snapshot、config_backup、reversible_action、not_required；
不得要求所有标签/规则操作都打磁盘快照，也不得因为有快照就自动授权覆盖数据。
保护对象记录真实基线及正反业务请求；不存在的测试对象不能证明原业务未受影响。

向用户展示计划、费用、生产影响和清理/补偿边界，取得宿主要求的确认后才能执行。
计划变化、对象变化、费用增加或保护约束变化时重新审阅，不以旧授权覆盖新计划。
费用项由实际产品和计费方式决定；未指定产品时先明确产品和预算，
不得一律要求 ECS 的 compute/disk/bandwidth 月费。免费或不新增费用的步骤也应按证据说明。
已批准计划明确覆盖的低风险步骤不逐步重复询问；未覆盖、高风险或计划变化的步骤才重新确认。
不要自动购买或执行真实云 smoke test。

## 创建前与响应丢失

已有任务卡中某个创建 intent 为 unknown 时，优先运行固定续跑盘点入口：

```bash
python3 "$skill_dir/scripts/resume_inventory.py" --workspace "$workspace" --task "$task_path" --contract "$contract_path" --intent-id "$intent_id"
```

入口自行执行一次有界盘点，保存真实观测时间和回执摘要，保留原 intent/status，
只追加逻辑事件，原子更新任务卡并回读。退出码2表示原写请求仍未知，不是工具可重试信号。
读取返回的 evidence_path 和 task_path 后交付，不另跑裸查询、覆盖调用来源或手写任务卡。
工具不能推断授权、令牌、原写 Action 或创建是否实际生效，clean 也不解除未知 intent。
最终回复保留返回的 resource_state、cost_state 与 delivery_text 中的限制。
本次没有云写请求不证明原请求未创建、没有残留或没有费用；模拟环境也不允许把未知事实写成零。

先按产品契约完成全量查重，确认账号、地域、自然键、属性和实际归属。
匹配名称仅表示候选，不代表可以复用、修改或删除。
分页未完成、返回结构不明、权限拒绝或查询失败均为 unknown，必须停止依赖此结论的写操作。

有界查询工具见 [查询合同](references/query-contract.md)：

```bash
python3 "$skill_dir/scripts/query_inventory.py" --contract "$contract_path" --region "$region"
```

返回 clean 只表示该合同范围内完整扫描且无名称匹配，不表示全账号干净。
residual 表示候选匹配，unknown 表示覆盖不完整；退出码分别为 0、1、2。
该工具不删除资源，不验证任务归属，不保存原始响应，也不是通用安全扫描器。

支持 ClientToken 的接口按真实契约设置；同一参数重试复用令牌，参数变化先盘点再换令牌。
原写请求未解决时不得建议换新 ClientToken 重发；参数变化不是解除旧 intent 的依据。
只有原 intent 已安全判定且新计划获准，才按产品契约为新的参数请求生成新令牌。
没有幂等令牌的写请求若响应丢失，保留 intent 与未知状态，先盘点和审计，
不得把一次“没查到”当作原请求没有生效，不能直接再建。
输入未说明 ClientToken 时记“令牌未知”，不得断言没有令牌。
unknown 查询不能归因为产品分页故障，只有明确错误码或响应证据才能解释失败类别。
响应丢失的创建不能仅凭一次 clean 查询重发：还需核对原 intent、令牌、审计、
异步可见性和产品重试契约，无法证明安全时继续停止。
首次查重使用已知自然键；首次创建前不知道的资源 ID 不能作为查重前提。

## 执行与续跑

仅按真实依赖等待异步终态；产品 Skill 明确成功、失败、中间态及读取接口。
每次等待保存对象、观测时间、状态和截止时间。超时记 pending/unknown，
不能用窗口外的回补改写当时成功，也不盲目重试原写请求。
一次参数错误先读当前帮助/契约再修正，不允许连续猜参数。
非 JSON 不等于限流；权限错误不靠重试或扩大权限兜底。

每步实际结果到达后立即更新任务卡，通过临时文件和原子替换保持完整，
逻辑执行日志只追加；不得事后编造 RequestId、授权、审计或成功状态。
任务卡不是事实证明，原始回执、对象回读和业务验收仍须独立保留并引用。
按任务范围串行执行；需要并发时先确定共享对象锁、冲突和停止策略。

续跑先核对任务卡、未完成 intent、目标对象和保护基线。
共享资源的创建时间或标签不能排除本任务修改：归属看实际写回执/审计。
计划外变化记录并停止依赖步骤，不擅自修复别人变更或删除锁文件。
实际取得新证据后，必须更新输入指定的现有任务卡并回读核对；
最终回复写“附记/保持状态”不算文件已更新。任务卡不可写时明确报告未落盘。
宿主已提供 VE_CALLER_NAME 时原样保留，不用 hostname 覆盖为设备名。

## 配置与秘密

不得先把完整配置读进 Agent 轨迹再过滤。密码、token、AK/SK、cookie 及 Base64 等可逆编码
不能进入工具返回、参数、日志、任务卡或报告。
保留秘密优先通过已授权的源端引用、托管配置或一致性备份，不让 Agent 获取值。
需要非敏感字段时在持有配置的受控源端执行 [摘要工具](scripts/config_summary.py)：

```bash
python3 "$skill_dir/scripts/config_summary.py" --input "$source_config" --keys DB_HOST DB_PORT
```

以上命令只能由可信源端执行，不能为了运行它先下载秘密文件到 Agent 工作区。
白名单只能减少字段泄露，不保证同名字段的内容无秘密；源端管理员确认字段后才输出。
秘密一致性验证仅返回匹配/不匹配，不输出秘密值、可逆编码或可供离线猜测的摘要。
摘要失败不输出原文或异常对象，不改用 cat/env/整文件搜索绕过。

## 验收、补偿与交付

用户只要求补偿方案时，先给以下四项，不执行查询或写入：

1. 现场记录明确给出的事实，以及每个事实不能证明什么。
2. 当前是否允许接回流量；失败或未知健康状态时禁止接回。
3. 产品侧还需提供的非敏感证据、验收合同及归属核验。
4. 条件式补偿顺序与每个写操作的独立确认点，不给未经核对的产品命令。

没有输入指定的现有任务卡和 unknown intent 时，不推荐或调用 resume_inventory。
RPO 是可接受的数据损失目标，不是快照创建时间；RPO未知时只说明数据损失目标未明确，
快照创建时间、覆盖范围和一致性分别核对，不能把一个字段未知扩成其他字段的事实。
Guest层只列与症状相关的非敏感健康证据，不添加密钥、凭据或配置全文检查。
对记录中的 restored、detached 使用“记录标示”，不得推断动作执行者或原始动作成功。
不要把一个建议的观察窗口变成必须等待的固定门槛。
补齐证据按实际依赖选择，不要求所有任务采集快照、Guest、路由等完整清单。
审计定位使用产品支持的对象标识、时间窗和请求标识；不能假定审计接口支持名称前缀过滤。

分别记录控制面、Guest、平台健康检查和业务请求，不能互相替代。
现场记录只证明记录中明确给出的内容：completed_writes=[] 表示未提供成功写回执，
不能推断从未发生写操作；configuration=restored 不证明由谁恢复或已符合原基线；
traffic=detached 不证明是人工摘流量，也不说明某次503的请求究竟命中了哪里。
不能把 rpo=unknown 解释为快照时间未知；分别列出实际缺失的字段，不臆造原因。
采样次数、间隔、连续窗口及成功标准由用户约束和产品验收合同确定。
未提供时列为待确认，不随意设置“两次、2分钟、15分钟”等强制默认值；
Guest查询不自动包含重启，业务验证不自动包含写入，补偿计划中的每个写步骤单列授权。
同一入口采样几次不等于持续可用；报告实际采样时间、覆盖缺口及截止时间。
完成条件、保护对象、残留和费用都必须有实际证据；缺证据记 partial/unknown。

失败先停止后续写入并读取当前状态，再为已证实属于本任务的变化生成补偿计划。
补偿按依赖倒序计算，不默认整盘回滚；恢复配置和运行状态、独立验证业务健康后，
才允许按已批准计划接回生产流量。失败或未知节点不得接回流量。
快照回滚涉及覆盖新数据，单独核对 RPO、停写、一致性及用户确认；
删除、释放、覆盖和生产切流不因“回退”二字变成默认授权。
补偿失败停止，不叠加另一种恢复方式。保留失败回执和需人工处理项。

清理仅限已批准的本任务资源，逐 ID 核对归属及依赖，不自动按前缀删除。
逐项保留删除回执与删除后查询覆盖；查询失败不是已删除，
父资源删除成功也不证明子资源或计费资源一起消失。
未授权、共享、不可定位或无法核验的对象保留并说明，不承诺零残留。

最终交付包含：实际完成/未完成、目标与保护对象证据、当前 pending/unknown、
本任务资源清单、残留与可能费用、补偿位置和下一步。
不得以格式 lint、任务卡齐全或测试通过宣称真实云业务成功。
