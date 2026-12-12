# CP 配置与运行查询

以下命令仅用于 CP 脚本的具体错误、pending 或运行关联问题。正常发布的终态等待和部署 RecordID 关联由 cp_release.py 完成，等待超时沿同一目录重跑或使用 `--check-only`，不把下列命令追加为发布步骤。参数依据 `ve cp <Action> --help`，响应字段与官方 Python SDK 5.0.62 的 CP 模型交叉核对；本轮未重新执行云端调用。

所有命令显式使用已授权 `CP_PROFILE`、实际 `CP_REGION`、已核实的 `CP_ENDPOINT`，POST、版本 `2023-05-01`；每次调用检查 `ResponseMetadata.Error`。下面的公共参数用 bash 数组保存，不能将请求与其他 API 业务参数混用：

```bash
export VE_CALLER_TYPE=ai_agent VE_CALLER_NAME=trae VE_SKILL_NAME=cp-api
CP_ARGS=(--profile "$CP_PROFILE" --region "$CP_REGION"
         --endpoint "$CP_ENDPOINT" --version 2023-05-01 --method POST)
```

## 工作区与流水线配置

```bash
ve cp ListWorkspaces "${CP_ARGS[@]}" \
  --Filter.Ids "$CP_WORKSPACE_ID" --PageNumber 1 --PageSize 100 \
  --query '{Metadata:ResponseMetadata,TotalCount:Result.TotalCount,Items:Result.Items[].{Id:Id,Name:Name}}' --output json

ve cp ListPipelines "${CP_ARGS[@]}" \
  --WorkspaceId "$CP_WORKSPACE_ID" --Filter.Ids "$CP_PIPELINE_ID" \
  --PageNumber 1 --PageSize 100 \
  --query '{Metadata:ResponseMetadata,TotalCount:Result.TotalCount,Items:Result.Items[].{Id:Id,Name:Name}}' --output json
```

创建超时尚无 ID 时，用 `--Filter.Name "$CP_PIPELINE_NAME"` 查询本工作区并精确匹配，再恢复原对象；重名不能任选。公开分页接口返回 `TotalCount`，与主机组 Inner 的 `Total` 不同；多页结果继续翻页。

需要核对配置时，在私有目录保存 `ListPipelines` 的完整响应，再读取精确 ID 的 Spec。服务端可能将 JSON Spec 规范化为 YAML，按对象解析。主干实测会省略任务的空 `dependsOn: []`，仅对原模板已有空数组的任务补空值后比较；不放宽其他字段。列表不含 Draft 时不将 null 当成 false。

## 运行与阶段

```bash
ve cp ListPipelineRuns "${CP_ARGS[@]}" \
  --WorkspaceId "$CP_WORKSPACE_ID" --PipelineId "$CP_PIPELINE_ID" \
  --Filter.Ids "$CP_PIPELINE_RUN_ID" --MaxResults 100 \
  --query '{Metadata:ResponseMetadata,NextToken:Result.NextToken,Items:Result.Items[].{Id:Id,Status:Status,Stages:Stages[].{Name:Name,Status:Status,Tasks:Tasks[].{Id:Id,Name:Name,Status:Status}}}}' \
  --output json
```

`ListPipelineRuns` 使用 `MaxResults/NextToken`，不使用 PageNumber/PageSize。下一页传返回的非空 `NextToken`。尚无 RunId 的 Webhook 触发可先省略 Filter.Ids，结合本次触发时间和运行关联信息查明 ID；不能直接将第一条或历史 Succeeded 当成本次结果。

终态按真实状态处理：Succeeded 才表示该层成功，失败或取消记录具体状态，运行中继续查询同一 ID，超过本次截止时间报告未完成，不重放 Webhook。

## 任务与日志

从同一运行的实际 Tasks 取得 TaskId，再查询：

