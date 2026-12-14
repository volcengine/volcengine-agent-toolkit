# ECS 凭据准备、服务角色授权与绑定

## 准备 API Key 与 KMS 凭据

凭据创建与运行身份接入是两个阶段。ECS 和 VKE 使用相同的方舟 Key → KMS 创建、托管和脚本内部比较流程，区别在于后续分别使用实例角色与 IRSA 读取。共用脚本保存在并列的 `volcengine-kms-irsa/scripts/`；从 ECS 入口仅执行凭据准备部分。回读响应仅在受控脚本内捕获和比较，Agent 只接收校验状态与非秘密引用，不能调用直接返回凭据明文的工具完成比较。

`SKILL_DIR` 为 ECS 子技能的绝对路径，凭据工作目录为项目外受限工作目录。按目标选择命令，默认只查看计划，已授权执行时追加 `--execute`：

```bash
# Store the Key and compare the captured readback internally; emit status only.
python3 "$SKILL_DIR/../volcengine-kms-irsa/scripts/sync_apikey_to_kms.py" \
  --work-dir "<凭据工作目录>" --region "$REGION" --secret-name "$SECRET_NAME"
```

已有方舟 API Key、尚未托管到 KMS 时，指定准确的数字 ID：

```bash
# Retrieve the value by numeric ID inside the script; never pass a raw API Key.
python3 "$SKILL_DIR/../volcengine-kms-irsa/scripts/upload_kms.py" \
  --api-key-id "$ARK_KEY_ID" \
  --work-dir "<凭据工作目录>" --region "$REGION" --secret-name "$SECRET_NAME"
```

已有 KMS 凭据时跳过上述命令，核对来源与归属后使用其引用。共用流程创建 `Generic` 凭据，内容为含 `api_key`、`api_key_id`、`base_url` 的 JSON；后端按该格式读取。执行身份和实例运行角色分开，实例角色只需要读权限。

运行前读取[共享凭据操作与续跑规则](../../volcengine-kms-irsa/references/provisioning.md)和[秘密隔离要求](../../volcengine-kms-irsa/references/security.md)，包括 profile/项目核对、授权参数、stdio 通道、同名比较及结果未知时恢复。Key 原值不经过聊天、命令参数或明文文件。创建或托管完成后，继续下面的 ECS 角色授权与绑定。

## 创建最小权限角色

在 IAM 控制台新建角色，选择信任身份“服务”及可信服务“云服务器”，创建**普通服务角色**。控制台生成 ECS 服务信任策略；从实际角色详情核对信任对象，不使用 VKE 的 OIDC 信任模板，不勾选权限由系统预设的服务关联角色。

将以下自定义策略附加到应用专用角色：

```json
{
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["kms:GetSecretValue"],
      "Resource": [
        "trn:kms:${Region}:${AccountID}:secrets/${SecretName}"
      ]
    }
  ]
}
```

`${Region}` 为 KMS 凭据地域（如 `cn-beijing`），`${AccountID}` 为目标账号 ID，`${SecretName}` 为实际凭据名。优先复制凭据元数据中的准确 TRN 并核对替换结果；默认不使用通配符。复用角色时核对全部附加策略和授权范围，精确读策略不会收窄已有的宽泛权限。

实例角色只负责读取。Key 创建、KMS 凭据写入和角色管理由独立执行身份完成。按目标 KMS 凭据类型确认服务开通、凭据版本和加密主密钥状态，不为排障直接授予 `KMSFullAccess`。

## 将角色绑定到实例

在 ECS 控制台选择目标项目、地域和实例，进入“··· → 实例设置 → 绑定 IAM 角色”，选择上述角色。绑定后实例取得该角色全部权限。

按官方实例角色文档核对绑定数量限制；已有应用角色时先核对其业务用途与权限，不能自动解绑替换。查询结果可能同时包含平台系统角色 `ServiceRoleForVolcECS` 和用户绑定的应用角色，不能把系统角色的存在当成应用已配置 KMS 权限。SDK 的 `type=user` 元数据查询用于查找用户角色。官方文档注明暂不支持同时为多台实例绑定，批量准备时逐台记录绑定需求和结果。

沿已授权的基础设施流程实施。使用 CLI/API 时先加载宿主 `volcengine-cli` 并核对当前参数；相关接口为 `AssociateInstancesIamRole`、`DescribeInstancesIamRoles` 和 `DisassociateInstancesIamRole`。交接实例 ID、角色名/TRN 与变更前绑定，便于恢复。

## 运行环境前提

元数据服务仅从目标实例内部访问。地址来源为[官方《查看实例元数据》](https://docs.volcengine.com/docs/6396/113780)，当前说明使用固定地址 `100.96.0.96`；以目标 ECS 当前官方说明及 SDK 契约核对，不泛化为其他云或特殊运行环境的通用地址。应用进程需能直连已核对的地址。隔离不可信进程对元数据的访问，防止业务 HTTP 代理或 SSRF 路径暴露实例身份。配置代理时将该地址加入 `NO_PROXY`/`no_proxy` 并核对 SDK 实际网络行为。

优先采用 Token 加固访问。仅加固模式的可用性和镜像支持以目标实例当前官方说明为准；文档注明该模式邀测且要求支持的自定义镜像。只在应用使用加固协议，不代表实例已禁止普通访问；改变实例元数据模式需单独核对兼容性和授权。

[ECS 实例 IAM 角色授权](https://docs.volcengine.com/docs/6396/1278083) · [查看实例元数据](https://docs.volcengine.com/docs/6396/113780) · [绑定实例 IAM 角色](https://www.volcengine.com/docs/6396/120181)
