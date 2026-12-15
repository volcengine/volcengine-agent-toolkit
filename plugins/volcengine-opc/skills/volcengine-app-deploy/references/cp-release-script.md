# CP 发布脚本

## 关键约束

- 正常 CP 创建、配置、触发和发布等待统一调用已有 cp_release.py；Skill 只填写实际参数、调用脚本、汇报和修复。Agent 直接使用 ve cp 仅用于具体问题排查，不把 CLI 请求样例作为另一条创建流程。
- 资源创建与真实业务包的 TOS 上传由 volcengine-infra-deploy 的 terraform_apply.py 在前一阶段完成；本脚本消费已上传的 TOS 引用，正常执行 CP 托管应用部署和流水线创建，最后验证服务入口并触发。
- ECS/EIP 由本任务统一 Terraform 管理的新 AS 派生，MySQL 就绪后在实际启停配置中注入端点；使用本任务真实 AS 成员调用脚本。
- 脚本使用包内 Temp.yaml、Inner API 和 JSON Spec；CreatePipelineInner 创建草稿，再 UpdatePipelineInner 更新同一 ID。`--execute` 配置 Webhook 但不发送，`--test-only` 独立验证公网文字功能，`--trigger-only` 最后触发流水线测试，不调用 RunPipeline。同一任务累计最多两次 Webhook POST；仅 trigger-only 在明确失败后重试一次，每次检查有效功能证据和服务入口。
- 严格保留 `build-archive/compile → app-deploy/appdeliver-deploy`：前段生成模板 Python 测试制品并原生上传，后段继承该次 `artifactOutput_upload-artifact`。只替换执行池、应用、环境、版本及上传 region/instance/repo，VERSION 字面量同步更新；不加入 TOS 下载、业务重打包或占位阶段。
- 强制 fresh_release=true，禁止已有 CP/流水线 ID；填写新工作区、机器组和应用请求。默认 reuse_artifacts=true，已有可用制品实例和仓库优先复用，其他资源不允许复用。
- Basic 制品基础实例每账号仅一个，历史实例属于明确复用例外；已有可用实例时填 `pipeline.artifact.instance` 并删除 `artifact_instance_create`。`fresh_release=true` 要求新 CP 对象，不要求重新创建制品基础实例。
- prompt 中“重建资源”“全部重建”“不复用资源”等泛化要求不覆盖制品实例/仓库的复用例外；保持 `reuse_artifacts=true`，选择已有可用实例与仓库，不删除或重建它们。
- 保留私有续跑状态、写操作 pending 和发布锁；这是脚本内部恢复数据，不是阶段交接契约。结果未知先查原操作，不盲目重放。
- 凭据不写入配置。Webhook URL 由脚本受控保存，但 CreateTrigger 调用的 ve --body 会短暂将 URL 放入子进程 argv，仅在可信执行机运行。

## 1. 填写配置

AccountId/UserId 使用 JSON 整数，样例中的身份占位字符串必须替换。用当前 `ve` 身份的只读 `STS GetCallerIdentity` 返回值填写：`Result.AccountId` 是主账号 ID；`IdentityType=User` 时，`Result.IdentityId` 是执行者的 UserId（不是不存在的 Result.UserId）。`workspace_request.VisibleUsers` 必须同时包含同账号的主账号 `UserId=0` 与实际执行者；`managed_app_request.MetaInfo.UserRoles` 必须为这两者填写 `UserType=User`、`RoleNames=["Administrator"]`。主账号身份 `IdentityType=Account` 对应 UserId=0，只需一条成员及一条管理员记录；角色或其他不能直接映射的身份阻塞创建，不猜 UserId。`caller_name` 是调用标记，`AdvancedConfig.ExecUser` 是 ECS Linux 用户，均不能代替 IAM 身份。

脚本在正常执行的首次 CP 创建及续跑创建前，使用相同凭据解析方式调用 STS（版本 `2018-01-01`、GET、STS 接入点，不使用配置中的 CP 接入点），核对上述成员和管理员；无身份、查询失败或缺少任一身份都在云写操作前阻塞，不自动添加成员或扩大权限。无执行参数的预览也进行此只读检查，因此需要可用的 `ve` 身份。此检查只证明配置包含调用者，不证明其所有发布权限；既有已接受运行的只读跟踪与 test-only/trigger-only 不追加创建身份检查。旧配置中的纯数字字符串仍在 CP 请求发送前转换，不改动原配置及续跑指纹。

