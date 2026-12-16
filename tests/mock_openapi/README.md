# 账号安全调查的本地 mock

在本地运行 `volcengine-incident-investigation`，让 Agent 自己选接口、填参数、翻页和追查关联对象。云接口连接到独立的 mock 服务；skill 和查询脚本保持原样，`ve` 使用真实的 2.0.1 版本。

十个场景都是新建的合成案例，使用虚拟账号和按场景选择的公网 IP。场景覆盖客户的十类提问，没有将旧调查报告、总结 CSV 或历史 Agent 回复交给模型。各场景的客户提问在 `scenarios.py` 的 `QUESTIONS` 中。

## 先跑自检

需要 Python 3.10+、Docker 和 OpenSSL，Docker 服务须已启动。首次运行下载镜像和安装真实 CLI，需要网络。

在仓库根目录执行：

```bash
python3 tests/mock_openapi/smoke.py --output .local/mock-smoke-01
```

依次检查十个场景的真实审计脚本、分页、身份查询和直接 HTTP helper；第 6 例另外检查同名用户重建，第 10 例检查组织/SSO 查询、跨账号和跨地域资源、费用三接口。所有请求和响应保存在各例的输出目录。

这是 mock 与命令链自检。Agent 调查和回复的效果，要通过下面的模型运行评测。

## 用 DeepSeek 跑一例

使用已登录的 TRAE CLI `auth.json`。只把这一个认证文件挂入容器，不挂载本机历史会话、用户配置或其他项目。

```bash
python3 tests/mock_openapi/run.py \
  --case 6 \
  --output .local/deepseek-case-06-run-01 \
  --model DeepSeek-V4.1-Flash \
  --auth-file ~/.trae/cli/auth.json
```

首次模型运行还会在 Docker 镜像中安装 TRAE CLI。它连接正常模型服务，云查询使用容器中的虚拟 AK profile，不需要 stable 账号。模型逐条运行，且禁止浏览器和子代理。

启动使用独立会话、忽略宿主用户配置，并通过 `--disable plugins` 关闭默认插件加载。模型只接收客户消息、授权会话、只读规则及冻结技能；覆盖统计、验收答案和评测要求留在后台，不要求模型记录或解释 mock 错误。客户输入、授权范围和 `AGENTS.md` 都以只读方式挂载，技能副本排除 Python 缓存和 macOS 目录缓存。

运行十例：

```bash
for case_id in $(seq 1 10); do
  python3 tests/mock_openapi/run.py \
    --case "$case_id" \
    --output ".local/deepseek-run-01/case-$case_id" \
    --model DeepSeek-V4.1-Flash \
    --auth-file ~/.trae/cli/auth.json || break
done
```

每次使用新的输出目录，已有结果不会覆盖。首轮重点看 Agent 是否真的查询、沿稳定 ID 追查、读全分页和给出有依据的回复；有 `MockNotCovered` 时先补 mock 数据，再跑新的一轮。

## 手动试查询

```bash
python3 tests/mock_openapi/run.py \
  --case 6 --output .local/manual-case-06 \
  -- ve iam GetUser --UserName svc-sync
```

省略末尾命令则进入容器 shell。里面的路径：

- `/workspace/customer-message.json`：客户提问、消息时间、当前账号。
- `/workspace/session.json`：当前账号及授权账号范围。其他账号的 profile 命名为 `account-<账号 ID>`。
- `/workspace/skills/`：本轮冻结的 skill 与依赖技能，只读。
- `/workspace/output/`：输出目录。

默认虚拟账号是 `2100000001`，profile 名为 `main`。例如查询授权成员时，使用 `--profile account-2100000101`；按正常调查流程先从组织和事件中发现成员 ID。

## 运行后看什么

| 文件 | 内容 |
| --- | --- |
| `client/output/reply.md` | 模型首轮完成时的完整原始答复 |
| `client/output/reply-last-message.md` | CLI 保存的最后一条消息，可能是后台工具完成后的补充 |
| `client/output/turn-replies.json` | 每个完成轮次的原始答复，按顺序保留 |
| `client/output/events.jsonl` | 模型运行事件和工具调用 |
| `client/output/stderr.log` | 模型启动或运行错误 |
| `backend/requests.jsonl` | 每次实际 HTTP 请求的账号、服务、版本、地域、参数及原始响应 |
| `backend/scenario.json` | 本轮合成事件、配置和费用数据，供准备者核对 |
| `manifest.json` | 客户输入、授权与规则哈希、实际启动命令、模型、skill/mock/data 哈希、客户端镜像 ID、执行状态、未覆盖调用及正常接口错误 |

`completed` 只表示执行结束且未出现 mock 覆盖错误，不是评测通过。`mock_incomplete` 表示存在未覆盖调用，进程退出码为 2；这轮不用于判定 skill 质量，应由准备者补齐后另起一轮。命令失败或模型没产出回复则记录相应失败状态。

不存在的对象、错误参数和不存在的接口分别返回对应错误，并保存在 `request_errors`，不计入 `uncovered`。合法空查询返回正常空列表。评测结论需要结合查询记录和原始回复检查，当前没有按关键词自动打分。

