"use strict";
(function () {
  const data = JSON.parse(document.getElementById("report-data").textContent);
  const green = new Set(["clear", "controlled", "valid"]);
  const cards = [...document.querySelectorAll(".check-card")];
  const findings = [...document.querySelectorAll(".finding")];
  function filters(selector, targets, attr, predicate) {
    document.querySelectorAll(selector).forEach(button => {
      button.addEventListener("click", () => {
        const key = button.dataset[attr];
        document.querySelectorAll(selector).forEach(other => {
          other.classList.toggle("active", other === button);
          other.setAttribute("aria-pressed", String(other === button));
        });
        targets.forEach(item => { item.hidden = !predicate(item, key); });
      });
    });
  }
  filters(".check-filter", cards, "checkFilter", (item, key) =>
    key === "all" || (key === "green" ? green.has(item.dataset.status) :
      (key === "failed" || key === "evidence_insufficient" ? item.dataset.execution === key : item.dataset.status === key)));
  filters(".filter", findings, "filter", (item, key) =>
    key === "all" || (key === "attention" ? item.dataset.kind !== "observation" : item.dataset.kind === key));
  document.getElementById("record-mode").addEventListener("click", function () {
    const active = document.body.classList.toggle("recording");
    this.setAttribute("aria-pressed", String(active));
    cards.concat(findings).forEach(item => { item.hidden = false; });
  });
  function toast(message) {
    const node = document.getElementById("toast");
    node.textContent = message; node.hidden = false;
    setTimeout(() => { node.hidden = true; }, 2500);
  }
  document.getElementById("fullscreen").addEventListener("click", async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch (_) { toast("当前窗口不支持全屏，请使用浏览器的全屏功能。"); }
  });
  function download(text, filename, type) {
    const url = URL.createObjectURL(new Blob([text], { type }));
    const link = document.createElement("a"); link.href = url; link.download = filename;
    link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  document.getElementById("download-md").addEventListener("click", () =>
    download(data.reportMarkdown, "安全渗透测试报告.md", "text/markdown;charset=utf-8"));
  document.getElementById("download-json").addEventListener("click", () => {
    const { reportMarkdown, ...summary } = data;
    download(JSON.stringify(summary, null, 2) + "\n", "结果摘要.json", "application/json;charset=utf-8");
  });
  let timer = null, step = 0;
  const sections = ["overview", "checks", "findings", "coverage", "uncovered", "quality", "evidence"];
  function focus() {
    cards.concat(findings).forEach(item => { item.hidden = false; item.open = false; });
    document.querySelectorAll(".replay-focus").forEach(item => item.classList.remove("replay-focus"));
    const id = sections[step++ % sections.length], node = document.getElementById(id);
    node.classList.add("replay-focus");
    if (id === "findings" && findings.length) findings[0].open = true;
    node.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function stopReplay() {
    if (timer !== null) clearInterval(timer);
    timer = null;
    document.querySelectorAll(".replay-focus").forEach(item => item.classList.remove("replay-focus"));
    const button = document.getElementById("replay");
    button.setAttribute("aria-pressed", "false"); button.textContent = "自动回放";
    // Cancel an outstanding smooth scroll as well as the scheduled section switches.
    window.scrollTo({ top: window.scrollY, left: window.scrollX, behavior: "instant" });
  }
  document.getElementById("replay").addEventListener("click", function () {
    if (timer !== null) { stopReplay(); return; }
    step = 0; focus(); timer = setInterval(focus, 6500);
    this.setAttribute("aria-pressed", "true"); this.textContent = "停止回放";
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") stopReplay();
  });
  // Saved HTML can contain active replay styling without an active timer.
  stopReplay();
  const charts = [];
  function bar(id, values, color) {
    const node = document.getElementById(id);
    const entries = Object.entries(values);
    if (!entries.length) { node.textContent = "本轮没有可核对记录"; return; }
    const chart = echarts.init(node, null, { renderer: "svg" }); charts.push(chart);
    chart.setOption({
      animationDuration: 650, color: [color],
      tooltip: { trigger: "axis", confine: true, axisPointer: { type: "shadow" } },
      grid: { left: 100, right: 40, top: 12, bottom: 25, containLabel: false },
      xAxis: { type: "value", minInterval: 1, axisLabel: { color: "#52647b" }, splitLine: { lineStyle: { color: "#e8eef4" } } },
      yAxis: { type: "category", inverse: true, data: entries.map(x => x[0]), axisLabel: { color: "#52647b", fontSize: 11 }, axisTick: { show: false }, axisLine: { show: false } },
      series: [{ type: "bar", data: entries.map(x => x[1]), barMaxWidth: 20, label: { show: true, position: "right", color: "#17283e" }, itemStyle: { borderRadius: [0, 3, 3, 0] } }]
    });
  }
  bar("chart-coverage", data.groups, "#006aff");
  bar("chart-responses", data.statuses, "#57a8e8");
  window.addEventListener("resize", () => charts.forEach(chart => chart.resize()));
  const observer = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (entry.isIntersecting) document.querySelectorAll(".nav a").forEach(a =>
        a.classList.toggle("nav-active", a.hash === "#" + entry.target.id));
    });
  }, { rootMargin: "-15% 0px -65% 0px" });
  sections.slice(1).forEach(id => observer.observe(document.getElementById(id)));
})();
