# 工具脚本参数

相对命令路径以 Skill 根目录为基准。完整帮助使用 `python3 ./scripts/call_mem0.py <action> --help`。

### 支持的操作（Actions）

下表中的项目 ID、API Key ID 可通过参数或环境变量提供。数据面默认需要项目 ID 来自动发现连接；也可直接配置数据面地址和 API Key。

| 操作 | 类型 | 说明 | 必需参数 |
|------|------|------|----------|
| `list-projects` | 控制面只读 | 查询记忆项目列表 | 无 |
| `describe-project` | 控制面只读 | 查询项目详情、提取策略、连接地址和 API Key ID | `--project-id` |
| `describe-api-key` | 控制面只读 | 查询已有 API Key 详情，值脱敏 | `--project-id`、`--api-key-id` |
| `create-project` | 控制面写入 | 创建记忆项目 | `--long-term-memory-strategies` |
| `modify-project-strategies` | 控制面写入 | 完整覆盖项目的长期记忆提取策略 | `--project-id`、`--long-term-memory-strategies` |
| `delete-project` | 控制面写入 | 删除记忆项目 | `--project-id` |
| `create-api-key` | 控制面写入 | 为指定项目创建 API Key | `--project-id` |
| `delete-api-key` | 控制面写入 | 删除指定项目中的 API Key | `--project-id`、`--api-key-id` |
| `ping` | 数据面 | 服务探活与权限校验 | 无额外参数 |
| `list-memories` | 数据面 | 列举指定范围的记忆 | `--user-id`、`--agent-id`、`--run-id` 至少一个 |
| `add-memories` | 数据面 | 添加记忆或提交异步提取任务 | 范围参数至少一个；`--text` 或 `--messages` |
| `search-memories` | 数据面 | 搜索相关记忆 | `--query` |
| `get-memory` | 数据面 | 读取单条记忆 | `--memory-id` |
| `update-memory` | 数据面 | 更新单条记忆 | `--memory-id`、`--text` |
| `delete-memory` | 数据面 | 删除单条记忆 | `--memory-id` |
| `delete-memories` | 数据面 | 删除指定范围的全部记忆 | 范围参数至少一个，且指定 `--confirm` |
| `get-event` | 数据面 | 查询异步任务状态和结果 | `--event-id` |

### 命令行参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `action` | 操作类型（必需，为位置参数） | 无 |
| `--region` / `-r` | 火山引擎地域 ID | `VOLCENGINE_REGION`，未设置时为 `cn-beijing` |
| `--project-id` | Mem0 记忆项目 ID | `MEM0_PROJECT_ID` |
| `--api-key-id` | 已有 API Key ID | `MEM0_API_KEY_ID`；自动发现时可选择唯一 `Ready` 的 Key |
| `--data-endpoint` | 数据面 HTTPS 地址，不含路径；自动读取 Key 时须匹配项目 `VisitAddrs` | `MEM0_ENDPOINT`，未设置时从项目详情发现 |
| `--env-file` | 读取凭证字面量赋值的文件 | 无 |
| `--timeout` | 单次请求超时，单位秒 | `60` |
| `--output` / `-o` | 另存脱敏 JSON 响应文件 | 无，结果始终输出到 stdout |
| `--page-number` | 项目列表页码 | `1` |
| `--page-size` | 列表每页条数，范围 1～1000 | 项目列表 `10`；记忆列表 `1000` |
| `--all-pages` | 查询项目列表当前页及后续全部页 | 关闭 |
| `--memory-project-name` | 查询时按记忆项目名称精确匹配；创建时设置 `MemoryProjectName` | 无 |
| `--resource-project` | 查询时按火山资源项目名称 `ProjectName` 筛选；创建时指定所属资源项目 | 未提供时由服务端处理；创建默认 `default` |
| `--tag-filters` | 项目标签筛选 JSON 数组，最多 10 组 | 无 |
| `--long-term-memory-strategies` | 创建项目或修改策略时的 `LongTermMemoryStrategies` JSON 数组，1～50 条 | 无，创建项目及修改策略时必需 |
| `--memory-project-type` / `--charge-type` | 创建项目的类型 / 计费类型，分别仅支持 `LongTermMemory` / `PostPaid` | `LongTermMemory` / `PostPaid` |
| `--description` | 创建项目或 API Key 的备注，最多 200 个字符 | 无 |
| `--enable-vpc` / `--no-enable-vpc` | 创建项目时是否开启 VPC 访问 | 使用服务端默认值 `false` |
| `--vpc-id` / `--subnet-id` | 创建项目的私有网络 / 子网 ID，开启 VPC 时均必需 | 无 |
| `--tags` | 创建项目时绑定的标签 JSON 数组，最多 20 组 | 无 |
| `--api-key-name` | 创建 API Key 时的名称 `APIKeyName` | 无，由服务端默认使用 Key ID |
| `--client-token` | 控制面五个写操作的 `ClientToken` 幂等标识，不超过 127 个 ASCII 字符 | 无 |
| `--user-id` / `--agent-id` / `--run-id` | 记忆所属用户、智能体或运行 ID | 无 |
| `--page` | 记忆列表页码，从 1 开始 | `1` |
| `--memory-id` / `--event-id` | 单条记忆 ID / 异步事件 ID | 无 |
| `--text` / `--messages` | 添加时的文本 / 对话消息 JSON 数组，二选一；更新使用 `--text` | 无 |
| `--metadata` | 添加时附加的元数据 JSON 对象 | 无 |
| `--infer` / `--no-infer` | 是否通过模型提取记忆 | 开启 |
| `--async-mode` / `--no-async-mode` | 是否异步处理添加请求 | 开启 |
| `--query` / `--top-k` | 搜索文本 / 返回条数，条数范围 1～1000 | 无 / 使用服务端默认值 |
| `--filters` | 搜索过滤条件 JSON 对象 | 无 |
| `--confirm` | 确认删除指定范围的全部记忆 | 关闭 |

