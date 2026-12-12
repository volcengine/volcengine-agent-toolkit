---
name: volcengine-ark-cua-harness
description: 适用于在 Codex 等自建 Agent 中连接火山方舟 Managed Agents（MA）独立 CUA 沙箱。用于查询实例、操作桌面、委托 CUA Task、复用 Context 或获取任务产物。
license: Apache-2.0
metadata:
  version: "1.0.1"
  openclaw:
    requires:
      bins: [curl]
    envVars:
      - name: MA_API_BASE_URL
        required: true
        description: 当前方舟环境的 HTTPS REST 地址，包含 /api/v3。
      - name: ARK_API_KEY
        required: true
        description: 宿主提供的方舟 API Key，具有当前沙箱的访问权限。
      - name: MA_CUA_SANDBOX_ID
        required: false
        description: 接入当前实例时提供的 sbi- ID，授权创建实例后也可从回执设置。
      - name: MA_CUA_OPERATION_KEY
        required: false
        description: 运行任务提交示例时使用的幂等键，重试同一次提交时复用。
  x-generated-from: plugins/volcengine-ark/skills/volcengine-ark-cua-harness/SKILL.md
  x-generated: "true"
---

# 接入火山方舟 MA CUA 沙箱

通过 MA 公网 REST v3 使用用户授权的独立 CUA 实例。已有关联实例时沿用当前绑定。只要求检查连接时，查询并返回实例状态。

## 安装与配置

从公开目录安装，或将 ZIP 解压到 `volcengine-ark-cua-harness` 目录后交给宿主加载。公开安装无需方舟 API Key。调用沙箱前，由宿主向执行 HTTP 请求的进程提供配置。使用控制台接入命令时，沿用填入的地址和实例 ID。

| 配置 | 值 |
| --- | --- |
| `MA_API_BASE_URL` | 当前方舟环境的 REST 地址，包含 `/api/v3`。中国站北京生产地址为 `https://ark.cn-beijing.volces.com/api/v3` |
| `MA_CUA_SANDBOX_ID` | 用户授权接入的当前 `sbi-` 实例 ID |
| `ARK_API_KEY` | 宿主密钥配置中有权访问当前环境和实例的方舟 API Key |

通过 `Authorization: Bearer <ARK_API_KEY>` 鉴权。只向宿主确认的方舟 HTTPS 地址发送 Key。对话用变量名指代凭证，凭证值保存在宿主。缺配置时指出缺少的字段，由用户在宿主侧补齐。

## 先查询当前实例

```sh
MA_API_BASE_URL="${MA_API_BASE_URL:?请配置当前环境的 MA REST 地址，包含 /api/v3}"
curl -q --fail --silent --show-error --proto '=https' \
  --request GET "${MA_API_BASE_URL%/}/sandbox_instances/${MA_CUA_SANDBOX_ID:?请配置当前 MA 沙箱 ID}" \
  --header "Authorization: Bearer ${ARK_API_KEY:?请先在宿主侧配置方舟 API Key}"
```

核对回执顶层 `id` 与当前绑定一致。三项状态同时为 `status=ready`、`runtime_status=running`、`desktop_readiness.status=ready` 时才操作桌面或提交任务。连接检查遇到 `paused` 时报告暂停状态。用户需要继续执行时，按写操作确认流程处理恢复，再复查就绪状态。

## 写操作确认

1. 创建、恢复或删除实例、提交或取消任务、答复追问、写入 Context、签发工作台链接，或通过桌面工具修改资料前，说明将在哪个环境和实例上执行什么、影响哪些资源或资料、如何收尾。创建实例时说明可能产生的用量、闲置时限和删除对文件的影响。
2. 取得对该目标和动作的明确授权后再执行。用户已明确授权的操作沿用当前授权。只要求计划或可行性判断时，提供计划并等待确认。目标、动作或清理范围发生变化时，确认新增范围。
3. 对本轮创建的临时实例，在宿主本地记录实际环境、实例 ID、名称、资源类型、归属和清理安排。受理状态不明确时，先查询或按同一幂等键核对，再继续写入。

## 按任务读取接口

- 创建、恢复、签发工作台链接或清理临时实例时，读取[独立沙箱实例](references/sandbox.md)。
- 查看或操作桌面、交还控制权时，读取[桌面 MCP](references/mcp.md)，按发现的工具 schema 调用。
- 委托任务、继续 Context 或获取结果与产物时，读取[CUA Task 与 Context](references/tasks.md)，保存原任务 ID 和幂等键。

结束本轮时，先交付需要保留的产物，再交还本轮桌面控制权并关闭自己建立的 MCP 会话。临时实例按[清理流程](references/sandbox.md#临时资源清理)核对归属与授权后删除，查询并记录终态。接入已有沙箱时，用交还控制权和关闭本轮 MCP 会话完成收尾。

HTTP 400 时核对路径、字段和幂等键。401 或 403 时核对 API Key 的环境和项目权限。404 时核对当前环境与实例 ID；MCP 会话失效时重新握手。遇到限流、连接中断或写请求结果未知时，先查询原资源状态，并用请求 ID 定位问题。
