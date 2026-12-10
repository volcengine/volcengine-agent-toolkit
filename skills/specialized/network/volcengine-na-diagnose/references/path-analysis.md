# 路径分析

<!-- 已适配 Volcengine Agent Toolkit。 -->

先执行 [执行约定](execution.md) 的 CLI、账号和 Python 检查。本场景仅处理 IPv4。遇到 IPv6、域名或无法确认的地址时，说明限制并补问可用于分析的 IPv4 或资源标识。各端支持的资源类型和 ID/IP 填法见 [路径资源指引](path-resources.md)。

## 补齐路径输入

1. 检查源端类型和标识、目的端类型和标识、各类型要求的 IP、协议与 TCP/UDP 目的端口。ICMP 省略端口。已有完整输入时直接标准化，无需补问两端实际地域。只缺协议或端口时只问这些字段。
2. 缺少资源字段时，运行 `prompt missing-input`。传入已知字段和已确认类型，完整展示 `user_prompt`。需要只读补齐或用户明确要求校验时，按 [路径资源指引](path-resources.md#5-资源查询与-resolve-规则) 运行 `resolve`。
3. `resolve` 使用 `resourcecenter:SearchResources`，按 `NextToken` 翻页直至查完，失败时停止。向用户展示查询概要和候选。多个候选时请用户选定，缺字段时只补问缺项。已定位资源后进入标准化。

下列示例中的方括号表示可选参数，执行时去掉方括号。所有命令应使用 [执行约定](execution.md) 中的调用标记。

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  python3 "<skill-root>/scripts/na_path_analysis.py" prompt missing-input \
  [--source-type "<SourceType>" --source-type-confirmed] [--source-id "<SourceId>"] [--source-ip "<SourceIP>"] \
  [--target-type "<TargetType>" --target-type-confirmed] [--target-id "<TargetId>"] [--target-ip "<TargetIP>"] \
  [--protocol "<Protocol>"] [--target-port "<TargetPort>"]

VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  python3 "<skill-root>/scripts/na_path_analysis.py" resolve --side "<source|target>" \
  [--resource-type "<ResourceType>"] [--resource-region "<ResourceRegion>"] \
  [--id "<ResourceId>"] [--ip "<IPv4>"] [--name "<ResourceName>"]
```

## 标准化并发起分析

1. 运行 `normalize` 做本地校验。调用地域优先使用用户选定的 `--region`，其次是 `VOLCENGINE_REGION`，两者缺省时脚本给出默认值 `cn-beijing`。核对实际调用地域，再用于发起分析。两端资源实际地域用于识别资源。
2. 使用相同的标准化入参运行 `analyze --confirmed`，保留 `normalize` 生成的 `PathName`。默认 `Save=false`，用户明确要求保存时才在预览与执行中传 `--save`。创建和读取需要 `na:CreatePathAnalysis`、`na:GetAnalysisPathReport`。
3. 默认每 5 秒查询一次，等待最多 180 秒。保留 `PathId`、`PathReportId` 和调用地域。超时或查报告失败后用相同 ID 继续查询已有报告。

`--confirmed` 表示标准化输入已核对，并且适用的执行前提已满足。内置模式下，展示目标、地域、是否保存及完整命令，取得用户确认后执行。CLI 安全策略模式下，由策略判定是否需要确认。用户批准被拦截的请求后才追加一次 `--yes`。`analyze --yes` 仅重试创建；报告查询被拦截时用同一报告 ID、调用地域和 profile 执行 `report`，该命令的 `--yes` 只传给首个查询。安全策略拒绝时停止。

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  python3 "<skill-root>/scripts/na_path_analysis.py" normalize \
  --source-type "<SourceType>" --source-id "<SourceId>" [--source-ip "<SourceIP>"] \
  --target-type "<TargetType>" --target-id "<TargetId>" [--target-ip "<TargetIP>"] \
  --protocol "<Protocol>" [--target-port "<TargetPort>"] [--region "<Region>"]

VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  python3 "<skill-root>/scripts/na_path_analysis.py" analyze \
  --source-type "<SourceType>" --source-id "<SourceId>" [--source-ip "<SourceIP>"] \
  --target-type "<TargetType>" --target-id "<TargetId>" [--target-ip "<TargetIP>"] \
  --protocol "<Protocol>" [--target-port "<TargetPort>"] --region "<ConfirmedRegion>" \
  --path-name "<ConfirmedPathName>" --confirmed
```

## 查询与解读报告

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  python3 "<skill-root>/scripts/na_path_analysis.py" report \
  --path-report-id "<PathReportId>" [--region "<Region>"] [--json]
```

- 用报告所属调用地域。报告返回 `Finish` 后才根据 `Reachability` 得出可达性结论。报告未完成、找不到或 API 返回错误时，展示实际状态和继续查询所需的 ID。
- 默认使用脚本返回的结论、异常证据、ResultCode 解释和拓扑。保留脚本生成的 Mermaid，渲染不支持时用脚本的文字拓扑。无法生成拓扑时说明报告数据缺失或不完整。若结论是 `Unknown` 或 `Unreachable`，结合异常节点给出排查建议。
- 需要命中规则、`RuleId` 或策略 ID 时，使用 `report --json` 内部核对 `summary.abnormal_nodes[].data` 和解析后的 `summary.report_details[].Data`，仅展示与问题相关的字段。API 未返回的字段明确标注。

## 反向与重新分析

- 只在用户要求反向分析时交换源和目的端的类型、ID、IP。目的端为 CLB 或私网 IP 时说明反向限制。校验交换后的端类型，保持原协议。TCP/UDP 反向目的端口须重新确认，ICMP 仍省略端口。按正向分析流程提交，使用新报告 ID。
- 用户要重新分析已保存路径时，核对 `PathId` 和原调用地域，按 [操作确认规则](execution.md#操作确认与结果) 调用 `ReanalysisPath`，再用新返回的 `PathReportId` 查报告。需要 `na:ReanalysisPath`。

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  ve na ReanalysisPath --PathId "<PathId>" --region "<Region>" --output json
```

用户明确要求删除路径记录或报告时，核对目标 ID、地域和删除影响，按 [操作确认规则](execution.md#操作确认与结果) 执行对应命令。

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  ve na DeleteAnalysisPath --PathId "<PathId>" --region "<Region>" --output json

VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-na-diagnose \
  ve na DeleteAnalysisPathReport --PathReportId "<PathReportId>" --region "<Region>" --output json
```

参考 [路径分析报告](https://docs.volcengine.com/docs/NetworkAdvisor/GetAnalysisPathReport-Gettingapathanalysisreport?lang=zh)、[重新发起路径分析](https://docs.volcengine.com/docs/NetworkAdvisor/ReanalysisPath-Restartingapathanalysis)。
