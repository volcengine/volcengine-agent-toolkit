# CP 主机组与 ECS 关联

## 关键约束

- 资源创建后使用实际实例集合，仅关联授权的同 VPC Linux 实例；标签先解析为固定集合。
- 正常流程由[cp_release.py](cp-release-script.md)执行组创建与 ECS 绑定；内部使用 ve cp、POST、版本 `2023-05-01`。北京接入点来源见[服务地址](https://docs.volcengine.com/docs/6461/1802289)。
- Type 使用已实测的 `Ecs`；服务端 Id、用户 UId、ECS 实例 ID 和 CP 成员 ID 分别使用。
- 新组带实例创建已通过；CreateHostServersInner 曾返回成功但成员未增加，增量关联仍需按实际错误处理，不删除业务组重建。

## 1. 新建

每次交付新建主机组，使用本任务唯一 UId 和新 AS 派生实例。仅同一任务续跑使用已创建组 ID，未知结果先查本任务原对象。创建请求：

```json
{
  "Name": "<主机组名称>",
  "UId": "<小写标识>",
  "Type": "Ecs",
  "OnlyForSpecifiedWorkspaces": true,
  "SpecifiedWorkspaceIds": ["<工作区 ID>"],
  "EcsRegion": "<ECS 地域>",
  "EcsVpcId": "<VPC ID>",
  "EcsVpcName": "<VPC 名称>",
  "HostEcsList": [{
    "EcsId": "<授权实例 ID>",
    "EcsName": "<实例名称>",
    "OsType": "<实际 OS>"
  }]
}
```

UId 长度小于 65，使用小写字母、数字和连字符，不以数字或连字符开头、不以连字符结尾。

将该对象填入脚本的 host_group_request，由脚本执行并传递真实组 ID。

## 2. 配置应用

使用返回的 Id 和授权实例直接进入[托管应用](cp-host-deploy.md)。不追加 Agent、成员或可见范围读回。

## 3. 失败修复

超时先查原对象。GetHostGroupInner 使用 Id、PageNumber、PageSize；ECS 成员是 HostEcsList.HostEcses，不能当作数组直接投影。不要输出 HostServerList、ConnectionConfig 或完整含秘密响应。

## 4. 授权移除

DeleteHostServerInner 传 HostGroupId、CP 成员 Id、Type=Ecs；DeleteHostGroupInner 传组 Id、Type=Ecs。仅处理授权对象，保留仍关联应用或共享的组。
