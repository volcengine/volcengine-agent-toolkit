# {{PROJECT_NAME}} · 云上核心验收说明

需求版本：{{REQUIREMENTS_VERSION}}；应用版本：{{APPLICATION_VERSION}}。

功能清单：{{FUNCTION_CHECKLIST_REFERENCE}}

制品：{{ARTIFACT_REFERENCE}}；配置版本：{{CONFIG_VERSION}}。

## 验收对象

{{ACCEPTANCE_SCOPE}}

## 入口验收（主流程）

| 检查 | 操作 | 预期结果 |
|---|---|---|
| 公网入口 | 从云资源私网之外访问 {{PUBLIC_ENTRY}} | HTTP/HTTPS 返回成功，无证书、跳转或网络错误 |
| 页面可读 | 打开首页或主界面 | 页面渲染，静态资源加载，无白屏或致命脚本错误 |

## 后台核心功能核验（不阻塞交付）

| 检查 | 操作 | 预期结果 |
|---|---|---|
| 核心业务操作 | 查看页面核心数据或执行一次已授权的页面操作 | 操作成功，返回可读回的业务结果 |
| 数据读回 | 通过页面或只读接口读回本次结果 | 结果与本次操作一致 |

## 结果记录

部署后由 volcengine-app-verify 将入口结果、访问时间、页面结果和证据路径写入 `.runtime/records/core-acceptance.md`；后台子 agent 将最小核验结果写入 `.runtime/verify/background-function-check.json`，仅核心业务闭环失败时附失败项和一行原因。轻微问题、非核心业务缺陷和非核心功能不可用不记录。
