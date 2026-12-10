---
name: volcengine-tosutil
description: >-
  Use when the user mentions tosutil, TOS object storage, bucket/object operations, batch upload
  or download, object metadata, TOS connectivity, or errors such as 403/network/argument failures.
  围绕火山引擎对象存储 tosutil 生成与校验命令、规划桶/对象操作并诊断错误；当用户提到
  tosutil、TOS 桶对象管理、批量上传下载或相关排障时调用。
license: MIT
version: 1.1.0
user-invocable: true
allowed-tools: Bash, Read, Write
metadata:
  openclaw:
    requires:
      bins:
        - ve
        - python3
    install:
      - kind: node
        package: "@volcengine/cli"
        bins: [ve]
    envVars:
      - name: VOLCENGINE_ACCESS_KEY
        required: false
        description: AccessKey for session STS (preferred) or AK/SK stateless fallback
      - name: VOLCENGINE_SECRET_KEY
        required: false
        description: SecretKey for session STS (preferred) or AK/SK stateless fallback
      - name: VOLCENGINE_SESSION_TOKEN
        required: false
        description: STS session token for temporary credentials (recommended over long-lived AK/SK)
      - name: VOLCENGINE_REGION
        required: false
        description: Default Volcengine region (defaults to cn-beijing)
      - name: VE_CALLER_TYPE
        required: false
        description: Set by the Agent for every ve invocation; recommended value ai_agent
      - name: VE_CALLER_NAME
        required: false
        description: The Agent product name, written by the Agent itself
      - name: VE_SKILL_NAME
        required: false
        description: Resolved from the active skill frontmatter name
  x-generated-from: plugins/volcengine-storage/skills/volcengine-tosutil/SKILL.md
  x-generated: "true"
---

# 火山引擎 tosutil Skill

面向火山引擎对象存储 TOS 的 `tosutil` 命令行工具，将用户意图转换为**默认只预览、安全可控、可校验**的 `tosutil` 操作流程（通过 `scripts/main.py` 封装入口时默认仅预览，需显式 `--run` 执行，破坏性命令需显式 `--yes`）。

## 凭据安全（最高优先级）

- **严禁打印或读取环境变量与本地凭据文件**：禁止运行 `env`、`printenv`、`set`、`export -p`、`echo $VOLCENGINE_*`，禁止读取 `~/.tosutilconfig`、`~/.volcengine/config.json` 或任何本地凭据/YAML 文件，也禁止使用 `sed`/`grep`/`awk` 自行截取或脱敏凭据。
- **严禁对携带签名的 HTTP 调试请求启用 `-v` / `--verbose`**：`curl -v` 与 `tosutil curl -v` 不会自动脱敏签名头与临时令牌；排障时仅检查 HTTP 状态码与 `x-tos-request-id`，绝不输出 `Authorization`、`X-Tos-Security-Token` 等请求头（注：`tosutil ls -v` 为列举多版本对象，不打印请求头）。
- **优先复用宿主配置，禁止 Agent 自动落盘写 `~/.tosutilconfig`**：
  1. 先直接运行 `ve tosutil ls`（独立安装时用 `tosutil ls` 或 `-conf=<path>`）复用宿主已有配置，**不要运行无参 `config` 查看配置，也不要由 Agent 自动执行 `tosutil config -i ... -k ...` 将会话密钥或会过期的 STS Token 写入本地 `~/.tosutilconfig`**。
  2. 仅当宿主尚未配置（`ls` 提示 `Please set ak in the configuration file!`）且当前会话已注入环境变量（优先临时 STS：`VOLCENGINE_ACCESS_KEY` / `VOLCENGINE_SECRET_KEY` / `VOLCENGINE_SESSION_TOKEN`）时，通过单次命令参数引用无状态透传（不创建或修改 `~/.tosutilconfig`，未设 `VOLCENGINE_SESSION_TOKEN` 时自动省略 `-t`）：
     ```bash
     VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME="volcengine-tosutil" \
       ve tosutil ls \
       -i="$VOLCENGINE_ACCESS_KEY" -k="$VOLCENGINE_SECRET_KEY" \
       ${VOLCENGINE_SESSION_TOKEN:+-t="$VOLCENGINE_SESSION_TOKEN"} \
       -e="tos-${VOLCENGINE_REGION:-cn-beijing}.volces.com" \
       -re="${VOLCENGINE_REGION:-cn-beijing}"
     ```
     独立安装 `tosutil` 时将 `ve tosutil` 替换为 `tosutil`；同一会话内的后续命令按需附带上述无状态参数，不落盘。
  3. 若用户希望在本机持久化初始化配置，请提示用户在自己的终端执行交互式配置 `ve tosutil config -interactive`（或 `tosutil config -interactive`），不代为落盘长期密钥。
- **若需通过本地脚本或 SDK 访问 TOS**：直接从进程环境变量读取凭据，严禁把密钥写入临时文件或打印到终端。

## 常见核验要点

