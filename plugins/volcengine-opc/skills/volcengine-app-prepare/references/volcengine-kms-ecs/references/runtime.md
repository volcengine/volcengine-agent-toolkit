# ECS 元数据与 KMS 读取

## 元数据协议

### 地址来源与适用范围

地址以目标产品的官方文档和所用 SDK 版本为依据。[火山引擎 ECS《查看实例元数据》](https://docs.volcengine.com/docs/6396/113780)将 `100.96.0.96` 描述为预先设定的固定地址；[官方 Python SDK ECS provider](https://github.com/volcengine/volcengine-python-sdk/blob/master/volcenginesdkcore/auth/providers/ecs_role_provider.py) 在已核对的 5.0.61 版本中定义 `_IMDS_ENDPOINT = "http://100.96.0.96"`，并采用下表的 Token 与角色路径。这里区分地址和路径：普通元数据手册展示 `/latest/`，provider 获取用户角色凭证使用 `/volcstack/latest/iam/security_credentials/`。

这个固定地址适用于上述火山引擎 ECS 文档和 SDK 契约，不是所有云平台、托管运行环境或未来版本的通用常量。当前来源没有给出按地域、实例网卡或默认网关推导地址的规则；不要自行替换成网关、其他云的元数据 IP 或扫描候选地址。接入时记录官方来源、SDK 版本和实例内实测结果；特殊环境或后续版本如另有官方地址，以其产品说明为准，并先核对 provider 是否支持。5.0.61 的 `EcsRoleCredentialProvider` 没有 endpoint 构造参数，不能声称环境变量可覆盖它。

在目标 ECS 内使用已经核对的元数据地址，不接受来自业务请求的 URL，不跟随重定向，不经过代理。官方 Python SDK 5.0.61 的 ECS provider 使用以下协议：

| 用途 | 方法与地址 |
|---|---|
| 获取元数据 Token | `PUT http://100.96.0.96/latest/api/token`，请求头 `X-volc-ecs-metadata-token-ttl-seconds` |
| 获取用户角色列表 | `GET http://100.96.0.96/volcstack/latest/iam/security_credentials?type=user&format=json` |
| 获取指定角色临时凭证 | `GET http://100.96.0.96/volcstack/latest/iam/security_credentials/<ROLE_NAME>` |

后两个请求均携带 `X-volc-ecs-metadata-token`。官方元数据手册同时列出 `/latest/iam/security_credentials` 元数据项；此处采用已核对的 SDK 路径，不能照搬其他云的 `/latest/meta-data/`。Token TTL 范围为 1～21600 秒，绑定到申请它的实例。

以下片段仅供实例内人工核对角色与临时凭证结构，关闭 shell tracing。Token 通过标准输入传给 curl，响应只输出字段名和有效期，不展示秘密值：

```bash
set +x
IMDS_TOKEN=$(curl --fail --silent --show-error --noproxy '*' \
  --connect-timeout 2 --max-time 5 --request PUT \
  --header 'X-volc-ecs-metadata-token-ttl-seconds: 300' \
  http://100.96.0.96/latest/api/token) || exit 1
test -n "$IMDS_TOKEN" || exit 1

printf 'X-volc-ecs-metadata-token: %s\n' "$IMDS_TOKEN" |
  curl --fail --silent --show-error --noproxy '*' \
    --connect-timeout 2 --max-time 5 --header @- \
    'http://100.96.0.96/volcstack/latest/iam/security_credentials?type=user&format=json'

# Set the exact role name confirmed above.
ECS_ROLE_NAME='your-ecs-role-name'
printf 'X-volc-ecs-metadata-token: %s\n' "$IMDS_TOKEN" |
  curl --fail --silent --show-error --noproxy '*' \
    --connect-timeout 2 --max-time 5 --header @- \
    "http://100.96.0.96/volcstack/latest/iam/security_credentials/$ECS_ROLE_NAME" |
  python3 -c 'import json, sys; d=json.load(sys.stdin); fields=("AccessKeyId","SecretAccessKey","SessionToken","ExpiredTime"); ok=all(isinstance(d.get(k),str) and d[k] for k in fields); print(json.dumps({"credentials_complete":bool(ok),"fields":sorted(d.keys()),"expired_time":d.get("ExpiredTime")},ensure_ascii=False)); sys.exit(0 if ok else 1)'
unset IMDS_TOKEN
```

当前 provider 读取 `AccessKeyId`、`SecretAccessKey`、`SessionToken`、**`ExpiredTime`**，不是示例中常见的 `Expiration`。有效期缺失或格式异常时停止接入并核对平台/SDK 契约，不能认定可自动续期。元数据 Token 和 STS 凭证是两种不同凭据，其有效期分别管理。

## 合入现有 Python 后端

在应用构建环境安装并锁定 `volcenginesdk-kms==5.0.61` 与 `volcenginesdk-core==5.0.61`；这组版本已核对 provider 签名及 KMS 请求字段。其他语言使用相应官方 SDK 的 ECS 实例角色 provider。

将以下片段合入现有后端；只配置非秘密引用 `APP_KMS_REGION`、`APP_KMS_SECRET_NAME`、`APP_ECS_ROLE_NAME`：

```python
import os
from volcenginesdkcore import ApiClient, Configuration
from volcenginesdkcore.auth.providers.ecs_role_provider import EcsRoleCredentialProvider
from volcenginesdkkms import GetSecretValueRequest, KMSApi

config = Configuration()
config.region = os.environ["APP_KMS_REGION"]
config.scheme = "https"
config.host = None
config.ak = config.sk = config.session_token = None
config.debug = False
config.verify_ssl = True
config.credential_provider = EcsRoleCredentialProvider(
    role_name=os.environ["APP_ECS_ROLE_NAME"],
    connect_timeout=1,
    read_timeout=1,
    max_retries=3,
    retry_interval=1,
    expired_buffer_seconds=300,
)
kms = KMSApi(ApiClient(config))
secret = kms.get_secret_value(
    GetSecretValueRequest(secret_name=os.environ["APP_KMS_SECRET_NAME"]),
    _request_timeout=(5, 10),
)
secret_value = secret.secret_value
# Use secret_value only for authentication in the existing backend.
```

显式 provider 并清空 AK/SK 配置，避免默认凭据链先使用环境变量或 CLI Profile 中的长期密钥。不要通过 per-request 配置重新覆盖为静态身份。如果 `VOLCENGINE_ECS_METADATA_DISABLED=true`，provider 会拒绝初始化，需先确认运行配置。

复用 provider 和 KMS client。SDK 在请求时检查 STS 有效期，默认提前 300 秒刷新，刷新时重新申请元数据 Token；不要只获取一次临时 AK/SK 后长期调用 `set_ak`/`set_sk`。角色被解绑或替换后，旧临时凭证可能在失效前仍被缓存，核对重新获取及新旧业务权限。

`SecretValue` 是字符串，按凭据实际格式解析：通用凭据可为原始字符串或 JSON；本插件方舟托管流程保存包含 `api_key` 的 JSON，读取时使用 `json.loads(secret_value)["api_key"]`。IAM 凭据的内容是被托管的业务 AK/SK，与元数据提供的调用 KMS 身份不同。不要直接打印 `secret_value`、`secret` 或将其加入模型消息。

STS 自动续期不等于 KMS 凭据自动刷新。应用按业务轮换要求设置内存缓存、刷新间隔和认证失败后的重新读取；刷新失败时不得无限使用失效值或回退到长期 AccessKey。SDK 异常处理只记录经筛选的错误码和请求 ID，不输出完整异常正文。

## 验证与排障

1. 从控制台/API 核对目标实例的实际角色与账号；在实例内核对角色列表、元数据 Token 和临时凭证结构，确认有效期有效。
2. 从元数据直连、KMS DNS/HTTPS 连通、KMS 地域与凭据引用开始排查。此路径由元数据服务提供 STS 三元组，应用不需要另持长期 Key 调用 `AssumeRole`。
3. KMS 拒绝访问时检查角色所有附加策略、准确凭据 TRN、项目授权范围和服务开通；凭据不可读时另核对版本及加密主密钥状态。
4. 在现有业务验证读取、内容解析、实际认证与日志脱敏；覆盖凭证刷新、元数据不可达和 KMS 失败。仅用已授权的合成测试凭据验证越权拒绝，要求明确 `AccessDenied`，不能用网络失败代替。

交接引用、SDK 版本、读取/续期结果及未验证项。离线核对只能证明示例接口与适配逻辑，不能证明目标 ECS 已绑定或真实 KMS 读取成功。

## 真实 ECS 验证经验

2026-12-03 在 `cn-beijing` 的 Linux ECS 内验证了上述固定地址及加固协议：Token 获取成功，`type=user` 查询返回绑定的应用角色，凭证包含 `AccessKeyId`、`SecretAccessKey`、`SessionToken` 和有效的 `ExpiredTime`。STS `GetCallerIdentity` 返回 `Role` 身份，assumed-role 引用同时关联目标角色与实例。精确授权单个凭据的 `kms:GetSecretValue` 后，读取既有通用凭据成功；重新获取元数据临时凭证后再次读取成功，秘密值没有输出。

此次真实 KMS 调用使用按官方 SDK 签名规则构造的 HTTPS OpenAPI 请求。实例内 SDK 安装在外部依赖下载阶段遇到 `URLError`，所以这次不证明 Python SDK 自动续期或自然到期轮换已经实测；本地合成验证与真实 API 读取的证据范围分别记录。发布前应在构建环境准备依赖，避免依赖生产实例临时访问外部下载站点。

验证后解绑临时应用角色、移除附加策略并删除临时角色与策略，核对实例恢复原有系统角色绑定。该次结果仅覆盖实际测试的 ECS 环境，其他地域或特殊运行环境仍应核对官方来源和实例内访问结果。

[官方 Python SDK 凭据指南](https://github.com/volcengine/volcengine-python-sdk/blob/master/docs/1-Credentials.md) · [ECS provider 实现](https://github.com/volcengine/volcengine-python-sdk/blob/master/volcenginesdkcore/auth/providers/ecs_role_provider.py) · [KMS GetSecretValue](https://docs.volcengine.com/docs/6476/1355653)
