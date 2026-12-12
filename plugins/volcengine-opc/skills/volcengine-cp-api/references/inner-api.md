# CP Inner 请求契约

从主干 volcengine-app-deploy 的 `cp-managed-pipeline.md` 与 `cp-host-groups.md` 复制关键契约，按当前脚本流程整理。流水线创建/更新已在主干记录真实调用通过；主机组增量关联的限制仍保留。以下 JSON 为结构示例，实际请求使用本任务值。

## 脚本请求参考

以下 JSON 与字段说明用于修复 cp_release.py 的请求构造或配置；正常创建、更新和触发统一执行发布脚本，不按这些样例逐条调用 ve CLI。只读问题查询见[查询手册](queries.md)。

创建接口的 `Result.Id` 是真实服务端 ID；更新返回 `Result={}` 是正常结果，脚本仍检查 `ResponseMetadata.Error`。未收录的 Action 由脚本使用 `--force`，不能改成同名公开接口。

## 流水线草稿创建

`CreatePipelineInner` 请求：

```json
{
  "WorkspaceId": "<工作区 ID>",
  "Name": "<本次唯一名称>",
  "Spec": "<json.dumps 生成的 Spec 字符串>",
  "Draft": true,
  "Caches": [
    {"Key": "m2", "Path": "$(CP_WORKSPACE)/.m2", "Type": "System", "Description": "maven缓存", "IsUsed": false},
    {"Key": "gradle", "Path": "$(CP_WORKSPACE)/.gradle/caches", "Type": "System", "Description": "gradle缓存", "IsUsed": false},
    {"Key": "npm", "Path": "$(CP_WORKSPACE)/node_modules", "Type": "System", "Description": "nodejs npm缓存", "IsUsed": false}
  ],
  "ResourceLimitsTag": true
}
```

`Spec` 先由 YAML 解析得到对象，再序列化成 JSON 文本字符串；外层请求仍是 JSON，不发送 YAML 文本或嵌套 Spec 对象。创建成功保存 `Result.Id`，此时不运行。

使用包内[Temp.yaml](../../volcengine-app-deploy/assets/Temp.yaml)，只替换实际 `app/env/versionNumber`、prepare 的 VERSION 字面量、执行池及上传 `region/instance/repo`。保留 `build-archive/compile → app-deploy/appdeliver-deploy`、组件、输出、资源、超时、工作目录和表达式，不改成下载 TOS 或业务构建。

## 更新同一流水线

`UpdatePipelineInner` 请求：

```json
{
  "WorkspaceId": "<与创建一致的工作区 ID>",
  "Id": "<CreatePipelineInner 返回的 Id>",
  "Name": "<同一名称>",
  "Description": "<用途>",
  "Sources": null,
  "Caches": [
    {"Key": "m2", "Path": "$(CP_WORKSPACE)/.m2", "Type": "System", "Description": "maven缓存", "IsUsed": false},
    {"Key": "gradle", "Path": "$(CP_WORKSPACE)/.gradle/caches", "Type": "System", "Description": "gradle缓存", "IsUsed": false},
    {"Key": "npm", "Path": "$(CP_WORKSPACE)/node_modules", "Type": "System", "Description": "nodejs npm缓存", "IsUsed": false}
  ],
  "Notification": null,
  "ShareWorkspace": false,
  "Spec": "<完整可执行配置序列化后的 JSON 字符串>",
  "Draft": false
}
```

上述 null 和缓存是新任务基线；修复已有配置时保留其已授权来源与通知。更新返回空 Result，不产生新 ID。查询配置使用 `ListPipelines`，不假设存在 `GetPipelineInner`。

流水线原生部署保留：

```json
{
  "artifactList": [{
    "Type": "Output",
    "Artifact": "$(stages.build-archive.tasks.compile.outputs.artifactOutput_upload-artifact)",
    "PlaceholderName": "Image"
  }]
}
```

托管应用 TOS 业务包与模板测试 Artifact 分别配置；测试制品上传/部署成功不等于业务验收成功。

## 主机组接口

| Action | 请求与响应 | 实测边界 |
|---|---|---|
| ListHostGroupsInner | 无过滤列表 body `{}`，Result.Total / Result.Items | 北京与旧接入点查询已通过，过滤与分页仍按实际契约 |
| GetHostGroupInner | Id、PageNumber、PageSize；Result.HostEcsList.HostEcses | 已通过，成员不是直接数组 |
| CreateHostGroupInner | 下述带实例创建请求；Result.Id | 空组与带 ECS 的 Ecs 组已通过 |
| CreateHostServersInner | HostGroupId、Type=Ecs、HostEcs 对象 | 成功响应但成员未增加，增量关联尚未通过 |
| DeleteHostServerInner | HostGroupId、CP 成员 Id、Type=Ecs | 测试成员移除已通过，不覆盖关联业务副作用 |
| DeleteHostGroupInner | Id、Type=Ecs | 未关联应用的测试组删除已通过 |

`CreateHostGroupInner` 带实例请求：

```json
{
  "Name": "<名称>",
  "UId": "<小写标识>",
  "Type": "Ecs",
  "OnlyForSpecifiedWorkspaces": true,
  "SpecifiedWorkspaceIds": ["<工作区 ID>"],
  "EcsRegion": "<ECS 地域>",
  "EcsVpcId": "<VPC ID>",
  "EcsVpcName": "<VPC 名称>",
  "HostEcsList": [{
    "EcsId": "<实际 ECS ID>",
    "EcsName": "<实例名称>",
    "OsType": "<实际 OS>"
  }]
}
```

UId 小于 65 字符，使用小写字母、数字与连字符，不以数字或连字符开头/连字符结尾；单组最多 100 台实例，来自同一 VPC。服务端 `Id`、用户 `UId`、CP 成员 `Id` 与 `EcsId` 分别保存。

查询指定主机组：

```json
{"Id": "<主机组 ID>", "PageNumber": 1, "PageSize": 100}
```

安全投影：

```bash
ve cp GetHostGroupInner --profile "$CP_PROFILE" --region "$CP_REGION" \
  --version 2023-05-01 --endpoint "$CP_ENDPOINT" --method POST --force \
  --body "$(cat "$PRIVATE_REQUEST_FILE")" \
  --query '{Metadata:ResponseMetadata,Id:Result.Id,Total:Result.HostEcsList.Total,Members:Result.HostEcsList.HostEcses[].{Id:Id,EcsId:EcsId}}' \
  --output json
```

增量关联的主干方案请求：

```json
{
  "HostGroupId": "<已有组 ID>",
  "Type": "Ecs",
  "HostEcs": {"EcsId": "<实例 ID>", "EcsName": "<名称>", "OsType": "<OS>"}
}
```

该路径尚未通过成员持久化验证。必须查询实际成员，不据 HTTP 成功认定绑定完成，不自动删除业务组重建。首次创建使用已验证的 `HostEcsList` 路径。AS 成员增加不会自动同步到 CP 组。

移除成员请求：

```json
{"HostGroupId": "<组 ID>", "Id": "<CP 成员 ID>", "Type": "Ecs"}
```

删除组请求：

```json
{"Id": "<组 ID>", "Type": "Ecs"}
```

删除需要对应授权，不能删除仍被应用引用的组或共享资源。完整来源与限制见[主机组手册](../../volcengine-app-deploy/references/cp-host-groups.md)。
