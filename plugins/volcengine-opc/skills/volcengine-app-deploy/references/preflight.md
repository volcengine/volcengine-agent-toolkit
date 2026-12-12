# 发布输入

沿用已有目标/region、实例或 namespace、制品、启动配置、凭据引用和授权，直接发布。

首次停止脚本必须在实际业务配置中先判断服务是否存在；不存在跳过，查询或停止失败非零退出。缺组/应用 ID 时才查已有对象或创建所需 CP 配置。

直接调用[cp_release.py](cp-release-script.md)：execute 配置并等初始 application_ready，不 POST；服务工人同目录 test-only 公网文字通过、必选触发前检查完成且基线冻结后，主 Agent 最后路由云 owner trigger-only。Temp.yaml 保持原测试 Artifact，提交 JSON Spec，不手工 Webhook。

沿[开发配置输入](../../volcengine-app-prepare/references/engineering-standards.md#cp-binary-制品与启停脚本)提供 AdvancedConfig.ExecUser/BinaryDownloadPath 和真实启停内容，显式 PORT/APP_PORT、app_url 有效端口及 Terraform app_port 对齐，代理映射据实核实。现有脚本新发布写入前校验，旧接受运行续查不追补；不猜别名或宣称公开 Swagger 完整保证。首发加载已有 0600 OTEL EnvironmentFile。失败沿原 ID/目录诊断，未知不重发，明确失败重查入口后累计至多两次。最终重启只定向 GET/新 Span，制品变化仍复查受影响安全/core，架构由原 owner 更新。
