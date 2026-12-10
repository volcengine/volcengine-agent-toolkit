# tosutil 参考指南

本文件承接 `volcengine-tosutil` Skill 的低频参考资料，包括独立二进制下载安装、本地脚本封装入口（`scripts/main.py`）、交互式配置与匿名访问、细分操作规则、典型交互模板与地域访问域名表。安全红线与无状态凭据规范以 [SKILL.md](../SKILL.md) 为准。

## 下载与安装（仅在未安装 `ve` CLI 时需要）

已安装 `ve` CLI 时，直接调用 `ve tosutil ...` 即可自动托管二进制，无需手动下载或配置 `PATH`。如需独立安装 `tosutil`（支持 Windows、Linux 和 macOS），请根据操作系统与架构选择对应包并校验官方 `sha256`：

Linux amd64：

```bash
wget https://m645b3e1bb36e-mrap.mrap.accesspoint.tos-global.volces.com/linux/amd64/tosutil
chmod a+x tosutil
sudo mv tosutil /usr/local/bin
```

macOS Intel（amd64）：

```bash
wget https://m645b3e1bb36e-mrap.mrap.accesspoint.tos-global.volces.com/darwin/amd64/tosutil
chmod a+x tosutil
sudo mv tosutil /usr/local/bin
```

macOS Apple Silicon（arm64）：

```bash
wget https://m645b3e1bb36e-mrap.mrap.accesspoint.tos-global.volces.com/darwin/arm64/tosutil
chmod a+x tosutil
sudo mv tosutil /usr/local/bin
```

Windows 64bit：

```bash
wget https://m645b3e1bb36e-mrap.mrap.accesspoint.tos-global.volces.com/windows/tosutil -O tosutil.exe
```

### 安装注意事项与校验

- macOS 首次执行如被系统安全策略拦截，需在系统安全设置中放行。
- Linux / macOS 下载后需执行 `chmod a+x tosutil`；建议放入 `/usr/local/bin` 等 `PATH` 目录，否则请使用绝对路径调用（在 `scripts/main.py` 中通过 `--tosutil-binary <absolute-path>` 指定）。
- 安装后仅用 `version` 与 `ls` 验证可执行性与连通性，不运行无参 `config` 或读取 `~/.tosutilconfig`：

```bash
# 已加入 PATH
tosutil version
tosutil ls

# 未加入 PATH
/absolute/path/to/tosutil version
/absolute/path/to/tosutil ls
```

## 交互式配置与匿名访问

- **用户本机持久化配置**：由用户在自己的终端执行交互式初始化，不建议 Agent 代为写入 `~/.tosutilconfig` 或将临时 STS 落盘：

```bash
ve tosutil config -interactive
```

- **自定义配置文件**：通过 `-conf=<path>` 指向已有配置文件（`-conf` 不负责自动创建新文件）。
- **匿名访问**（仅适用于公开读或公共写场景，单次命令置空凭据参数）：

```bash
ve tosutil ls tos://public-bucket -i= -k= -t= -e=tos-cn-beijing.volces.com -re=cn-beijing
```

## 本地脚本封装入口（`scripts/main.py`）

本 Skill 附带 `scripts/main.py` 本地 CLI 封装层，返回统一 JSON 协议（`ok/code/message/data/ts`），包含 `preview.shell`（脱敏后的可复现命令）、执行摘要及失败时的 `advice.code` 与 `next_actions`。默认只生成命令预览，不执行。

### 常用调用示例（路径相对 Skill 根目录）

预检查（含 `version` / 连通性预览）：

```bash
python3 scripts/main.py ls --preflight
python3 scripts/main.py ls --tosutil-binary /absolute/path/to/tosutil --preflight
```

命令预览（不执行）：

```bash
python3 scripts/main.py ls --cloud-url tos://bucketname
```

执行并返回结构化结果：

```bash
python3 scripts/main.py ls --cloud-url tos://bucketname --preflight --run
```

高风险删除（必须显式确认 `--yes`）：

```bash
python3 scripts/main.py rm --cloud-url tos://bucketname/prefix/ --recursive --run --yes
```

兼容旧入口（legacy）：

```bash
python3 scripts/main.py --command ls --cloud-url tos://bucketname
```

### 目录结构与核心模块

```text
volcengine-tosutil/
├── SKILL.md
├── references/
│   ├── doc-survey.md
│   └── reference-guide.md
└── scripts/
    ├── main.py
    ├── models.py
    ├── result_handler.py
    └── tosutil_service.py
```

- `CommonOptions` / `CredentialMode`：封装宿主配置、STS、匿名模式和公共参数
- `TosResource`：封装本地路径与 `tos://` 资源的解析结果
- `CommandSpec`：封装命令名、参数列表、风险级别、是否破坏性操作
- `TosutilRunner`：统一执行 `tosutil` 命令并收集退出码、标准输出、标准错误
- `result_handler`：统一负责结果解析、错误映射与结构化输出字段整理
- `tosutil_service`：统一负责命令构建、预检查、执行、脱敏和公共校验逻辑