- **产品规则以官方文档正文为准**：涉及计费粒度与最短保存期、配额限流、生命周期/跨区域复制（CRR）/归档恢复/默认加密/分层桶（HNS）等功能边界时，先通过 `volcengine-knowledge-search` 核对官方文档正文，勿直接套用 S3 习惯、单语言 SDK 说明或凭记忆补充断言。
- **分片、版本与原始结构实查**：排查未合并分片时，对每个 `UploadId` 调用 `ListParts` 核实实际占用与空任务，不按总大小均摊估算；统计版本空间时严格区分当前版本、非当前历史版本与 DeleteMarker；读取桶标签、CORS 或策略时先核对原始 JSON/XML 字段结构，准确区分字段缺失与非规范/占位值；精确桶名不存在时列出 `ListBuckets` 返回的全部相关候选桶与地域供用户确认。
- **忠实汇报执行路径与状态码**：若同桶同键直接复制受限而改用临时对象中转，如实说明两步复制与清理过程，不表述为同键原地复制；不把返回 `403` 的探测表述为成功验证，CLI 未返回具体 HTTP 状态码时不自行补写；只读盘点或评估任务严禁触碰或修改既有历史对象。

## 何时使用

- 创建桶、列举桶/对象/多版本/未合并分片、查询对象属性（`ls`、`mb`、`stat`）
- 上传、下载、云上复制、批量删除对象（`cp`、`rm`）
- 统计容量、设置对象元数据、生成预签名链接（`du`、`setmeta`、`presign`）
- 排查 `Http status [403]`、连通性失败、参数错误，或规划 `share`/`set-acl`/`mount`/`probe`/`netdig` 等高级命令

## 工作原则与安全策略

- **区分读/写/删风险**：如用户只要求“生成命令”，默认只输出预览不执行；对 `rm -r`、`rm -f`、批量 `setmeta`、批量 `cp` 先说明影响范围并做只读检查（如先 `ls` 确认目标前缀），不跳过确认。
- **删除语法与范围控制**：非交互删除使用 `-f`，不是 `-y`；清理产物时限定精确前缀（例如 `ve tosutil rm tos://bucket/prefix/ -r -f`），避免漏删或误删无关对象。
- **域名与地域校验**：始终使用 TOS 协议域名（`tos-<region>.volces.com` 或内网 `tos-<region>.ivolces.com`），不要使用 S3 协议域名；显式指定 `region + endpoint` 避免跨地域误操作。
- **批量与大文件控制**：大文件传输显式评估并发 `-j`、分片并发 `-p`、分片阈值 `-threshold`、分片大小 `-ps` 与结果目录 `-o`；`du` 在海量对象下按目录拆分，避免全桶递归扫描；批量 `setmeta` 必须带 `-r` 并限制 `-j`。
- **高级命令先查 `help`**：对 `share`、`set-acl`、`mount`、`probe`、`netdig`、`curl` 等未完全确认参数的命令，先执行 `ve tosutil help <command>` 校验，不臆造参数。

## 标准流程与核心命令

### 1. 预检查

有 `ve` 时优先使用 `ve tosutil`（自动托管二进制，无需配置 `PATH`），独立安装时直接用 `tosutil`：

```bash
ve tosutil version
ve tosutil ls
```

重点检查：二进制可执行、`Endpoint` 为 TOS 协议域名、`Region` 与目标桶一致、凭据有效（宿主配置或无状态 STS 参数）。**不运行无参 `config` 或读取 `~/.tosutilconfig`。**

### 2. 常见命令速查

```bash
ve tosutil ls
ve tosutil ls tos://bucketname/prefix/ -d
ve tosutil mb tos://bucketname
ve tosutil cp /local/file.txt tos://bucketname/file.txt
ve tosutil cp tos://bucketname/file.txt /local/file.txt
ve tosutil rm tos://bucketname/file.txt
ve tosutil du tos://bucketname/prefix/ -d
ve tosutil setmeta tos://bucketname/object.png -meta aaa:bbb#ccc:ddd
ve tosutil stat tos://bucketname/object.png
```

无本地配置且使用会话环境变量时，在上述命令后追加无状态参数（`-i="$VOLCENGINE_ACCESS_KEY" -k="$VOLCENGINE_SECRET_KEY" ${VOLCENGINE_SESSION_TOKEN:+-t="$VOLCENGINE_SESSION_TOKEN"} -e=... -re=...`）。

### 3. 输出信号与故障速查

| 信号 | 含义与首要排查方向 |
| --- | --- |
| `successfully` / `Bucket number is:` / `Succeed count is:` / `Task id is:` | 执行成功或任务已提交 |
| `Please set ak in the configuration file!` | 宿主未配置 `~/.tosutilconfig`；按顶部「凭据安全」改用无状态 STS 参数或请用户交互式配置 |
| `Http status [403]` | 检查凭据/STS 是否过期、目标桶或对象权限及地域是否匹配 |
| `A connection attempt failed` | 检查网络、代理、防火墙及 `Endpoint`（是否误用内网域名或 S3 域名） |
| 参数缺失或格式错误 | 运行 `ve tosutil help <command>` 核对精确参数，不猜测 |
| 断点续传或中断残留 | 使用 `ve tosutil clear` 清理记录文件并核对未合并分片 |

## 参考文档（按需阅读）

不要默认一次性加载全部参考文档，仅在当前任务需要对应细节时按需阅读：

- [references/reference-guide.md](references/reference-guide.md)：各平台独立二进制下载安装命令、交互式配置与匿名访问说明、`scripts/main.py` 结构化封装脚本用法、配置/传输/统计/元数据细则、典型交互流程、测试边界及地域/访问域名表。
- [references/doc-survey.md](references/doc-survey.md)：`tosutil` 官方文档调研摘要与本 Skill 命令覆盖边界。