```bash
ve cp ListTaskRuns "${CP_ARGS[@]}" \
  --WorkspaceId "$CP_WORKSPACE_ID" --PipelineId "$CP_PIPELINE_ID" \
  --PipelineRunId "$CP_PIPELINE_RUN_ID" --TaskId "$CP_TASK_ID" \
  --PageNumber 1 --PageSize 100 \
  --query '{Metadata:ResponseMetadata,TotalCount:Result.TotalCount,Items:Result.Items[].{Id:Id,Status:Status}}' --output json
```

TaskRunId 必须来自这次查询；步骤和输出引用在受控响应中读取。空 Steps 不等于没有日志，原生应用部署任务使用 `StepName=""` 查询任务级日志。

```bash
umask 077
ve cp GetTaskRunLog "${CP_ARGS[@]}" \
  --WorkspaceId "$CP_WORKSPACE_ID" --PipelineId "$CP_PIPELINE_ID" \
  --PipelineRunId "$CP_PIPELINE_RUN_ID" --TaskId "$CP_TASK_ID" \
  --TaskRunId "$CP_TASK_RUN_ID" --StepName "" --Offset 0 --Limit 100 \
  --output json > "$PRIVATE_LOG_FILE"
```

有真实步骤时换成实际 StepName。原始日志可能包含配置、下载地址或秘密，先在受控脚本中脱敏再展示，不直接 cat 整个文件。按实际返回的日志范围继续 Offset 分页。

## 应用变更与主机发布步骤

从该运行任务日志/输出中的 `RecordID` 取得本次变更 ID：

```bash
ve cp ListManagedAppChangeRecords "${CP_ARGS[@]}" \
  --WorkspaceId "$CP_WORKSPACE_ID" --AppId "$CP_APP_ID" \
  --Filter.Ids "$CP_CHANGE_RECORD_ID" --PageNumber 1 --PageSize 100 \
  --query '{Metadata:ResponseMetadata,TotalCount:Result.TotalCount,Items:Result.Items[].{Id:Id,Status:Status,Version:Config.BasicConfig.VersionNumber,TriggerType:TriggerType}}' \
  --output json

ve cp ListManagedAppChangeSteps "${CP_ARGS[@]}" \
  --WorkspaceId "$CP_WORKSPACE_ID" --AppId "$CP_APP_ID" \
  --ChangeRecordId "$CP_CHANGE_RECORD_ID" \
  --query '{Metadata:ResponseMetadata,Items:Result.Items[].{Id:ID,ChangeRecordId:ChangeRecordID,Phase:Phase,Type:Type,Status:Status}}' --output json
```

AppId 使用 `CreateManagedApp.Result.Id`，不能以 Spec 的 app 名称代替。步骤响应使用 `ID` / `ChangeRecordID`，不是 `Id` / `ChangeRecordId`；请求仍使用 `ChangeRecordId`。流水线 Succeeded 与应用变更 Succeeded 分别记录，并核对目标版本。收到 RecordID 但主机发布失败时只查该变更步骤，不重新创建应用。

## 触发器绑定

```bash
ve cp ListTriggers "${CP_ARGS[@]}" \
  --WorkspaceId "$CP_WORKSPACE_ID" --PipelineId "$CP_PIPELINE_ID" \
  --PageNumber 1 --PageSize 100 \
  --query '{Metadata:ResponseMetadata,TotalCount:Result.TotalCount,Items:Result.Items[].{Id:Id,Name:Name}}' --output json
```

触发器配置需要在私有完整响应中核对真实绑定，不输出 Webhook URL。`RunPipeline` 是独立主动触发 API；当前发布脚本统一触发 Webhook，明确发布失败允许重试一次且同一任务累计最多两次，查询时不得调用 RunPipeline 或另行发送 Webhook。创建与更新触发器的完整字段沿现有 cp_release.py，不因查询功能另建触发器。

官方依据：[ListPipelineRuns](https://docs.volcengine.com/docs/6461/1284015)、[Webhook](https://docs.volcengine.com/docs/6461/1285518)、[应用部署组件](https://docs.volcengine.com/docs/6461/2384166)。未收录的读取接口按版本和本环境真实契约处理。
