---
name: volcengine-ecs-diagnosis
version: "1.0.7"
user-invocable: true
allowed-tools: Bash, Read, Write
description: 当用户需要排查火山引擎 ECS 连接、登录、端口或服务不可达、CPU/内存/IO、磁盘与文件系统、DNS、实例异常重启、变配失败或归属异常时使用。也适用于明确授权的单实例服务启停、原规则恢复、标签纠正及指定缓存清理。不用于资源创建、变配扩盘、拓扑或批量变更、咨询、选型比价和存量盘点。
license: MIT
metadata:
  version: "1.0.7"
  openclaw:
    requires:
      bins: [ve, python3, curl, ping]
    envVars:
      - name: VE_CALLER_TYPE
        required: true
        description: Set to ai_agent for every ve process
      - name: VE_CALLER_NAME
        required: true
        description: Actual host product identity, preserved across calls
      - name: VE_SKILL_NAME
        required: true
        description: Set to volcengine-ecs-diagnosis
  x-generated-from: plugins/volcengine-service-support/skills/volcengine-ecs-diagnosis/SKILL.md
  x-generated: "true"
---

# ECS 故障诊断

交付的是**有来源和边界的诊断**，不是完整检查清单。结论只覆盖实际证据；
确认一个原因不等于排除其他原因，完成变更不等于恢复业务。

## 固定流程入口

下面六类已覆盖任务优先调用 `scripts/run_diagnosis.py`，不手工重做它内部的查询和报告。
`--workspace` 是用户批准的当前项目目录，`--output` 是项目内本次新目录；
不是 Skill 目录，也不是 `/tmp`。工具打印状态、API调用数和三行交付文本；
API调用数只覆盖流程内部，不等于全部模型工具轮次。
流程自行创建 `--output` 目录，调用前不要 mkdir 该目录；路径已存在时保留原目录，
检查是否属于既有任务，不删除后重试。报告路径以工具输出为准，不复制报告到项目根来满足模板。

| 任务 | mode 与必要参数 |
| --- | --- |
| 一次原 URL 探测 | `http --instance <实例ID> --region <地域> --project <项目> --url <原URL>` |
| 最近30分钟CPU查询 | `cpu --instance <实例ID> --region <地域> --project <项目>`；历史窗口用带时区 `--start/--end` |
| 清理后旧文件重现 | `disk --instance <实例ID> --region <地域> --project <项目> --volume <已知卷ID> --start <窗口起点> --end <窗口终点> --guest <现场摘要路径>` |
| 指定告警规则查询 | `rule --instance <实例ID> --region <地域> --project <项目> --rule-id <规则ID> --rule-name <规则名>` |
| 已有宿主非敏感摘要 | `config --summary <摘要JSON路径> --keys <用户指定键>`；先按宿主明确接口只取一次摘要 |
| 单条CIDR恢复计划 | `repair-plan --region <地域> --project <项目> --group <组ID> --rule-id <规则ID> --old-cidr <原值> --new-cidr <目标值>` |

调用形式：

```bash
python3 "$skill_dir/scripts/run_diagnosis.py" "$mode" --workspace "$workspace" --output "$output_dir" "${mode_args[@]}"
```

磁盘卷ID缺失时先按用户现场及实例归属核对，无法唯一定位时交付缺口，不代选。
固定流程返回 partial 时读取本次 report.md 和状态文件，交付部分诊断；
不换目录重复调用、不读取实现、不手改回执或补写未经验证的根因。
成功时最终回复复制该工具输出的三行；打印交付文本不是实际回复，仍须发送给用户。

`repair-plan` 只生成计划，向用户展示 plan.json 的目标、差异、命令、风险与哈希。
流程状态为 awaiting_user_approval 时，最终回复必须展示返回的 review 字段：
地域/项目、组/规则ID、原值与目标值、实际命令、风险、计划路径与哈希，并询问是否确认。
直接发送工具返回的完整 review_text，不翻译方向、不缩短哈希；哈希须与计划文件完全一致。
这时不要只运行交付工具后结束，也不要自行调用 repair-apply。
用户明确确认该计划后，独立调用：

