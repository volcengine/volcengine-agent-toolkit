---
name: volcengine-cloud-security-detection
description: Scan code, enforce evidence-based acceptance and generate offline reports. Use for code security checks, repair validation or scan demos. Do not use for penetration testing.
---

# 火山引擎云安全智能检测

执行「范围盘点 → 检测 → 逐项复核 → 按需修复与复扫 → 验收门禁 → 离线展示」。所有模型遵守同一执行顺序与验收条件，不因模型能力、经验判断或单轮对比得分省略步骤。所有命令中的 `SKILL_DIR` 指本文件所在目录；示例中的 `<项目根目录>` 替换为本次应用源码根目录的实际绝对路径。OPC 运行资料保存在项目根目录下的 `.runtime`，独立检测没有应用项目时使用用户指定的工作目录。

由 volcengine-app-prepare 调用时，测试子 Agent 负责读取、扫描、复核、复扫/gate 与结果/报告，开发子 Agent 负责代码修复；候选扫描与修复不得并发，主 Agent 只接收短结论及引用、调度和展示。运行中 Agent 复用与不能续跑时的 fresh context 替代交接沿[prepare 并行分工](../references/parallel-development.md)，不 fork 父历史、不要求嵌套 spawn。独立检测入口仍按本技能原顺序执行，本分工不扩展到 volcengine-app-verify。

## 必须按序执行的约束

