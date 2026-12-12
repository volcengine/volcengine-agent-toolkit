# 常用官方文档索引

本文件记录知识咨询场景高频使用的官方文档。所有链接在 2026-11-13 用 `ve docs fetch` 实际读取过。

**维护要求**：引用前重新 fetch 一次确认页面可读；页面内容与本文记录不一致时，以实际读取为准并更新本文件。

## 变配与规格

| 主题 | URL | 关键内容 |
|---|---|---|
| 更改实例规格 | https://docs.volcengine.com/docs/6396/69800 | Windows 包年包月仅同规格族变配；变配前须停机；实例 ID、云盘、数据保留 |
| 支持变更的实例规格 | https://docs.volcengine.com/docs/6396/69824 | 具体哪些规格支持变配 |
| 计算型实例规格族 | https://docs.volcengine.com/docs/6396/68528 | c3il 支持 Windows；c3i 暂不支持 Windows 镜像 |
| 规格列表总览 | https://docs.volcengine.com/docs/6396/70840 | 各规格 vCPU/内存/网络/云盘数量 |

## 停机与计费

| 主题 | URL | 关键内容 |
|---|---|---|
| 停止实例 | https://docs.volcengine.com/docs/6396/67752 | 普通停机与节省停机的区别 |
| 按量计费节省停机模式说明 | https://docs.volcengine.com/docs/6396/71817 | 计费规则、使用限制、保留资源继续计费 |
| 按量计费节省停机模式 | https://docs.volcengine.com/docs/6396/1343921 | 启用条件、操作方式、库存风险 |
| 公网IP按量计费 | https://docs.volcengine.com/docs/6402/68415 | IP 配置费 + 流量费；配额 ≤1000 绑定时免收 IP 配置费 |

## 云盘与快照

| 主题 | URL | 关键内容 |
|---|---|---|
| 云盘 FAQ | https://docs.volcengine.com/docs/6396/78527 | 不支持压缩云盘空间；缩小需新建+复制+切换 |
| 扩容云盘 | https://docs.volcengine.com/docs/6396/71816 | 只支持扩容 |
| 使用快照创建新云盘 | https://docs.volcengine.com/docs/6396/101939 | 新盘 UUID 与原盘相同；仅可用快照；同可用区 |
| 使用快照回滚云盘 | https://docs.volcengine.com/docs/6396/91536 | 回滚覆盖源盘；挂载时需停机 |
| 云盘约束限制 | https://docs.volcengine.com/docs/6396/67721 | 单盘挂载限制、云盘数量 |

## 登录与访问

| 主题 | URL | 关键内容 |
|---|---|---|
| 登录概述 | https://www.volcengine.com/docs/6396/81032 | 控制台 VNC / ECS Terminal 不要求公网 IP；第三方工具要求公网 IP |
| VNC 登录 | https://docs.volcengine.com/docs/6396/67747 | VNC 操作方式、180s 无操作断开 |
| DescribeInstanceVncUrl | https://docs.volcengine.com/docs/6396/92768 | 获取 VNC 管理终端地址的接口 |

## API 使用

| 主题 | URL | 关键内容 |
|---|---|---|
| 签名机制 | https://docs.volcengine.com/docs/6369/67270 | Authorization 头结构；SK 只在本地参与计算 |
| StopInstance | https://docs.volcengine.com/docs/6396/70468 | 有 ClientToken、有 DryRun |
| StopInstances | https://docs.volcengine.com/docs/6396/101067 | 有 ClientToken、**无 DryRun**、返回 OperationDetails |
| RunInstances | https://docs.volcengine.com/docs/6396/76275 | 有 ClientToken、有 DryRun、返回 InstanceIds |
| ModifyInstanceSpec | https://docs.volcengine.com/docs/6396/76277 | 有 ClientToken、有 DryRun、返回 InstanceId/OrderId |
| RebootInstance | https://docs.volcengine.com/docs/6396/70464 | 有 ClientToken、有 DryRun |
| DescribeTasks | https://docs.volcengine.com/docs/6396/120437 | 只查镜像创建/导入/导出/复制任务，不是实例操作任务中心 |

## 接口能力速查

用 CLI 帮助核对当前版本的实际支持情况，比文档更贴近：

```bash
ve ecs "$action" -h | grep -E "ClientToken|DryRun"
```

`$action` 填要核对的接口名，例如 `ModifyInstanceSpec`。

2026-11-13 核对结果：

| Action | ClientToken | DryRun |
|---|---|---|
| StopInstance | 有 | 有 |
| StopInstances | 有 | 无 |
| RunInstances | 有 | 有 |
| ModifyInstanceSpec | 有 | 有 |
| RebootInstance | 有 | 有 |

## 文档读取记录

| 核对日期 | 核对方式 | 结论 |
|---|---|---|
| 2026-11-13 | `ve docs fetch` 逐页读取 | 上表链接全部可读，关键内容与记录一致 |
| 2026-11-13 | `ve ecs <Action> -h` | 五个接口的 ClientToken/DryRun 支持情况与上表一致 |

**已知漂移点**：`DescribeAvailableResource` 返回的可售状态随时变化，不能写入文档当作长期事实。每次回答带查询时点。