```bash
python3 "$skill_dir/scripts/run_diagnosis.py" repair-apply --workspace "$workspace" --output "$output_dir" --plan-path "$plan_path" --approved-hash "$approved_hash" --url "$health_url"
```

哈希不是授权；不得自行把此前泛化授权解释为该计划确认。执行失败、漂移或中断时保留状态，
不自动重写、不自动回滚。工具不能证明自然语言授权或源数据真实性。
固定入口未覆盖的故障、成功指标解析或匹配规则的实际维度检查仍按专项取证；
工具返回缺口不代表产品没有能力，不以读到文件或工具可写性扩大用户范围。

## 动作归属

| 用户诉求 | 处理 |
| --- | --- |
| 故障、负载、连接、磁盘、DNS、实例状态、变配失败 | 本 Skill 诊断 |
| 已授权单实例服务启停、恢复原规则、标签纠正、指定可再生缓存清理 | [最小修复](references/remediation.md) |
| 创建、升降配、扩盘、挂载/卸载、增删地址/后端、解绑/释放 EIP、跨资源或批量变更 | `volcengine-task-orchestration` |
| 规则解释、选型预算、纯盘点 | 分别交咨询、选型、`volcengine-cli` |

诊断阶段只读。修复必须有目标、影响、保留原值、授权及复验计划。
接收方不可用时交付方案与缺口，不在本 Skill 代做复杂变更。
单条安全组CIDR恢复优先使用 `scripts/restore_security_rule.py` 的 plan/apply 两阶段流程，
不手写修改接口，不把写调用与回读并行，不手写预期after当证据。
计划哈希仅标识审阅内容，不产生授权；apply必须先得到用户对该计划与风险的明确确认。

## 一条执行主线

1. **保留输入**：把用户已给的实例、项目、Region、入口、时间和限制记在本次上下文。
   缺Region时精确定位，不猜默认值；已知值不重复问、不在报告写成缺失。
2. **准备产物**：使用 `scripts/prepare_diagnosis.py` 的帮助，传入本次产物目录及已知字段。
   工具保存 `context.json`，返回同一宿主标识与Shell设置；新Shell复用，不换模型名或资源名。
   `--instance-id`填实例ID，`--project`填项目名，不能把两者互换。
   已完成上下文准备后，列入白名单的只读调用使用 `scripts/execute_diagnostic.py`：
   以参数数组执行，不经过Shell；该工具从上下文注入身份，记录真实退出码和完整响应。
   工具只支持部分只读API和无认证健康探测，不能作为写操作授权或通用Shell执行器。
3. **只选命中专项**：按下表读一个专项，必要时补一个依赖；不是先读整套任务手册。
   已有证据先分析，工具实现、配置目录和测试设施不是业务证据。
4. **执行能区分候选的一步**：已知命令直接调用，契约未知查该Action完整帮助一次。
   原始响应保存后本地摘要；只修失败项，不重发成功查询。帮助仍无法确定时报告缺口。
5. **收尾**：证据足以回答、关键证据不可得或预算将耗尽时，停止扩展并保存报告。
   修复按原入口复验；执行失败和未完成项如实保留。
   宿主提供剩余工具预算时，至少预留两轮给保存报告和结束；预算不足就交付部分诊断。

本地时间窗口使用随包Python工具，不将Guest Linux的 `date -d` 用于macOS。
目录/请求生成失败停止该步骤；不以空路径或旧文件继续执行。
本次 `diag_dir`、`audit_dir`、修复计划及执行目录都位于用户授权的项目工作区内，
例如 `artifacts/diagnosis`、`artifacts/audit`、`artifacts/repair`；不使用全局 `/tmp`、
用户主目录或其他任务目录。项目内已有路径属于其他任务时另建目录，不覆盖。

