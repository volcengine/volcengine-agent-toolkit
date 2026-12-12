# 开发阶段安全扫描

Prepare 中由测试子 Agent 读取本规范及检测子技能，执行基线/候选 scan、复核、必要复扫与 gate，独占写结果和报告。开发子 Agent 负责代码/依赖/脚本修复；扫描期间开发不改候选，修复期间测试停止该候选扫描，交回后沿现有轮次继续。主 Agent 只接收失败简报、gate 结论与报告引用并负责展示，不读取原始日志或自行扫描；Agent 复用/替代沿[并行分工](parallel-development.md)。本分工不改变独立安全检测入口或 volcengine-app-verify 策略。

## 基础检查

随步骤 4 集中检查一次本次改动和实际候选制品；V2 在步骤 2 先执行基线扫描并修复阻断项，本步骤对最终源码复核：

- 源码、配置、前端产物与归档的秘密隔离；弱密码、鉴权、调试开关、公开端口、参数化查询和日志脱敏。
- 实际依赖及交付制品的已知漏洞，不为扫描构建业务镜像。优先使用项目已有扫描器和有效缓存；依赖/制品未变且证据有效时复用，变更后扫描受影响内容。影响交付的发现修复后复查。
- 依赖和数字素材的商用许可、必要署名/NOTICE 等义务。选用许可明确的成熟组件，授权问题按实际影响处理。[安全与版权规范](engineering-standards.md#安全与版权)

秘密检查在工具内完成，原值不进入模型、输出、报告或制品。可能含秘密的输入先做不回显、不保存原值的检查；脱敏副本不能作为原源码无秘密的证据。模型 API Key 原生项目外存储沿临时豁免，AK/SK 与 STS 沿原保管要求。[模型凭据规范](model-access.md)

工具已有可用能力时直接使用，只记录范围、结果和未覆盖项；工具缺失先采用已批准的等价方法，必需检查仍无法完成时报告阻塞。报告与运行资料写入项目外 `W`，正式 checklist 保留脱敏结论。

## 代码静态检测与报告（默认执行）

开发完成后默认对业务源码执行静态检测、修复前后对比并生成离线可视化报告，使用[云安全智能检测](../volcengine-cloud-security-detection/SKILL.md)。现有隔离环境可用时复用，否则通过 `scripts/bootstrap.py` 准备；`scripts/detect.py` 执行 scan/report/demo。输入确认不含真实 Key/AKSK 后，复用构建阶段的 `W/staging` 源码副本，从扫描到复核门禁保持该副本不变；报告写入另一独立目录。运行配置、可信 CA、显式文件清单与超时处理沿该技能的统一规则执行，避免扫描用户项目目录及依赖全局缓存权限。

### 固定轮次编排

扫描按固定轮次一次编排，不临场决定下一步。使用 `volcengine-cloud-security-detection/scripts/round.py`：

依赖选定后先独立审计，再昂贵离线 wheel/归档。`ROUND` 指上述内嵌脚本（项目 `.trae/skills/volcengine-cloud-security-detection/scripts/round.py` 为同源符号链接）；`LOCK/AUDITOR/EARLY` 为实际锁文件、审计器与项目外结果目录，最终扫描使用实际 `STAGING/RULES/SEMGREP/FINAL`：

```bash
python3 "$ROUND" audit --requirements "$LOCK" --pip-audit "$AUDITOR" --output "$EARLY"
python3 "$ROUND" scan --target "$STAGING" --rules "$RULES" --semgrep "$SEMGREP" \
  --output "$FINAL" --requirements "$LOCK" --audit-run "$EARLY"
```

首条在离线归档前执行，默认 300 秒有界；正常发布要求退出 0，漏洞或不完整退出 2。仅查询公共漏洞库，不调用应用/模型。第二条在候选源码齐备后执行一次，仅复用扁平、全量固定版本且锁 SHA 完全一致的审计，并核对报告 SHA，证据沿已有 `round.json` 保存；变化或缺证据不复用。原未传 requirements 的调用保留可选审计兼容行为，不新增参数、框架或状态文件。

1. **一次准备。** 复用已有隔离环境；缺环境时只 bootstrap 一次。项目规则 YAML 一次写全，覆盖实际语言与文件类型，不先用默认三条规则起步。
2. **一次扫描。** 对候选执行一次 semgrep，按上述 requirements/audit-run 复用有效早期审计，不重复全局依赖测试；未复用时沿原支持的审计路径。命中按规则分组写入 `triage.md`；漏扫、skipped 或执行错误退出 2，先修范围/规则，不进入复核。
3. **一次批量复核。** 同一规则、同一模式的命中共用一次分析，但每条保留自己的行号与源码哈希证据。全部命中在同一轮内给出 confirmed / false_positive 结论。
4. **一次修复。** 测试交缺陷引用，由开发集中修完本轮所有 confirmed 命中并交回候选，不边扫边改。
5. **一次复扫。** `round.py rescan --baseline <首轮目录>` 对同一目标、同一规则、同一引擎版本复扫一次，自动生成待复核清单；真实正常/异常回归随复扫一起执行。
6. **一次门禁。** 填写 `review.json` 后执行 `check_review.py gate`。只有本轮 gate 退出 0 且 `gate.json.status=pass` 才记该源码范围完成；零命中、报告成功、零用例或旧证据不能代替门禁通过。默认产出 `W` 下的 `report/index.html` 与 `report.zip`，正式 checklist 记录脱敏摘要、报告路径和 gate 结论；基础检查与静态检测分别记录，互不替代。

固定两轮封顶：首轮诊断 + 修复后复扫。复扫后仍有 confirmed 命中时，说明修复不完整，先补齐修复再一次复扫，并记录原因，不做逐条复扫。禁止项：边扫边改、逐条修复逐条复扫、每轮临时搭环境、每轮重装依赖、先用默认规则扫描再补规则。实测参考：单轮 semgrep 4 到 7 秒，`pip-audit` 依赖网络通常数十秒；8 分钟耗时主要来自规则返工与逐条复核，而不是扫描本身。

测试生成本轮报告并返回短结论和引用，主 Agent 按[报告展示](../../volcengine-infra-validate/references/execution-contract.md#报告展示)主动打开 HTML 并核对展示后交接。既有记录分别保留源码 gate 和报告展示结果，不能只展示交付说明或保存报告路径。
