# 创建实例角色权限并绑定 ECS

AS 组、启动模板/伸缩配置、密钥对、启用及 ECS/EIP 派生继续由统一 Terraform 管理。[scaling_role.py](../scripts/scaling_role.py) 仅通过官方 CLI 创建实例运行角色、自定义权限策略、附加策略，并绑定该 AS 的实际 ECS 成员；AS 接口只读，不创建或修改 AS，不执行 Terraform。

## 一次创建角色并绑定

复制 [配置样例](../assets/scaling-role.example.json) 到 `.runtime/infra` 内本任务受限目录，替换 profile、region、唯一角色/策略名和本任务 KMS 凭据的准确 TRN。无需提供子网、镜像、ECS 规格或 AS 创建配置。

接收 Terraform 实际输出的 scaling_group_id 后执行：

```bash
python3 scripts/scaling_role.py \
  --config "$PRIVATE_DIR/scaling-role.json" \
  --work-dir "$PRIVATE_DIR/scaling-role-run" \
  --scaling-group-id "$TASK_SCALING_GROUP_ID"
```

执行路径：CreateRole → CreatePolicy → AttachRolePolicy → 查询本任务 AS 组及实际成员 → 等待 InService/Protected → 逐台 AssociateInstancesIamRole → 查询确认角色。角色信任 Service=["ecs"]，依据 CreateRole 官方契约；读权限只授予本任务准确 KMS 凭据 TRN。Key/KMS 创建写入仍沿既有凭据脚本，不重写。

本任务新角色已准备好时设 role.create=false；脚本只绑定，不重建或改写该角色。相同任务重跑沿原配置、group ID 和 work-dir，仅处理未完成步骤。配置错误或结果未知时保留当前任务，不改名称重复创建。执行身份需要 IAM CreateRole/CreatePolicy/AttachRolePolicy、AS 查询、ECS 角色查询/绑定及相应 PassRole 权限；运行角色只读业务所需凭据。

成功输出 status=bound、scaling_group_id、role_name、instance_ids、desired_instances、elapsed_seconds、state_path。instance_ids 只包含当前已确认目标角色的成员；随后才交给云助手主机准备和 CP 应用发布。绑定成功不代表应用已经发布。

## 后续扩容补绑

```bash
# Bind new members without creating roles, changing AS or resetting capacity.
python3 scripts/scaling_role.py --config "$PRIVATE_DIR/scaling-role.json" \
  --work-dir "$PRIVATE_DIR/scaling-role-run" \
  --scaling-group-id "$TASK_SCALING_GROUP_ID" --reconcile

# Keep the process running to bind future ready members.
python3 scripts/scaling_role.py --config "$PRIVATE_DIR/scaling-role.json" \
  --work-dir "$PRIVATE_DIR/scaling-role-run" \
  --scaling-group-id "$TASK_SCALING_GROUP_ID" --reconcile --watch \
  --poll-seconds 10 --timeout-seconds 900
```

持续补绑依赖 --watch 进程存活；脚本不自动安装常驻服务或定时任务。也可在已有扩容 Runbook 的容量调整后执行 --reconcile，再准备采集、关联 CP 和发布。单次绑定不保证未来成员自动绑定。

单独补绑的配置只需 profile、region 和 role.RoleName；由同一脚本创建角色的任务续跑保持原完整配置。所有组/成员分页查询限定显式 group ID；成员 Error 时停止，加入中等待，移出/停用/备用跳过。ServiceRoleForVolcECS 不算应用角色，已有目标角色不重复写，有其他应用角色则停止，不解绑替换。未确认目标角色的成员不交付。

## 状态与恢复

工作目录持单写者锁，状态只保存配置摘要、group ID、步骤、固定 ClientToken、绑定标识及安全错误字段，不保存 API 原始响应或凭据。CLI 原有审批/阻断生效，不自动添加 --yes 或修改安全策略。

绑定结果未知时保留 pending，用同一 ClientToken 查询/续跑，不重复创建角色。IAM 创建/附权结果未知时停止，先通过官方查询确认原请求；只有确认生效后才将对应 step 成功值写回同任务状态并清除 pending。配置变更先核对未完成请求，不覆盖摘要或换目录重复创建。脚本不销毁资源，不接管或删除 Terraform state。

资源准备时只将实例运行角色/其权限和绑定交给脚本，不删除 Terraform 的 AS/启动模板/密钥对定义；同一运行角色不由 Terraform 和本脚本双重创建或管理。Terraform 主路径无需为 provider 的角色绑定缺口改成 CLI 创建 AS。

本能力本地测试使用模拟 CLI，真实角色创建及 ECS 绑定效果在有实际配置和授权时另行实测。

官方依据：`ve iam CreateRole/CreatePolicy/AttachRolePolicy --help --detail` 的角色信任及策略契约；[实例角色绑定](https://www.volcengine.com/docs/6396/120181)及 `ve ecs AssociateInstancesIamRole/DescribeInstancesIamRoles --help`；`ve autoscaling DescribeScalingGroups/DescribeScalingInstances --help` 的成员查询契约。
