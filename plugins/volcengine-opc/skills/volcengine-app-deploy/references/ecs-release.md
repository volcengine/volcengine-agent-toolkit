# ECS 发布与回退

## 关键约束

- 顺序为资源部署脚本创建 Terraform 基础资源并上传 TOS，再由 CP 脚本部署托管应用、创建流水线，最后验证服务并触发。
- 部署包与源码归档均保持私有，版本使用独立对象路径；桶不允许公共读写，归档排除秘密和生产数据。
- 主机准备与取证走云助手，业务发布走 CP，不通过 SSH、Git 拉取或脚本下载代替托管应用。
- 原始日志、凭据、缓存、Git 历史和 Agent 资料不进入归档。

## 1. 接收已上传制品

部署阶段直接分发 volcengine-app-prepare 当前已验证版本的 tar.gz 部署包，CP 使用 Binary 模式和实际启停脚本运行服务；不构建业务容器镜像或要求 Docker/CR。测试记录沿用同版源码的核心验证，云上发布效果由后续验收记录。

接收 volcengine-infra-deploy 脚本已上传的业务包与 bucket/key/region/sha256；服务部署阶段不再上传。业务包保持 private，沿实际版本和包参数配置，不匿名下载复检。

## 2. 配置 CP

Terraform 创建并启用 AS 后，按 [实例角色脚本](../../volcengine-infra-deploy/references/scaling-role-script.md)创建角色/权限并绑定派生 ECS，只接收 status=bound 的当前实际 instance_ids；后续扩容先用同一 --scaling-group-id 执行 --reconcile 补绑，再关联 CP 和发布。脚本不创建或修改 AS，未确认角色的成员不提前作为发布目标。

使用本任务新派生 ECS 新建[主机组](cp-host-groups.md)，按[托管应用](cp-host-deploy.md)绑定本任务新建 TOS 和实际启停脚本。仅同一任务续跑保留已创建对象，首次停止兼容服务不存在。

## 3. 运行发布

按[已有 CP 脚本](cp-release-script.md)执行托管应用部署、流水线和触发器创建/修改；完成后先验证入口可达，最后触发 Webhook；明确发布失败允许重试一次，累计最多两次。汇报实际入口与结果，继续观测配置与最终安全校验。

## 4. 修复或回退

失败只查同一运行和对应错误。恢复上一固定版本时使用完整 CP 应用配置，TriggerManagedAppDeploy 仅用于授权恢复/回退。保留持久数据和共享配置，代码回退不能代替数据恢复。

## 5. 收尾

仅清理已授权临时对象，保留运行所需身份。最终生成并打开安全报告和结构图后结束，不追加业务或配置复测。

## TOS 源码上传（默认）

保留主干 [tos_release.py](../scripts/tos_release.py) 的源码归档发布能力，默认通过 `ve tosutil` 执行 `upload --acl private`。源码归档包含正式源码、配置示例和项目文档，排除真实凭据、Git 历史、生产数据、日志及 Agent 资料；桶禁止公共读写。上传按大小与摘要幂等判断并读回，复用同内容对象时仍显式设置私有 ACL，不能沿用历史公共权限。记录源码 `tos://` URI 与摘要，不生成公共下载地址或默认签名链接；需要临时分享时仅按用户明确要求使用 presign。业务部署包已由 volcengine-infra-deploy 上传，不在本阶段重传。