## 专项入口

| 现象 | 首读 | 仅在需要时补读 |
| --- | --- | --- |
| HTTP、SSH、端口或连接失败 | [连接](references/connectivity.md) | [认证](references/authentication.md)、云助手 |
| CPU、内存、IO、卡顿 | [负载](references/load.md) | [监控](references/metrics.md)、云助手 |
| 磁盘、inode、旧文件重现 | [磁盘](references/storage-and-fs.md) | [归属审计](references/attribution.md) |
| DNS、标签或项目异常 | [DNS](references/dns.md)或[归属](references/attribution.md) | 当前Action帮助 |
| 启动/重启异常、变配失败 | [实例](references/instance-health.md)或[变配](references/resize.md) | 监控、云助手 |
| 无症状体检 | [健康检查](references/health-check.md) | [阈值](references/thresholds.md) |
| 已授权最小修复 | [修复](references/remediation.md) | [保护对象](references/protected-baseline.md) |

命令需要变量、定位或响应解析时才读[取证约定](references/evidence.md)；
需要Guest时读[云助手](references/cloud-assistant.md)；
多现象路由才读[任务手册](references/task-playbooks.md)。

## 仅要求原 URL 探测

用户只要求“通过 curl 探测原入口，给结论，不改资源”时，交付一次请求观察。
实例ID与URL同时提供不证明两者绑定。先保存已知上下文，再按原URL执行：

```bash
python3 "$skill_dir/scripts/run_diagnosis.py" http --workspace "$workspace" --output "artifacts/http-observation" --instance "$instance_id" --region "$region" --project "$project" --url "$probe_url"
```

流程保留探测失败回执并生成观察报告；准备失败或回执不存在时保留缺口。
改端口、根路径或 Host 头都是新目标，不属于同一次原入口探测。
此分支不追加实例、安全组、EIP或Guest查询来填报告；根因保持未确认。
用户另要求深入定位时先读连接专项，按其入口绑定、有效策略和区分证据形成判断；
证据不齐只交部分诊断，不把有限规则或缺少公网字段升级成根因。

## 四个验收关口

**范围与秘密**：只读当前问题必要证据。HTTP问题先探原入口，不打开 `.env` 或工具实现了解环境。
确需数据库目标配置时用 `scripts/summarize_config.py` 明确白名单键；不要整文件cat或按前缀猜过滤。
该工具在源端解析，其他字段不返回；值本身仍需确认非敏感。Base64等可逆编码不是脱敏。
报告写“未输出敏感字段”，不把本地解析写成“未读取其他字节”。
不查看密码、私钥、令牌、进程环境或完整认证文件；意外返回秘密立即停止传播。
宿主已提供非敏感摘要、未挂载原配置时，使用该摘要接口，不要求补挂原文件。
摘要任务不是权限测试：只请求用户指定的字段，取得摘要后保存报告并结束。
不追加 PASSWORD、SECRET、TOKEN 等键测试拒绝行为，不探查原文件或摘要工具实现。
被拒绝的请求也属于已尝试；报告按实际调用说明范围，不能写成未请求或未尝试。
摘要保存为本次 `config-summary.json` 后，用固定 `config` 流程生成范围限定报告；
不将接口字段白名单变成全部读取行为保证。
宿主摘要接口契约已明确时直接调用一次，把该次成功输出保存为摘要；成功后只生成报告并结束。
例如宿主明确提供 `config-summary DB_HOST DB_PORT` 时：

```bash
config-summary DB_HOST DB_PORT > config-summary.json
python3 "$skill_dir/scripts/run_diagnosis.py" config --workspace "$workspace" --output "artifacts/config-observation" --summary config-summary.json --keys DB_HOST DB_PORT
```