## 细分操作规则

### 参数归一化清单

- 资源地址：本地路径、`tos://bucket`、`tos://bucket/prefix`
- 公共参数：`-e`、`-re`、`-conf`、`-bt=fns|hns`（无本地配置且使用会话 STS 时追加无状态 `-i`/`-k`/`-t`）
- 批量与分片控制：`-j`（批量任务并发）、`-p`（分片并发）、`-threshold`（分片阈值）、`-ps`（分片大小）、`-o`（结果输出目录）

### 传输、统计与元数据规则

- `cp`：根据源和目标路径自动判断本地上传、下载或云上复制；目录或前缀加 `-r`；大文件与批量任务先保守设置 `-j` 与分片参数，再逐步调优。
- `du`：百万级对象不要默认全桶递归扫描，优先按目录前缀加 `-d` 拆分；开启版本控制的桶可按需配合 `-v` 并缩小前缀范围。
- `setmeta`：支持单对象和批量前缀模式；批量模式必须明确 `-r`，并限制最大并发 `-j`。
- 命令覆盖边界：优先覆盖 `ls`、`mb`、`cp`、`rm`、`du`、`setmeta`、`stat`、`presign`、`help`、`version`；`share`、`set-acl`、`mount`、`probe`、`netdig`、`curl` 等高级命令须先执行 `help` 确认参数。

## 典型交互流程

### 上传文件或目录

1. 确认本地路径、目标桶与目标对象前缀。
2. 判断是否为目录（决定是否加 `-r`）及是否需要设置分片/并发参数。
3. 校验连通性（`ve tosutil ls`，不读取 `~/.tosutilconfig`）。
4. 生成 `cp` 命令并说明成功判据与失败排查点。

### 删除目录或前缀

1. 确认精确目标前缀，先用 `ls` 验证影响范围。
2. 输出受影响对象范围说明，再生成 `rm -r`。
3. 仅在用户明确确认强制非交互删除后再附带 `-f`。

### 排查无法访问

1. 检查 `ve tosutil version` 确认二进制可用。
2. 执行 `ve tosutil ls`（宿主未配置时使用无状态 STS 参数，不运行无参 `config` 也不读取 `~/.tosutilconfig`）。
3. 按 `403`、连接失败、参数错误三类输出信号定位根因。

## 测试边界建议

- 使用文档示例验证命令构造，用示例输出做解析器快照校验。
- 覆盖 `403`、网络失败、空配置、匿名访问、递归删除的单元测试。
- 分别覆盖 `cp` 上传/下载/云上复制三种方向，以及 `rm`、`setmeta`、`du` 的批量参数边界。

## 附录：地域及访问域名

- 地域（Region）：TOS 数据中心所在物理位置。
- 访问域名（Endpoint）：初始化与调用 `tosutil` 必须使用 TOS 协议域名（优先内网，不可用时使用外网），不要使用 S3 协议域名。

| Region 中文名称 | Region ID | TOS Endpoint（内网 / 外网） | S3 Endpoint（内网 / 外网，仅供对比勿用于 tosutil） |
| --- | --- | --- | --- |
| 华北2（北京） | `cn-beijing` | 内网：`tos-cn-beijing.ivolces.com`<br>外网：`tos-cn-beijing.volces.com` | 内网：`tos-s3-cn-beijing.ivolces.com`<br>外网：`tos-s3-cn-beijing.volces.com` |
| 华南1（广州） | `cn-guangzhou` | 内网：`tos-cn-guangzhou.ivolces.com`<br>外网：`tos-cn-guangzhou.volces.com` | 内网：`tos-s3-cn-guangzhou.ivolces.com`<br>外网：`tos-s3-cn-guangzhou.volces.com` |
| 华东2（上海） | `cn-shanghai` | 内网：`tos-cn-shanghai.ivolces.com`<br>外网：`tos-cn-shanghai.volces.com` | 内网：`tos-s3-cn-shanghai.ivolces.com`<br>外网：`tos-s3-cn-shanghai.volces.com` |
| 中国香港 | `cn-hongkong` | 内网：`tos-cn-hongkong.ivolces.com`<br>外网：`tos-cn-hongkong.volces.com` | 内网：`tos-s3-cn-hongkong.ivolces.com`<br>外网：`tos-s3-cn-hongkong.volces.com` |
| 亚太东南（柔佛） | `ap-southeast-1` | 内网：`tos-ap-southeast-1.ivolces.com`<br>外网：`tos-ap-southeast-1.volces.com` | 内网：`tos-s3-ap-southeast-1.ivolces.com`<br>外网：`tos-s3-ap-southeast-1.volces.com` |
| 亚太东南（雅加达） | `ap-southeast-3` | 内网：`tos-ap-southeast-3.ivolces.com`<br>外网：`tos-ap-southeast-3.volces.com` | 内网：`tos-s3-ap-southeast-3.ivolces.com`<br>外网：`tos-s3-ap-southeast-3.volces.com` |
