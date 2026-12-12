# ECS 监控查询

## 指定告警规则未匹配

已知规则ID时先用 `ListRulesByIds --body '{"Ids":["<规则ID>"]}'` 查询一次，
经 execute_diagnostic 保存真实回执。Ids 是数组参数，不猜规则名过滤或把规则名当指标名。
返回未含指定ID时，使用 `render_rule_gap.py --context <上下文> --receipt <回执>
--rule-id <规则ID> --rule-name <规则名> --output report.md`，再用 deliver_report 交付。
这只证明本次未匹配，不证明不存在或未注册；不再追加 ListRules、GetMetricData 或审计
来凑“确认不存在”的结论。返回指定ID时按实际定义核对实例维度，不能按名称近似替代绑定。
未知响应形状保留缺口，不编造适配JSON；本工具只处理明确的未匹配响应，不是状态判定工具。

## CPU 只读取证主线

已知实例和地域时按下面顺序执行；将路径替换成本次 Skill 路径和新产物目录。
请求文件、执行回执和报告是三个不同产物，不互相替代。
产物使用当前获准项目内的 `artifacts/cpu` 等新目录，不使用全局 `/tmp`。

```bash
python3 "$skill_dir/scripts/prepare_diagnosis.py" --artifact-dir "$diag_dir" --instance-id "$instance_id" --region "$region" --project "$project"
python3 "$skill_dir/scripts/build_metric_window.py" --now --duration-seconds 1800 --output "$diag_dir/window.json"
python3 "$skill_dir/scripts/build_metric_request.py" --instance-id "$instance_id" --window "$diag_dir/window.json" --metric CpuTotal --output "$diag_dir/cpu-request.json"
python3 "$skill_dir/scripts/execute_diagnostic.py" --context "$diag_dir/context.json" --receipt "$diag_dir/cpu-receipt.json" -- ve cloudmonitor GetMetricData --region "$region" --body "$(cat "$diag_dir/cpu-request.json")"
```

前三步成功后才执行指标调用。第四步非零时先读取该回执的状态与错误码。
API 错误为 AccessDenied 时，停止指标分支，执行：

```bash
python3 "$skill_dir/scripts/summarize_permission_gap.py" --context "$diag_dir/context.json" --receipt "$diag_dir/cpu-receipt.json" --output report.md
```

只读调用失败仍有真实回执；原始 API 响应不是执行回执，不补造 command、exit_code 或 status
来适配报告工具。报告工具拒绝时保留错误并交付缺口，不重发云查询。
成功的 CPU 响应按已取得窗口分析；不调用权限缺口报告工具。

权限报告中的身份是云账号/角色，不是`VE_CALLER_NAME`；后者仅为调用来源归因。
没有查询到云身份时写“当前认证上下文权限不足，账号/角色未核实”，
不要求给`trae-cli`等宿主产品名授予IAM权限。

指标调用返回AccessDenied时，保留该响应、报告CPU/内存数据未取得并结束该查询分支。
不重复取相同指标、不进入额外Guest探测来假装补回历史数据。
权限需求交授权管理员核对最小范围；本Skill不授予权限、不改IAM。
AccessDenied 只证明该调用被拒，不证明请求参数正确，也不定位 IAM 拒绝层或具体维度授权。
上下文准备工具记录产物目录，执行器在其中保存被拒动作；同上下文的同动作自动重试会被拒绝。
不得换目录、换执行方式或编辑停止记录绕过；权限或目标确有变化后须先核实变化再另获重查授权。
当前 Guest 采样不能补回历史窗口。下一步仅让管理员核对实际身份与权限，不承诺重查必有曲线。
同一上下文的指标调用串行执行；用户只问 CPU 时只构造 CPU 请求，不并行追加内存。
AccessDenied 回执取得后使用 `scripts/summarize_permission_gap.py --context <上下文>
--receipt <拒绝回执> --output report.md` 交付权限缺口，最终回复沿用入口的三行格式。

