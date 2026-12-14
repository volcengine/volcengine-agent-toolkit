# CP 主机准备与直连恢复

## 关键约束

- 使用 Terraform 创建的实际 ECS、网络和 TOS 配置；CP 配置在资源创建之后执行。
- 创建、配置和发布调用[已有 cp_release.py](cp-release-script.md)，以下步骤只说明参数含义；云助手负责主机准备，不使用 SSH 或浏览器。
- CP API 版本 `2023-05-01`，北京接入点见[服务地址](https://docs.volcengine.com/docs/6461/1802289)。每次调用携带 VE_CALLER_TYPE=ai_agent、实际 VE_CALLER_NAME、VE_SKILL_NAME=volcengine-app-deploy。
- 仅使用本任务新建对象的参数和 ID；缺参数或报错才查对应接口。
- 首发与日常发布走[流水线](cp-managed-pipeline.md)，TriggerManagedAppDeploy 仅用于恢复、回退。

## 1. 新建工作区

CreateWorkspace 使用本任务唯一 Name、Visibility=Specified、VisibleUsers，包含真实主账号与执行者，主账号 UserId=0；执行者按当前 STS 的 AccountId 和 User 身份的 IdentityId 填写。脚本在任何创建前核对工作区成员及应用管理员，不自动补成员，缺失即阻塞。保存 Result.Id。仅同一任务续跑使用该 ID，超时先查本任务原对象，不选取历史工作区。

## 2. 关联主机组

使用[主机组接口](cp-host-groups.md)创建带实例的 Ecs 组，限制到授权工作区和实例。云助手缺失时通过官方 CLI 安装。成功后直接使用组 ID 配置应用。

## 3. 配置托管应用

CreateManagedApp 沿实际完整请求填写：

- UserRoles.User.AccountId/UserId 使用 JSON 整数，不加引号。脚本兼容旧数字字符串并在调用前转成整数，拒绝布尔值、小数及非法 ID；工作区 VisibleUsers 同样处理。样例身份占位字符串须按 STS 返回替换，主账号 UserId=0 保留，User 身份的执行者 UserId 使用 IdentityId；两者均显式配置 UserType=User 和 Administrator。
- MetaInfo：DeployType=Host，非 Java AppStack=Other；管理员 RoleNames=Administrator。
- EnvConfig：DeployResourceType=Host、DeployResourceId 为主机组 ID、EcsIds 为授权组内实例。
- BasicConfig：DeployType=Binary，实际 Specification、VersionNumber、EnableVCI/UseCustomSpecification。
- AdvancedConfig：ExecUser、独立 BinaryDownloadPath、StartConfig.Type=CustomScript、StartConfig.CustomScript.Content、StopConfig.CustomScript.Content。秘密不写入 EnvVariables。
- ReleaseStrategy：主机使用 FullRelease 或 BatchRelease，不与流水线 RollingUpdate 混用。

TOS 来源由 CP 获取，不能用启停脚本自行下载代替：

```json
{
  "DeployType": "Binary",
  "BinaryPackageConfig": {
    "PackagePath": "",
    "StorageConfig": {
      "StorageType": "CustomTos",
      "CustomTosStorageConfig": {
        "Region": "<产物地域>",
        "Bucket": "<授权桶>",
        "Path": "<完整 tar.gz 对象 key>"
      }
    }
  }
}
```

流水线 Artifact 另按 Temp.yaml 继承，不填 TOS URI、不要求两个包相同。启动脚本使用 CP 下载的本地包，安全解包并切换服务；持久数据和上一可用版本保留，凭据通过实例身份获取。

CP 首发前按所选镜像完成实际运行时准备。业务启动脚本在 pip 安装前检查解释器主/次版本，缺失或不匹配立即失败；下面示例只适用于准备好的 Python 3.12，其他目标替换为实际版本与路径：

```bash
set -eu
PYTHON=/usr/bin/python3.12
EXPECTED_PYTHON=3.12
actual=$("$PYTHON" -c 'import sys; print("%d.%d" % sys.version_info[:2])')
if [ "$actual" != "$EXPECTED_PYTHON" ]; then
  echo "Python runtime does not match the prepared package" >&2
  exit 1
fi
```

随后 venv、`python -m pip` 与服务 ExecStart 使用同一解释器。CentOS 9/Python 3.9 不能安装 cp312 wheel；必须先准备兼容依赖或独立的目标解释器，不在发布失败后临时改系统 Python。资源未变化而包有修正时，调用原 terraform_apply.py --upload-only 上传，同步 CP 版本与 TOS 引用，不再次执行 apply。

## 4. 兼容首次停止

CP 可能先停止再安装，新服务不存在时应跳过停止。直接在实际业务脚本中判断，不增加模板或测试组件：

```bash
set -eu
load_state=$(systemctl show --property=LoadState --value "$SERVICE_NAME")
if [ "$load_state" != "not-found" ]; then
  systemctl stop "$SERVICE_NAME"
fi
```

查询或真实停止失败应非零退出，不使用 `|| true` 吞错。

启动脚本在 `systemctl restart "$SERVICE_NAME"` 后等待实际健康入口，使用有界重试：

```bash
curl --fail --silent --show-error --retry 5 --retry-connrefused \
  --retry-delay 2 --connect-timeout 2 --max-time 5 "$HEALTH_URL"
```

`HEALTH_URL` 指向本机实际端口和无秘密健康路径；暂时连接拒绝允许重试，耗尽重试仍失败。业务包的 PyMySQL 参数 SQL 字面 `%` 转义和 Linux wheel 离线供应按[开发规范](../../volcengine-app-prepare/references/engineering-standards.md#cp-binary-制品与启停脚本)落实在实际制品中，部署不重新编写另一套启动逻辑。

业务 `runtime.env` 与 CP `EnvVariables` 不定义 `OTEL_*`，也不覆盖 volcengine-app-ops 管理的观测环境文件/drop-in。实际 CP 启动脚本在首次业务启动前让 unit 先加载业务环境文件，再加载 volcengine-app-ops 已提供路径的独立观测 `EnvironmentFile`（已有 drop-in 可直接复用）；不重新生成观测文件或模板，也不能先启动业务再补加载。保留已有 0600 私有文件、重复变量防护及有效进程检查，不能以 `Environment=` 或文件名顺序覆盖业务文件中的重复值。发布时发现重复定义先修复配置归属；修改 unit/drop-in 后 `daemon-reload` 并重启，按[可观测规范](../../volcengine-app-prepare/references/observability-prepare.md#metrics-与-trace)安全核对最终进程环境和本轮应用 Span，CP 成功与 Trace 接通分别记录。

## 5. 创建并发布

由 cp_release.py 调用 CreateManagedApp 并保存 Result.Id，名称不能代替 AppId。创建会自动首发，不另调用 TriggerManagedAppDeploy；脚本等待 10 秒后配置流水线及 Webhook，确认入口可达后触发；明确发布失败允许重试一次，累计最多两次且每次触发前检查入口。发布成功后汇报结果并继续应用观测配置。

## 6. 修复或回退

失败只修正同一应用和对应步骤。恢复调用 TriggerManagedAppDeploy 时沿用完整 BasicConfig、AdvancedConfig、ReleaseStrategy，仅传 WorkspaceId/AppId 不足。对象按版本独立保存，包改变时同步版本及脚本参数。

返回 500 或超时先查原请求和对象，禁止盲目重建。只在错误需要时查询主机步骤、网络或应用来源；原始配置与日志先脱敏。

本次用户实测 CreateManagedApp 返回 InternalError 后，将 AccountId/UserId 从字符串改为整数即成功；服务端未说明根因，只记为已验证的参数修正。脚本保留 action/error_code/request_id/cli_exit_code，并将失败步骤写入私有 state.last_error；不输出原始 Message、请求体或完整 stderr。pending 仍保留，未知结果先查同一对象再恢复。

[工作区](https://docs.volcengine.com/docs/6461/1278084) · [ECS 主机组](https://docs.volcengine.com/docs/6461/1390279)
