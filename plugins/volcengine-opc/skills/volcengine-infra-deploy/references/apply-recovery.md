# 直接执行与失败修复

[部署脚本](../scripts/terraform_apply.py)先通过官方 SDK 刷新指定 profile 的临时身份，再运行 init 和 apply；成功后在本阶段上传 TOS 业务包，将非秘密对象引用交给 CP。

| 实际错误 | 处理 |
|---|---|
| 字段/依赖不支持 | 读取该资源官方契约或当前 provider schema，修正同一模板再 apply；不改走 CLI 创建 |
| 部分创建 | 沿原 state 重跑，Terraform 处理剩余差异；仅对未入 state 或结果未知资源按归属查询/import |
| 超时或异步结果未知 | 查同一请求/资源，明确结果后恢复，不换名称或幂等键重复创建 |
| 认证失败 | 按 [profile 规则](../../volcengine-infra-prepare/references/provider-auth.md)修复原身份，不索要或导出长期密钥 |
| TOS 上传失败 | 资源已 apply 时保留原 state，修复 SDK 依赖/权限/包路径后重跑同一脚本；成功上传记录可复用，未成功不得进入 CP |
| 锁冲突 | 确定原操作已结束后恢复，不关闭 state 锁或自动 force-unlock |
| VPC 创建返回 InvalidOperation.Conflict | 同 VPC 子网串行创建；安全组、启动模板、AS 和 MySQL 等待全部子网完成，沿原 state 重跑 |
| 安全组已创建但立即配置规则冲突 | 使用示例的 security_group_rules_ready 与部署脚本，创建不带业务规则的组后等待 10 秒并查询 Available，再由完整 apply 配置；已有组只等待/查询，不清空原规则。未入 state 时先核实本任务对象再恢复，不能重建另一组 |
| 默认出站规则导致安全组读回不一致 | 新模板不声明重复的 egress_permissions，保留平台默认出站的 Optional+Computed 回读；修复仅改本任务配置，不清空云端规则或忽略整组变化 |
| MySQL 密码超过服务长度或字符规则 | 模板在首次创建资源前校验 8–32 字符、允许字符集及至少三类字符；自动生成使用 24 位且覆盖四类。只修复未创建账号的受控输入，不截断、回显或自动重置已创建实例密码 |
| AS 缺少 ECS 登录凭据 | 同模板新建 ECS 密钥对，启动模板引用 key_pair_name，AS 等待密钥和启动模板；不沿用镜像内旧密钥 |
| MySQL 目标可用区售罄 | 默认 SingleNode 仅配置 mysql_primary_zone_id；显式 DoubleNode 才配置备用区。数据库子网随主库区，创建未成功时只改选区沿原 state 重跑，不改 ECS/AS 或已创建数据库类型，不据历史 C/D 推定库存 |
| MySQL import 后误判替换 | provider 0.0.79 不回读部分创建字段；按下述同任务恢复例外处理，保留删除保护，不自动删除重建 |
| 容量、配额或网络失败 | 只查询对应错误所需信息；涉及方案/费用变化时展示受影响方案再按已有确认节点处理 |

完整日志保存在脚本返回的私有目录，先脱敏再分享。保留 state、原资源归属和持久化数据，不为修复自动销毁环境。资源与发布完成后进入 volcengine-app-verify，并行执行核心效果验证、安全校验和部署结构图生成。

云端正常创建 MySQL 与 AS/ECS 的等待不能通过修复凭据或模板消除。耗时汇报分别列出每次命令执行、云端创建等待以及定位/配置修复耗时；MySQL 和 AS 按依赖并行，不将两者创建耗时直接相加或将最后一次成功执行当作整轮耗时。

## MySQL 同任务 import 恢复

本轮 provider 0.0.79 实测：导入后 `allow_list_ids`、`port`、`super_account_name`、`super_account_password`、`charge_detail.number` 缺少回读值，原配置会触发替换；删除保护实际拒绝了删除。只对已确认本任务创建且缺失 state 的数据库 import，不接管历史数据库。

先依据本任务原始创建记录确认账号、计费配置和端口，通过官方 CLI 核实账号可用、白名单关联本实例及私网地址。密码不回读、不输出；不能将协议握手当作密码认证或业务 SQL 成功。实际配置一致且替换仅由上述缺失字段引起时，在本任务私有 Terraform 目录使用 `recovery_override.tf`：

```hcl
resource "volcenginecc_rdsmysql_instance" "main" {
  lifecycle {
    prevent_destroy = true
    ignore_changes = [
      allow_list_ids,
      charge_detail,
      port,
      super_account_name,
      super_account_password
    ]
  }
}
```

资源名称按实际模板填写。此例外仅用于已核实的恢复目录；不合入新任务默认模板，不忽略全部变更，不用于更改账号、端口、白名单或计费方式，也不关闭删除保护来通过 apply。其余替换原因继续按原错误修复。
