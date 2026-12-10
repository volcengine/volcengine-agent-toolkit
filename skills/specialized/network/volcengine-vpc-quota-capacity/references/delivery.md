# 最终答案事实核对

沿用现有 `--snapshot` / `--evidence` 参数，operation设为 `delivery_evidence`，
提供context、window、items及answer_claims。证据封装与同目录evidence.md一致。
仅提取已保存事实，不访问云，不解析整篇自然语言，不证明调用方选择了正确业务范围。

items支持三种kind：

- `field`：ref指向原始对象字段，输出value。资源ID应选择对应资源类型、目标对象及关联字段；不能以另一个真实ID代替目标。null返回unknown。
- `sum`：pages中每页提供items_ref、total_ref；id_pointer、value_pointer分别指向列表元素的ID和非负整数计数。输出value合计、object_count、terms明细。分页总数须一致，ID不可重复，实际对象数须等于总数；缺页/缺计数不能当零。调用方先确认所有分页属于同一过滤范围及同一种计数口径；配额用量请使用同插件 `volcengine-vpc-quota-capacity` 的 `check_capacity.py`，operation设为 `capacity_evidence`，不能用此模式替代配额口径。
- `ipv4_change`：before_ref、after_ref指向原始IPv4地址或CIDR字段；输出changed_octets（position从左起1开始、before、after）以及prefix_before、prefix_after、prefix_changed。前缀单独比较，IPv6不会套用八位组说明。

例如一个计数项：
```json
{"kind":"sum","pages":[{"items_ref":{"source":"tables","pointer":"/Result/Tables"},"total_ref":{"source":"tables","pointer":"/Result/TotalCount"}}],"id_pointer":"/Id","value_pointer":"/EntryCount"}
```

若其输出为items[0].value=12，草稿的合计应绑定：
```json
{"field":"/items/0/value","value":12}
```

ID也绑定`/items/N/value`；地址位置说明绑定完整的`/items/N/changed_octets`列表（position、before、after），
而非只校验某一个位置；“仅改变某段”也须核对没有遗漏其他变化。前缀说明绑定对应prefix字段。
不需要位置解释时，直接引用原始地址或CIDR，不把完整地址自行改写为“末段”等位置结论。
这些value必须取自准备交付的草稿，不能复制期望值制造“通过”后又自由改写正文。
unknown时不要宣称事实已验证；answer_check只覆盖声明字段，即使consistent也不证明全文或业务范围正确。

派生指标的边界：本模式没有通用公式或历史汇总功能。已用量=总容量−可用量、变化量=当前−历史
应保留算式、同对象/同范围明细及计算结果；无对应输出字段的派生值不能声称已由本模式验证。
位置解释须在校验一致后保留；unknown/mismatch时修正草稿，或只给有原始记录支持的完整地址。
