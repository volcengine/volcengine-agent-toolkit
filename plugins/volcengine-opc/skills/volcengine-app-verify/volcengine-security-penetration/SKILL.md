---
name: volcengine-security-penetration
description: Run authorized read-only Web/API penetration checks and build redacted offline reports. Use for penetration tests, security rechecks or scan reports. Do not use for source code scans.
---

# 安全渗透测试

完整 OPC 上云验收在 `volcengine-app-verify` 步骤 3 必须执行本技能，对已授权非生产环境中的 Web/API 进行受限检测，保存证据、复核匹配并生成离线报告。独立检测与整改复验使用同一入口。

## 接入与交接

1. 从发布记录接收非生产环境、版本或镜像 digest、HTTP(S) 根入口、授权范围及项目根目录下的 `.runtime/security-acceptance` 安全工作目录。沿用仍有效且覆盖本轮目标的授权，将其写入 `.runtime/security-acceptance/authorization.json`；缺少授权才向用户确认，不重复询问。
2. 按[检测流程与证据约定](references/workflow.md)准备固定版本、筛选请求并验证签名。运行依赖与原始证据保存在项目运行目录内，业务源码和插件目录只保留各自实现。
3. 先扫描，再对明确授权的只读路径补查。复核匹配时使用请求/响应和负对照；将结论及证据编号写入复核记录。OPC 验收中一旦识别到安全问题或命中风险/规则，立即保存证据并交主 Agent 按[安全发现后的用户选择](../SKILL.md#安全发现后的用户选择)询问，等待期间暂停追加扫描与补查；修复选择沿原整改复验流程，跳过选择沿用最新报告并结束该轮扫描。
4. 在项目运行目录生成脱敏 HTML 报告及 ZIP，将已有单文件 `安全渗透测试报告.html` 按[统一目录](../../volcengine-app-prepare/references/project-boundary.md#h5-报告统一目录)复制为项目源码 `.runtime/docs/security-penetration.html`，外置资源和 ZIP 留在项目运行目录。校验桌面、窄屏、筛选、回放与下载，按[报告展示](../../volcengine-infra-validate/references/execution-contract.md#报告展示)主动打开本轮正式 HTML 并记录实际展示结果。向 `volcengine-app-verify` 交回版本、时间、复核结果、执行错误、覆盖缺口、正式 HTML、生成器返回的工作报告 `report`、`archive` 路径及展示记录；主流程复用同版本展示结果，不因只交回路径而省略展示。

## 运行

从插件根目录执行。`PROJECT` 设置为本次应用源码根目录的实际绝对路径，`RUN_ID` 使用本轮已有版本/目录标识，`TARGET` 使用已授权的根入口。安全依赖、证据和工作报告写入项目根目录下的 `.runtime/security-acceptance`，正式 H5 报告写入 `.runtime/docs`。以下脚本支持 Python 3.9+。

OPC 验收执行下列每条 `scan`/`probe` 后，先检查已保存的结果；识别到安全问题或命中风险/规则立即交主 Agent 询问，取得选择前不执行后续检测请求。选择跳过后省略余下 `scan`/`probe` 和整改复验，仅复用最新报告或执行 `report` 补齐产物。

```bash
S="$(pwd)/skills/volcengine-app-verify/volcengine-security-penetration"
python3 "$S/scripts/bootstrap.py" --work "$PROJECT/.runtime/security-acceptance/runtime" --project-root "$PROJECT"
PY="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["python"])' "$PROJECT/.runtime/security-acceptance/runtime/runtime.json")"
"$PY" "$S/scripts/detect.py" select --runtime "$PROJECT/.runtime/security-acceptance/runtime/runtime.json" --work "$PROJECT/.runtime/security-acceptance/evidence" --project-root "$PROJECT"
"$PY" "$S/scripts/detect.py" scan --runtime "$PROJECT/.runtime/security-acceptance/runtime/runtime.json" --work "$PROJECT/.runtime/security-acceptance/evidence" --project-root "$PROJECT" --target "$TARGET" --authorization "$PROJECT/.runtime/security-acceptance/authorization.json" --version "$VERSION"
"$PY" "$S/scripts/detect.py" probe --work "$PROJECT/.runtime/security-acceptance/evidence" --project-root "$PROJECT" --target "$TARGET" --authorization "$PROJECT/.runtime/security-acceptance/authorization.json" --version "$VERSION"
"$PY" "$S/scripts/detect.py" report --evidence "$PROJECT/.runtime/security-acceptance/evidence" --output "$PROJECT/.runtime/security-acceptance/report/$RUN_ID" --project-root "$PROJECT"
mkdir -p "$PROJECT/.runtime/docs"
cp "$PROJECT/.runtime/security-acceptance/report/$RUN_ID/安全渗透测试报告.html" "$PROJECT/.runtime/docs/security-penetration.html"
```

`bootstrap.py` 固定 Nuclei 3.11.1、PyYAML 6.0.2 和模板提交。使用 `--nuclei`、`--templates`、`--python` 可复用已验证依赖；模板提交变化须显式传入完整 `--template-ref`。选择特定模板或组件 CVE 时重复传入 `select --include`，不凭技术识别结果宣称漏洞存在。

`scan` 或 `probe` 已保存合法目标上下文后返回非零时，仍从现有证据生成报告，保留失败状态与缺口。前置授权或环境条件不满足、或报告生成失败时，向主流程交回阻塞原因和所需条件，恢复后完成检测及报告交付。每次选择、扫描、补查及报告使用新的目录；不覆盖旧证据。OPC 验收整改复验须先取得上述“修复”选择，整改后使用同样模板重新执行并人工比较；用户选择“跳过”后只复用当前报告，必要时从已有证据生成 HTML/ZIP，报告生成不发送目标请求。当前不提供自动基线对比。

报告模板位于本技能的 `assets/index.html`，离线依赖位于 `assets/assets/` 和 `assets/_shared/`。生成脚本在项目运行目录读取模板并复制这些依赖，保持工作报告的相对资源引用，同时自动导出已内嵌样式、脚本、字体、图表和下载附件的单文件 HTML。复制同版单文件报告不发送目标请求。

## 结果规则

- 仅执行审核后的 GET/HEAD/OPTIONS，配置限速 5 请求/秒、并发 2；关闭重定向、外部回连、自动更新与云上传。
- 将规则匹配视作待复核线索。确认问题必须引用实际证据；响应头加固与技术识别单独呈现。
- 风险描述分别说明验证事实、触发条件、潜在影响、评级依据和验证边界；整改建议附可执行的复测验收条件。合并同一入口或组件的重复线索，不将指纹、文档公开或响应头缺失直接等同于可利用漏洞。
- 配置、文件、日志、调试和只读漏洞检查只有在清单、签名、进度、请求与响应证据完整且零匹配时才能显示绿勾。检测结果只包含有请求或匹配记录的项目，分别标明执行失败、证据不足或需进一步复核；未执行和执行状态待确认的方向单列于未覆盖范围，不计入已执行数量。补查检查独立判断。
- 绿色只描述对应范围，不等于整体安全通过。报告显式列出执行错误、统计差异、跳过模板及未覆盖登录态等范围。
- 分享包仅包含脱敏的结构化事实、报告、离线资源和哈希。原始响应正文、提取的秘密、请求头、真实地址、模板内容和运行路径留在 `.runtime/security-acceptance/evidence`。

源码静态扫描与修复前后代码比较沿用 [volcengine-cloud-security-detection](../../volcengine-app-prepare/volcengine-cloud-security-detection/SKILL.md)。插件目录不存放实际目标地址、凭据、扫描结果或演示报告；运行环境、原始证据、外置资源及 ZIP 写入项目运行目录，面向用户的单文件报告写入应用源码 `.runtime/docs`。独立检测未指定项目时沿用户指定输出位置处理。
