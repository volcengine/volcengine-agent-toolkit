/* Offline view of actual detection evidence. No network requests or automatic repair. */
(() => {
  "use strict";
  const data = window.SCAN_DATA;
  const $ = (selector) => document.querySelector(selector);
  const $$ = (selector) => [...document.querySelectorAll(selector)];
  if (!data?.current?.summary || data.schema_version !== 1) {
    $("#incomplete-note").hidden = false;
    $("#incomplete-note").textContent = "未能加载检测记录，请保留页面与 assets 文件夹的相对位置。";
    return;
  }
  const escape = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const text = (value) => Array.isArray(value) ? value.join(" / ") : String(value ?? "");
  const icon = (name) => `<svg aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const baseline = data.before;
  const origin = baseline || data.current;
  const items = origin.summary.findings.map((item, index) => ({ ...item, id: index }));
  const title = (item) => text(item.metadata?.title) || item.rule_id;
  const state = { stage: 0, selected: 0, query: "", playing: false, start: 0, frame: null,
    chart: null, evidence: "summary", version: "current", lastFocus: null, toastTimer: null };
  const available = baseline ? [0, 1, 2, 3] : [0, 1, 3];
  const selected = () => items.find((item) => item.id === state.selected);
  const complete = (record) => record.manifest.scan_status === "completed";
  const accepted = (record) => record.acceptance?.status === "pass";
  const verdict = (record) => ({ pass: "保存时范围验收通过", review_required: "待复核", blocked: "验收阻塞", incomplete: "覆盖不完整" }[record.acceptance?.status] || "待复核");
  const record = () => state.stage === 3 ? data.current : origin;
  const num = (value) => Number(value || 0).toFixed(2);

  function highlight(line) {
    const regex = /("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|#.*$|\b(?:def|with|as|return|import|from|try|except|if|else|not|or|in|True|False|None|const|let|function|async|await)\b|\b\d+\b)/g;
    let result = "", index = 0;
    for (const match of line.matchAll(regex)) {
      result += escape(line.slice(index, match.index));
      const token = match[0];
      const kind = /^["']/.test(token) ? "string" : token.startsWith("#") ? "comment" : /^\d+$/.test(token) ? "number" : "keyword";
      result += `<span class="token-${kind}">${escape(token)}</span>`;
      index = match.index + token.length;
    }
    return result + escape(line.slice(index));
  }

  function block(item, version) {
    const source = (version === "before" ? baseline : data.current)?.sources?.[item.file];
    if (source == null) return [];
    const lines = source.split("\n");
    let start = Math.max(0, (item.start_line || 1) - 9), end = Math.min(lines.length, (item.end_line || 1) + 8);
    if (item.function) {
      const index = lines.findIndex((line) => new RegExp(`^\\s*(?:async\\s+)?def\\s+${item.function.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*\\(`).test(line));
      if (index >= 0) {
        start = index;
        const indent = lines[index].match(/^\s*/)[0].length;
        end = lines.findIndex((line, i) => i > index && line.trim() && line.match(/^\s*/)[0].length <= indent);
        if (end < 0) end = lines.length;
        if (start > 0 && lines[start - 1].trim().startsWith("@")) start--;
      } else if (version === "current" && baseline) return [];
    }
    while (end > start && !lines[end - 1].trim()) end--;
    return lines.slice(start, Math.min(end, start + 60)).map((line, index) => ({ line: start + index + 1, text: line }));
  }

  function code(item, version, diff = false) {
    let rows = block(item, version);
    const isOrigin = version === (baseline ? "before" : "current");
    const original = new Set(block(item, baseline ? "before" : "current").map((row) => row.text));
    if (state.stage === 1 && !diff && !item.function) rows = rows.filter((row) => row.line >= item.start_line - 5 && row.line <= item.end_line + 5);
    const label = diff ? (version === "before" ? "基线代码" : "本轮代码") : item.file;
    if (!rows.length) return `<div class="code-frame"><div class="code-toolbar">${escape(label)}</div><div class="empty-detail"><p>没有对应源码快照或该函数已移除，请核对实际代码变更。</p></div></div>`;
    return `<div class="code-frame"><div class="code-toolbar"><span class="file-name ${diff ? (version === "before" ? "before-label" : "after-label") : ""}">${icon("code")}${escape(label)}</span><span class="code-context">${diff ? escape(item.file) : "检测时的源码快照"}</span></div><div class="code-lines" tabindex="0" aria-label="${escape(label)}代码">${rows.map((row) => {
      const danger = isOrigin && row.line >= item.start_line && row.line <= item.end_line;
      const changed = diff && version === "current" && !original.has(row.text);
      return `<div class="code-row${danger ? " danger" : ""}${changed ? " safe" : ""}"><span class="line-number">${row.line}</span><span class="code-text">${highlight(row.text)}</span>${danger && !diff ? `<span class="line-marker">${icon("alert")}风险命中</span>` : ""}</div>`;
    }).join("")}</div></div>`;
  }

  // Security scan outcomes are limited to the selected rules and saved scanned sources.
  function passedItems(r) {
    const m = r?.manifest, raw = r?.raw, sarif = r?.sarif, summary = r?.summary;
    if (!m || !raw || !sarif || !summary || m.scan_status !== "completed" || summary.scan_status !== "completed" || m.exit_code !== 0 || !Array.isArray(m.scanned_paths) || !m.scanned_paths.length || (m.errors || []).length || (raw.errors || []).length || (m.skipped || []).length || (raw.paths?.skipped || []).length || (raw.skipped_rules || []).length) return [];
    const runs = sarif.runs;
    if (!Array.isArray(runs) || !runs.length || !Array.isArray(summary.findings) || !Array.isArray(raw.results) || !runs.every(run => Array.isArray(run.results) && Array.isArray(run.tool?.driver?.rules))) return [];
    const catalog = [...new Map(runs.flatMap(run => run.tool.driver.rules).map(rule => [rule.id, rule])).values()];
    const results = runs.flatMap(run => run.results);
    if (!catalog.length || catalog.some(rule => typeof rule.id !== "string" || !rule.id.trim()) || catalog.length !== m.rule_count || summary.finding_count !== summary.findings.length || raw.results.length !== summary.finding_count || results.length !== summary.finding_count) return [];
    const matched = new Set([...summary.findings.map(item => item.rule_id), ...raw.results.map(item => item.check_id), ...results.map(item => item.ruleId)]);
    if ([...matched].some(id => !catalog.some(rule => rule.id === id))) return [];
    const labels = { "CWE-78": "命令注入检查", "CWE-89": "SQL 注入检查", "CWE-502": "不安全反序列化检查", "CWE-95": "动态代码执行检查", "CWE-79": "跨站脚本检查", "CWE-319": "明文传输检查", "CWE-918": "服务端请求伪造检查", "CWE-22": "路径遍历检查", "CWE-798": "硬编码凭据检查", "CWE-327": "不安全加密检查" };
    const checks = catalog.filter(rule => !matched.has(rule.id)).map(rule => {
      const tags = rule.properties?.tags || [], cwe = tags.map(tag => String(tag).match(/CWE-\d+/)?.[0]).find(Boolean);
      const description = rule.fullDescription?.text || rule.help?.text || "本轮所选规则在已扫描源码中未命中。";
      const candidates = [rule.properties?.metadata?.title, rule.properties?.title,
        labels[cwe], rule.shortDescription?.text, rule.name];
      // Generated SARIF descriptions are not descriptive titles. Preserve the rule's identity.
      let title = candidates.find(value => typeof value === "string" && value.trim()
        && !/^Semgrep Finding:/i.test(value.trim()) && value.trim() !== "安全规则检查")?.trim() || rule.id;
      if (rule.id.endsWith("html-assignment-review")) title = "HTML 赋值注入检查";
      if (rule.id.endsWith("insert-html-review")) title = "HTML 插入注入检查";
      return { title, description, ruleId: rule.id };
    });
    // Several distinct rules can share a CWE or supplied title; do not merge their outcomes.
    const counts = new Map();
    checks.forEach(check => counts.set(check.title, (counts.get(check.title) || 0) + 1));
    return checks.map(check => ({ ...check,
      title: counts.get(check.title) > 1 ? `${check.title}（${check.ruleId}）` : check.title }));
  }

  function renderPassed() {
    const checks = passedItems(record());
    $("#passed-panel").hidden = state.stage !== 0;
    $("#passed-count").textContent = checks.length;
    $("#passed-items").innerHTML = checks.length ? checks.map(check => `<div class="passed-item"><span class="passed-icon">${icon("check")}</span><div><strong>${escape(check.title)}</strong><p title="${escape(check.description)}">所选规则扫描完成，本轮未命中。</p></div></div>`).join("") : '<p class="passed-empty">当前没有可展示的安全扫描通过记录，请查看风险清单与检测状态。</p>';
    $("#passed-note").textContent = "通过仅表示本轮所选安全规则在已扫描源码中未命中；不涵盖未选规则、未扫描范围或人工复核，整体源码验收仍以门禁记录为准。";
  }

  function metrics() {
    const r = record(), m = r.manifest, count = r.summary.finding_count;
    const allComplete = complete(r) && complete(data.current);
    const failedRecord = !complete(data.current) ? data.current : r;
    const cards = [
      ["风险命中", count, "处", complete(r) ? (count ? "待核实与处理" : `本轮规则零命中 · ${verdict(r)}`) : "检测不完整", count ? "risk" : accepted(r) ? "clean" : "", "shield"],
      ["已检测文件", m.scanned_paths.length, "个", `${m.rule_count} 条检测规则`, "", "code"],
      [state.stage === 3 && baseline ? "复扫耗时" : "检测耗时", num(m.elapsed_seconds), "秒", "实际执行记录", "", "clock"],
      ["检测错误", m.errors.length, "个", `跳过 ${m.skipped.length} 个文件`, m.errors.length ? "risk" : "", "check"]
    ];
    $("#metrics").innerHTML = cards.map(([label, value, unit, note, kind, symbol]) => `<article class="metric-card ${kind}"><span class="metric-icon">${icon(symbol)}</span><div class="metric-top">${label}</div><div class="metric-value"><strong>${escape(value)}</strong><span class="unit">${unit}</span><span class="metric-note">${escape(note)}</span></div></article>`).join("");
    $("#scan-status").classList.toggle("incomplete", !allComplete);
    $("#scan-status").innerHTML = `<span class="small-dot"></span>${allComplete ? `检测完成 · ${verdict(data.current)}` : "检测不完整"}`;
    $("#target-label").textContent = r.label;
    $("#incomplete-note").hidden = allComplete;
    $("#incomplete-note").textContent = allComplete ? "" : `检测未完整完成，当前命中数不能作为安全通过结论。${failedRecord.manifest.errors.map((e) => text(e.message || e.type || e)).join("；")}`;
  }

  function list() {
    const query = state.query.trim().toLowerCase();
    const filtered = items.filter((item) => `${title(item)} ${item.file} ${text(item.metadata?.cwe)} ${item.rule_id} ${item.message} ${item.evidence}`.toLowerCase().includes(query));
    $("#finding-count").textContent = items.length;
    $("#finding-version").textContent = baseline ? "基线" : "本轮";
    $("#finding-files").textContent = `${new Set(items.map((i) => i.file)).size} 个命中文件`;
    $("#scope-summary").textContent = `${origin.manifest.scanned_paths.length} 个检测文件 · ${origin.manifest.rule_count} 条规则`;
    $("#findings-list").innerHTML = filtered.map((item) => `<button class="finding ${state.selected === item.id ? "selected" : ""}" data-finding="${item.id}" aria-pressed="${state.selected === item.id}"><div class="finding-first-row"><span>${escape(text(item.metadata?.cwe) || "代码风险")}</span><span class="finding-index">${String(item.id + 1).padStart(2, "0")}</span></div><h3>${escape(title(item))}${icon("chevron")}</h3><div class="finding-location"><span class="finding-tag">${escape(item.severity)}</span><strong>${escape(item.file)}</strong> : ${escape(item.start_line)}</div></button>`).join("");
    $("#no-results").hidden = filtered.length > 0;
  }

  function detail() {
    const item = selected(), panel = $("#detail-panel");
    panel.classList.toggle("location-mode", state.stage === 1);
    if (!item) {
      panel.innerHTML = `<div class="empty-detail">${icon(complete(origin) ? "shield" : "alert")}<h2>${complete(origin) ? "本轮规则未发现命中" : "检测尚未完整完成"}</h2><p>${complete(origin) ? "在当前规则覆盖范围内未匹配到风险。零命中不代表项目不存在漏洞。" : "请先查看执行记录与错误日志，解决检测阻塞后再执行。"}</p><button class="text-button" data-open-evidence>查看原始证据 ${icon("arrow")}</button></div>`;
      return;
    }
    const diff = state.stage === 2;
    let content = "";
    if (diff) {
      const c = data.comparison;
      const normalized = (value) => String(value).replace(/\s+/g, " ").trim();
      const persistent = c?.persistent?.some((i) => i.rule_id === item.rule_id && i.file === item.file && i.function === item.function && normalized(i.evidence) === normalized(item.evidence));
      const status = !c?.comparable ? "对比条件未满足" : persistent ? "本轮仍有命中" : "原命中本轮未再匹配";
      content = `<div class="diff-header"><span>保存时的源码快照</span><span class="prepared-badge">${icon("doc")}${data.demo ? "预制样本实测" : "基线与本轮"}</span></div><div class="diff-grid">${code(item, "before", true)}${code(item, "current", true)}</div><div class="repair-card">${icon("diff")}<div><strong>${escape(status)}</strong><p>绿色背景标示新增或变化的代码行。${escape(c?.comparable ? text(item.metadata?.remediation) || "结合代码上下文与回归结果核实修改。" : c?.reason)}</p></div></div>`;
    } else {
      const version = baseline ? "before" : "current";
      const rows = block(item, version);
      const input = rows.find((r) => /request\.(args|get_data|get_json)/.test(r.text));
      if (state.stage === 1) {
        content += `<div class="flow-heading"><span>代码证据路径</span><span>静态上下文 · 非运行时追踪</span></div><div class="risk-flow"><div class="flow-node"><small>01 · CONTEXT</small><strong>${escape(item.function || item.file)}</strong><p>${input ? `请求输入 · 第 ${input.line} 行` : "查看命中代码上下文"}</p></div><div class="flow-arrow">${icon("arrow")}</div><div class="flow-node danger-node"><small>02 · MATCH</small><strong>第 ${escape(item.start_line)} 行</strong><p>${escape(title(item))}</p></div></div>`;
      }
      content += code(item, version);
      content += `<div class="finding-insight"><div><div class="insight-title">${icon("alert")}处理建议</div><p>${escape(text(item.metadata?.remediation) || item.message)}</p></div><span>${escape(text(item.metadata?.cwe))}</span></div>`;
    }
    panel.innerHTML = `<header class="detail-heading"><div><div class="detail-title-line"><h2>${escape(title(item))}</h2><span class="cwe-chip">${escape(text(item.metadata?.cwe) || item.severity)}</span></div><p class="detail-description">${escape(item.message)}</p></div><span class="confidence-badge">${escape(text(item.metadata?.confidence) || "规则匹配证据")}</span></header><div class="detail-tabs"><button class="detail-tab ${!diff ? "active" : ""}" data-go-stage="1">${icon("code")}代码证据</button><button class="detail-tab ${diff ? "active" : ""}" data-go-stage="2" ${baseline ? "" : "disabled"}>${icon("diff")}修改对比</button></div><div class="detail-content">${content}<div class="detail-bottom"><span class="rule-caption" title="${escape(item.rule_id)}">${escape(item.rule_id)}</span><button class="text-button" data-open-evidence>查看检测证据 ${icon("arrow")}</button></div></div>`;
  }

  function verification() {
    const r = data.current, c = data.comparison, tests = r.regression;
    const ok = complete(r), clean = ok && r.summary.finding_count === 0;
    const condition = baseline ? c?.comparable : ok;
    const heroClass = !condition ? "failed" : accepted(r) ? "" : "pending";
    const heading = !condition ? "本轮尚不能作通过结论" : accepted(r) ? "保存时范围验收通过" : clean ? "规则零命中，验收待复核" : "本轮仍有风险待核实";
    const numbers = baseline ? `<div><span class="old-number">${baseline.summary.finding_count}</span><small>基线命中</small></div>${icon("arrow")}` : "";
    const rows = c?.comparable ? [...c.resolved.map((i) => [i, "本轮未再命中", "resolved-label"]), ...c.persistent.map((i) => [i, "仍有命中", "matched-label"]), ...c.new.map((i) => [i, "本轮新增", "matched-label"])] : r.summary.findings.map((i) => [i, "待核实", "matched-label"]);
    const testsPassed = tests?.status === "passed" && tests.executed_count > 0;
    const testNames = tests?.log?.split("\n").filter((line) => /^test_.* \.\.\. ok$/.test(line)) || [];
    const testLabels = {
      test_invalid_json_schema_is_rejected: "拒绝非法 JSON 结构",
      test_legacy_binary_input_is_rejected: "拒绝旧二进制输入",
      test_network_route_uses_arguments_without_shell: "使用无 shell 参数数组",
      test_shell_input_is_rejected_before_execution: "执行前拒绝注入输入",
      test_sql_input_cannot_expand_result_set: "SQL 输入不能扩大查询",
      test_user_lookup_still_works: "正常用户查询保持可用",
      test_valid_json_preferences_work: "正常偏好设置保持可用"
    };
    $("#verification").innerHTML = `<div class="verification-top"><article class="success-hero ${heroClass}"><div class="success-label">${icon(condition ? "shield" : "alert")}${baseline ? "复扫记录" : "本轮检测记录"}</div><h2>${heading}</h2><div class="success-numbers">${numbers}<div><span class="new-number">${r.summary.finding_count}</span><small>本轮命中</small></div></div><p class="hero-caption">${escape(condition ? `${r.manifest.scanned_paths.length} 个文件 · ${num(r.manifest.elapsed_seconds)} 秒 · ${r.manifest.errors.length} 个检测错误` : c?.reason || "请查看执行记录并解决检测阻塞。")}</p></article><article class="chart-panel"><div class="chart-heading"><h3>检测命中对比</h3><div class="chart-legend">${baseline ? '<span><i class="legend-key"></i>基线</span>' : ""}<span><i class="legend-key mint"></i>本轮</span></div></div><div id="result-chart" role="img" aria-label="基线与本轮风险命中数对比"></div><div class="chart-caption">按真实检测记录统计</div></article></div><div class="verification-bottom"><article class="resolution-panel"><div class="verification-panel-heading"><h3>${baseline ? "风险对比明细" : "本轮命中明细"}<span class="count-badge">${rows.length}</span></h3><span>${c?.comparable ? "相同规则 · 检测完整" : "检测证据"}</span></div>${rows.length ? `<table class="resolution-table"><thead><tr><th>风险 / 位置</th><th>本轮状态</th></tr></thead><tbody>${rows.map(([i, status, cls]) => `<tr><td>${escape(title(i))}<small>${escape(i.file)}:${escape(i.start_line)}</small></td><td><span class="${cls}">${escape(status)}</span></td></tr>`).join("")}</tbody></table>` : `<p class="detail-description">${condition ? "本轮规则范围内无风险命中。" : "当前未获得可用于通过结论的完整结果。"}</p>`}</article><article class="tests-panel"><div class="verification-panel-heading"><h3>功能回归</h3><span>${tests ? "实际进程结果" : "未提供测试"}</span></div><div class="tests-summary"><strong>${tests ? (tests.test_count == null ? (testsPassed ? "PASS" : "FAIL") : `${tests.test_count} 项`) : "—"}</strong><span>${tests ? (testsPassed ? "命令执行成功" : "回归失败") : "未执行回归"}</span></div>${testNames.length ? `<div class="test-list">${testNames.map((line) => `<div>${icon("check")}<span>${escape(line.replace(/ \([^)]*\)/, "").replace(/ \.\.\. ok$/, ""))}</span></div>`).join("")}</div>` : `<p class="detail-description">${tests ? "完整日志见原始证据，测试进程退出码为 " + tests.exit_code + "。" : "当前记录仅包含代码检测；回归状态未验证。"}</p>`}<div class="test-footer"><span>${tests ? `${num(tests.elapsed_seconds)} 秒 · 退出码 ${tests.exit_code}` : "无回归记录"}</span><button class="text-button" data-open-regression>查看日志 ${icon("arrow")}</button></div></article></div><div class="verification-note">${icon("doc")}<span>零命中表示本轮规则范围内未匹配，不能证明项目不存在漏洞。${data.demo ? "本页为预制风险与修复样本的真实检测回放。" : "检测脚本不会自动修复代码。"}</span></div>`;
    if (tests && !testsPassed) $("#verification .tests-summary").classList.add("failed");
    const acceptance = r.acceptance || { reasons: ["缺少复核门禁记录"], uncovered: [] };
    const exclusions = Object.entries(r.manifest.coverage?.excluded || {});
    const missing = acceptance.uncovered || [];
    $("#verification").insertAdjacentHTML("beforeend", `<article class="resolution-panel review-scope-panel"><div class="verification-panel-heading"><h3>待复核与未覆盖范围</h3><span class="review-state">${escape(verdict(r))}</span></div><div class="review-scope-items"><div class="review-scope-item">${icon("alert")}<p>扫描完成与安全验收分开记录。当前源码验收须重新执行门禁；本页仅展示保存时记录。${data.demo ? "预制样本回归通过不代表业务项目安全验收。" : ""}</p></div>${(acceptance.reasons || []).map(reason => `<div class="review-scope-item">${icon("alert")}<p>${escape(reason)}</p></div>`).join("")}${missing.map(item => `<div class="review-scope-item">${icon("alert")}<p>${escape(typeof item === "string" ? item : JSON.stringify(item))}</p></div>`).join("")}${exclusions.map(([file, item]) => `<div class="review-scope-item">${icon("alert")}<p>明确排除 ${escape(file)}：${escape(item.reason)}（${escape(item.authorization_ref)}）</p></div>`).join("")}${!missing.length && !exclusions.length ? `<div class="review-scope-item">${icon("alert")}<p>无已记录的文件覆盖缺口；仍须完成适用检查和命中复核。</p></div>` : ""}</div></article>`);
    $$("#verification .test-list span").forEach((span) => { span.textContent = testLabels[span.textContent] || span.textContent; });
    if (window.echarts) {
      state.chart = window.echarts.init($("#result-chart"), null, { renderer: "svg" });
      const ruleIds = [...new Set([...origin.summary.findings, ...r.summary.findings].map((i) => i.rule_id))].slice(0, 8);
      const labels = ruleIds.length ? ruleIds.map((id) => title([...origin.summary.findings, ...r.summary.findings].find((i) => i.rule_id === id))) : ["风险命中"];
      const counts = (v) => ruleIds.length ? ruleIds.map((id) => v.summary.findings.filter((i) => i.rule_id === id).length) : [v.summary.finding_count];
      state.chart.setOption({ animation: false, grid: { top: 20, left: 10, right: 15, bottom: 10, containLabel: true },
        tooltip: { trigger: "axis", renderMode: "richText" }, xAxis: { type: "value", minInterval: 1, min: 0, max: ruleIds.length ? null : 1, splitLine: { lineStyle: { color: "#e7edf5" } }, axisLabel: { color: "#63738b", fontSize: 10 } },
        yAxis: { type: "category", data: labels, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: "#52627a", fontSize: 10, width: 125, overflow: "truncate" } },
        series: [...(baseline ? [{ name: "基线", type: "bar", data: counts(baseline), barMaxWidth: 15, itemStyle: { color: "#c84535", borderRadius: [0, 3, 3, 0] } }] : []),
          { name: "本轮", type: "bar", data: counts(r), barMaxWidth: 15, itemStyle: { color: "#167b58", borderRadius: [0, 3, 3, 0] }, label: { show: true, position: "right", color: "#52627a" } }] });
    } else $("#result-chart").textContent = `本轮 ${r.summary.finding_count} 处命中`;
  }

  function render() {
    if (state.chart) { state.chart.dispose(); state.chart = null; }
    $$(".stage-nav .stage").forEach((button) => {
      const active = Number(button.dataset.goStage) === state.stage;
      button.classList.toggle("active", active);
      if (active) button.setAttribute("aria-current", "step"); else button.removeAttribute("aria-current");
    });
    $("#workbench").hidden = state.stage === 3;
    $("#verification").hidden = state.stage !== 3;
    metrics();
    renderPassed();
    if (state.stage === 3) verification(); else { list(); detail(); }
  }

  function toast(message) {
    clearTimeout(state.toastTimer);
    $("#toast").textContent = message;
    $("#toast").hidden = false;
    state.toastTimer = setTimeout(() => { $("#toast").hidden = true; }, 2600);
  }

  function stop() {
    state.playing = false;
    cancelAnimationFrame(state.frame);
    state.frame = null;
    document.body.classList.remove("playing");
    $("#playback-rail").hidden = true;
    $("#play-button").textContent = "自动回放";
    $("#play-button").setAttribute("aria-pressed", "false");
  }

  function go(stage, manual = true) {
    if (!available.includes(stage)) return;
    if (manual) stop();
    state.stage = stage;
    render();
  }

  function play() {
    if (state.playing) { stop(); return; }
    state.playing = true;
    state.start = performance.now();
    document.body.classList.add("playing");
    $("#playback-rail").hidden = false;
    $("#play-button").textContent = "停止回放";
    $("#play-button").setAttribute("aria-pressed", "true");
    go(0, false);
    const duration = 6000 * available.length;
    const frame = (time) => {
      if (!state.playing) return;
      const elapsed = time - state.start;
      const stage = available[Math.min(available.length - 1, Math.floor(elapsed / 6000))];
      if (state.stage !== stage) go(stage, false);
      $("#playback-progress").style.width = `${Math.min(100, elapsed / duration * 100)}%`;
      if (elapsed >= duration) { stop(); return; }
      state.frame = requestAnimationFrame(frame);
    };
    state.frame = requestAnimationFrame(frame);
  }

  function evidenceValue() {
    return state.evidence === "comparison" ? data.comparison : data[state.version]?.[state.evidence];
  }
  function renderEvidence() {
    const value = evidenceValue();
    $("#evidence-content").textContent = value == null ? (state.evidence === "regression" ? "未执行回归，没有可验证的回归日志。" : "没有该项记录。") : typeof value === "string" ? value : JSON.stringify(value, null, 2);
    $("#evidence-filename").textContent = state.evidence === "comparison" ? "comparison.json" : `${state.version}/${state.evidence === "sarif" ? "results.sarif" : state.evidence + ".json"}`;
    $$(".evidence-tabs button").forEach((button) => { const active = button.dataset.evidence === state.evidence; button.classList.toggle("active", active); button.setAttribute("aria-selected", String(active)); });
  }
  function openEvidence(kind = "summary") {
    stop();
    state.lastFocus = document.activeElement;
    state.evidence = kind;
    $("#evidence-modal").hidden = false;
    renderEvidence();
    $("#close-evidence").focus();
  }
  function closeEvidence() {
    $("#evidence-modal").hidden = true;
    state.lastFocus?.focus();
  }
  function download(value, filename) {
    const blob = new Blob([typeof value === "string" ? value : JSON.stringify(value, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob), link = document.createElement("a");
    link.href = url; link.download = filename; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast("证据已导出");
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button || button.disabled) return;
    if (button.dataset.goStage != null) go(Number(button.dataset.goStage));
    else if (button.dataset.finding != null) { stop(); state.selected = Number(button.dataset.finding); list(); detail(); }
    else if (button.dataset.evidence) { state.evidence = button.dataset.evidence; renderEvidence(); }
    else if (button.hasAttribute("data-open-evidence")) openEvidence();
    else if (button.hasAttribute("data-open-regression")) openEvidence("regression");
  });
  $("#finding-search").addEventListener("input", (event) => { state.query = event.target.value; list(); });
  $("#clear-search").addEventListener("click", () => { $("#finding-search").value = ""; state.query = ""; list(); });
  $("#record-button").addEventListener("click", () => {
    const active = document.body.classList.toggle("recording");
    $("#record-button").setAttribute("aria-pressed", String(active));
    state.chart?.resize();
  });
  $("#fullscreen-button").addEventListener("click", async () => {
    try { if (document.fullscreenElement) await document.exitFullscreen(); else await document.documentElement.requestFullscreen(); }
    catch (_) { toast("可使用浏览器全屏快捷键进入全屏"); }
  });
  $("#play-button").addEventListener("click", play);
  $("#stop-playback").addEventListener("click", stop);
  $("#sidebar-evidence").addEventListener("click", () => openEvidence());
  $("#evidence-button").addEventListener("click", () => openEvidence());
  $("#close-evidence").addEventListener("click", closeEvidence);
  $("#evidence-modal").addEventListener("click", (event) => { if (event.target === $("#evidence-modal")) closeEvidence(); });
  $("#evidence-version").addEventListener("change", (event) => { state.version = event.target.value; renderEvidence(); });
  $("#passed-evidence").addEventListener("click", () => {
    state.version = baseline ? "before" : "current";
    $("#evidence-version").value = state.version;
    openEvidence("sarif");
  });
  $("#export-current").addEventListener("click", () => download(evidenceValue(), $("#evidence-filename").textContent.replace("/", "-")));
  $("#export-bundle").addEventListener("click", () => download(data, "cloud-security-detection.json"));
  window.addEventListener("resize", () => state.chart?.resize());
  document.addEventListener("keydown", (event) => {
    if (!$("#evidence-modal").hidden) {
      if (event.key === "Escape") closeEvidence();
      if (event.key === "Tab") {
        const focusable = $$(".evidence-dialog button, .evidence-dialog select, .evidence-dialog [tabindex='0']");
        const first = focusable[0], last = focusable.at(-1);
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
      return;
    }
    if (event.repeat || /INPUT|SELECT|TEXTAREA|BUTTON|A|SUMMARY/.test(event.target.tagName)) return;
    if (/^[1-4]$/.test(event.key)) go(Number(event.key) - 1);
    if (event.key === " ") { event.preventDefault(); play(); }
    if (event.key === "/") { event.preventDefault(); $("#finding-search").focus(); }
    if (event.key === "Escape") stop();
  });
  $("#record-kind").textContent = data.demo ? "预制样本实测" : "真实检测记录";
  $("#session-id").textContent = data.current.id;
  $("#session-time").textContent = new Date(data.current.manifest.started_at_utc).toLocaleString("zh-CN");
  $("#stage-overview-note").textContent = `${origin.summary.finding_count} 处规则命中`;
  $("#compare-stage").disabled = !baseline;
  $("#stage-compare-note").textContent = baseline ? "查看两轮代码快照" : "未提供修复前记录";
  $("#verify-stage-label").textContent = baseline ? "复扫验证" : "结果校验";
  $("#stage-verify-note").textContent = `本轮 ${data.current.summary.finding_count} 处命中`;
  $("#footer-context").textContent = `生成时间 ${data.generated_at_utc}`;
  $("#evidence-version").innerHTML = `${baseline ? `<option value="before">基线 · ${baseline.summary.finding_count} 命中</option>` : ""}<option value="current" selected>本轮 · ${data.current.summary.finding_count} 命中</option>`;
  // Exported HTML may retain a running button label; timers never survive a reload.
  stop();
  render();
})();
