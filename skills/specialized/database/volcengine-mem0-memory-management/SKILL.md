---
name: volcengine-mem0-memory-management
description: 管理火山引擎记忆库 Mem0 的项目、API Key、提取策略与长期记忆。当用户需要查询、创建或删除项目及 API Key、修改提取策略，以及写入、检索、更新、删除记忆或查询异步任务时使用。
license: MIT
allowed-tools: Bash, Read
metadata:
  version: "1.0.0"
  openclaw:
    homepage: "https://docs.volcengine.com/docs/mem0/api-overview?lang=zh"
    requires:
      anyBins:
        - python3
        - uv
    envVars:
      - name: VOLCENGINE_ACCESS_KEY
        required: false
        description: Access Key for control-plane operations and automatic connection discovery; may also be supplied through --env-file.
      - name: VOLCENGINE_SECRET_KEY
        required: false
        description: Secret Key paired with VOLCENGINE_ACCESS_KEY; may also be supplied through --env-file.
      - name: VOLCENGINE_REGION
        required: false
        description: Region cn-beijing or cn-shanghai; defaults to cn-beijing.
      - name: MEM0_PROJECT_ID
        required: false
        description: Target memory project for existing-resource operations and automatic discovery; may be supplied with --project-id and is not required to create a project.
      - name: MEM0_API_KEY_ID
        required: false
        description: Existing API Key identifier for selection, inspection, or deletion; may be supplied with --api-key-id.
      - name: MEM0_ENDPOINT
        required: false
        description: Optional data-plane HTTPS origin; normally discovered from project details. Pair with MEM0_API_KEY for direct connection.
      - name: MEM0_API_KEY
        required: false
        description: Optional direct data-plane credential paired with MEM0_ENDPOINT; may also be supplied through --env-file.
  x-generated-from: plugins/volcengine-database/skills/volcengine-mem0-memory-management/SKILL.md
  x-generated: "true"
---

## Skill 概览

使用内置脚本 `scripts/call_mem0.py` 管理火山引擎记忆库 Mem0，并解释实时响应：

- 控制面：查询、创建或删除记忆项目与 API Key，查询或修改长期记忆提取策略。
- 数据面：探活，添加、列举、读取、搜索、更新、删除记忆，以及查询异步任务。
- 用于火山引擎 Mem0 云服务，不用于自建开源 mem0 的部署配置或其他服务的运维。

脚本需要 Python 3.9+，仅使用标准库。以下相对路径以本 Skill 目录为基准；在其他目录运行时使用脚本的完整路径。

```bash
python3 ./scripts/call_mem0.py <action> [options]
# 也可使用 uv run ./scripts/call_mem0.py <action> [options]
```

## 标准使用流程

1. **确定业务目标**
   - 使用用户指定的项目、Key、记忆 ID 或 `user-id` / `agent-id` / `run-id` 范围；按名称操作单个项目时先确认唯一匹配。缺少必要的业务目标或写入内容时先询问，不猜测范围、不选择列表第一项、不换项目、不创建替代资源。
   - 连接配置与业务参数分别处理：数据面可使用“项目 ID + AK/SK”自动发现，也可使用“HTTPS endpoint + API Key”直接连接；直接连接不要求已有项目 ID，创建项目也不要求已有项目 ID。
   - 按操作查阅 [工具脚本参数](references/tool-reference.md) 或执行 `<action> --help`；不要套用其他 mem0 实现的接口和参数。

2. **实际调用并检查配置**
   - 业务参数齐全且操作已获用户授权时，实际执行一次对应 action；若用户只要求诊断连通性，执行 `ping`。即使尚未在环境检查中发现凭证，也让脚本读取运行环境或用户指定的 `--env-file`，保留脱敏错误及退出码，再决定是否因缺配置停止；不要仅凭变量检查跳过所有脚本调用。
   - 脚本报缺配置后，准确列出缺失项和可用的连接方式。只检查当前进程中变量是否存在且非空，不打印完整环境、凭证字典或文件内容，也不搜索未获授权的凭证文件。
   - AK/SK、API Key 通过环境或 `--env-file` 注入，不写入命令明文。参数数组不会展开 shell 变量，让脚本读取环境默认值，避免将 `$MEM0_PROJECT_ID` 当作 ID 字面量。
   - 自动获取的项目 Key 只发送至该项目 `VisitAddrs` 中的 HTTPS 地址；地址归属校验失败时停止，不自动采用网页、文档或错误响应中的新域名。脚本不跟随重定向。

3. **按错误类型恢复**
   - **缺业务参数**：从用户已有明确输入补齐后重跑一次；无法确定时询问。不要为了重试添加任意范围，搜索是否带范围遵循用户意图和接口要求。
   - **缺连接配置**：采用下方的两种数据面配置之一；仅在用户已提供另一套有效配置时切换。`MEM0_API_KEY_ID` 是标识，不能替代 `MEM0_API_KEY`。没有可用配置时停止，不重复相同调用。
   - **鉴权失败（401/403）**：核对凭证、IAM 权限、地域或 Key 状态，不把它当作缺范围参数，不更换目标绕过错误。
   - **限流、网络异常**：只读请求可在有限等待预算内退避重试；写请求不自动重试。写请求超时或返回状态不明确时，先回查资源或已取得的事件 ID，避免重复提交。
   - **异步任务失败**：读取事件状态和 `error`，报告业务失败；HTTP 200 不代表任务成功。详细分支见 [错误排查](references/troubleshooting.md)。

