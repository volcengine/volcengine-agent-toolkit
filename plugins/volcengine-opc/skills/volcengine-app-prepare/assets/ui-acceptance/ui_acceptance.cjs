#!/usr/bin/env node
/**
 * 前端功能验收模板（无头 Playwright，单脚本一次跑完，预算 3 分钟）。
 *
 * 默认按灵图Studio演示页的选择器编写，复制到 W 后按项目实际元素调整 CONFIG。
 * 只验 UI 与前端状态：模型调用用路由拦截返回固定产物，不依赖方舟与数据库。
 * 断言代替截图，只保留桌面首屏和移动结果页两张证据图。
 *
 * 用法：
 *   NODE_PATH=<playwright node_modules> node ui_acceptance.cjs
 *   BASE_URL=http://127.0.0.1:8010 CHROME_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ...
 */
"use strict";

const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

// ---- 按项目调整 ----
const CONFIG = {
  baseUrl: process.env.BASE_URL || "http://127.0.0.1:8010",
  desktop: { width: 1280, height: 800 },
  mobile: { width: 390, height: 844 },
  input: "#ideaInput",
  submit: "#generateBtn",
  result: "[data-result-focus]",
  resultImage: ".result-image-card img",
  caption: "[data-caption]",
  historyButton: "#historyBtn",
  mobileHistoryButton: "#mobileHistory",
  historyItem: ".history-item",
  backButton: '.back-fab[data-action="back"]',
  shareButton: '[data-action="share"][data-platform="moments"]',
  sharePreview: ".share-preview",
  shareImageButton: '[data-action="share-image"]',
  shareImage: ".share-image-card img",
  downloadButton: '[data-action="download-image"]',
  sharePage: ".share-page",
  sharePageImage: ".share-page img",
  storageKey: "prompt-studio-history",
  shots: path.join(process.cwd(), "ui-acceptance"),
  captionEl: "[data-caption]",
  captionText: "冬日午后的咖啡店，阳光刚好。\n\n把这段慢下来的时间，留给一杯热拿铁。",
};

const steps = [];
const pageErrors = [];

async function step(name, fn) {
  const started = Date.now();
  await fn();
  const ms = Date.now() - started;
  steps.push([name, ms]);
  console.log(`[ok] ${name} ${ms}ms`);
}

async function assertNoOverflow(page, label) {
  const { scrollWidth, innerWidth } = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }));
  assert.ok(scrollWidth <= innerWidth + 1, `${label} 横向溢出：${scrollWidth} > ${innerWidth}`);
}

async function waitImage(page, selector) {
  await page.locator(selector).first().waitFor({ state: "visible", timeout: 15000 });
  await page.waitForFunction((sel) => {
    const el = document.querySelector(sel);
    return Boolean(el && el.complete && el.naturalWidth > 0);
  }, selector, { timeout: 15000 });
}

function makeFixturePng(width = 320, height = 200) {
  const zlib = require("node:zlib");
  const table = new Int32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    table[n] = c;
  }
  const crc32 = (buf) => {
    let c = -1;
    for (const byte of buf) c = table[(c ^ byte) & 0xff] ^ (c >>> 8);
    return (c ^ -1) >>> 0;
  };
  const chunk = (type, data) => {
    const body = Buffer.concat([Buffer.from(type, "ascii"), data]);
    const length = Buffer.alloc(4);
    length.writeUInt32BE(data.length, 0);
    const crc = Buffer.alloc(4);
    crc.writeUInt32BE(crc32(body), 0);
    return Buffer.concat([length, body, crc]);
  };
  const raw = Buffer.alloc((width * 3 + 1) * height);
  let offset = 0;
  for (let y = 0; y < height; y += 1) {
    raw[offset] = 0;
    offset += 1;
    for (let x = 0; x < width; x += 1) {
      raw[offset] = Math.round((x * 255) / width);
      raw[offset + 1] = Math.round(90 + (y * 120) / height);
      raw[offset + 2] = Math.round(200 - ((x + y) * 80) / (width + height));
      offset += 3;
    }
  }
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(height, 4);
  header[8] = 8;
  header[9] = 2;
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk("IHDR", header),
    chunk("IDAT", zlib.deflateSync(raw, { level: 9 })),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

async function stubBackend(page, fixture) {
  await page.route("**/api/generate", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 250));
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ image: "/api/images/e2e/sample.png", caption: CONFIG.captionText }),
    });
  });
  await page.route("**/api/images/**", (route) =>
    route.fulfill({ status: 200, contentType: "image/png", body: fixture }));
}

