# 创建方舟 API Key 并写入 KMS

完整 OPC 上云默认一步创建 Key 并写入 KMS，使用已登录且明确选定的 ve 与 arkcli 上下文，核对两者的账号、地域和方舟项目；arkcli 需使用 platform profile。仅用户明确要求单独创建普通 Key 时才只核对 Ark 管理面认证，不依赖 native ve 或 KMS，沿[模型凭据流程](../../model-access.md)。执行身份须有实际操作所需权限；需要缩小模型或推理接入点权限时按实际方舟授权能力配置，脚本不会生成自定义权限策略。

`SKILL_DIR` 是本 skill 的绝对路径；凭据工作目录是本任务新的项目外受限凭据目录。独立命令默认只输出计划，执行已授权的操作时追加 `--execute`；完整 OPC 上云直接传 --execute，不额外运行计划。选择 profile 时传入 `--ve-profile`、`--ark-profile`，用 `--ark-project` 核对方舟项目，用 `--project` 指定 KMS 项目。

## 一步创建并托管

```bash
python3 "$SKILL_DIR/scripts/sync_apikey_to_kms.py" \
  --work-dir "<凭据工作目录>" --region "$REGION" --secret-name "$SECRET_NAME"
```

完整 OPC 上云在上述命令追加 --execute，并使用本任务唯一 SECRET_NAME。串联入口先核对 native ve 身份和 Ark 管理面状态，再验证 KMS stdio 通道的身份，随后创建 Key 和写入凭据。回读响应在受控脚本内捕获，仅在内存中比较，不返回 Agent。执行结果只输出 ID、凭据引用、版本及 `kms_value_matches` 状态；匹配失败输出固定错误码，不输出原值、长度、摘要或差异内容。

## 分开执行与已有 Key

本节仅用于明确单独创建/托管或同一任务失败后的接续，不替代完整上云默认的组合入口。

```bash
python3 "$SKILL_DIR/scripts/create_apikey.py" \
  --work-dir "<凭据工作目录>" --execute

python3 "$SKILL_DIR/scripts/upload_kms.py" \
  --work-dir "<凭据工作目录>" --region "$REGION" --secret-name "$SECRET_NAME"
```

第一步自动新建 Key，只输出已核验的 ID、名称、账号、地域、项目及保存和远端状态。第二步默认读取同一个凭据工作目录中的 Key ID。用户明确要求托管指定已有 Key 时只执行上传命令，追加 `--api-key-id "$ARK_KEY_ID"`。脚本按准确的数字 ID 获取原值，不使用当前 profile 的 Key 导出或明文交接文件。

## KMS 内容与复用

脚本创建 `Generic` 凭据，初始版本名为 `initial`，内容是包含 `api_key`、`api_key_id`、`base_url` 的 JSON。加密可使用凭据管理的默认加密密钥。同名凭据存在时先核对账号、地域、项目及 TRN，再由受控脚本捕获回读响应并在内存中比较完整 JSON；只有完全一致才复用，不覆盖或自动轮换。Agent 不接收比较双方的内容；禁止用直接显示 `SecretValue` 的 CLI/API 工具替代脚本内部校验。

仅接入已有 KMS 凭据时跳过这两个脚本，核对元数据并按约定字段接入现有应用。

## 确认与恢复

- 方舟新 Key 默认使用 `--yes` 自动创建，不增加二次创建确认；该参数不替代登录。认证、权限或实际工具拒绝时记录固定 error_code、operation 和已有创建状态，按原官方恢复流程处理，不擅自换身份或重建 Key。AUTH_REQUIRED 按 operation 区分 native ve 和 Ark 失败；ARK_AUTH_REQUIRED 表示 Ark 状态检查未通过，不假定前置 ve 调用必然恢复 Ark 登录。
- KMS 要求确认时，批准返回的准确动作后追加 `--approve-operation kms.CreateSecret --execute` 等对应参数。批准动作必须与状态中的待确认记录一致。
- 创建响应必须提供可验证的数字 ID。出现 `CREATED_KEY_ID_UNVERIFIED_DO_NOT_RECREATE` 时，通过已授权的元数据确认 ID，再用上传脚本接续；不得用列表新增项猜测 Key 归属。
- 超时后先核对实际状态，续跑沿用同一个凭据工作目录，不要换目录重试创建。

[方舟 API Key 管理](https://docs.volcengine.com/docs/82379/1361424) · [KMS CreateSecret](https://docs.volcengine.com/docs/key-management-system/create-secret-create-secret?lang=en)
