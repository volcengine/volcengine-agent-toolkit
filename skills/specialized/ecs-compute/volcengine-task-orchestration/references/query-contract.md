# 有界查询合同

从产品当前 CLI 帮助和响应契约取得 service、action、items_path、id_field、
name_field、prefix、parameters 和 pagination。不得从旧示例推断所有产品一致。

工具只允许 Describe/List Action，且不使用 shell 执行参数；这不是接口语义或无泄密保证。
产品 Skill 应提供不含秘密的参数，必要时选择不会返回凭据的查询接口。
原始响应仅在进程内解析，不进入报告；只输出候选 ID、读取状态和覆盖范围。

token 分页必须提供 token_path、token_parameter、size_parameter。
末页必须按当前产品响应约定明确返回空/null token；缺失字段记 unknown。
若产品末页省略该字段，先在产品适配层按真实契约转换，不擅自把缺失当空。

page 分页必须提供 total_path、page_parameter、size_parameter。
页短不代表完整，累计读取达到 TotalCount 才结束；TotalCount 改变、空页但总数未达、
循环 token、超时或达到 max-pages 都不能 clean。

clean：仅该查询合同完整且无名称前缀候选。
residual：合同完整但存在名称前缀候选；不代表本任务拥有这些对象。
unknown：失败、结构不符合合同、分页不完整或状态变化。

工具不覆盖所有产品、不获取写授权、不执行删除。
同名匹配、客户端过滤与完全分页不能替代并发隔离和资源归属核验。