1. **固定范围。** 记录实际项目、源码目录、语言、框架、输入入口、危险操作和适用检查。默认三条规则只覆盖特定 Flask 路径，零命中不能代替认证、授权、秘密、依赖和配置等补查。脚本的候选后缀清单不是任意语言的完整识别器；须核对实际业务文件，不能因未识别而漏记。
2. **执行并对账。** 执行 `scan`，核对独立候选清单、实际扫描集合和哈希，包括 `.gitignore` 中的业务文件。适用规则缺失、漏扫、skipped、执行错误或证据冲突都不得进入通过结论。显式排除必须有 `pattern`、`reason`、已有 `authorization_ref`，保留在报告；不能靠缩小目标、删除规则或增加忽略项隐藏问题。
3. **全量复核。** 执行 `check_review.py init`，保留全部生成的检查、当前命中和基线命中，不删项、重复或修改原始身份。按下表逐项完成补查；关闭命中必须填写 `source`、`sink`、`analysis`、`reason`、带哈希的证据和可追溯 `reviewer` / `authority_ref`。仅写“误报”“已修复”或引用自身 review/gate 不算证据。
4. **修复与复验。** 修复后使用同一 `target`、`source_root`、范围、引擎版本和规则哈希复扫，逐条对应基线。必须执行真实正常/异常功能回归并核对测试源哈希；删除接口、弱化断言或命中消失不能代替安全修复。已授权的功能移除仍须说明业务契约变化并验证，删除基线文件须记录 `removal_authorization_ref`。
5. **运行门禁并交付。** OPC 开发期已按[用户选择](../references/sdlc-scan.md#返工后的用户选择与完成条件)明确跳过时沿用最新报告与原 gate 状态结束该项扫描；其余路径执行 `check_review.py gate`。**只有本次 gate 退出 0 且 `gate.json.status=pass`，才可声明“本次源码范围验收通过”**。不得手工写入通过状态或绕过校验器；`scan`/`report` 退出 0、零命中、页面绿色和口头“已检查”都不能代替门禁。交付时复用最新报告，必要时仅从已有证据生成并核对 HTML、Markdown、JSON、ZIP 的状态和统计一致。

| 必须保留的检查 ID | 复核内容 |
|---|---|
| `scope` | 全部语言/框架、规则适用性、实际业务文件、扫描对账和排除边界；必须 `verified` |
| `flows` | 不可信入口到 SQL、命令、反序列化等适用危险操作，含别名、封装和跨函数路径 |
| `access` | 本次源码的认证、授权、租户/对象隔离和信任边界 |
| `secrets_outputs` | 凭据、日志和制品输出隔离；沿用已批准的模型 Key 缓存例外 |
| `dependencies_config` | 适用依赖、镜像、构建和部署配置、权限、调试开关及端口 |

除 `scope` 外，不适用项可填 `not_applicable`，但必须有具体理由和可核验的范围证据。未运行、执行失败、证据不足维持 `pending` 并单列未覆盖范围，不能显示为已检测或绿色通过。详细填写规则见 [强制复核与门禁](references/review-gate.md)。

## 固定轮次编排

OPC 开发阶段识别到安全风险或漏洞后的用户询问、按选择修复及跳过后的完成条件统一按[开发阶段安全扫描](../references/sdlc-scan.md#返工后的用户选择与完成条件)执行。工具保持真实 scan/review/gate 结果；用户跳过由主流程记录处置和扫描完成，保留当前报告及风险。独立检测仍按本技能的证据门禁执行。

OPC 项目默认用 `scripts/round.py` 执行首轮扫描；用户明确选择修复后再执行一轮修复及复扫：

```bash
# 首轮：一次扫描 + 并行依赖审计 + 按规则分组生成 triage.md
python3 "$SKILL_DIR/scripts/round.py" scan \
  --target "<项目根目录>/.runtime/staging" --output "<项目根目录>/.runtime/security/before" \
  --rules "<项目根目录>/.runtime/rules.yml" --semgrep "<项目根目录>/.runtime/security-env/bin/semgrep" \
  --pip-audit "<项目根目录>/.runtime/security-env/bin/pip-audit" --requirements "<项目根目录>/.runtime/staging/requirements.txt"

# 修复后：一次复扫 + 正常/异常回归 + 自动 init 待复核清单
python3 "$SKILL_DIR/scripts/round.py" rescan \
  --target "<项目根目录>/.runtime/staging" --output "<项目根目录>/.runtime/security/after" \
  --baseline "<项目根目录>/.runtime/security/before" \
  --rules "<项目根目录>/.runtime/rules.yml" --semgrep "<项目根目录>/.runtime/security-env/bin/semgrep" \
  --tests "<项目根目录>/.runtime/runtime/bin/python" -B -m unittest discover -s tests -v
```

环境只准备一次，规则一次写全；首轮不完整直接退出 2，不进入复核。命中按规则分组批量复核，同一规则同一模式共用一次分析但每条保留独立行号与哈希证据；识别到安全风险或漏洞先交主流程询问用户，用户选择修复后集中修复并只复扫一次，仍有风险或漏洞再次询问用户。`round.py` 只编排，扫描、报告和门禁仍由 `detect.py` 与 `check_review.py` 完成。

## 停止条件与证据失效

出现以下任一情况，停止验收并报告具体缺口；有已批准的等价方法时补齐证据后重跑，不把“工具不可用”改成“不适用”：

- 缺依赖、权限、适用语言/规则覆盖，或存在漏扫、skipped、执行错误；原始 JSON、SARIF、摘要的规则/文件/行号、源码片段或哈希不一致。
- 检查或命中未复核、处置缺证据，或无法判断复杂数据流、功能保持及豁免合理性；保留待复核并取得有能力的实质复核。
- 修复回归未执行、失败、零用例、全跳过、计数不可核验，或必需正常/异常测试未实际通过；源码或测试源与执行证据不一致。
- 前后扫描项目、目标、范围、引擎或规则不同；当前源码、测试、扫描/基线证据、复核记录或校验器变化，仍试图复用旧门禁。

证据变化后在项目运行目录建立新的运行记录，重新执行受影响的扫描、回归、`init`、复核和 `gate`，保留历史记录；不覆盖旧清单或手工改哈希以凑通过。schema 1 和 `purpose=demo` 记录仅用于历史回放/样例展示，不能用于当前项目 gate。门禁只核对证据形式与一致性，不能独立证明语义分析、测试断言或授权来源正确，也不能证明不存在漏洞。

## 准备

1. 确认实际源码目录、语言与框架。内置规则覆盖 Python Flask 请求输入进入动态 SQL、`shell=True` 命令、不可信 `pickle.loads` 三种路径；其他语言/框架提供适用的本地 YAML 规则，使用 `--rules`。不能把未覆盖语言记为安全通过。
2. 将运行环境与额外检查证据放在项目运行目录；OPC 面向用户的单文件报告按[统一目录](../references/project-boundary.md#h5-报告统一目录)保存到 `.runtime/docs/source-security.html`。OPC 应用扫描只复制当前应用源码及必要配置、前端资源和依赖声明，按[扫描输入范围](../references/sdlc-scan.md#代码静态检测与报告默认执行)排除非业务文件；已有 `.runtime/staging` 副本符合此范围时复用。从 scan 到 gate 保持该副本不变。修复时保留基线证据，再更新同一暂存目录并复扫，以保持 target/source_root 与比较契约一致。独立扫描遇到并发改写时同样使用隔离副本。
3. 默认检测会保存原始输出和源码快照。先确认输入与基线不含真实 Key/AKSK；可能含秘密时，先使用不回显、不落原值的工具完成检查，记录脱敏结论，缺安全输出能力则停止。脱敏副本的通过不能证明原文无秘密。模型 Key 项目外原生缓存的已批准例外保持，缓存不进入扫描输入、模型上下文或制品。
4. 如未有兼容的检测环境，执行：

   ```bash
   python3 "$SKILL_DIR/scripts/bootstrap.py" --env "<项目根目录>/.runtime/security-env"
   ```

   脚本固定安装依赖，保存完整安装日志；Python 低于 3.10 时通过 uv 准备 Python 3.12。可用 `--uv /path/to/uv` 复用现有安装器。扫描和报告脚本自身只使用 Python 标准库。

   bootstrap 与 scan 共用运行配置：日志、设置与版本缓存写入本次项目运行目录运行目录；优先保留已配置的可信 CA 文件，缺省从扫描器 Python 环境的 certifi 获取。需要企业 CA 时，两者均可传 `--ca-bundle /path/to/trusted.pem`。证书不可用、目录不可写或启动超时均保留失败记录，不关闭证书校验或修改用户全局设置。

## 单次检测与展示

```bash
python3 "$SKILL_DIR/scripts/detect.py" scan \
  --target "<项目根目录>/.runtime/staging" \
  --output "<项目根目录>/.runtime/security/before" \
  --semgrep "<项目根目录>/.runtime/security-env/bin/semgrep"
```

默认产生 `report/index.html` 和 `report.zip`，以及 `raw.json`、`results.sarif`、`manifest.json`、`summary.json`、`sources.json`、规则快照与执行日志。打开 HTML 即可查看真实风险、行号、源码高亮与原始证据，支持搜索、录屏模式、全屏和结果回放。页面与依赖全部离线可用。

OPC 中以上扫描运行目录保留在项目运行目录，正式展示和交接使用 `.runtime/docs/source-security.html`。扫描/复核完成或需交用户选择时，按[源码报告导出](../references/sdlc-scan.md)仅复制本轮已生成的单文件 `report/线上安全检测报告.html`；同版本正式报告直接复用，必要时仅从已有证据在项目运行目录生成报告，不重新扫描。单文件已内嵌样式、脚本、字体、图表和下载附件；外置资源、`report.zip` 和原始运行记录继续在项目运行目录。

报告模板位于本技能的 `assets/index.html`，页面依赖位于 `assets/assets/` 和 `assets/_shared/`。生成脚本只复制这些报告资源，并保持相对引用；规则、环境依赖清单和演示代码不复制到报告中。报告遵守[固定模板与成品完整性](../../volcengine-infra-validate/references/execution-contract.md#报告展示)：禁止在模板或生成后的 HTML 中手工追加、删除或修改 HTML、CSS、脚本和页面模块，不能为用户跳过决定另加顶部说明或摘要。决定仅通过正式支持的数据字段生成；没有对应字段时写入既有确认记录、执行记录或 checklist。正式单文件与本轮生成器产物逐字节核对一致后再展示和交接。

- 命令退出 0 仅表示检测执行完整；退出 2 表示错误、漏扫、跳过、空目标、证据不一致或无有效回归。输出另有 `acceptance_status`，未复核默认 `review_required`；命中数另见 `summary.json`。
- 脚本默认排除任意层级的 `.runtime/`、`.venv/`、`node_modules/` 及 `*.log` 文件，排除原因和本规范来源保留在清单与报告中。额外排除非业务内容时传 `--scope /absolute/path/scope.json`，`round.py scan/rescan` 同样支持；每项必须包含相对 `pattern`、`reason`、`authorization_ref`。排除项不能记为已检测，不允许据此隐藏业务问题。
- 扫描器接收独立清单中的显式文件路径，避免再次遍历项目目录，并纳入被 Git/默认忽略规则隐藏的测试和业务源码。排除范围由 `--scope` 决定；原始结果仍与清单逐项对账，文件漏扫、规则缺失或解析错误继续阻止通过。
- 版本检查最多 15 秒；完整扫描与回归各默认 300 秒，可用 `--timeout`、`--test-timeout` 调整，均须放在 `--tests` 前。超时终止本次进程树，生成 incomplete 报告和错误证据，不将未完成扫描记为零风险或自动更换目标重试。
- Python 文件同时执行纯语法解析，避免容错解析将残缺源码记为完整检测；默认使用调用脚本的解释器。项目使用不同 Python 版本时传 `--syntax-python /path/to/project/python`，不会执行或导入被检测源码。
- 不完整结果仍生成页面并明确标示，不能将其零命中记为通过。
- 单次检测不展示虚构的修复或回归结果。
- 修复需在用户授权范围内实施，结合上下文核实命中，避免为了归零删除功能或隐藏告警。扫描脚本不会自动修改目标源码。

## 修复后复扫与比较

保存修复前结果，再修改源码并复扫：

```bash
python3 "$SKILL_DIR/scripts/detect.py" scan \
  --target "<项目根目录>/.runtime/staging" \
  --output "<项目根目录>/.runtime/security/after" \
  --baseline "<项目根目录>/.runtime/security/before" \
  --semgrep "<项目根目录>/.runtime/security-env/bin/semgrep" \
  --tests "<项目根目录>/.runtime/runtime/bin/python" -B -m unittest discover -s tests -v
```

`--tests` 必须放在末尾，其后的参数作为测试进程的参数数组执行，工作目录是检测目标目录（文件目标则为其父目录）；不经过 shell。仅做首轮诊断扫描时可省略，修复验收必须提供。使用项目原有运行时和真实测试，启用 verbose 输出以记录实际通过的测试名。

- 对比项目目标、根目录、范围、引擎版本、规则哈希和检测完整性；只有条件一致时，才展示“本轮未再命中 / 仍有命中 / 本轮新增”。预制样本的跨目录对比仅用于演示，不能用于项目验收。
- 按规则、相对文件、函数与命中代码配对，忽略单纯行号移动。代码变化可能表现为旧命中消失与新命中出现；人工结合差异判断。
- 对比显示保存时的源码快照，不重新读取已修改的基线源码。零命中只表示本轮规则范围内未匹配，不能证明项目不存在漏洞。
- 回归要求退出 0 且 unittest/pytest 日志有非零实际执行数量。零用例、全跳过、未知计数为 `insufficient`；修复验收须在 `behavior.positive_tests` 和 `behavior.negative_tests` 各列至少一个实际通过的正常/异常测试名，全部必需用例须完成。选定 Python 测试源哈希必须与执行时一致；其他框架、非 Python 测试或隐式外部依赖先提供可核验适配，不能仅凭退出 0 算回归通过。

扫描后生成待复核清单，并在完成复核后运行硬门禁（首轮无基线时省略两处 `--baseline`）：

```bash
python3 "$SKILL_DIR/scripts/check_review.py" init \
  --run "<项目根目录>/.runtime/security/after" --baseline "<项目根目录>/.runtime/security/before"
# 按 references/review-gate.md 填写 after/review.json，再执行：
python3 "$SKILL_DIR/scripts/check_review.py" gate \
  --run "<项目根目录>/.runtime/security/after" --baseline "<项目根目录>/.runtime/security/before"
```

`init` 只生成 `pending`，不授予通过；重复运行不覆盖已有复核。`checks` 只能据实记 `verified` / `not_applicable`；当前命中只有有证据的 `false_positive` 可关闭，真实风险保持 `confirmed` 并修复复扫，不能直接把仍命中的记录标为 `fixed`。基线命中只有结合当前代码、复扫和回归证明修复后，才可记 `fixed`。

门禁核对当前候选清单与源码哈希、JSON/SARIF/摘要逐条一致性、规则和证据哈希、清单完整性、命中复核字段及回归绑定。`review_required` / `blocked` 均为未通过，修复具体原因后重跑。之后用 `report` 重新生成，页面、Markdown、下载 JSON 和 ZIP 均包含同一验收状态及未覆盖范围。

从已保存的证据重新生成展示，无需重新扫描：

```bash
python3 "$SKILL_DIR/scripts/detect.py" report \
  --run "<项目根目录>/.runtime/security/after" \
  --baseline "<项目根目录>/.runtime/security/before" \
  --output "<项目根目录>/.runtime/security/review"
```

**生成报告时核对“通过”区域的名称与规则 ID 对应关系。** 优先使用规则的描述性标题；缺少标题时显示规则 ID，不统一替换成“安全规则检查”。不同规则使用同一标题时，附上各自规则 ID，保留真实检查数量。网页、单文件 HTML 和 ZIP 中的展示保持一致。

## 视频演示自检

```bash
python3 "$SKILL_DIR/scripts/detect.py" demo \
  --output "<项目根目录>/.runtime/security-demo" \
  --semgrep "<项目根目录>/.runtime/security-env/bin/semgrep" \
  --python "<项目根目录>/.runtime/security-env/bin/python"
```

在隔离目录展开预制风险/修复样本，实际运行两轮检测及 7 项正常/异常输入回归。页面明确标记“预制样本实测”，不伪装为自动修复或在线云服务。演示代码以 `.py.txt` 保存，避免其被普通仓库检测误判为业务源码；不部署风险样本。

Demo 的 3→0 命中和 7 项回归仅证明预制样本流程可运行；未完成项目复核时仍显示待复核，不能作为业务项目安全验收或模型能力排名的证据。

交付前打开生成页，核对数据与证据一致，验证 1920×1080 录屏、窄屏、风险切换、搜索、对比、回放及证据导出。展示名称统一为“火山引擎云安全智能检测”，页面产品区域不放检测引擎名称或版本标签；原始执行证据保留实际依赖与命令。

报告生成后按[报告展示](../../volcengine-infra-validate/references/execution-contract.md#报告展示)主动打开本轮 HTML 并核对可见，单独记录展示结果。源码 gate 完成和报告生成不代替报告展示；在完整 OPC 流程中，正常完成展示后再交接后续步骤。

最终给出 HTML、ZIP、明确检测范围、执行状态、当前门禁状态、命中处置、实际回归数量及未覆盖项。未完成项单列，并区分未运行、执行失败和证据不足；原始敏感标识、真实凭据不得进入对外页面、下载和分享包。只根据实际记录给结论，不编造检查、修复、测试、覆盖率或总体“安全通过”。
