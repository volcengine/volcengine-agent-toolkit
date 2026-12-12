# 现有应用通过 VKE IRSA 读取 KMS

## 集群与 IAM

复用现有 VKE 集群，查询 IRSA 状态和真实 `Issuer`、`Audience`、`OidcTrn`。已有集群开启 IRSA 需取得对应授权并安排变更窗口：开启后无法关闭，API Server 会短暂重启。以目标集群当前官方说明为准。

从目标 KMS 凭据元数据取得准确 TRN。按下面模板替换非秘密引用，使用现有 IAM CLI 或基础设施流程创建、核对角色与策略。`<OIDC_TRN>`、`<ISSUER>` 来自目标集群；`<AUDIENCE>` 与投射 Token 的 audience 一致，VKE IRSA 使用 `sts.volcengine.com`。

角色信任策略：

```json
{
  "Statement": [{
    "Effect": "Allow",
    "Action": ["sts:AssumeRoleWithOIDC"],
    "Principal": {"Federated": ["<OIDC_TRN>"]},
    "Condition": {"StringEquals": {
      "oidc:aud": "<AUDIENCE>",
      "oidc:iss": "<ISSUER>",
      "oidc:sub": "system:serviceaccount:<NAMESPACE>:<SERVICE_ACCOUNT>"
    }}
  }]
}
```

角色读取策略：

```json
{
  "Statement": [{
    "Effect": "Allow",
    "Action": ["kms:GetSecretValue"],
    "Resource": ["<EXACT_SECRET_TRN>"]
  }]
}
```

将策略绑定到应用专用角色。复用角色时核对所有已附加策略；一条精确读策略不能抵消其他策略已有的宽泛授权。

## ServiceAccount 与 Pod

将角色 TRN 绑定到现有应用的 ServiceAccount：

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: <SERVICE_ACCOUNT>
  namespace: <NAMESPACE>
  annotations:
    vke.volcengine.com/role-trn: <ROLE_TRN>
```

在现有 Pod 模板中设置 `spec.serviceAccountName`。按集群 IRSA 注入机制配置，核对最终 Pod 的角色、投射路径和环境变量；需要手动投射时，将下面片段合入现有 Pod 配置：

```yaml
# Relevant fields of the existing Pod spec.
serviceAccountName: <SERVICE_ACCOUNT>
automountServiceAccountToken: false
volumes:
  - name: irsa-token
    projected:
      sources:
        - serviceAccountToken:
            audience: sts.volcengine.com
            expirationSeconds: 3600
            path: token
containers:
  - name: <EXISTING_CONTAINER>
    env:
      - name: VOLCENGINE_OIDC_ROLE_TRN
        value: <ROLE_TRN>
      - name: VOLCENGINE_OIDC_TOKEN_FILE
        value: /var/run/secrets/irsa/token
    volumeMounts:
      - name: irsa-token
        mountPath: /var/run/secrets/irsa
        readOnly: true
```

合并字段，不覆盖现有 containers、volumes 和 env。挂载投射目录，不使用 `subPath` 固定单个 Token 文件，以接收 Kubernetes 轮换。关闭通用 Token 自动挂载前核对应用是否另需 Kubernetes API 权限。应用只接收地域、凭据名及角色引用，不注入长期 AK/SK 或 API Key。

## 在现有后端读取

使用原技术栈的官方 SDK。以下 Python 片段展示显式 OIDC provider；在项目构建阶段安装并锁定支持此接口的 KMS/STS SDK。原参考版本为 `volcenginesdk-kms==5.0.61`、`volcenginesdk-sts==5.0.61`，升级时核对 provider 签名及轮换行为。

```python
import json
import os
from volcenginesdkcore import ApiClient, Configuration
from volcenginesdkcore.auth.providers.sts_oidc_provider import StsOidcCredentialProvider
from volcenginesdkkms import GetSecretValueRequest, KMSApi

config = Configuration()
config.region = os.environ["APP_KMS_REGION"]
config.scheme = "https"
config.host = None
config.ak = config.sk = config.session_token = None
config.debug = False
config.verify_ssl = True
config.credential_provider = StsOidcCredentialProvider(
    role_trn=os.environ["VOLCENGINE_OIDC_ROLE_TRN"],
    oidc_token_file=os.environ["VOLCENGINE_OIDC_TOKEN_FILE"],
    region=config.region,
    host="sts.volcengineapi.com",
    policy="",
    session_name="app-kms-reader",
    duration_seconds=3600,
    timeout=10,
)
kms = KMSApi(ApiClient(config))
secret = kms.get_secret_value(
    GetSecretValueRequest(secret_name=os.environ["APP_ARK_SECRET_NAME"]),
    _request_timeout=(5, 10),
)
api_key = json.loads(secret.secret_value)["api_key"]
# Use api_key only for authentication in the existing backend client.
```

复用 provider/client，让 SDK 在需要续期时读取轮换后的投射 Token。显式 provider 和清空配置 AK/SK 可避免意外使用环境中已有长期凭据。根据业务需求设置 Key 缓存、刷新与错误恢复；不要把整个 KMS 响应或 SDK 异常正文直接写入日志。使用已确认的方舟 HTTPS 端点，限制携带认证头的重定向。

## 验证与排障

使用现有业务调用或运行环境完成验证，不另建诊断服务：

1. 用运行时 STS 身份查询核对账号、角色及 assumed-role TRN，再检查指定 KMS 凭据读取成功。
2. 核对应用实际使用的 ServiceAccount、角色、Token 路径与轮换，以及容器到 STS/KMS 的网络连通。
3. 读取被拒绝时检查 OIDC 信任的 issuer/audience/sub、角色附加权限、目标凭据 TRN 与地域。网络或认证错误不能算作权限隔离成功。
4. 需要验证权限隔离时，仅使用已授权且包含合成值的独立测试凭据，要求明确 AccessDenied；没有测试资源时标记未实测。

记录版本、身份引用、读取状态与脱敏请求标识。离线示例不代表目标集群接入已经成功。

[VKE IRSA 指南](https://docs.volcengine.com/docs/vke/using-irsa-in-clusters?lang=zh) · [Python SDK OIDC 凭据](https://github.com/volcengine/volcengine-python-sdk/blob/master/docs/1-Credentials.md#sts-assumerolewithoidc)
