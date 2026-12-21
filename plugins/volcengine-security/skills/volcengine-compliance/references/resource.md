# 资源检索、配置变更对比与时间线查询

这部分操作全部只读，不会修改云资源或配置审计设置。

所有命令在本 skill 目录下运行。默认查询当前账号。查询账号组时，先用 `ve config ListAccountGroups` 获取账号组 ID，再在后续命令中加 `--group '<账号组 ID>'`。

## 检索资源

按状态、类型、地域、名称、关键词、标签或合规状态查找资源。

```bash
python3 scripts/compliance.py resource search --status Held --type Volcengine::TLS::Topic --region cn-beijing
python3 scripts/compliance.py resource search --keyword apmplus
python3 scripts/compliance.py resource search --compliance NonCompliant --limit 20
python3 scripts/compliance.py resource search --status Deleted
python3 scripts/compliance.py resource search --count-only
python3 scripts/compliance.py resource search --group '<账号组 ID>' --account-id '<成员账号 ID>'
```

参数说明：

- `--status`：`Held` 表示保有中，`Deleted` 表示已删除。省略时查全部。
- `--name`：按资源名称精确匹配。只记得部分名称、ID 或类型时，改用 `--keyword`。
- `--tag`：按标签筛选，格式为 `key=value` 或 `key`。
- `--compliance`：`Compliant` 表示合规，`NonCompliant` 表示不合规。
- `--count-only`：只返回资源总数，不拉明细。

查看单个资源的当前配置和基本属性：

```bash
python3 scripts/compliance.py resource show --id '<资源 ID>'
```

只传 `--id` 时，脚本自动补全资源类型和地域。遇到同名或跨地域重复匹配时，补充 `--type` 和 `--region`（账号组场景同时补 `--account-id`）。

### 检索结果展示要求

- 用表格列出匹配资源，包含：`资源 ID / 名称`、`资源类型`、`地域`、`状态`（保有中 / 已删除）。
- 查询账号组时增加`所属账号`列；按合规状态筛选时增加`评估结果`列。
- 匹配数超过 20 条时，先展示前 20 条，写出总条数，并提示用户可按类型、地域或关键词缩小范围。
- 未命中时直接说明无匹配结果，不要猜测资源存在。

## 查询资源时间线

时间线把同一资源的配置变更事件和合规评估事件合并显示，按时间从新到旧排列。

```bash
python3 scripts/compliance.py resource timeline --id '<资源 ID>' --days 30
python3 scripts/compliance.py resource timeline --id '<资源 ID>' --start 2026-11-01 --end 2026-11-25
python3 scripts/compliance.py resource timeline --id '<资源 ID>' --days 7 --event-type config
python3 scripts/compliance.py resource timeline --id '<资源 ID>' --days 30 --event-type compliance
```

时间范围说明：

- 不传时间参数时，默认查询最近 30 天。
- 快捷天数可用 `--days 1`、`3`、`7`、`30`。自定义区间用 `--start` 和 `--end`，格式为 `YYYY-MM-DD` 或带时区的 ISO 8601 时间。
- 结束时间晚于当前时间时，脚本自动截断为当前时间。
- 控制台时间线单次最多查 90 天。超过 90 天时脚本会提示，接口可能只返回保留期内的记录。

### 时间线展示要求

1. **先写资源头部信息**：资源 ID、名称、类型、地域、当前状态，以及本次查询的时间范围（标明时区，例如 UTC+8）。
2. **按时间从新到旧排列**：最新事件排在最前，与控制台保持一致。
3. **统一事件格式**：每条事件写清`时间`、`事件类型`和`摘要`：
   - **配置变更事件**：写明动作（`首次发现` / `配置更新` / `资源删除`）和变更字段数。若为`配置更新`，顺带列出最多 5 个关键变更字段；超过 5 项时提示用户可运行配置变更对比查看完整差异。
   - **合规评估事件**：写明评估结果（`合规` / `不合规`）、规则名称、风险等级和原因说明（`Annotation`）。
4. **空结果处理**：时间范围内无事件时，直接说明“该时间范围内无记录”。提示用户扩大时间范围，或检查配置记录器是否已开启并覆盖该资源类型。

## 对比配置变更

对比资源的配置字段差异，支持三种方式：

```bash
# 1. 对比最近一次配置变更（最新快照与其前序快照）
python3 scripts/compliance.py resource diff --id '<资源 ID>'

# 2. 对比指定快照与其前序快照（快照 ID 来自 timeline 输出）
python3 scripts/compliance.py resource diff --id '<资源 ID>' --snapshot '<快照 ID>'

# 3. 对比任意两次快照（支持快照 ID 或倒序索引，0 表示最新，1 表示上一版）
python3 scripts/compliance.py resource diff --id '<资源 ID>' --from 2 --to 0

# 直接输出 Markdown 对比表
python3 scripts/compliance.py resource diff --id '<资源 ID>' --format markdown
```

### 配置变更对比展示要求

1. **先标明对比版本**：写出旧快照与新快照的采集时间和快照 ID（例如 `2026-11-13 16:18:00 → 2026-11-24 16:17:14`）。首次发现无前序快照时，直接说明这是资源首次被记录，没有可对比的旧版本。
2. **必须用三列表格展示差异**：列头固定为 `| 配置项 | 变更前 | 变更后 |`，与控制台“资源配置变更概览”保持一致。
   - 新增字段时，`变更前`填 `-`。
   - 删除字段时，`变更后`填 `-`。
   - 嵌套对象或数组按字段路径展开（例如 `Shards[0].Status`、`Tags.owner`），不要整段粘贴完整原始 JSON。
3. **区分实质变更与仅时间戳更新**：如果输出中的 `OnlyTimestampChange` 为 `true`（例如只有 `UpdatedTime` 变化），主动告诉用户本次快照仅更新时间变化，没有其他业务配置项改动。
4. **安全与边界**：
   - 展示配置内容时，不得输出 AK、SK、Session Token 等敏感凭证。
   - 配置审计只记录“改了什么”和“何时改的”，不记录“是谁改的”。用户追问操作人或调用来源时，转用操作审计（`volcengine-cloud-trail`）按变更时间前后缩小范围查询。
