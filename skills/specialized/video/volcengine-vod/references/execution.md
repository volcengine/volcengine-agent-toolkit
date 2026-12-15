# 原生接口执行

## 发现与版本

1. 用 `ve --help` 确认服务入口，用 `ve <service> --help` 确认 Action。
2. 用 `ve <service> <Action> --help --detail` 获取真实参数定义；中文帮助可追加 `--lang ZH`。
3. 名称带日期的服务入口对应非默认 API 版本。不要因为名称相同就跨版本替换 Action，也不要一律选择日期最新的入口。
4. 按顶层路由读取对应业务 Reference，筛选当前 service 与 Action；完整参数定义以当前详细帮助和官方 API 文档为准。
5. 参考记录未覆盖的 Action 先核对当前帮助和官方 API 文档，确认参数、版本、行为和风险后再处理；资料不足时说明缺口。

## 默认地域与接入地址

- 所有 VOD API 请求默认显式携带 `--region cn-north-1 --endpoint vod.volcengineapi.com`，不按业务类型选择其他默认地域。
- 只有用户明确指定其他地域时才覆盖默认值；先按官方文档核对该地域的接入地址，不继承 profile、环境变量或已有登录会话中的其他地域。
- 用户明确指定特殊接入地址时，先核对其服务与地域是否匹配。确定后的地域和接入地址在重试、预检、轮询及正式执行中保持一致。
- `--region` 是 CLI 系统参数，业务字段 `--Region`、`--RegionList` 等按接口定义单独绑定，不能相互替代。

## 执行前核对

根据详细帮助核对参数并预览完整请求，使用只读查询确认目标和当前状态。写操作按 safety.md 说明影响并满足必要确认后执行，不要求服务端支持 `DryRun`，也不添加不存在的预检参数。本地核对不代表服务端已验证权限、资源或业务状态。

## 参数绑定

- 系统参数和业务参数统一写 `--Name value`，参数和值之间用空格，不写 `--Name=value`。
- 系统参数放在 Action 后，常见为 `--profile`、`--region`、`--endpoint`、`--output`、`--query`。
- 保留真实业务参数大小写。常见业务参数为 PascalCase；不要擅自改写帮助中的名称。
- 数组可使用 `--Items.1 value --Items.2 value`；下标从 1 开始且连续。对象数组使用帮助支持的 dotted key。
- JSON 参数保留帮助声明的类型。字符串中的 JSON 不等于 JSON 请求体。
- `--body` 必须是对象或数组，不能与其他展开业务参数混用；可以和系统参数及 `--header` 同时使用。
- 帮助只暴露 `--body` 时，获取官方请求结构后构造 JSON，不能猜测字段。
- `--header` 是传输控制参数，不进入业务请求体；禁止覆盖 `Host`、`Authorization`、`Content-Length`。
- 参数冲突、互斥项、枚举或范围缺失时先澄清；不通过未知参数透传来规避校验。

## 可执行的查询示例

先读取真实用户给出的 Vid，再将其放入局部变量；下列 `$vod_vid` 不是默认值。

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME=trae VE_SKILL_NAME=volcengine-vod \
  ve vod20200801 GetPlayInfo --help --detail

VE_CALLER_TYPE=ai_agent VE_CALLER_NAME=trae VE_SKILL_NAME=volcengine-vod \
  ve vod20200801 GetPlayInfo --region cn-north-1 --endpoint vod.volcengineapi.com \
    --Vid "$vod_vid" --output json
```

示例的 Agent 名只适用于 TRAE，其他宿主替换为自身产品名。每个工具调用重新设置调用方标识。

## 响应处理

默认保留完整 JSON。先判断错误，再抽取 `Result`，不要先过滤掉 `ResponseMetadata`。

确认真实字段路径后，才使用 JMESPath 的 `--query`；需要输出列表时可用 `--output table`，提取单个 ID 时可用 `--output text`。创建和提交任务不得使用 `--output off` 丢失任务标识。

列表必须按该 Action 的实际分页参数遍历。用户要求全部或统计总数时读完分页；若只读取部分，标注已读范围和未读原因。不要把本页数量冒充全量。

## 未收录接口

`--force` 仅用于官方接口确实存在、当前元数据尚未收录的情况。必须从官方资料取得 service、Action、API 版本、接入域名、HTTP 方法及请求结构。

未收录 service 必须提供 `--version` 和固定 endpoint；已收录 service 可按当前 CLI 规则复用元数据。`--force` 是纯开关，不写 `--force true`。不使用 `--force` 绕过安全策略、鉴权失败或参数错误。

## 完成判定

只有真实请求返回成功，才报告查询或变更成功。生成命令、读取帮助、本地参数核对和可选的服务端预检分别报告，不视为正式执行。