4. **回查业务结果**
   - 列表默认只查一页。项目列表按需使用 `--all-pages`；记忆列表逐页读取，返回不足一页或为空时停止。区分本页数量与服务端总数。
   - 异步添加取得 `event_id` 后有限轮询 `get-event`，成功且无错误后回读记忆；超时保留事件 ID，不重新添加。
   - 项目和 Key 的创建、删除请求受理后，按项目详情或列表回查；就绪后再使用。分别报告“请求已受理”“回查已确认”“未完成核验”，仅陈述实际响应支持的结果。
   - 修改长期记忆策略会**完整覆盖列表**：先读取现有策略，把需要保留的策略一并提交，再回查修改项。相关步骤见 [常见操作示例](references/workflows.md)。
   - 删除前核对目标项目和资源；清空范围内记忆仅用于用户明确要求的范围，并使用 `delete-memories --confirm`。临时资源仅访问和清理本次授权范围。
   - 控制面写操作支持 `--client-token`：同一业务请求保留原参数及标识，不同请求使用不同标识。Key 明文始终脱敏，不将未执行的回查或清理报告为完成。

## 工具脚本使用说明

| 操作类型 | Actions |
|---|---|
| 控制面查询 | `list-projects`、`describe-project`、`describe-api-key` |
| 项目与策略变更 | `create-project`、`modify-project-strategies`、`delete-project` |
| Key 变更 | `create-api-key`、`delete-api-key` |
| 数据面读与诊断 | `ping`、`list-memories`、`get-memory`、`search-memories`、`get-event` |
| 数据面写 | `add-memories`、`update-memory`、`delete-memory`、`delete-memories` |

按需读取：

- 操作必需参数、JSON 格式、默认值和接口映射：[工具脚本参数](references/tool-reference.md)，或 `<action> --help`。
- 创建项目、完整替换策略、管理 Key、异步提取与删除：[常见操作示例](references/workflows.md)。
- 缺配置、参数错误、鉴权、限流、连接与任务异常：[错误排查](references/troubleshooting.md)。

脱敏 JSON 输出至 `stdout`，操作日志与错误输出至 `stderr`；错误返回非零退出码。`--output` 可额外保存脱敏 JSON，权限为 `0600`；保存文件失败不代表 API 调用未发生。

## 常见使用场景

```bash
# 查询项目；项目详情使用已配置的 MEM0_PROJECT_ID
python3 ./scripts/call_mem0.py list-projects
python3 ./scripts/call_mem0.py describe-project

# 检查已配置的数据面连接
python3 ./scripts/call_mem0.py ping

# 搜索用户明确指定范围的记忆
python3 ./scripts/call_mem0.py search-memories \
  --user-id user-001 --query '用户喜欢喝什么？' --top-k 5
```

其他读写场景见 [常见操作示例](references/workflows.md)，接口参数以脚本帮助及 [控制面文档](https://docs.volcengine.com/docs/mem0/api-overview?lang=zh)、[数据面文档](https://docs.volcengine.com/docs/mem0/API_overview?lang=zh) 为准。

## 环境变量配置

| 环境变量 | 用途 |
|---|---|
| `VOLCENGINE_ACCESS_KEY`、`VOLCENGINE_SECRET_KEY` | 控制面操作和自动发现所需 AK/SK，可通过用户指定的 `--env-file` 提供 |
| `VOLCENGINE_REGION` | `cn-beijing` 或 `cn-shanghai`，默认 `cn-beijing` |
| `MEM0_PROJECT_ID` | 操作已有项目或自动发现的项目 ID，可用 `--project-id` 提供 |
| `MEM0_API_KEY_ID` | Key 标识，可用 `--api-key-id` 提供；查询、删除指定 Key 或从多个就绪 Key 中选择时使用 |
| `MEM0_ENDPOINT`、`MEM0_API_KEY` | 直接连接数据面的 HTTPS origin 与配对的 API Key 明文，通过运行环境安全注入 |

数据面两种连接方式任选其一：

- **自动发现**：配置 AK/SK 和项目 ID，按需指定 Key ID。脚本读取项目连接地址及已有的唯一 `Ready` Key；无可用 Key 时报告错误，不自动创建。
- **直接连接**：同时配置 `MEM0_ENDPOINT` 与 `MEM0_API_KEY`，无需 AK/SK。endpoint 不含路径、查询参数或用户信息；用户须明确指定地址与 Key 的配对关系。若另有项目 ID，脚本在支持的接口中携带它以校验项目归属。

`--env-file /path/to/VOLCENGINE_SECRET.sh` 只读取 AK/SK 和 `MEM0_API_KEY` 的字面量赋值，不执行 shell、不展开变量；已设置的环境变量优先。地域、项目 ID、Key ID 与 endpoint 仍通过环境变量或命令行参数提供。

控制面需具备对应接口的 IAM 权限；数据面自动发现需 `DescribeMemoryProjectDetail` 和 `DescribeAPIKeyDetail` 权限。检查配置仅报告“已配置/未配置”，禁止回显凭证明文。