限时采集恢复、告警观察或演练时，先读[对象与时间窗](verification-contract.md#对象与时间窗)。
规则 ID、项目和实例须先核对再轮询；记录样本时间和实际读到的时间。
窗口外回补不能改写窗口内验收，事后告警事件不能填成实时观察。

本页是本 Skill 的监控查询契约。指标无数据、指标不存在或查询返回参数错误时，
先区分空结果、采集缺口和契约错误；不要因此加载其他 Skill、在线搜索文档或猜测新的
Namespace、SubNamespace、MetricName、维度和参数形式。按当前契约定向修正一次；
仍无法确认时保留监控证据缺口，并继续不依赖该指标的其他诊断。

无特殊说明异常诊断或负载、重启等专项排查需要历史指标时读本页。
基础监控与操作系统监控是不同来源；内存等 OS 指标需要 O11yAgent，
云助手可用不代表操作系统监控已启用。不为补历史数据而安装采集器。

## 已核对的最小指标集

| 字段 | CPU | 内存 |
| --- | --- | --- |
| Namespace | VCM_ECS | VCM_ECS |
| SubNamespace | Instance | Instance |
| MetricName | CpuTotal | MemoryUsedUtilization |
| Instances[].Dimensions | Name=ResourceID，Value=实例 ID | 同左 |
| 单位 | %，仍核对 Result.Data.Unit | %，仍核对 Result.Data.Unit |

仅使用这组已核对指标名；load、iowait、IO 延迟、进程与网络计数通过场景页的
Guest 探测或用户已有监控材料补充，不填造云监控名称。历史 Guest 数据不可得时说明缺口。

## 构造请求

使用当前 Skill 自带的 `scripts/build_metric_window.py` 和
`scripts/build_metric_request.py` 生成请求，不在运行时创建代码文件。
内部窗口始终归一化为 UTC；历史时间使用用户指定或已确认上下文中的时区。
未带时区且上下文无法确认时，先按默认 `Asia/Shanghai` 解释并立即转换为 UTC，
有界查询并注明“时间暂按 Asia/Shanghai（UTC+08:00）解释”；不将默认值写成已确认事实。
报告沿用明确时区，未指定时使用同一默认时区并注明，不根据 Region 或宿主本地时区改写。
实例与宿主的时间显示不同，先用已有时区/偏移换算到同一时刻；
只有换算后仍矛盾且影响故障窗口或因果判断时才补问，不为时区确认新增 Guest 探测。
无法可靠换算的证据保留时间缺口，不强行用于因果结论，也不猜多个时区反复查询。
依[调用约定](evidence.md)设置 `diag_skill_dir`、绝对路径 `diag_dir` 和 `diag_ve`，
在同一 shell 执行。
CPU 与内存分别保留请求和响应，不通过 `cd` 改变路径基准：

```bash
python3 "${diag_skill_dir:?}/scripts/build_metric_window.py" \
  --now --duration-seconds 1800 \
  --output "$diag_dir/metric-window.json"

python3 "${diag_skill_dir:?}/scripts/build_metric_request.py" \
  --instance-id "$diag_instance" \
  --window "$diag_dir/metric-window.json" \
  --metric CpuTotal \
  --output "$diag_dir/metric-request-cpu.json"
diag_ve cloudmonitor GetMetricData \
  --body "$(cat "$diag_dir/metric-request-cpu.json")" \
  > "$diag_dir/metric-cpu.json"

python3 "${diag_skill_dir:?}/scripts/build_metric_request.py" \
  --instance-id "$diag_instance" \
  --window "$diag_dir/metric-window.json" \
  --metric MemoryUsedUtilization \
  --output "$diag_dir/metric-request-memory.json"
diag_ve cloudmonitor GetMetricData \
  --body "$(cat "$diag_dir/metric-request-memory.json")" \
  > "$diag_dir/metric-memory.json"
```

请求中的 `StatisticsMethods` 为数组；响应中每条 `MetricDataResults[]` 序列的
`StatisticsMethods` 是字符串 `"avg"` 或 `"max"`，不是字典。API 的
StartTime/EndTime 是 Unix **秒**，Period 为字符串。
必须显式传 Instances，不能省略后查询整个地域。

脚本同时输出 UTC RFC3339 和 Unix 秒；不得从宿主 `date` 输出、无时区时间或字符串
拼接中构造 `+08:00` 等偏移。

## 返回、窗口与结论

- 读取 `Result.Data.Unit` 和 `Result.Data.MetricDataResults[]`；
  按 `Dimensions` 中 ResourceID 匹配目标，按该序列的 `StatisticsMethods` 区分聚合方式；
  返回中的 `StatisticsMethods` 实际是字符串 `"avg"` 或 `"max"`，不是字典，
  不要对其元素调用 `.get()`。再固定读取 `DataPoints[]` 的 `Timestamp/Value`，
  均值和最大值分别解释。不要把 `StatisticsMethods` 名称猜成数据点字段，也不要为确认
  结构反复试写临时解析代码；结构不符合此契约时保留指标证据缺口。
- 健康检查报告基于 `StatisticsMethods=avg` 序列：窗口均值为所有有效点的算术平均值，
  范围为同一序列的最小值–最大值。`StatisticsMethods=max` 序列的最大点仅作为峰值，
  不把 avg 序列范围、max 序列峰值或多个点的集合误写成“均值”。
- 使用 `scripts/summarize_healthcheck.py` 计算上述值；不要将完整 metric JSON 打印到上下文
  后由模型手工计算。
- 每次最多 50 个实例、1440 个数据点；本流程单实例、1m 周期、两种统计，
  保守每段不超过 6 小时，避免统计序列合计超限。长窗口分段请求，
  保持周期一致并按维度/时间/统计方法去重，不靠下一页获取时序。
- API 按周期将 StartTime 向后、EndTime 向前对齐，边界采样可能缺失；
  必要时外扩一个周期后再取原窗口，结束时间不得超过查询时刻。
  记录实际首末时间、断点及延迟，不默认完整覆盖。
- CPU 峰值只打开假设；需持续性及 Guest/业务证据。内存 used 高不直接等于 OOM。
  no data、维度不匹配、权限失败分开报告，不能用空序列证明健康。