新发布在任何 CP 云写操作前检查现有主机契约：`AdvancedConfig.ExecUser`、绝对且非根目录的 `BinaryDownloadPath`、`StartConfig.Type=CustomScript` 和非空实际启停 `CustomScript.Content`；占位配置不能进入创建。已接受旧运行的续查不追加这些必填项，不改变指纹或重发。2026-12-09 只读核对官方 [CreateManagedApp 契约](https://api.volcengine.com/api-explorer?serviceCode=cp&version=2023-05-01&action=CreateManagedApp)：确认 ID 为整数、EnvVariables 为 Key/Value 数组，但公开 Swagger 未收录 ExecUser/BinaryDownloadPath/StopConfig，不能将本仓库已用主机字段表述为公开契约已完整验证，也不猜另一下载字段或别名；真实请求若要求其他字段，先核实再补。

实际运行端口沿已有业务配置取值，`app_url` 有效端口（未写端口时 HTTP=80、HTTPS=443）、公网功能 URL 和 Terraform `app_port` 使用同一值。仅显式 CP `AdvancedConfig.EnvVariables` 的 `PORT`/`APP_PORT` 字符串声明可由脚本直接比对；未声明时不强制新增环境字段，不解析任意启动脚本，也不猜 `runtimeEnvVariables` 形状。该检查不读取安全组或证明主机已监听；经代理映射的入口须按实际映射核实，不能把外部端口自动当作内部端口。

首次业务启动必须沿已验证启停脚本加载 volcengine-app-ops 已提供的独立私有观测 `EnvironmentFile` 路径：业务环境文件先加载，已有观测文件后加载，再启动服务。直接复用该路径、0600 文件、重复变量防护及有效进程检查；不生成另一份观测模板、不把 OTEL 值复制进 CP EnvVariables。脚本只检查启停内容存在，不以字符串匹配宣称已验证 systemd 加载或 Trace 到达。

该私有文件及 resolved context 正式值必须在第一次 CP 业务启动前真实就绪，不是仅引用不存在的路径；准备方式沿已核验接入契约，未解决则阻塞首发，不推测命令。

复制[完整样例](../assets/cp-release-config.example.json)，填写新工作区/组请求、本任务 AS 新派生 ECS、应用完整配置、本任务新建私有 TOS 引用及流水线参数。制品实例 ID 沿本账号已有成功配置填写；缺失或归属有问题时才使用 CLI 排查，缺少独立列表接口不等于账号没有实例。脚本接收显式实例 ID，不自动发现实例。现有仓库 URL 可直接填 pipeline.artifact.repo 并删除 artifact_repository_request。保留仓库创建请求且 reuse_artifacts=true 时，脚本先选择可用 Basic/Generic/Hosted 仓库，未找到才新建仓库。停止脚本兼容首次服务不存在。

应用首发的真实业务包通过 `BasicConfig.BinaryPackageConfig` 绑定本任务新私有 TOS；流水线 Artifact 则来自模板前段生成并上传的 Python 测试制品。两者分别配置、记录与验证，不要求内容或摘要相同，不能用 TOS URI 替换流水线输出引用。原生部署可能使应用使用本次测试 Artifact，须按实际应用配置、安装文件与版本确认当前运行内容，不能假定仍运行首发业务包。

启动脚本兼容 CP 下载的 `.tar.gz` / `.gzip` 和 CP 自动解包的文件；按本次实际部署制品及版本选择内容，不固定历史包路径或版本。测试制品部署成功只证明相应流水线能力，真实业务功能须有独立有效证据。本任务主机准备通过云助手执行，应用安装仍交给 CP。

应用 CustomTos 的 Region/Bucket/Path 使用资源部署脚本返回的 artifact.region/bucket/key；该脚本已完成私有上传，CP 阶段不再调用 tosutil 或 TOS SDK 上传真实业务包。流水线模板内的测试 Artifact 上传仍保留。

`functional_test` 仅含 request_url、method=POST、payload_file、response_text_path、timeout_seconds（1~120）。实际业务 URL 与 app_url 的协议/主机/端口一致，不用健康、mock、localhost 或私网地址；URL 不带凭据/查询串，不跟随重定向。独立开发/测试工人按路径准备项目运行目录中本人持有、0600、非符号链接、最多 64 KiB 的 JSON 对象文件；公开配置只写绝对路径，不嵌入正文/认证头/凭据。云工人部署/触发仅检查文件元数据，不读请求正文；仅 test-only 读取正文并拒绝凭据。response_text_path 为具体对象属性路径，如 data.text，不支持通配/表达式。响应最多 64 KiB，非空文字才通过；不记录原始请求/响应或异常详情，只保存状态、布尔结果、时间和哈希。

## 2. 执行脚本

```bash
python3 "$SKILL_DIR/scripts/cp_release.py" \
  --config "$RELEASE_CONFIG" --work-dir "$RELEASE_DIR" --execute
```

优先复用已有兼容 PyYAML 的解释器；依赖缺失时在项目运行目录内独立环境按[requirements.txt](../scripts/requirements.txt)安装，安装和调用使用同一解释器。缺依赖而未发出云端请求时，补齐后沿原目录执行，不重建资源。正常流程直接执行，不先调用预览或 check-only。

## 3. 发布完成判断与并行交接

脚本完成工作区、主机组/ECS 绑定、托管应用、仓库、流水线和触发器；应用创建后固定等待 10 秒，初始 TOS 部署由应用创建发起。`--execute` 全部配置完成后先 GET 服务入口，默认有界等待 300 秒；HTTP 2xx 后返回 `application_ready`，不 POST Webhook。该结果是首发入口就绪，不冒充 CP 原生首发终态或业务功能通过。首发入口不可达记录 `initial_application_unreachable`，沿同一目录恢复，不重建对象。

初始版本已知及 application_ready、Webhook 未触发时，主 Agent 默认直接 fresh context 派发服务验证、安全、唯一观测/Trace 三路，可与本地文字验证/功能架构联合验收并行。服务工人兼任 volcengine-app-verify CLI/HTTP 入口与下方 --test-only，不另派入口/测试者；沿既有发布锁串行写 release-state，期间云 owner 不并行执行同状态的 execute/check/trigger。主 Agent 不 curl/测试，只路由服务工人运行：

```bash
python3 "$SKILL_DIR/scripts/cp_release.py" \
  --config "$RELEASE_CONFIG" --work-dir "$RELEASE_DIR" --test-only
```

只发一次实际公网业务 JSON POST，断言指定属性为非空文字；发送前保存 pending 和请求摘要，网络错误/超时/中断保存未知，禁止自动重发。已完成、匹配同一应用/配置/首发版本及请求文件元数据的通过证据直接复用，无重复模型调用。失败/未知/过期或损坏证据不能手工改 passed、删除记录重试或绕过；按原任务查因修复，真实新候选沿原发版路径处理。首发资源新建 + 健康就绪 + 本次公网真实功能通过证明该应用可用，不新增未经验证的首发 CP API。

原有必选触发前检查结束、运行时/版本固定，服务工人返回 functional_passed 并交出发布状态写入权后，主 Agent 最后派原云工人运行：

```bash
python3 "$SKILL_DIR/scripts/cp_release.py" \
  --config "$RELEASE_CONFIG" --work-dir "$RELEASE_DIR" --trigger-only
```

trigger-only 不创建或更新 CP 对象；匹配私有状态中的完整功能证据并重查健康才 POST。缺失、失败、pending/unknown、文件元数据或绑定不符都阻断。运行时/启动/版本变更必须先停止受影响测试/扫描，先完成变更再验证固定基线，不能并行变更后复用旧证据；仅文件路径不能表示文件内容已验证。功能证据不含正文，只用路径配置、文件元数据与请求 sha256 绑定，不接受手动通过布尔或 bypass。正常流程始终沿脚本阶段，不手工 Webhook curl/ve CP。

流水线或精确关联的应用发布单明确 Failed/Canceled/Cancelled/Timeout 时，仅 trigger-only 允许一次重试，再次检查有效首发功能证据与入口后 POST 同一 Webhook。同一任务 `webhook_attempts` 累计最多两次，发送前保存次数，进程中断或 POST 结果不明也占一次；旧状态已有接受记录或发送时间时按已用一次迁移。重试将原运行与发布单存入 `webhook_history`，重新关联第二次运行并排除前次 RunId，不复用失败的 RecordID。第二次失败即停止，沿原目录续跑不会获得新额度。execute/check-only 不发起失败重试；已有接受记录只跟踪原运行。旧配置/指纹保持原语义，check-only 可查旧接受运行，不补功能请求、不给未触发旧任务豁免。

`initial_app_http_status` 记录触发前的首发状态，不表示流水线测试后版本已生效。脚本记录 POST 前时间，内部读取 `ListPipelineRuns`，按本流水线、Webhook 类型和本次触发时间匹配唯一运行，持久化 RunId；运行记录的内建 TriggerId 可能与 CreateTrigger 的配置 ID 不同，不要求两者相等。存在多个匹配运行时明确失败，不挑选最新运行；已保存 RunId 时不切换到其他运行。确认构建与部署阶段/任务成功后，通过任务输出或日志 RecordID 关联精确应用发布单，核对目标版本及 Succeeded，最后返回 `status=succeeded`。原始任务日志只在内存处理，不输出到报告。该等待用于发布完成，不是额外业务测试。

首发入口和 CP 终态各使用 `--wait-seconds` 的有界预算，默认 300 秒、上限 600 秒。超时、关联缺失、版本不符或 API 错误返回未完成；沿同一配置和目录重跑，或使用原命令加 `--check-only` 只读等待，已接受的 Webhook 不重复触发。缺少触发时间的旧状态不能自动关联当前运行，交问题排查，不选取历史成功记录。

TOS 首发功能证据与流水线测试 Artifact 终态、实际当前版本分别记录。后者可能替换业务应用，不能用首发通过验证变更后 Artifact；最终已接受业务版本仍须符合原验收策略，只定向复检受影响项，不强制全量/图片测试。仅需要制品安装证据时沿云助手取证。CP 返回中的 Webhook 等秘密不进入报告；`succeeded` 不表示最终业务验收完成。

最后一次实际 CP 流水线/业务重启后，唯一观测工人复用 resolved context 执行 `onboard.py verify --context <resolved> --require-data`，verify 不重新配置或重启应用。轻量 GET 须经过真实应用 HTTP 埋点，并在后端读回当前 ECS、时间不早于本次最终 verify 开始的新请求 Span；Collector `fakeSpan`、首发/历史 Span、无数据或查询失败不通过，不重复上述一次公网 test-only 文字请求或追加付费生成。

分别展示 CP 脚本耗时、固定 10 秒等待与实际确认版本生效的时间；本轮独立测试服务的 MySQL 协议握手不等于认证 SQL 成功，未执行的模型/KMS、日志/指标/Trace/告警接入明确列为未验证。

## 4. 失败修复

按脚本已完成步骤、本次流水线与应用发布单的实际结果分类，沿原任务修复：

若旧脚本已创建仅主账号可见的工作区而遗漏实际调用者，由主账号或现有工作区管理员恢复该调用者的工作区访问和发布所需权限，并核对应用管理员。保留原工作区、主机组、制品和私有发布状态；编辑配置会触发指纹不一致，失败写入仍可能保留 pending，不能以换目录、清空 pending 或重建对象绕过。先查明原应用创建是否生效；涉及配置/状态迁移时须单独核实恢复方案，本脚本不自动迁移或盲目重放。

| 失败位置 | 优先处理 | 结论边界 |
|---|---|---|
| 首发入口不可达，Webhook 未触发 | 首次停止、CP 下载/解包路径、运行依赖、配置注入、systemd 启动及监听端口 | 有具体安装/启动证据才确认原因，不把 HTTP 不可达直接等同于平台故障 |
| 首发已通过，流水线部署任务失败 | 本次测试 Artifact 的文件结构与启动路径，是否错误要求业务入口、依赖、MySQL/KMS 或观测 SDK | 测试包失败与业务首发结果分别记录 |
| 流水线及应用发布已成功，脚本仍缺关联或超时 | 当前运行匹配、RecordID、版本与等待阶段的错误，必要时只读查询同次运行 | 记终态关联未完成，不认定已证实的安装失败；保持未完成状态，补齐证据后再记 succeeded |

包和启停脚本问题按[开发阶段要求](../../volcengine-app-prepare/references/engineering-standards.md#cp-binary-制品与启停脚本)修复同一业务配置，不修改 Temp.yaml 为业务构建、不新增旁路发布或重复测试。

失败输出包含可安全分享的 action/error_code/request_id/cli_exit_code，私有 release-state.json 保存 last_error 和原 pending 步骤；没有这些字段时只报告已有信息，不猜根因。原始响应 Message 和 stderr 不进入公开诊断。CreateManagedApp 的整数 ID 修正来自本次用户实测，不将其表述为服务端已确认的 InternalError 根因。

只修复对应入参或步骤，沿同一私有状态恢复。已有可用基础实例时直接复用，不能停在核实重复新建接口的步骤。仅确认无实例或不可用时，核实官方开通/创建能力及 service/action/version/endpoint/body/id_path 后才配置 artifact_instance_create；收到账号单例限制错误时先查现有对象，不重试创建，不冒充已创建。脚本自动仓库选择沿已有 Basic 路径；其他实例类型须显式填写已核实归属的仓库 URL。
