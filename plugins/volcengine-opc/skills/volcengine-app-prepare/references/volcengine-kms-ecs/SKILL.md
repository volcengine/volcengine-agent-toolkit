---
name: volcengine-kms-ecs
description: Prepare Ark API Keys in KMS and read them using ECS IAM roles. Use for ECS credential provisioning, role binding or KMS integration. Do not use for VKE IRSA or general deployment.
---

# ECS 实例角色读取 KMS 凭据

按完整流程准备 ECS 应用凭据：创建或选择方舟 API Key → 受控脚本写入 KMS、内部回读比较并仅输出校验状态 → 绑定 ECS IAM 角色 → 加固元数据服务取得临时 STS 凭证 → 后端内部调用 KMS `GetSecretValue` → 使用凭据认证。已有 KMS 凭据时从角色接入开始。

## 1. 核对目标与凭据引用

确认应用运行在 ECS，区分创建新 Key、托管指定已有 Key、接入已有 KMS 凭据三个目标。核对账号、方舟项目、KMS 项目与地域、凭据名/准确 TRN，以及目标实例、角色名/TRN。已有绑定优先复用并检查权限；仅准备应用时记录绑定需求，不执行云端变更。

## 2. 创建 API Key 并写入 KMS

需要新建或托管 Key 时，先读取[凭据准备与角色授权](references/provisioning.md#准备-api-key-与-kms-凭据)。执行环境需为 Linux/macOS，提供 Python 3.9+、`ve` 1.1.11+ 和本机 stdio MCP CLI；复用已选定的 ve/arkcli profile，核对执行身份的 Key 管理和 KMS 创建、查询、回读权限。

与 IRSA 子技能共用同一套凭据创建脚本；这些脚本不依赖 VKE 或 IRSA。以本 ECS 子技能的绝对路径作为 `SKILL_DIR`：

```bash
python3 "$SKILL_DIR/../volcengine-kms-irsa/scripts/sync_apikey_to_kms.py" \
  --work-dir "<凭据工作目录>" --region "$REGION" --secret-name "$SECRET_NAME"
```

命令默认查看计划；本次创建与写入已获授权后追加 `--execute`。指定已有 Key 时改用共享的 `upload_kms.py --api-key-id <数字 ID>`，沿用同一个项目外的受限凭据工作目录。脚本内部按 ID 获取原值，经私有 stdio 写入 KMS；回读响应被脚本内部捕获，在内存中比较完整内容。Agent 只接收 ID、凭据引用、版本及 `kms_value_matches` 状态，不接收原值或原始响应。不要另行通过 Agent 可见的 `GetSecretValue` 工具、终端命令或打印响应完成校验。同名内容不匹配时不覆盖，结果未知时按[共享续跑规则](../volcengine-kms-irsa/references/provisioning.md#确认与恢复)核对后继续，不重复创建。

已有 KMS 凭据时跳过创建与写入，核对引用、来源、账号、地域和内容格式。完成凭据准备后继续 ECS 角色接入；无需执行 IRSA 的集群或 ServiceAccount 步骤。

## 3. 准备 ECS 服务角色与绑定

读取[角色授权与实例绑定](references/provisioning.md)，创建信任“云服务器”的普通服务角色，授予精确凭据 TRN 的 `kms:GetSecretValue`。核对所有附加策略及实例现有角色，沿已有授权和基础设施流程绑定；不要为应用读取赋予 IAM 管理、KMS 写入或全量读取权限。

## 4. 接入现有后端

读取[元数据与 SDK 接入](references/runtime.md)，优先采用 IMDSv2 Token 加固访问和显式 ECS credential provider。核对 SDK 版本、元数据地址、有效期字段、临时凭证续期及 KMS 超时；读取到的凭据只用于现有后端认证。

禁止输出元数据 Token、临时 AK/SK/SessionToken、完整 KMS 响应或凭据值；禁止写入明文文件、命令参数、模型上下文或制品。使用合成值验证本地适配，真实读取在目标 ECS 内通过已有业务路径验证。

## 5. 验证与交接

核对实际实例角色与目标引用一致，指定凭据读取成功，临时凭证到期前可刷新，业务使用和日志脱敏符合约定。网络错误、缺少绑定或认证失败不能作为权限隔离成功。

创建或托管过 Key 时记录 API Key 数字 ID、KMS 回读匹配状态；另记录实例 ID、账号/地域、角色引用、KMS 凭据引用/版本、SDK 版本、读取与续期状态及未验证项。仅完成离线准备时明确尚未在真实 ECS 验证；交接现有发布流程，不新增诊断应用。
