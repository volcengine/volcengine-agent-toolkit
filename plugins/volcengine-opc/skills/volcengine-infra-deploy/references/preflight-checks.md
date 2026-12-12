# 资源执行输入

只读取已有目标、全量 Terraform 根模块、变量文件和方案授权。正常执行直接调用 [terraform_apply.py](../scripts/terraform_apply.py)，不要求预检证据、保存 plan、摘要、配额/权限探测或连通性检查。

新建基础资源全部由模板管理，包含 ECS、MySQL、EIP 与依赖。错误后再按[执行与恢复](apply-recovery.md)处理相关项。用户明确要求只读检查时使用可选 volcengine-infra-validate，不将其结果作为正常部署门槛。