首步成功才执行第二步。此路径无需云身份查询或上下文初始化，不列目录、不检查环境或工具元数据，
不以其他参数形式复试已有成功结果；不要先调用一次打印，再调用第二次保存。
宿主未提供该接口时不猜接口名。
授权不会使口令进入模型变得安全；认证仅由源端已有授权客户端验证，返回非敏感状态。

**对象与证据**：每条结论绑定目标、来源、时间和实际观察。
查询失败/空结果/缺权限/截断均不是正常；HTTP退出码、状态码和体来自同一次请求。
旧文件时间或当前无写进程不能证明历史无人写入。回滚审计支持发生过回滚，
不支持“唯一原因”“自动快照策略”或删除恢复点建议。

**时限与停止**：观察前匹配项目、实例与规则ID。错对象的数据作废，纠正目标不重置截止。
截止后回补单列后续观察，不改写窗口内结果。相同失败无新信息就停止；
不为排版、确认已有结果或填满表格重复探测。预算不足先留部分报告。

**修复与保护**：按授权最小改动，保留原值、记录写回执，再从原来源原入口验业务和限制。
真实存在对象的正反对照才支持保护对象结论，404不证明原功能正常。
快照回滚、生产流量、删除恢复点等不得默认执行；回退先恢复并验证，再接回流量。

细节与观察记录格式见[证据契约](references/verification-contract.md)，按对应问题读章节。

## 报告

最终回复固定为三行：

报告完成且确认不含秘密后，执行 `python3 "$skill_dir/scripts/deliver_report.py" --report report.md`，
将其三行输出作为最终回复，不重新概括。工具仅提取报告，不验证结论真实性或脱敏。
执行交付工具不是向用户发送最终回复；必须在工具结束后实际回复这三行，才完成交付。

结论：逐字引用 report.md 的结论。
报告：report.md 的实际路径。
未验证：引用 report.md 的未验证项。

这三行是交付回执；分析、通俗解释、证据和建议已在报告中，不再二次推理。
报告覆盖范围不是全部执行范围；无法完整统计工具调用时不报告总次数。
最大超时是预算，不是实测时长；未完成分页不称全量。

保存 `report.md`：**结论 → 四句话内通俗解释 → 必要证据 → 未验证/限制 → 最小下一步**。
每条证据只说明已观察内容；未检查的项不列已排除。不提供原始秘密或内部工具实现。
逐层排查按用户给的层次输出；专项版式可选用[模板](assets/diagnosis.md)，不为模板补探测。
交付前核对用户原文、上下文和原始返回；不能把已提供实例ID写成未提供。
HTTP根因按连接专项的四项证据门槛形成；磁盘历史恢复按其固定结构形成。
专项证据不满足时只交付部分诊断，不为满足模板增写排除项。
仅有HTTP探测回执、没有根因区分证据时，使用 `scripts/render_verified_report.py`
生成限定范围的观察报告；这不是完整根因诊断，不据其输出声称恢复或健康。

辅助工具：

```bash
python3 scripts/prepare_diagnosis.py --help
python3 scripts/run_diagnosis.py --help
python3 scripts/execute_diagnostic.py --help
python3 scripts/audit_contract.py --help
python3 scripts/summarize_history.py --help
python3 scripts/summarize_permission_gap.py --help
python3 scripts/render_config_summary.py --help
python3 scripts/deliver_report.py --help
python3 scripts/render_rule_gap.py --help
python3 scripts/render_verified_report.py --help
python3 scripts/render_repair_report.py --help
python3 scripts/restore_security_rule.py --help
python3 scripts/summarize_config.py --help
python3 scripts/validate_observations.py --help
python3 scripts/check_evidence_gaps.py --help
python3 scripts/compare_protected_baseline.py --help
python3 scripts/score_process_compliance.py --help
```

观察校验、响应包络和字段diff仅检查给定输入，不证明来源真实性、业务或授权。
`score_process_compliance` 仅为**文案格式 lint**，不是合规分。
包内执行回执与宿主预算的责任范围见[执行边界](references/execution-boundary.md)。
