# 任务卡与证据合同

任务卡保存 task_id、profile_reference、region、goal、protected_objects、steps、
logical_events、created_resources 和 outstanding_risks，不保存凭据或完整账户标识。

每个 step 保存：

- intent_id、所属产品 Skill、对象范围、依赖和用户批准的预期差异。
- status：planned、awaiting_approval、in_progress、pending、verified、failed、unknown。
- approval_reference：可回查的实际确认；程序不能推断自然语言授权。
- backup：type、位置引用、覆盖窗口和一致性限制，不强制所有步骤用 snapshot。
- resource_ids、request_id、实际时间戳及证据文件引用。
- compensation_plan：可逆步骤、生产流量确认点和不能自动做的动作。

执行前记 intent，回执到达后立即原子更新；logical_events 只追加，保留历史。
响应丢失保存 unknown，续跑前读取实际对象和审计，不将 planned 当作未执行。
保护基线包含真实允许请求和拒绝请求，不存在的对象不作为业务保护验收。
真实账号/资源记录是本地业务产物，不提交公共仓库或作为示例默认值。

任务卡 schema 或状态机只能约束记录形状，不验证来源真实、授权充分或业务已恢复。