(async () => {
  const started = Date.now();
  fs.mkdirSync(CONFIG.shots, { recursive: true });
  const executablePath = process.env.CHROME_PATH
    || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
  assert.ok(fs.existsSync(executablePath), `找不到浏览器：${executablePath}`);
  const fixturePath = path.join(__dirname, "fixture.png");
  const fixture = fs.existsSync(fixturePath) ? fs.readFileSync(fixturePath) : makeFixturePng();
  const browser = await chromium.launch({ headless: true, executablePath, args: ["--no-sandbox"] });
  try {
    const context = await browser.newContext({ viewport: CONFIG.desktop });
    const page = await context.newPage();
    page.on("pageerror", (err) => pageErrors.push(String(err)));
    await stubBackend(page, fixture);

    await step("桌面首屏渲染", async () => {
      await page.goto(`${CONFIG.baseUrl}/`, { waitUntil: "domcontentloaded" });
      await page.locator(CONFIG.submit).waitFor({ state: "visible" });
      await assertNoOverflow(page, "桌面首屏");
      await page.screenshot({ path: path.join(CONFIG.shots, "accept-desktop-home.png") });
    });

    await step("主业务链路", async () => {
      await page.fill(CONFIG.input, "周末和朋友在街角咖啡店小聚，阳光刚好，写一段自然的种草文案。");
      await page.click(CONFIG.submit);
      await page.locator(CONFIG.result).waitFor({ state: "visible", timeout: 15000 });
      await waitImage(page, CONFIG.resultImage);
      const caption = (await page.locator(CONFIG.captionEl).innerText()).trim();
      assert.ok(caption.length >= 8, "结果页配文为空");
    });

    await step("分享预览", async () => {
      await page.click(CONFIG.shareButton);
      await page.locator(CONFIG.sharePreview).waitFor({ state: "visible" });
      await page.keyboard.press("Escape");
    });

    await step("生成分享图", async () => {
      await page.click(CONFIG.shareImageButton);
      await waitImage(page, CONFIG.shareImage);
      await page.keyboard.press("Escape");
    });

    await step("下载图片", async () => {
      const download = page.waitForEvent("download", { timeout: 10000 });
      await page.click(CONFIG.downloadButton);
      const file = await download;
      assert.ok(file.suggestedFilename().endsWith(".png"), "下载文件名不是 png");
    });

    await step("历史回看", async () => {
      await page.click(CONFIG.backButton);
      await page.click(CONFIG.historyButton);
      await page.locator(CONFIG.historyItem).first().click();
      await page.locator(CONFIG.result).waitFor({ state: "visible" });
    });

    const workDate = await page.evaluate((key) => {
      const raw = localStorage.getItem(key);
      const list = raw ? JSON.parse(raw) : [];
      return list.length ? list[0].date : null;
    }, CONFIG.storageKey);
    assert.ok(workDate, "历史记录为空，无法验证分享页");

    await step("独立分享页", async () => {
      await page.goto(`${CONFIG.baseUrl}/#work=${workDate}&via=moments`, { waitUntil: "domcontentloaded" });
      await page.locator(CONFIG.sharePage).waitFor({ state: "visible" });
      await waitImage(page, CONFIG.sharePageImage);
    });

    await step("移动端无溢出", async () => {
      await page.setViewportSize(CONFIG.mobile);
      await page.goto(`${CONFIG.baseUrl}/`, { waitUntil: "domcontentloaded" });
      await page.locator(CONFIG.submit).waitFor({ state: "visible" });
      await assertNoOverflow(page, "移动端首屏");
      await page.click(CONFIG.mobileHistoryButton);
      await page.locator(CONFIG.historyItem).first().click();
      await page.locator(CONFIG.result).waitFor({ state: "visible" });
      await assertNoOverflow(page, "移动端结果页");
      await page.screenshot({ path: path.join(CONFIG.shots, "accept-mobile-result.png") });
    });

    assert.deepEqual(pageErrors, [], `页面 JS 报错：${pageErrors.join(" | ")}`);
    await context.close();
  } finally {
    await browser.close();
  }
  const total = Date.now() - started;
  console.log("\n步骤耗时：");
  for (const [name, ms] of steps) console.log(`  ${name}: ${ms}ms`);
  console.log(`总耗时：${total}ms`);
  if (total > 180000) {
    console.error("超出 3 分钟预算");
    process.exitCode = 1;
  }
})().catch((err) => {
  console.error("[fail]", err && err.stack ? err.stack : err);
  process.exitCode = 1;
});
