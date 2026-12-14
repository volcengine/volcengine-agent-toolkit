# 模型调用与凭据规范

本规范适用于 [应用准备](../SKILL.md) 中确有模型调用的服务设计、开发和本地集成。完整 OPC 上云涉及方舟普通模型 API Key 时，沿参考分支的 sync_apikey_to_kms.py 一次创建本任务 Key 并写入新 KMS 凭据；本地由受控进程注入服务端环境变量，部署后由 ECS 实例角色读取 KMS。创建、托管和失败续跑默认沿本 OPC 流程及其子参考执行。已有项目保留模型供应商、接口和环境变量读取方式。其它供应商、Plan 专属或团队席位凭据按实际协议处理。本地功能测试涉及方舟模型调用时，主 Agent 必须在首次真实调用前按[统一用户确认门禁](../../volcengine-infra-validate/references/execution-contract.md#用户确认门禁)，取得用户对使用 API Key 测试及可能产生少量费用的明确同意；数据授权仍按原要求。

Prepare 的开发子 Agent 读取模型实现资料、案例及必需数据，落实全部模型功能；测试子 Agent 独立验证并写结果，主 Agent 仅加载凭据既有脚本所需操作段、执行凭据准备和传安全引用。模型正文、样例数据、运行时 prompt 不回传主 Agent，费用仅接收所需模型/调用量/token/图片数量等假设摘要；任何 Agent 均不接收秘密原值。调用与产物均沿同一候选及[并行分工](parallel-development.md)，不能由主 Agent 接管测试。

## 默认自动创建并托管

本节是完整 OPC 上云的凭据子流程。普通 Key 创建与托管默认先沿组合脚本完成，不把独立配置管理预设为前置；失败后按脚本错误和实际环境定位，需要其它能力或配置变更时按对应工具约束及用户授权处理。

- 功能实现需要方舟模型调用和普通 API Key 时，自动执行本节流程，不要求用户额外确认、输入 Key、提供授权码或登录控制台。默认新建本次任务的 Key，不复用账号、Profile 或既有环境变量中的旧 Key；用户明确指定其它凭据策略时按其要求处理。
- 完整上云复用已选定的 ve 与 Ark platform Profile、账号、地域和项目，由组合脚本核对身份与 KMS 私有通道，不在 Agent 层另做逐条认证预检。沿有效登录态执行，不额外启动交互登录、打开浏览器或切换身份。CLI 缺失时沿官方安装流程在项目外准备；认证、权限或实际工具拒绝时按脚本的 `error_code` 和 `operation` 定位失败环节，继续不依赖该凭据的工作。
- 一次任务只创建一把普通 Key 和对应 KMS 凭据。新任务使用新的项目外凭据目录与唯一凭据名；同一任务续跑沿用原目录和准确 ID，不重复创建、轮换或删除。仅用户明确要求本地使用或单独创建 Key 时才调用 create_apikey.py，此限定路径不依赖 native ve 或 KMS；不将其作为完整上云的默认入口。不包含购买 Plan、创建 Endpoint、扩大 IAM 权限或更换费用主体；其它云动作沿其原授权边界执行。
- 凭据类型按实际协议确认，普通模型 API Key、Plan 专属 Key、团队席位 Key 等不能相互替代。仅返回非敏感状态、权限和标识，具有鉴权能力的字段按秘密处理。
- 仅汇报本次 Key 的创建/保存结果、准确 ID、名称、账号、地域、项目和远端状态。未成功时记录实际缺口，不以旧 Key 或 mock 冒充本次新 Key；尚未完成原生本地 API Key 加密迁移按下述临时豁免处理。

## CLI 执行与核验

- OPC 组合脚本调用官方 Ark CLI，要求 `ve >= 1.1.11`；`ve` 自动准备缺失的 Ark CLI。CLI 可用于执行和错误定位；是否需要其它能力由实际错误和恢复路径决定，不从命令名或单个字段直接推断。保持用户原 npm 配置，安装缓存和命令运行目录在项目外。每个 `ve` 进程携带 `VE_CALLER_TYPE=ai_agent`、Agent 自身的 `VE_CALLER_NAME` 及当前 `VE_SKILL_NAME`。
- 完整上云直接调用[创建并托管脚本](volcengine-kms-irsa/scripts/sync_apikey_to_kms.py)，不先单独创建 Key，也不另写创建、上传或回读流程。以本 `volcengine-app-prepare` 目录的绝对路径为 `SKILL_DIR`，`CREDENTIAL_DIR` 为本任务新的项目外受控目录，`KMS_REGION` 和唯一 `SECRET_NAME` 沿当前任务配置，直接执行：

```bash
python3 "$SKILL_DIR/references/volcengine-kms-irsa/scripts/sync_apikey_to_kms.py" \
  --work-dir "$CREDENTIAL_DIR" --region "$KMS_REGION" \
  --secret-name "$SECRET_NAME" --caller-name "<制品目录>GENT_NAME" --execute
```

- 组合脚本依次核对版本、native ve 身份及 Ark 管理面状态、账号/地域/项目，验证 KMS stdio 通道，再执行一次 `ve arkcli auth apikey create --yes --format json` 并写入 KMS。沿已有账号和 Profile；显式选择时使用原脚本的 --ve-profile、--ark-profile、--ark-project、--project，不增加先看计划或逐次确认步骤。所有 stdout/stderr 在受控进程内捕获，掩码或后缀同样不回显；`--yes` 仅用于 Key 创建确认，不代表用户同意付费模型测试，不修复失效登录或绕过工具权限。
- KMS 创建 Generic 凭据，内容含 api_key、api_key_id、base_url，沿原默认加密方式；回读仅在脚本内存中比较，输出非秘密引用、版本及 kms_value_matches。同名内容不一致不覆盖。仅同一任务已创建 Key、尚未完成托管时，沿同一目录调用 upload_kms.py --api-key-id "<制品目录>RK_KEY_ID" --execute 接续，不传历史任务 Key 或 KMS 引用。
- AUTH_REQUIRED 是通用认证错误，按 operation 区分 native ve 与 Ark 调用；ARK_AUTH_REQUIRED 表示脚本的 Ark 状态检查未通过。保留具体失败阶段和已有创建状态，不仅凭通用错误认定方舟管理面失效，也不假定前置 ve 调用必然恢复 Ark 登录。恢复按原官方认证流程与当前授权执行，续跑使用同一凭据目录。
- 创建响应须返回唯一准确数字 `key_id`、`created=true` 和 `saved=true`；按该 ID 读回远端列表，核对账号、项目及 `Active` 状态，最多做三次状态查询。创建响应或保存未核实、超时和结果未知时保留原 ID/状态，只查询原结果，不盲目重新创建。
- API Key 创建在方舟云端，Ark CLI 同时保存原生本地凭据；交付时分别说明云端归属和本地保存状态，不把本机存储描述为额外云空间。原生 identity、`.env` 或 Profile 的项目外存储适用下面的临时豁免。AK/SK 与 STS 不在此豁免范围内，仍遵守原安全要求。

## API Key 原生本地存储临时豁免

- 仅豁免模型 API Key 在 Ark CLI 原生 identity、`.env` 或 Profile 本地存储中的明文落盘。存储必须位于用户项目、Git、构建上下文及发布归档之外；需要当前目录 `.env` 时在项目外受控目录运行。
- 原生文件只供已授权工具或应用进程读取，限制本机访问权限，优先仅当前用户可读写。该豁免不代表文件已加密，不扩展到任意临时副本、日志、报告、源码、制品或云端持久化配置。
- 不因这项存储豁免回显、打印或展示 Key，也不将原值、片段、后缀、长度或哈希传入模型上下文、审批文本、命令参数、剪贴板或业务 Prompt。
- AK/SK、STS 会话凭据及其它秘密不适用该豁免。凭据不符合其原有规则时保留对应安全缺口，不借可选 API Key 流程绕过。
- 生命周期和清理按实际授权处理；不擅自删除既有 Key、CLI 身份、用户文件或其它应用的绑定。恢复加密保管要求时单独更新该豁免。

## 读取、注入与交付

- 源码、配置和诊断信息由工具先检查敏感内容，模型只接收变量名、引用、位置或脱敏代码。禁止读取真实 `.env`、认证缓存或完整环境后直接返回模型；原生缓存不复制到暂存副本或交付目录。
- Key 在受控工具/应用进程内读取并作为 SDK 鉴权参数使用。工具捕获含钥响应和 stdout/stderr，在进程内部完成必要交接；原始响应、debug 或异常堆栈不保存到报告或转发模型。无法保证输出隔离时停止该凭据分支并汇报未完成。
- 服务端继续从 `ARK_API_KEY` 等环境变量读取，不自动加载项目 `.env`。受控启动进程按本次新 Key 的数字 ID，通过 `ve arkcli api apikey.get_raw --params '{"Id":<本次数字ID>}'` 在进程内捕获并解码 `Result.ApiKey`，覆盖服务进程继承的旧 `ARK_API_KEY` 后启动服务；不将原值展开到 shell/argv 或输出。重启服务仍注入本次已创建的 Key，不再新建，也不依赖用户手动 `read` 或 `export`。环境变量注入是后端凭据传递方式，不等于允许打印或写入源码、配置、制品和报告。
- 云上默认沿[ECS 实例角色接入](volcengine-kms-ecs/SKILL.md)使用 SDK 临时身份读取本任务 KMS，角色只授予准确凭据的 kms:GetSecretValue，CP 启动配置只传地域和引用；角色创建与实际 ECS 绑定交部署阶段。明确选用 VKE 时沿[IRSA 接入](volcengine-kms-irsa/SKILL.md)。KMS 在方案和结构图中体现，不询价或计入预算。
- 密钥不进入 H5、前端构建、构建产物、运行环境文件、持久化配置或未核实安全性的 Kubernetes Secret；云端托管和注入继续遵循部署安全要求。
- 用户项目只保存 `ARK_API_KEY` 等变量名和受控引用，文档写供应商、模型/API、权限及注入方式。API Key 属于鉴权信息，不拼入模型 Prompt、业务字段或日志。

## 验证与交接

- 模型接入开发中验证 SDK 适配、超时、限流、鉴权失败、依赖异常和秘密隔离。用合成标记检查请求业务内容、日志、错误和制品不含密钥；仅 mock 的结论限定在适配逻辑。已有有效开发结果直接交接。
- 测试子 Agent 沿[主流程步骤 5](../SKILL.md)完成一次核心验证，在上述方舟测试费用确认通过后，使用受控进程注入本次新 Key，只做一次真实文字生成；生图功能完整实现，验证直接跳过，不额外记录图片测试状态。当前候选已有有效结果直接复用，mock、创建/保存及管理状态不能代替真实文字生成验收；其它必要安全检查沿开发阶段执行。
- 交接只包含模型依赖、认证方式、Key 数字 ID、KMS 引用/版本、kms_value_matches 和实际验证结果。原生本地缓存留在授权目录，不进入五类交付产物；云端密钥配置按资源部署文档处理。模型产品或 Plan 按实际使用列入费用清单，API Key 绑定不等同于 Plan 购买。

## 官方参考

- [认证管理](https://github.com/volcengine/ark-cli/blob/main/skills/arkcli-auth/SKILL.md)
- [方舟 API Key 管理与项目权限](https://docs.volcengine.com/docs/82379/1361424)
- [API Key 查询与交接](https://github.com/volcengine/ark-cli/blob/main/skills/arkcli-auth/references/api-key-query.md)
- [Profile Key 持久化契约](https://github.com/volcengine/ark-cli/blob/3b51e443d4fd2b2cc0349ed0e925d04562d90f82/skills/arkcli-profile/references/arkcli-profile-keys.md)