输出文件保留，运行完只移除这次自建的容器和网络。本机 `ve` 配置不进入容器，也不会被运行入口修改。

## 数据和查询边界

客户端容器只挂载客户输入、授权范围、skill 和输出目录。后端数据、准备代码、请求记录在另一个容器中，客户端没有这些文件或 Docker socket。`smoke.py` 的断言也不会复制到模型运行环境。

目前支持：

- `LookupEvents` 的账号、时间窗口、AND 条件、来源 IP 和分页；每页最多 3 条，以实际经过多页查询。cursor 绑定原查询和账号。
- `GetCallerIdentity`，以及场景中的 IAM 用户/角色、策略、AK、用户组、登录配置查询。
- 场景中的组织、云身份中心、ECS 只读查询。静态响应按请求参数匹配；ECS 另按请求地域匹配。
- IAM 用户的名称、ID 和 AK 查询入口；按当前身份 ID 区分同名用户重建，已删除对象返回错误。
- 账单明细的月/日/明细周期、账单项/实例/产品/账号分组、零金额过滤；金额来自准备的费用行，分组后保持总额一致。
- 组织单元、服务地域、成员安全联系人、费用接收人、SSO 任务和外部身份提供者配置；资源中心索引由同一份 ECS 当前状态生成，支持跨账号查询、按地域统计和分页。
- 费用三接口的当期/基期、维度、过滤和金额聚合。只覆盖本轮准备的账号及月份。
- 真实 CLI 的 GET/JSON POST，以及既有 Python HTTP helper 的请求转发；服务端校验虚拟凭据签名。

公开动作目录及本轮接口参数冻结在 `api_contracts.json`，来源为官方 Python SDK 5.0.59，并以真实 CLI 2.0.1 核验使用的命令。文件仅供后端判断参数和接口是否存在，不进入模型客户端。已知不存在的动作/版本返回 `InvalidActionOrVersion`；已知错误参数返回 `InvalidParameter` 或 `MissingParameter`；合法但未准备的查询返回 `MockNotCovered`。未覆盖查询不会作为成功空数据返回。

写操作不执行；查询结果保留正常活动和失败事件。日志隐藏密码、秘密密钥及认证头，保留事件 ID、AK ID、请求参数和分页 token。

当前没有接入通知读取、通知联系人当前配置、quota 及其他关联产品的全部接口；第 9 例联系人变更来自明确标注为合成的控制台审计事件。未找到公开接口依据的 `message.ListContacts` / `message.ListMessageContacts` 不构造成可用查询；安全联系人、费用接收人与通知联系人也不互相代替。需要评测通知联系人当前配置时，先取得真实工具契约再补数据。资源中心目前只准备按地域统计及部分精确筛选，其他合法筛选仍明确报未覆盖。

这里验证已准备的调用契约和调查行为，真实云服务连通性另在测试环境验证。准备者应在重评前补齐查询覆盖，不能将测试缺数据解释成客户缺资料。

审计临时会话沿用 `SessionContext.CreationDate` 与 `SessionIssuer` 结构；不填入 SDK 未定义的用户 ID、权限集 ID或会话过期时间。当前会话的签发身份是角色，角色会话与 SSO 用户的关系需要另从实际授权和签发证据核实。

来源 IP 使用已核对的公网地址，覆盖中国、印度尼西亚和新加坡的运营商或云服务商地址。客户改密使用中国办公出口，实例角色调用使用云实例出口，SSO 与成员资源操作使用独立出口；同一 AK 可以跨 IP 使用，不同身份也可以共享业务出口。第 6 例的身份重建全部来自中国，保留不同于境外登录场景的来源特征。IP 选择只体现在工具数据中，客户提问不附加国家、风险标签或调查答案。

`ip_locations.json` 保存公开 `https://ipwho.is/{ip}` 查询的原始响应和采集时间，只进入后端及冻结场景。容器内真实 curl 和 stdlib HTTP 查询此服务时，转发到 mock 并返回相同响应结构；可用 `fields` 筛选返回字段。归属地结果不会预填到审计接口的未定义字段，也不写入客户端输入。请求记录保留原始查询 URL，便于查证国家信息来源。尚未准备的 IP 或查询选项明确报 `MockNotCovered`，其他归属地服务尚未模拟。

## 怎样补数据

1. 查看 `backend/requests.jsonl` 中失败调用的服务、版本、地域和参数，从现有 CLI 帮助或正式接口资料确认契约。
2. 在 `scenarios.py` 中补对应事件和查询时点的配置/费用。静态查询用 `Builder.route()`，按正确参数和地域返回原接口字段；复杂筛选或分页在 `Store` 中实现并加小测试。
3. 用原 skill 命令验证该查询，再重新运行模型。准备者的事件链和验收答案继续留在后端。

不要新增一个不存在的查询 API 来方便模型，也不要忽略未知参数后固定返回某个答案。场景冻结到 `backend/scenario.json`，客户消息时间之后的事件不进入本轮数据。

单元测试：

```bash
python3 -m unittest discover -s tests -p test_mock_openapi.py -v
```
