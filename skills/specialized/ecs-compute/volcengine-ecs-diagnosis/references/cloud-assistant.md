# 云助手取证执行

## Table of Contents

- [1. 检查通道和授权](#1-检查通道和授权)
- [2. 组装一小段诊断命令](#2-组装一小段诊断命令)
- [3. 提交一次并保留响应](#3-提交一次并保留响应)
- [4. 轮询逐实例结果](#4-轮询逐实例结果)
- [5. 解码并验收](#5-解码并验收)

仅在需要 Guest 证据时加载。以下命令包含通道检查、编码、提交与结果验收；
使用本地 Python 3 标准库，无需安装 SDK 或在 Guest 安装 Python。
本页只适用于诊断阶段，远程任务仅运行有界只读取证。用户明确要求实施重启、改配置、
修复或清理时，结束当前诊断并按主入口交接；后续操作能力可按自身授权继续使用云助手，
但不再使用本页组装或约束变更命令。

无特殊说明健康检查固定查询云助手状态；该只读查询契约已写在
[证据入口](evidence.md#关联资源控制面状态)，不需要因此加载本页。
只有决定执行 Guest 命令时才加载本页。无特殊说明健康检查不因追求“完整”自动提交
Guest 任务；若已进入某个专项，则按该专项对 Guest 证据的需要决定。
当专项判断需要实例内证据时，助手 `Running` 应默认触发一次最小有界只读探测；
不能因为控制面指标已有结果就把 Guest 证据降为可选项。助手 Running 只说明通道可用，
不能单独证明业务健康，但它是取得所需 Guest 证据的优先路径。
若专项不需要 Guest 证据、用户明确只要求控制面，或已有公开证据足够且不存在
Guest 证据缺口，才不提交 RunCommand。

## 1. 检查通道和授权

- 按[调用约定](evidence.md)设置函数，执行
  `diag_ve ecs DescribeCloudAssistantStatus --InstanceIds.1 "$diag_instance" --PageNumber 1 --PageSize 100`。
  将完整响应保存为 `cloud-assistant.json`，读取 `Result.Instances[]` 中匹配目标的
  `InstanceId/Status/LastHeartbeatTime`；
  按 `Result.TotalCount/PageNumber/PageSize` 分页。助手状态与 ECS 实例状态不同。
- 助手 Running 才进入执行准备；Lost、Error、ReadyReboot、InstallFailed 等记录为通道问题。
  Updating/Initializing 可在本次预算内有限查询；不自动安装、升级或重启。
- 确认 OS 与 Type 匹配；Linux 用 Shell，Windows 用 PowerShell，不向 Windows 发送 bash。
- 对负载、内存、IO、启动、登录或其他必须取得 Guest 证据的诊断，
  云助手是优先实例内取证通道；不要求用户额外使用“实例内诊断”措辞。
  已明确的诊断目标可作为该次最小只读 Guest 诊断范围的请求依据。
  执行前仍说明目标、拟读项目、最大时间及会产生远程任务，不重复泛化询问。
  只有本节前述的不需要 Guest 证据、控制面明确范围或证据已足够等条件成立时，
  才不提交 RunCommand；不能仅以“助手 Running 不是健康证明”为理由跳过取证。
  同一目标和脚本范围内只集中确认一次；后续轮询原 InvocationId 不重复请求 Guest 执行授权。

## 2. 组装一小段诊断命令

先按[秘密处理](verification-contract.md#秘密处理)检查读取路径与输出字段。
配置、应用日志和进程完整参数可能含口令；在 Guest 内提取白名单摘要，
不回显完整 `.env`、进程环境或可逆编码秘密。无法可靠过滤就保留证据缺口。

只选当前假设需要的命令，先本地查看脚本文本。Shell 首行为 `#!/bin/bash`；
本流程不使用 Python 类型远程任务。

负载问题的脚本由 LLM 根据问题和当前假设裁剪，以下是可选证据而不是固定清单：

- CPU：`date -u`、`uptime`、`getconf _NPROCESSORS_ONLN`、
  `vmstat 1 5`、按 CPU 排序的前 20 个进程；
- 内存：`free -m`、`vmstat 1 5`、按内存排序的前 20 个进程；
- CPU/内存原因定位时，可选择进程摘要，包含 PID、PPID、命令或进程身份、
  启动时间、CPU 和内存占用；现有字段不足以定位当前问题所需的资源来源时，
  再取得一项受限、脱敏且有长度限制的身份摘要；
- 通用负载摘要：可追加 `df -h`，用于区分磁盘空间问题，但不以磁盘使用率
  代替 IO 延迟或文件系统健康；
- IO：在已有 IO 线索时追加 `iostat -xz 1 5`（命令不存在则记录缺口），
  不为了补证安装工具或执行压力测试。

不读取进程环境、完整日志或凭证；如确有必要读取命令身份，只允许读取经过长度
限制和脱敏的摘要。每项输出和退出码单独记录。
审核管道、重定向、命令替换和复合语句的实际效果；不得夹带安装、停服务、
修改防火墙、删除、格式化或其他变更。首轮尽量保留当前假设需要的完整上下文，
例如用 `ss` 查看监听、保留相关防火墙链和规则顺序，避免截掉关键关联后反复补查。

- 默认一次性作业 `RepeatMode=Once`，不要创建周期或定时任务。
- 显式 `InvocationName`：不超过 64 字符，中文/字母/数字/下划线/连字符，
  不能以数字或连字符开头，例如 `ecs-diag-load`。名字可重复，不是幂等键。
- 显式 `ContentEncoding=Base64`，用 Python 标准库对 UTF-8 脚本编码一次，避免多行或重复编码。
  当前帮助也支持 PlainText；本流程统一 Base64 以减少传参歧义。
- 默认 `Timeout=60` 秒。当前帮助范围 30–86400；旧上游参考记录最低 60，
  不使用旧错误记录推断所有版本，也不为诊断任务拉长到数小时。
- 命令内容与参数有 16KB 限制；本 Skill 保守将编码后无自定义参数的载荷控制在 16KB 内，
  更大时拆成有界探测，不靠截断脚本绕过限制。
- 记录每项命令的退出状态；采样限制次数，日志限制时间/条数，输出过大时定向缩小范围。
  不用 `|| true` 或最后一条 echo 把失败包装成整体成功。
- 用户名、端口、服务名、路径等先校验类型和取值，使用参数数组或正确引用，
  不把用户输入/日志拼接成可执行 shell。不要采集完整进程参数或环境。

Shell 示例仅用于说明逐项状态记录，可按负载场景选取；不要不分症状地全量执行：

复合 Shell 语句（例如 `for ... do ... done`、管道组合或重定向）不能直接作为
`run_probe` 的未引用参数传入；应放入独立脚本块，或通过正确引用的 `sh -c`/`bash -c`
执行，并在提交前做一次本地 Shell 语法检查（如 `bash -n`）。脚本语法错误时应修正后
再提交，不能把一次失败的云助手任务当作有效取证结果。

```bash
#!/bin/bash
run_probe() {
  printf 'probe=%s\n' "$1"
  shift
  "$@"
  probe_rc=$?
  printf 'probe_exit=%s\n' "$probe_rc"
  return 0
}
run_probe clock date -u
run_probe load uptime
run_probe memory free -m
run_probe sample vmstat 1 5
```

这里允许各项失败后继续收集，整体退出码不能代替 `probe_exit`。
工具缺失会留下非零项；Windows 采用对应的分项 try/catch 和状态输出，
PowerShell 非终止错误也需捕获，不仅依赖进程退出码。

## 3. 提交一次并保留响应

将审核过的 Linux 脚本保存在本次产物目录的 `probe.sh`，本地编码一次。
跨 Shell 时每次都在命令中直接传入已核实的绝对 `diag_dir`，不要通过
`/tmp/*dir*.txt`、`/tmp/current_diag_dir.txt` 等临时标记文件、环境变量残留或当前工作目录
恢复目录。不要为此探测宿主配置目录、
IDE 配置文件或其他无关路径：

```python
import base64
from pathlib import Path

import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: encode.py DIAG_DIR")
diag_dir = Path(sys.argv[1])
if not diag_dir.is_absolute():
    raise ValueError("absolute diagnostic directory required")
diag_dir = diag_dir.resolve()
script_path = diag_dir / "probe.sh"
command_path = diag_dir / "command.b64"
if not diag_dir.is_dir():
    raise ValueError("diagnostic directory required")
if not script_path.is_file():
    raise ValueError("probe.sh required inside diagnostic directory")
raw = script_path.read_bytes()
raw.decode("utf-8")
if not raw.startswith(b"#!/bin/bash\n"):
    raise ValueError("Shell shebang required")
encoded = base64.b64encode(raw)
if base64.b64decode(encoded, validate=True) != raw:
    raise ValueError("Base64 round-trip mismatch")
if len(encoded) > 16384:
    raise ValueError("Split into smaller bounded probes")
command_path.write_bytes(encoded)
```

后续 Shell、Python 解码和结果摘要均显式传入同一个绝对 `diag_dir`；不能用
`cat /tmp/...`、`pwd` 或 `Path.cwd()` 猜测产物目录，也不能写入目录标记文件。
脚本生成或编码失败时先在本地修正并重新校验，不提交半成品。

Windows 对 UTF-8 `probe.ps1` 同样编码，省去 bash shebang 检查，提交 Type 改为 PowerShell；
不得直接复用 Linux 脚本。`diag_caller_env/diag_skill` 按[调用约定](evidence.md#调用约定)初始化，
`diag_name` 为本次生成、符合上文约束的任务名。提交时间、目标和脚本摘要先留存。
提交前按调用约定完成本次按需 Safety Policy 判定；只有用户指定 profile 时才复用
同一个 `--profile`。

```bash
diag_ve ecs RunCommand --InstanceIds.1 "${diag_instance:?}" \
  --InvocationName "$diag_name" --Type Shell --RepeatMode Once \
  --ContentEncoding Base64 --CommandContent "$(cat "$diag_dir/command.b64")" \
  --Timeout 60
```

提交前一次性核对必需参数：`InvocationName`、`Type`、`RepeatMode`、
`ContentEncoding`、`CommandContent`、`Timeout` 和目标实例。参数仍不确定时先定向
读取 `ve ecs RunCommand --help --detail` 的完整内容，核对后复用，
帮助按管理命令直接调用，不经过追加 API 参数的 wrapper，不猜字段或反复查帮助。
明确返回参数契约错误时只修正并重试一次；`InvalidBase64Content.Malformed` 时先
重新校验脚本、编码往返与传入内容，确保传的是 Base64 文本而非文件路径，再修正一次。
本地校验失败不提交，第二次仍失败则记录缺口；受理未知按下文查原任务，不套用纠错重发。

先检查进程退出码和 `ResponseMetadata.Error`，再读取 `Result.InvocationId`，
保存任务 ID、RequestId、目标、提交时间、命令摘要和完整响应到本次产物目录。
命令提交超时但未拿到 ID 时，用
`diag_ve ecs DescribeInvocations --InvocationName "$diag_name" --PageNumber 1 --PageSize 100`
读取 `Result.Invocations[]` 的 `InvocationId/InvocationName/StartTime/EndTime`。
名称过滤是模糊搜索，名字也可重复；分页后按准确名字、提交时间筛候选，
再用下一节的结果查询核对目标实例。无法唯一确认受理记录时报告未知，不重发。

优先逐实例提交；批量执行前按 OS、助手可用性和授权分组。
RunCommand 最多 200 个 ID、助手状态查询最多 100 个 ID（本次帮助依据）；
任意不满足条件的目标可能导致提交失败，不自动扩大目标或丢弃失败实例。

## 4. 轮询逐实例结果

```bash
diag_ve ecs DescribeInvocationResults \
  --InvocationId "$diag_invocation" --InstanceId "$diag_instance" \
  --PageNumber 1 --PageSize 100
```

- 首次结果查询后先保存完整响应，检查 CLI 退出码和 API 错误，再用下方脚本读取
  `InvocationResultStatus`，不要用 grep、拼接摘要或缺省值判断是否继续。
  只有明确 `Pending/Running` 才间隔 5 秒查询原任务；默认等待上限 120 秒，
  按单调时钟计算，每个 CLI 进程也设超时。到期报告未完成，不直接重发。
- `Success/Failed/Timeout` 为当前已知终态；目标终态结果取得且分页完成后立即停止。
  缺字段、`None`、未知状态或解析失败不是待执行状态：立即暂停自动轮询，
  检查已保存响应的结构、目标和分页，定向修正本地解析后复用同一响应；
  仍无法确认则记录缺口，不重复查询直到耗尽预算。
  目标缺失或分页未读全时，按当前分页契约补取必要页面，不把空返回当作 Pending。
  `DescribeInvocationInstances` 只辅助查执行状态，
  不能替代包含输出和退出码的 `DescribeInvocationResults`。
- 在 `Result.InvocationResults` 中按目标实例匹配，不盲取 `[0]`。
  分页读全再说“全部完成”；根据当前响应总数/分页契约终止，
  空页、重复页、下一页失败、目标缺失均说明覆盖缺口。
- `Success` 且 `ExitCode=0` 只证明脚本进程成功；还需读取输出中的每项探测状态。
  Failed/Timeout 也保留可读的部分输出，不把缺失项补成正常。

## 5. 解码并验收

首次查询和后续轮询统一使用[结果验收脚本](../scripts/inspect_invocation_result.py)。
`diag_skill_dir` 是本次实际加载的 Skill 绝对目录，按
[证据记录](evidence.md#证据记录)取得；`diag_dir/diag_instance` 复用已确认的值：

```bash
: "${diag_skill_dir:?}" "${diag_dir:?}" "${diag_instance:?}"
python3 "$diag_skill_dir/scripts/inspect_invocation_result.py" \
  --diag-dir "$diag_dir" --instance-id "$diag_instance"
```

脚本读取 `invocation-results.json`；多页分别保存后用 `--responses` 显式传入全部页面的
绝对路径。调用方只在退出码为 0 且 JSON `action=continue` 时继续轮询；
`action=complete` 停止，非零退出码或 `action=inspect_saved_response` 转本地核查。
不要把非零退出码当作继续条件。完整响应保留原任务 ID、目标、时间和错误字段供核对。

已核对结果字段为 `InvocationResultStatus/ExitCode/Output/StartTime/EndTime/ErrorCode/ErrorMessage`，
该 API 的 Output 为 Base64，最大 16KB；接近上限或结尾不完整时检查截断。
宿主展示截断时先解析已保存的完整响应，不重发任务；服务端 Output 达到上限时，
重复查询不保证补齐。只有缺失内容影响当前结论时，才按原授权边界缩小范围追加
一次有界探测；否则报告缺口，不把截断、空输出或工具缺失解释为正常。
将成功取得的响应保存为 `invocation-results.json`；上述脚本在终态时同时严格解码
Output，写入本次 `diag_dir/probe-output.log`，无需临时重写解码代码或再查原任务。
Failed/Timeout 保留可读的部分输出；`output_available=false` 或空输出保留为缺口。
解码失败只影响输出验收，不把已取得的终态改为 Pending；先核查本地响应，
不重新提交任务，也不把旧解码文件当作本次成功产物。
多页逐页保存后再匹配，不能覆盖遗漏，不将解码产物写入当前工作目录。

核对输出的目标关联、时间、分项退出码、采样范围和截断迹象后，才能用于诊断。
远程采样来自哪台实例以提交目标和结果关联为依据，不能仅凭脚本打印的字符串判断。
一个实例成功不能替其他实例背书；输出为空也不能解释为“没有异常”。

诊断结束保留远程任务与日志，报告未完成任务和本地证据路径。
用户要求清理或修复时结束本流程并交对应操作能力处理，复用已有证据，不重新执行无关诊断。
真实命令输出先脱敏再进入共享报告。
