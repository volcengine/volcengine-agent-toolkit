# 资源预检与计划交接

按项目约定初始化 Terraform 并选定 workspace。确认身份与 backend 后，从本 skill 目录运行脚本，将输出目录放在仓库和云同步目录之外。

```bash
python3 scripts/terraform_preflight.py plan --directory "$IAC_DIR" --output-parent "$PRIVATE_DIR" --var-file "$TFVARS"
```

脚本执行格式与模板校验并保存 plan，输出 workspace、位置、摘要和动作计数。在可信环境检查共享 VPC、ECS 实例/磁盘或实际 VKE 节点池、有状态资源和公网暴露的差异，记录删改原因和恢复路径。会话只保留脱敏结论。

复用已确定的账号、地域、资源范围、选型及执行配置，按[最小核对与专项触发规则](execution-contract.md)审阅本次计划；不另做一轮全量环境调查。

- 已验证 provider、锁文件及授权 profile 沿用，正常 plan 的实际读取即可验证认证；配置变化或失败时再按[认证手册](../../volcengine-infra-prepare/references/provider-auth.md)处理。
- 身份、库存、配额或网络信息仅在缺失、失效或当前变更确需时补查；使用已有有效选型证据，不遍历无关地域和产品。
- 计划涉及特殊功能或共享资源变更时，只检查对应条件。例如新建 NAT 或修改出口时核对默认路由和受影响子网；已有默认出口不能未经授权覆盖。
- ECS 伸缩组原生 ve 计划与保存的 Terraform plan 一起审核：初始 0/1/10、无伸缩策略、规格/镜像/子网/安全组相容、EIP 分配与释放参数、配置激活和组启用顺序、派生资源及持久化清理范围。已有组核对当前容量，不把新建默认值当作变更要求；纯 Terraform 组管理另核对 schema 可写字段及依赖环。
- 未创建资源的连接、采集端及应用配置由后续阶段验证。预检复用已测试制品标识和配置，不重跑构建、本地功能或恢复测试。

额外查询使用已授权接口，仅按当前缺项读取命令契约。预检完成后交付计划摘要及适用证据；资源实施前仍需覆盖本次变更的费用和风险授权。

[Volcengine IaC](https://raw.githubusercontent.com/volcengine/volcengine-agent-toolkit/main/plugins/volcengine-service-support/skills/volcengine-iac/SKILL.md) · [Volcengine API](https://raw.githubusercontent.com/volcengine/volcengine-agent-toolkit/main/plugins/volcengine-service-support/skills/volcengine-api/SKILL.md)
