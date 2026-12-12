# CP 流水线发布

## 关键约束

- 按[已有发布脚本](cp-release-script.md)执行，不另拼逐条 ve 命令或切换发布控制方。
- 保留包内[Temp.yaml](../assets/Temp.yaml)的阶段、任务、组件和输出，仅替换实际目标参数。
- 固定 `build-archive/compile → app-deploy/appdeliver-deploy`，前段生成并上传模板 Python 测试制品，后段继承同次输出；不增加 TOS 下载、业务重打包或占位阶段。
- 创建草稿取得 ID，再修改同一流水线的 JSON 字符串 Spec 和 Draft=false；--execute 配置 Webhook 后等首发入口并返回 application_ready，不 POST。独立 --test-only 公网文字功能通过后最后 --trigger-only；仅明确发布失败允许重试一次，累计最多两次，每次检查有效功能证据及入口。
- 托管应用 TOS 来源与流水线 Artifact 分别配置；不据入口可达宣称新版业务已验证。
- 两者不要求内容或摘要相同。原生部署可能切换到测试 Artifact，按本次应用配置、安装内容和版本核实；测试制品成功不作为真实业务验收结果。
- 北京端点来源见[服务地址](https://docs.volcengine.com/docs/6461/1802289)，不推断其他地域地址；秘密与日志受控处理。

## 1. 准备入参

按配置样例提供应用、环境、版本、执行池和制品库，保留上游输出：

```json
{
  "artifactList": [{
    "Type": "Output",
    "Artifact": "$(stages.build-archive.tasks.compile.outputs.artifactOutput_upload-artifact)",
    "PlaceholderName": "Image"
  }]
}
```

## 2. 执行发布

调用 cp_release.py --execute，新建 CP 对象、优先复用可用制品实例/仓库、更新流水线并绑定触发器。新应用创建后等 10 秒，配置后等首发入口 HTTP 2xx，返回 application_ready，绝不发送 Webhook。首发版本已知后主 Agent 默认直接 fresh context 派三路服务验证、安全、唯一观测/Trace；服务工人兼入口检查与同配置/目录 --test-only，一次实际公网文字请求证据沿既有发布锁串行保存到私有 release-state，期间云 owner 不并行写同状态。原必选触发前检查结束、运行时固定及公网文字通过后，主 Agent 最后派云工人 --trigger-only，匹配功能证据/健康才 POST 并等待本次运行/RecordID/目标版本成功，不额外 RunPipeline。已接受运行用 --check-only 或重复 --execute 只跟踪，未知不重发。首发业务证据不验证改变后的测试 Artifact。

## 3. 汇报与交接

沿脚本输出分列首发入口、公网文字功能、最后触发终态与耗时；初始 application_ready 且首发版本已知即进入平级服务验证/安全/唯一观测 Trace 三路，不等流水线终态。架构由原开发/架构 owner 更新同一 HTML，不新增第四路默认验收。首发真实功能证据不能验证随后改变的测试 Artifact；最终业务版本只按原策略定向复检受影响项。

仅错误或运行关联有问题时读取[CP 查询手册](../../volcengine-cp-api/references/queries.md)。两个 Inner 请求结构保留在[契约参考](../../volcengine-cp-api/references/inner-api.md)，用于修复脚本，不提供正常创建的 CLI 流程。

## 4. 失败修复

只查询失败步骤，修正同一配置后恢复；未知结果先查原操作，不重复创建。独立自愈可用 ecs-ops@1.0.0，不能把 Custom 主机组件用于 Ecs 组。

[部署组件](https://docs.volcengine.com/docs/6461/2384166) · [Webhook](https://docs.volcengine.com/docs/6461/1285518)
