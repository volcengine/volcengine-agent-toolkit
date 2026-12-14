---
name: volcengine-kms-irsa
description: Create Ark API Keys and store them in KMS. Use for API Key credential management or VKE IRSA integration guidance. Do not use for general application deployment.
---

# 方舟凭据管理与 VKE IRSA

将方舟 API Key 在受控脚本内写入 KMS 凭据管理，交接凭据引用。需要 VKE 接入时，指导现有应用使用 IRSA 临时身份读取该凭据。

## 1. 核对目标与执行身份

确认用户目标是创建新 Key、托管指定已有 Key，还是接入已有 KMS 凭据。核对账号、地域、方舟项目、KMS 项目与凭据名，复用已选定的 ve/arkcli profile。使用项目外的受限凭据工作目录保存非秘密续跑状态。

执行环境需为 Linux/macOS，提供 Python 3.9+、`ve` 1.1.11+，以及支持本机 stdio MCP 的 CLI。确认 KMS 凭据管理已开通，执行身份有对应 Key 管理和 KMS 创建、查询、回读权限。[凭据操作](references/provisioning.md)

## 2. 创建或托管凭据

本节脚本是 ECS 与 VKE 共用的凭据准备能力，不依赖 IRSA。ECS 完成创建与托管后继续并列的[ECS 接入子技能](../volcengine-kms-ecs/SKILL.md#3-准备-ecs-服务角色与绑定)；VKE 继续步骤 3。

完整 OPC 上云按[模型凭据规范](../model-access.md)直接调用组合脚本并传 `--execute`，不先单独创建 Key、不增加先看计划或逐次确认。独立使用本子技能时保留默认计划模式，实际执行沿当前授权追加 `--execute`；不重复询问已有有效授权。

| 目标 | 脚本 |
|---|---|
| 创建新 Key 并写入 KMS | `scripts/sync_apikey_to_kms.py`，优先使用 |
| 仅创建新 Key | `scripts/create_apikey.py --execute`，自动创建，只输出 ID、名称、账号/地域/项目及保存和远端状态 |
| 托管指定已有 Key | `scripts/upload_kms.py --api-key-id <数字 ID>` |

以本 skill 的绝对路径作为 `SKILL_DIR`：

```bash
python3 "$SKILL_DIR/scripts/sync_apikey_to_kms.py" \
  --work-dir "<凭据工作目录>" --region "$REGION" --secret-name "$SECRET_NAME"
```

分开执行时使用同一个凭据工作目录。凭据值只在受控脚本及其 CLI 子进程的内存与私有管道中处理，不从聊天接收，不输出原始 CLI 响应，不放入命令参数、临时文件或交接文档。脚本通过私有 stdio 管道写入 KMS；内部捕获回读响应，在内存中比较完整内容，仅向 Agent 输出 `kms_value_matches` 和非秘密引用。不要单独调用 Agent 可见的 `GetSecretValue` 工具或打印回读响应。[凭据边界与续跑](references/security.md)

组合脚本先核对 native ve 与 Ark 身份、验证 KMS stdio 通道，再通过 `ve arkcli auth apikey create --yes` 创建一次 Key 并写入 KMS。仅明确单独创建 Key 时才使用 create_apikey.py，该限定路径只需有效 Ark 管理面认证。`--yes` 处理创建确认，不修复失效登录。完整规则沿[模型凭据规范](../model-access.md)。KMS 操作仍沿其既有授权：CLI 要求确认时，说明具体动作，取得对应授权后按待审批记录续跑。策略拒绝时停止；创建结果未知时先核对元数据；同名凭据不匹配时不覆盖。

## 3. 指导现有应用通过 IRSA 读取

仅需凭据托管时完成后结束。用户需要 VKE 接入时，读取 [VKE IRSA 接入经验](references/runtime.md)，核对集群 OIDC、角色信任、精确 KMS 读权限、ServiceAccount 绑定及 SDK OIDC provider。复用现有基础设施和应用发布流程，将策略模板与接入示例合入现有配置和后端。

## 4. 交接结果

记录 API Key 数字 ID、账号与地域、KMS 凭据名或 TRN、版本及回读匹配状态。IRSA 接入另记录集群、命名空间、ServiceAccount 和角色引用，以及实际读取结果和未验证项。凭据值、投射 Token 和临时 AK/SK 始终留在执行环境中。
