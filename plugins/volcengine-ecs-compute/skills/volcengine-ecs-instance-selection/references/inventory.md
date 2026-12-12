# 候选购买可行性

仅在用户需要可购买方案、镜像兼容或跨产品 AZ 时读取；单纯选族或询价不加载。

以 Skill 目录为基准执行 scripts；生成任务唯一 run_id 和实际宿主 caller_name，复用已确认的账号/profile。

```bash
run_dir="/tmp/rec_${run_id:?}"
mkdir -m 700 "${run_dir}"
export VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="${caller_name:?}"
export VE_SKILL_NAME=volcengine-ecs-instance-selection
```

所有 ve 调用含 help/version/重试继承上述标识，不因失败切换身份；临时文件只放本次私有目录。
消费脚本标准 JSON，不预读源码、不另写解析器。检查退出码、业务状态与字段，partial 仅消费独立成功项。
瞬态故障最多重试一次（含脚本内部重试），认证/参数错误先纠正，缺价保留未知。


需要可购买方案时，按“SKU + 镜像 + AZ + 盘/网络依赖 + 计费 + 数量”核验相关项。
镜像查精确 ID、来源、地域、资格、OS/架构、系统盘和应用依赖；平台兼容不代表应用运行
或性能已验证。规格、镜像、库存、资格/配额分别取证，ECS 有货不代表盘或 RDS 有货。

## 镜像兼容：必须区分公共镜像与市场镜像

`DescribeImages --InstanceTypeId` 不按规格-镜像兼容性做严格过滤，会把 marketplace
（镜像市场）镜像一并返回。判断“某规格能否装某系统”时，必须加 `--Visibility public`：

```bash
ve ecs DescribeImages --region "${region:?}" --InstanceTypeId "${sku:?}" \
  --OsType Windows --Visibility public --MaxResults 100
```

不带 `--Visibility public` 时，`Visibility=marketplace` 的结果不能当作公共镜像兼容证据：
这类镜像带 `ProductCode`、由第三方上架、计费与责任方都与公共镜像不同。实测
`ecs.c3i.2xlarge` 不带该参数返回 23 个 Windows 镜像（全部 marketplace），加
`--Visibility public` 后为 0 个，而官方规格文档写明 c3i「暂不支持使用 Windows 镜像」。

反向校验用 `DescribeInstanceTypes --ImageId <image-id>` 时必须沿 `NextToken` 读完全部分页，
且该接口同样不区分公共/市场镜像，不能单独作为兼容结论；最终以官方规格族文档的
Windows/OS 说明为准，并把三者交叉核对后再下结论。

已知不支持公共 Windows 镜像的规格族（2026-11-13 实测，cn-shanghai）：`c3i`、`g3i`、`g3a`。
`c3il`、`g3il`、`g3al`、`g3ine`、`g4i`、`g4il` 有 9 个公共 Windows 镜像（含 5 个
Windows Server 2022）。这些族名会随官方调整变化，开跑前按上面的命令复取一次。

将所有独立 ECS/云盘库存写入同一 `inventory-plan.json`，单次执行（最多 50 项，超出才分批）：

```json
{"queries":[
  {"id":"ecs-a","region":"<region>","zone_id":"<az>","destination_resource":"InstanceType","instance_charge_type":"PrePaid","instance_type_id":"<confirmed-sku>"},
  {"id":"disk-a","region":"<region>","zone_id":"<az>","destination_resource":"VolumeType","instance_charge_type":"PrePaid","volume_type":"ESSD_PL0"}
]}
```

```bash
python3 scripts/parallel_inventory.py --plan "${run_dir}/inventory-plan.json" --caller-name "${caller_name:?}"
```

`id` 唯一；按量用 `PostPaid`，包年包月用 `PrePaid`（不是 `Subscription`）。实例按量可用
`spot_strategy=NoSpot/SpotAsPriceGo`，PrePaid 不传；云盘目标为 `VolumeType`（不是 Volume），
仅支持已核实的 `ESSD_PL0/ESSD_FlexPL`。不放凭据；7 SKU × 2 AZ 不拆成多轮调用。
脚本默认 6 并发、单请求超时 20 秒。按输入 ID 与范围读取 `results[].status/availability`，
`status=ok` 本身不代表有货；仅成功且匹配 AZ、
资源种类、SKU/盘类型及明确 `Available/SoldOut` 才判可售/售罄，其余为 `unknown`。
可售不保证数量、白名单、配额或容量锁定。RDS 使用其自身已核实能力，不放入 ECS 计划。

跨产品 AZ 逐项核验 ECS、盘与 RDS；任一必需项未知不能宣称整套可售。未知资格不视为已开放。
