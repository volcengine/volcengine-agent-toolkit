# `veops-cli` 与运维技能包

`volcengine-app-ops` 只使用 `veops-cli` 的官方生产发布源（[安装指南](https://veops-cli.tos-cn-beijing.volces.com/public/install.md)）。安装时先读取 `https://veops-cli.tos-cn-beijing.volces.com/public/latest.json`，再读取其中 `manifest_url` 指向的版本化 manifest；CLI 版本、技能包名称、文件和能力均以该 manifest 与本机安装结果为准，不在 OPC 中固定最新版。

仓库不再内嵌 preview manifest 或旧技能副本。历史环境复现使用对应 Git commit/tag，不把旧二进制或旧技能与当前生产安装混用。

## 安装边界

- `../scripts/bootstrap_veops.py`：仅依赖 Python 标准库，支持 `darwin/linux` 与 `arm64/amd64`；校验 manifest 中的 SHA-256 后原子安装 CLI，并下载、校验、复制安装 manifest 中全部技能包。
- `bootstrap` 在一次执行中只解析一次生产 manifest，确保 CLI 与技能来自同一发布；默认全局安装技能，`--project` 改为当前项目安装。
- `install-cli` 只安装 CLI；`sync-skills` 只安装 manifest 技能。单独执行任一命令时仍通过生产 `latest.json` 解析 manifest。
- 生产 manifest 的 `skills` 数组是技能集合的唯一权威来源；仅在该字段缺失或为 `null` 时兼容旧顶层 `skill` 字段。包名由上游发行决定，不因本仓库的 `volcengine-` 命名规则而改写。
- 每个技能包必须含 `SKILL.md`；包名、相对路径、重复项、同源 HTTPS URL 与文件 SHA-256 全部通过后，才逐包执行 `npx -y skills add <package-dir> -g -y --copy`。项目级安装移除 `-g`。

CLI 安装不安装 ECS 的 O11yAgent、LogCollector 或 exporter；目标机组件按 [ECS 两阶段接入](ecs-observability.md)准备。

## 准备、安装与更新

以下命令中的 `SKILL_DIR` 指 `volcengine-app-ops` 所在目录，执行位置是 Agent 所在环境。

先执行只读检查；该命令通过本机 `veops-cli version` 和 `doctor` 检查 CLI、凭证、网络及已安装技能：

```bash
python3 "$SKILL_DIR/scripts/bootstrap_veops.py" check
```

### 完整生产安装

未安装 CLI、技能缺失/落后，或需要确保 CLI 与技能来自同一发布时执行：

```bash
python3 "$SKILL_DIR/scripts/bootstrap_veops.py" bootstrap
```

项目级安装技能时，从目标项目目录执行并追加 `--project`：

```bash
python3 "$SKILL_DIR/scripts/bootstrap_veops.py" bootstrap --project
```

完整安装依赖 `curl` 等官方指南列出的系统工具；本引导脚本自身下载依赖 Python 3，技能注册依赖 `npx`。任一技能文件下载或 SHA-256 校验失败时，不执行任何技能安装。

### 只补 CLI 或技能

仅安装生产 CLI：

```bash
python3 "$SKILL_DIR/scripts/bootstrap_veops.py" install-cli
```

仅重新同步生产 manifest 中全部技能：

```bash
python3 "$SKILL_DIR/scripts/bootstrap_veops.py" sync-skills
```

项目级技能同步追加 `--project`。不要从仓库内查找或复制静态 `manifest.json`；线上版本化 manifest 才是生产清单。

### 已安装生产版 CLI

每个 Agent 会话最多检查一次更新：

```bash
veops-cli update --check --json --ttl 6h
```

`update_available=false` 时不升级；确认需要升级且用户授权生产版本更新后执行：

```bash
veops-cli update --yes
veops-cli version
veops-cli doctor
```

`update --yes` 只有在二进制实际升级时才同步已经安装的技能包。二进制已是最新版但技能缺失/落后、manifest 新增技能，或项目级/非标准目录仍有旧技能时，重新执行 `sync-skills` 或官方安装指南第 2 节的完整技能安装；不要把二进制更新结果当作独立的技能修复证据。

## 登录与可用性验证

凭证存放在 `~/.volcengine/config.json`（与火山官方 `ve` CLI 共享），`~/.veops-cli/config.yaml` 仅保存 `read_only`、`save_cache_dir` 等业务偏好，禁止写入 AK/SK：

- **远程 / 无头环境首选（两阶段登录，无 PTY/stdin 依赖）**：先执行 `veops-cli login start -p default -r cn-beijing`，让用户在浏览器完成登录，再把页面显示的整段 base64 响应原样交给 `veops-cli login finish <session_id> --response '<base64-response>'`。不要解码、截断或改写响应。敏感环境下由用户在自己的终端执行 finish，避免短时 OAuth code 进入 Agent 日志。
- **本机桌面环境**：直接执行 `veops-cli login`。
- **已有静态 AK/SK**：通过进程环境变量 `VOLCENGINE_ACCESS_KEY`、`VOLCENGINE_SECRET_KEY`、`VOLCENGINE_REGION` 注入，不落盘进仓库或日志。

安装或登录后使用不依赖业务资源的命令体检：

```bash
veops-cli version
veops-cli schema --index
veops-cli doctor
```

确认 `doctor` 输出 `credentials=ok`、`network=ok`；`skill=warn` 时重新同步生产技能，并检查诊断报告中的项目级或非标准旧副本。体检结果不证明目标机组件健康或业务数据已接入。构造 `--input` 前运行 `veops-cli schema <product>`，按实际字段和操作构造请求。写操作（`--allow-write`）先记录具体请求、影响及有效授权；已有明确授权覆盖同一动作时沿用，新增目标或影响再确认。凭据和完整安装输出不进入报告。

## ECS 模式与能力边界

按 `prepare-collectors`、`configure-app`、`diagnose`、`recover` 路由，组件安装由目标机执行器完成，数据/配置查询在 Agent 环境完成。原生 APMPlus 输出保留，OPC 三层状态另记。

生产 manifest 当前可提供 `veops-cli`、`alertcenter`、`dashboard`、`devops-agent`、`integration-center`、`vmp` 等技能，但集合可随发布变化；每次以实际 manifest、本机 `doctor` 和 `veops-cli schema <product>` 重新发现，不根据版本说明猜测 operation 或字段。

APMPlus 服务、Span、日志和语义指标及 CM 指标可用于实例数据验收。TLS 有主题/规则/索引读回与查询，没有采集规则创建；VMP 没有 ECS 采集任务的查询和创建；配置 DevOps Agent 告警值守与 AS 扩容分别按 [ECS 告警规则与告警值守](alert-watch.md) 与 [ECS 弹性伸缩与扩容值守](as-scaling.md)执行。未封装动作使用已核实且已授权的产品工具或控制台，否则明确待人工配置或缺能力。规则与值守任务读回不代表告警触发、恢复或通知送达，AS 接口受理不代表扩容实例已业务就绪。