**参数说明**：

- `--region`、`--project-id`、`--api-key-id` 等通用参数可放在子命令前或后；操作专用参数放在对应子命令后。未知参数会报错。
- 自动读取项目 API Key 时，`--data-endpoint` 的域名和端口必须与项目 `VisitAddrs` 中的一条记录一致，支持其中的公网或私网地址。校验失败时不读取 Key，也不发起数据面请求；默认 HTTPS 端口 `443` 可省略。
- `--memory-project-name` 查询时匹配 `MemProjectName`，创建时设置 `MemoryProjectName`；`--resource-project` 对应火山资源项目名称 `ProjectName`，通常为 `default`，两者不能混用。
- 按名称筛选项目时，`TotalMemProjectsNum` 保留服务端总数，`MatchedMemProjectsNum` 表示精确匹配数。标签筛选格式为 `[{"Key":"team","Values":["dev"]}]`。
- 创建项目及 API Key 的名称长度为 1～128，只能包含中文、英文、数字、下划线和中划线，不能以数字或中划线开头；不提供名称时使用服务端默认值。
- `--long-term-memory-strategies` 对应文档中的策略对象数组，仅支持 `Source`、`StrategyType`、`StrategyName`、`Prompt`、`Description`。`Source` 为 `System` 或 `Custom`；`StrategyType` 为 `SummaryMemoryStrategy`、`UserPreferenceMemoryStrategy` 或 `SemanticMemoryStrategy`。策略名称长度为 1～128，只能包含中文、英文、数字、下划线和中划线，同一项目中不能重复。自定义策略必须提供 `Prompt`，长度不超过 2000 个字符。
- 创建项目的 `--tags` 格式为 `[{"Key":"team","Value":"dev"}]`，标签键必填、值可省略，与查询的 `--tag-filters` 格式不同。
- `--text` 添加时会构造一条 `user` 消息；`--messages` 的每项需包含非空的 `role` 和 `content`。
- `--messages`、`--metadata`、`--filters`、`--tag-filters`、`--long-term-memory-strategies`、`--tags` 支持 JSON 字符串或 `@文件`，`@-` 表示从 stdin 读取。元数据键不能以 `__` 开头或结尾。
- 记忆列表使用 `--page` 和 `--page-size` 分页。返回条数小于每页条数或为空时停止翻页；脚本每次只请求一页。
- `--no-infer` 必须同时使用 `--no-async-mode`。添加还支持 `--memory-type`、`--prev-job-id`；搜索支持 `--enable-graph` / `--no-enable-graph`；探活支持 `--org-id`，详见对应子命令的 `--help`。
- 搜索过滤目前按官方文档支持时间范围与策略，不假定任意元数据键均可过滤。

### 输出格式

脚本将操作信息输出到 `stderr`，将脱敏后的 JSON 响应输出到 `stdout`，便于分离日志和结果：

```text
[操作] ping  [地域] cn-beijing
{
  "project_id": "mp-xxx",
  "org_id": "your-account-id"
}
```

参数、鉴权、HTTP 或控制面业务错误返回非零退出码。`--output` 保存的文件权限为 `0600`。控制面响应使用 `Result`，数据面响应按接口返回 `results`、单条记忆对象或任务详情。


## 官方接口

- 控制面：`DescribeMemoryProjects`、`DescribeMemoryProjectDetail`、`DescribeAPIKeyDetail`、`CreateMemoryProject`、`ModifyMemoryProjectLongTermStrategy`、`DeleteMemoryProject`、`CreateAPIKey`、`DeleteAPIKey`。版本 `2025-10-10`，签名服务名 `mem0`。参见 [控制面 API 列表](https://docs.volcengine.com/docs/mem0/api-overview?lang=zh)。
- 数据面：项目 HTTPS 地址，`Authorization: Token <API Key>`；记忆操作 `/v1/memories/`、`/v1/memories/{memory_id}/`，搜索 `/v1/search/`，探活 `/v1/ping/`，异步任务 `/v1/event/{event_id}/`。参见 [数据面 API 列表](https://docs.volcengine.com/docs/mem0/API_overview?lang=zh)。
- 创建参数见 [CreateMemoryProject](https://docs.volcengine.com/docs/mem0/creatememoryproject?lang=zh)，策略覆盖见 [ModifyMemoryProjectLongTermStrategy](https://docs.volcengine.com/docs/mem0/modifymemoryprojectlongtermstrategy?lang=zh)，记忆分页见 [获取全部记忆](https://docs.volcengine.com/docs/mem0/get-memories?lang=zh)。
- 错误处理分支见 [错误排查](troubleshooting.md)。
