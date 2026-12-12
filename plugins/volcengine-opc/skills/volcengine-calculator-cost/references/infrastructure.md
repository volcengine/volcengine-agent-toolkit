# 计算、容器与网络报价

按需读取对应小节：[ECS 与云盘](#ecs-与云盘)、[VKE 与 VCI](#vke-与-vci)、[CLB](#clb)、[EIP 与 CDT](#eip-与-cdt)。先区分资源角色，平台自动创建的配套与用户选购的业务资源分别询价；整单已覆盖的计算、盘和公网只算一次。

## ECS 与云盘

用 ECS 官方规格、库存和镜像查询确认目标地域、可用区和 SKU。涉及 VKE 还要交叉核对节点支持。同需求复算别漏掉之前核实的低价 SKU。目录缺编码时走官网公开模板，无需浏览器或临时解析脚本：

```bash
python3 scripts/read_ecs_quote_bindings.py --region cn-beijing --sku ecs.e-c1m4.large --include-data-disk
```

无数据盘时去掉 `--include-data-disk`。脚本匿名 GET 官网导航和 ECS 的 `ListTemplate`，输出计算和 PL0 双盘绑定；独立云盘模板可能只有数据盘。再用 `ve billing` 按商品和计费方式询价。核对 `AvailableZone` 与 `ChargeItemRange`，绑定不能证明库存。其它盘型从对应官方模板或元数据找实际绑定。

北京 `ecs.e-c1m4.large`（共享 2 核 8 GiB）实测绑定，用于同规格询价，价格重新查。各行 `Quantity=1`，`Count` 为字符串。包月 `UseDuration=1`，按量 720 小时传 `720`。

| 费用 | Product | ConfigurationCode 按量 / 包月 | ChargeItemCode | Count |
| --- | --- | --- | --- | --- |
| ECS | ECS | `ecs.e-c1m4.large` / `ecs.e-c1m4.large.month` | `ecs.e-c1m4_large_cn-beijing` | 台数计量值，此例 `"1"` |
| PL0 系统盘 | volume | `system-EBS_ESSD_PL0` / `system-EBS_ESSD_PL0.month` | `system-EBS_ESSD_PL0_cn-beijing` | 容量 GiB，此例 `"20"` |
| PL0 数据盘 | volume | `data-EBS_ESSD_PL0` / `data-EBS_ESSD_PL0.month` | `data-EBS_ESSD_PL0_cn-beijing` | 容量 GiB，此例 `"20"` |

| 云盘项 | 如何核算 |
| --- | --- |
| 容量 | 区分盘角色、类型、地域、容量、数量和时长。小时费 × GiB × 小时只用于已确认的线性小时费率。服务端含期限的整单不再乘一次。RDS 内置存储不另计 EBS。[计费说明](https://docs.volcengine.com/docs/26444/434935?lang=zh) |
| 额外性能 | FlexPL IOPS/吞吐或吞吐型 SSD 的额外性能单列，核对盘型、容量下限和基线。FlexPL 购买额外性能的容量门槛以现行规则校验。[额外性能](https://docs.volcengine.com/docs/elastic-block-storage/extra-performance-essd-flex-p-lvolume?lang=zh) |
| 快照 | 按实际快照计费容量和保留时长算。不能从盘容量或快照数直接推导。[快照计费](https://docs.volcengine.com/docs/elastic-block-storage/snap-shot?lang=zh) |

## VKE 与 VCI

| 核查项 | 路径 |
| --- | --- |
| 控制面与配套 | 用 `ve docs fetch` 查[创建](https://www.volcengine.com/docs/6460/100936)和[计费](https://www.volcengine.com/docs/6460/70612)。按所选版本、规格、集群数、使用时间取价。关闭 API Server 公网访问也会自动创建收费私网 CLB，单列；开启时核对 EIP。 |
| 工作节点 | 通过 `ve vke ListSupportedResourceTypes` 按地域、可用区核对完整 SKU，结合 ECS 库存、[镜像](https://docs.volcengine.com/docs/vke/overview-of-operating-system-images?lang=zh)、版本和 VPC-CNI/Flannel 网络限制。已有 ECS 与随节点池新建分别核对：前者查[接入规则](https://www.volcengine.com/docs/6460/115198)、同 VPC、镜像余量、云助手和网卡；后者查[节点池容量](https://docs.volcengine.com/docs/vke/createnodepool?lang=zh)。20 GiB 是否能保留取决于路径，不能照用新建节点最低容量。 |
| 其它配套 | 按拓扑查 NAT、业务 CLB、观测、日志、镜像仓库、持久卷等实际启用项。节点未就绪时也检查组件会否默认运行在 VCI。 |
| VCI | 按[计费概述](https://docs.volcengine.com/docs/6460/76912)和[按量](https://docs.volcengine.com/docs/6460/111933)查实例规格或 CPU/内存、运行时长、镜像缓存及额外网络/存储。独立商品 Code 缺失时用现行费率。VKE 控制面另算。 |

已核验的接入例子：北京 VKE 的新建节点系统盘最低 40 GiB；接入已有 ECS 时，兼容 veLinux 8 GiB 镜像加 10 GiB 的系统盘空间要求允许 20 GiB。复用时仍需核对所选镜像、版本与接入文档。镜像条件满足不代表同 VPC、云助手或库存已验证。

**确认 CLB 的身份再询价。** 既有集群可从 `ve vke ListClusters` 获取实际端点/关联资源，用明确的 ID 或匹配的私网 IP 查 `ve clb DescribeLoadBalancers`，核对规格和计费方式；新建时查同配置的官方创建规则和费用证据。仅在用户明确要求网页核验时读取创建首步的「综合费用 → 费用明细」，部署授权提示不妨碍读取已展示分项。将控制面和传统负载均衡计费行拆开。综合价减控制面只有在已确认没有其它费用且口径一致时才可推算。

**对照案例（非默认价）。** 北京托管专业版、VPC-CNI、可用区级控制面、关闭 API Server 公网访问，2026-12-02/03 预览显示控制面 0.60 元/小时，私网 CLB 0.35 元/小时（720 小时 252 元）。[普通 CLB 小型 II](#clb) 的 CLI 费率相同，可作参考，不能证明 VKE 实际 SKU。新配置查相应证据。只有匹配历史价时，把数值计入参考合计并注明条件；未知费率时保留公式。账号尚缺 VPC、授权等列为部署条件。

## CLB

独立或业务 CLB 按实际用途、地域、规格、内外网、数量和计费模式查价。按规格核对实例费与规格费；按使用量核对实例费及连接/处理量对应的 LCU，不能拿其中一项充当整单。公网另核对 EIP/CDT。自动创建的 API Server CLB 走 [VKE 配套](#vke-与-vci)，控制面的对照价不能套到独立或业务 CLB。[按规格](https://www.volcengine.com/docs/6406/79578) · [按使用量](https://docs.volcengine.com/docs/load-balancer/pay-by-cu?lang=zh)

| 普通 CLB，北京按规格后付 | ConfigurationCode | ChargeItemCode | 样本（720 小时） |
| --- | --- | --- | --- |
| 小型 I | `loadbalancer_and_small_1_spec` | `spec_small_1_cn-beijing` | 72 元 |
| 小型 II | `loadbalancer_and_small_2_spec` | `spec_small_2_cn-beijing` | 252 元 |

使用 `Product=CLB`、`Quantity=1`、`Count="1"`、`UseDuration=实际小时数`，由 `ve billing QueryPriceForPayAsYouGo` 查现价。这两组覆盖实例及规格费，不能再加一次。其它地域或规格用官方计费元数据/匿名公开模板确认编码，不拼码。只需核对配置时可读官网计算器 HTML 的 `_ROUTER_DATA` 公共模板，不执行网页代码。

## EIP 与 CDT

| 费用 | 查证要点 |
| --- | --- |
| IP 配置费 | 用 `ve quota ListProductQuotas --ProviderCode EIP --QuotaCode eip --MaxResults 50 --output json` 取 `Result.Quotas`，按 `Dimensions.Name=region_code` 及目标地域匹配，取 `TotalQuota`（非已用量），按 `NextToken` 翻页。也可用匹配的 `GetProductQuota`。结合[绑定减免规则](https://docs.volcengine.com/docs/6402/68415?lang=zh)，闲置/解绑单列。 |
| 按带宽或按流量 | 按线路和实际模式查价。需求只写“峰值/带宽上限”且未要求固定带宽或保障时，基准按实际流量估算并保留所给 Mbps 上限；按量、包月及账号列沿用同一出网假设，EIP 仍按量。用户要求固定带宽保障时，固定带宽方案按实际 Mbps 档位报价；也可作为独立对照，标注服务差异，不能混进按流量基准。若计入 ECS 整单，不再另计相同公网费。 |
| CDT | EIP 与 CDT 出账的同一流量只算一次。查[公网流量规则](https://docs.volcengine.com/docs/cloud-data-transfer/public-traffic-billing?lang=zh)与账号是否可用、线路、地域及当期剩余额度。未证实的抵扣另做条件预算。 |
| 共享带宽与其它网络路径 | 带宽包费单列，移出后按对应时段恢复独立 EIP 计费。IP 配置费仍独立判断。按方向、链路、地域和 GB/GiB 区分 NAT、CLB、TOS 直出、CDN 回源和出站等，避免重复或漏掉独立收费。 |
