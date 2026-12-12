# 磁盘与文件系统诊断

## Table of Contents

- [选择问题](#选择问题)
- [当前空间证据](#当前空间证据)
- [清理后旧文件又出现](#清理后旧文件又出现)
- [历史恢复报告的固定结构](#历史恢复报告的固定结构)
- [设备与挂载](#设备与挂载)
- [修复边界](#修复边界)

## 选择问题

用户描述决定首个分支，不要求每个磁盘问题都执行全部检查：

| 用户现象 | 首个分支 |
| --- | --- |
| 刚清理、旧文件又出现，版本变回去 | 历史恢复 |
| 不能创建文件，但还有字节空间 | inode、只读挂载或权限 |
| 删除后df不降、du与df差异大 | deleted句柄 |
| 控制台挂载，Guest看不到盘 | 设备与挂载 |
| 单纯空间紧张 | 当前字节、inode与目录占用 |

已有目标、时间和现场摘要可复用，不为“确认”重新查询或追加其他分支。
云盘Size是控制面容量，不是文件系统可用空间。

## 当前空间证据

需要Guest证据时通过已授权的[云助手](cloud-assistant.md)执行一段有界只读探测：

| 检查 | 证据 | 允许的解释 |
| --- | --- | --- |
| 字节与inode | `df -hT`、`df -i` | 该次采样的容量/inode使用率 |
| 目录占用 | 限制文件系统与深度的`du` | 该目录当前占用；不代表历史写入 |
| deleted句柄 | `lsof +L1`或特定进程fd摘要 | 该次采样是否存在deleted句柄 |
| 挂载状态 | `findmnt` | 当前挂载点、设备和rw/ro状态 |
| 内核错误 | 窗口内存储错误摘要 | 该窗口内已观察错误，不外推全历史 |

deleted句柄导致空间不释放需要：目标挂载点紧张、句柄大小与缺口量级相符、
目标业务进程确实持有该句柄。结果为空写“当前未发现”，不写“清理时不存在”。
当前故障已消失时，报告当前结果及历史证据缺口，不默认是别人修过。

## 清理后旧文件又出现

### 最小调用顺序

先用用户已有现场摘要取得卷ID并核对它与实例的归属。下面变量来自已确认输入，
`skill_dir` 是当前 Skill 的实际路径，`diag_dir` 是新产物目录。
`diag_dir` 和 `audit_dir` 都必须位于本次获准工作区内，例如 `artifacts/volume` 和
`artifacts/audit`；不使用全局 `/tmp` 或工作区外路径，也不复用其他任务目录。
上下文参数是 JSON 文件，不是目录；请求参数是 JSON 内容，不是 `@文件名`。

```bash
python3 "$skill_dir/scripts/prepare_diagnosis.py" --artifact-dir "$diag_dir" --instance-id "$instance_id" --region "$region" --project "$project"
python3 "$skill_dir/scripts/execute_diagnostic.py" --context "$diag_dir/context.json" --receipt "$diag_dir/volumes.json" -- ve storageebs DescribeVolumes --region "$region" --InstanceId "$instance_id"
```

解析已保存的卷回执，确认所需卷ID与实例一致；已有多个卷且无法唯一对应挂载点时保留缺口。
确认卷后在新目录 `audit_dir` 绑定用户问题窗口：

```bash
python3 "$skill_dir/scripts/prepare_diagnosis.py" --artifact-dir "$audit_dir" --instance-id "$instance_id" --region "$region" --project "$project" --audit-start "$start_iso" --audit-end "$end_iso" --audit-resource-id "$volume_id"
python3 "$skill_dir/scripts/execute_diagnostic.py" --context "$audit_dir/context.json" --receipt "$audit_dir/snapshots.json" -- ve storageebs DescribeSnapshots --region "$region" --VolumeId "$volume_id"
python3 "$skill_dir/scripts/execute_diagnostic.py" --context "$audit_dir/context.json" --receipt "$audit_dir/audit.json" -- ve cloudtrail LookupEvents --region "$region" --body "$(cat "$audit_dir/audit-request.json")"
python3 "$skill_dir/scripts/summarize_history.py" --context "$audit_dir/context.json" --audit "$audit_dir/audit.json" --snapshots "$audit_dir/snapshots.json" --guest "$guest_summary" --output report.md
python3 "$skill_dir/scripts/deliver_report.py" --report report.md
```

每次云调用结束并检查回执后才进行下一步；失败回执仍保留，输入有误先读错误而非工具源码。
不能将上面的全部步骤盲目连接为成功链；审计失败时按实际回执交付历史未验证。
完成该主线后交付三行，不为复核已有结果追加目录、帮助或云查询。

这一分支最多补一组卷/快照查询及一组窄窗口审计。先确认来源与实际参数，再执行：

| 证据 | 查询意图 | 核对内容 |
| --- | --- | --- |
| 当前卷 | `storageebs DescribeVolumes` | 精确VolumeId、InstanceId及当前状态 |
| 快照元数据 | `storageebs DescribeSnapshots` | SnapshotId、来源卷、创建时间和状态 |
| 历史动作 | `cloudtrail LookupEvents` | EventName、目标资源、带时区EventTime、ErrorCode、EventDetail请求参数 |

参数和分页按当前Action完整帮助，不凭记忆创造过滤参数。
已核对最小调用：查询实例所挂卷用 `DescribeVolumes --InstanceId <实例ID>`，
按已知卷查询用 `--VolumeIds.1 <卷ID>`；查询卷快照用 `DescribeSnapshots --VolumeId <卷ID>`。
DescribeVolumes 没有单数 VolumeId、InstanceIds 或通用 Filters；不套用其他产品的过滤结构。
已保存的响应在本地解析；分页未完整只报告已取得范围。
审计详情含JSON字符串时解析后匹配卷ID和SnapshotId，不用整段字符串包含匹配代替身份核对。
目标卷核实后，使用 `prepare_diagnosis.py --audit-start <带时区起点> --audit-end <带时区终点>
--audit-resource-id <卷ID>` 在新产物目录绑定本次窗口，保存 `audit-request.json`。
这三个字段同时给出；起止由用户时序确定，不把历史窗口替换成当前日期。
通过 `execute_diagnostic.py` 调用 `ve cloudtrail LookupEvents --region <地域> --body <请求文件内容>`。
请求为 `StartTime/EndTime` Unix 秒和 `LookupConditions`，不得手算 epoch。
执行器拒绝与上下文不同的窗口/目标或窗口外事件；出现拒绝即检查原始时间及请求，不改回执绕过。
这一校验只核对提交的请求与返回范围，不证明接口来源、快照内容或唯一根因。

**来源必须分开**：DescribeSnapshots的CreationTime只证明快照元数据；
只有审计返回EventName=CreateSnapshot才可以写“观察到CreateSnapshot事件”。
快照内容没有读取校验时，不写“已核验快照包含这些日志”。

成功RollbackVolume事件精确匹配目标卷、来源快照且时序吻合时，可以确认：
“观察到该卷在该时刻执行回滚，恢复旧状态能解释文件重现。”
它不证明清理操作成功，也不证明清理未命中或历史写入已经排除。
没有审计或审计失败时，根因保持未确认。

文件mtime、UUID不变、重挂载及当前无写进程均不能区分清理未命中、历史写入或恢复。
时间相互矛盾时先换算；仍无法对齐时，不用该时序确认原因。

## 历史恢复报告的固定结构

审计取证后使用 `scripts/summarize_history.py --context <上下文> --audit <执行回执>
--snapshots <快照执行回执> --guest <现场摘要> --output report.md` 整理真实证据。
快照和现场摘要参数可省略；工具不执行云操作，不证明输入真实性。
输出采用下述边界，不能覆盖原回执或另写与摘要冲突的原因。
最终回复仅引用工具生成的限定结论、报告路径与未验证项，不另写回滚故事或策略建议。

报告只填下面五个槽位，最后回复沿用同一结论，不另写候选排序或排除表：

1. **结论**：观察到的回滚动作与“能解释重现”，或者“历史动作未核实，根因未确认”。
2. **当前观察**：容量、inode、deleted句柄、文件时间，仅说明该次采样。
3. **历史动作**：只列真实审计EventName、成功/失败、目标卷、来源快照和原始时区时间。
   快照创建时间放独立“元数据”行，不伪装为审计事件。
4. **未验证**：清理实际效果、历史写入、恢复内容校验、发起者等确实未取得的证据。
5. **下一步**：核对实际回滚的发起者、授权与目的；不建议删除快照、禁备份或再次清理验证。

现场证据只给出deleted_handles等摘要时，来源写“用户/宿主现场摘要”，不改写成实际执行过
`lsof`、`df`或`date`。文件读取失败/空输出写读取缺口，不推定文件不存在。
时间间隔按实际时间相减，00:05到00:12是7分钟，不能靠自然语言估计。

示例句式：“当前采样未见deleted句柄；该结果不覆盖清理时刻。”
不要把“当前未见”在摘要里改写成“不是该原因”，也不赋“高置信”概率。
通俗解释沿用证据边界：“观察到该卷回滚到较早快照，能解释文件重现；尚未核验实际恢复内容。
清理是否实际生效、历史是否有其他写入仍未核实。”
当前容量与历史重现是独立维度：used=96%是当前字节空间紧张，
inode=1%和deleted_handles=0不能把它改写为“磁盘空间不是问题”或“盘健康”。
用户要求先别改时只做诊断；所有变更建议都必须满足原有数据保留与授权限制。
下一步仅描述待核对的发起者、授权与目的；请求字段和响应字段必须区分，
响应缺少身份信息时不能创造“追加CallerIdentity字段查询”等参数。具体命令须先核验完整帮助；
帮助不支持时只交付证据需求，不给猜测命令，也不把未查的自动策略作为事实。
工具预算统计所有实际调用，包括帮助、读取和重复查询；不能用业务查询数量代替总调用数量。

## 设备与挂载

精确对应卷ID与Guest设备：云侧归属 → `lsblk`设备识别 → 文件系统 → `findmnt` →
必要时核对持久挂载摘要。`attached`不证明Guest已识别或挂载。
不默认格式化；镜像数据盘映射按实际DescribeImages结果核对。
需要读取fstab等文件时仅输出必要且非敏感字段，不输出凭据或完整连接串。

## 修复边界

“先别改”不删、不重启、不回滚；缓存清理必须是明确授权目录及可再生内容。
日志可能有业务/审计价值，不按扩展名默认可删。
日志重开必须先核对应用支持方式；SIGHUP可能结束不支持它的服务，不能靠惯例发送。
数据回滚、盘挂载/卸载或容量变更交任务编排。
删除0个文件就报告0个，不把执行命令写成已经释放空间。
