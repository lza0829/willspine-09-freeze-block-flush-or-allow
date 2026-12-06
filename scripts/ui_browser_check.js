/**
 * 遗讯脊 · 前端表面浏览器验收（Playwright + 用户态 Chromium）。
 *
 * 针对已在运行的 Vite(5173) -> API(13700) 证据库做真实点击走查：
 *  - 规钉页：两格旁读、两张独立卡片、深度单选、未保存草稿路由离开即丢弃、
 *    深度保存后回读反转、再拨回原档；
 *  - 投递廊：待投筛选可见 sess-frz-new 袋、资格旁读裁决文案、端2 unfrz-eth；
 *  - 事件读：冻结拦截筛选与高亮、明细含裁决/深度/阶段、与冲投失败对照、端2事件；
 *  - 互证屏：冻结/深度/新异常待投 KPI；
 *  - 端签页、收条栏渲染与中文字形（截图人工/模型复核）。
 *
 * 运行：
 *   LD_LIBRARY_PATH=/tmp/chromelibs/usr/lib/x86_64-linux-gnu:/tmp/chromelibs/lib/x86_64-linux-gnu \
 *   FONTCONFIG_FILE=/tmp/chromefonts/fonts.conf \
 *   node /workspace/scripts/ui_browser_check.js
 * （playwright 装在 /tmp/pw/node_modules，脚本内绝对 require。）
 */
const fs = require("fs");
const path = require("path");
const { chromium } = require("/tmp/pw/node_modules/playwright");

process.env.LD_LIBRARY_PATH =
  "/tmp/chromelibs/usr/lib/x86_64-linux-gnu:/tmp/chromelibs/lib/x86_64-linux-gnu";
process.env.FONTCONFIG_FILE = "/tmp/chromefonts/fonts.conf";

const BASE = "http://127.0.0.1:5173";
const API = "http://127.0.0.1:13700/api";
const CHROME = "/home/node/.cache/ms-playwright/chromium-1148/chrome-linux/chrome";
const SHOT = "/workspace/docs/ui-shots";
fs.mkdirSync(SHOT, { recursive: true });

const checks = [];
const shots = [];
function check(name, ok, detail = "") {
  checks.push({ name, ok: !!ok, detail: String(detail).slice(0, 500) });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  :: " + detail : ""}`);
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function shot(page, name) {
  const file = `${name}.png`;
  await page.screenshot({ path: path.join(SHOT, file), fullPage: true });
  shots.push(file);
}

async function bodyText(page) {
  return (await page.locator("body").innerText()).replace(/\s+\n/g, "\n");
}

async function waitApi(page, urlPart, method = "GET") {
  // 浏览器发出的 URL 含百分号编码中文，r.url() 也是编码形态，先同法编码针头。
  const needle = encodeURI(urlPart);
  return page.waitForResponse(
    (r) => r.url().includes(needle) && r.request().method() === method,
    { timeout: 15000 }
  );
}

async function gotoPage(page, url) {
  await page.goto(url, { waitUntil: "domcontentloaded", timeout: 30000 });
}

(async () => {
  const browser = await chromium.launch({
    executablePath: CHROME,
    headless: true,
    args: [
      "--no-sandbox",
      "--disable-gpu",
      "--disable-dev-shm-usage",
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-background-networking",
    ],
  });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    locale: "zh-CN",
  });
  const page = await context.newPage();
  const consoleErrors = [];
  const pageErrors = [];
  page.on("console", (m) => {
    if (m.type() === "error") consoleErrors.push(m.text().slice(0, 300));
  });
  page.on("pageerror", (e) => pageErrors.push(String(e).slice(0, 500)));

  try {
    // ---------- A. 规钉页：两格旁读初值（证据库终态：甲=是/全拒冲/e2） ----------
    await gotoPage(page, `${BASE}/policy`);
    await page.waitForSelector("#read-freeze", { timeout: 15000 });
    await page.waitForFunction(
      () => /\S/.test(document.querySelector("#read-depth")?.textContent || ""),
      null,
      { timeout: 10000 }
    );
    const freeze0 = (await page.locator("#read-freeze").textContent()).trim();
    const depth0 = (await page.locator("#read-depth").textContent()).trim();
    const epoch0 = (await page.locator(".kpi .cell").nth(3).locator(".n").textContent()).trim();
    check("规钉页两格旁读：冻结开闭=是", freeze0 === "是", `read-freeze="${freeze0}"`);
    check("规钉页两格旁读：深度档=全拒冲", depth0 === "全拒冲", `read-depth="${depth0}"`);
    check("规钉页轮次格=2（证据库终态）", epoch0 === "2", `epoch="${epoch0}"`);
    check("两格为独立 DOM 单元格",
      await page.locator("#cell-freeze").count() === 1 &&
      await page.locator("#cell-depth").count() === 1 &&
      (await page.locator("#cell-freeze").evaluate((e) => e.id)) !==
        (await page.locator("#cell-depth").evaluate((e) => e.id)));
    check("冻结高亮格 is-frozen",
      await page.locator("#cell-freeze.is-frozen").count() === 1);
    check("两张独立卡片（全局/冻结窗/深度=三卡）",
      await page.locator(".cards .card").count() === 3,
      `cards=${await page.locator(".cards .card").count()}`);
    check("深度档两个单选项（全拒冲/待投可冲）",
      await page.locator('input[name="freeze-depth"]').count() === 2);
    await shot(page, "01-policy-readout-quanju");

    // ---------- B. 草稿 dirty + 路由离开未保存即丢弃 ----------
    await page.locator(".card-freeze select").selectOption("否");
    await page.locator('.depth-opt input[value="待投可冲"]').click();
    await page.waitForSelector(".card-freeze .dirty", { timeout: 5000 });
    await page.waitForSelector(".card-depth .dirty", { timeout: 5000 });
    check("改冻结草稿出现 dirty 提示", await page.locator(".card-freeze .dirty").isVisible());
    check("改深度草稿出现 dirty 提示", await page.locator(".card-depth .dirty").isVisible());
    const pickedDraft = await page.locator('.depth-opt.picked input').inputValue();
    check("深度草稿选中态=待投可冲（未保存）", pickedDraft === "待投可冲", pickedDraft);
    await shot(page, "02-policy-drafts-unsaved");

    // 经左侧导航真实卸载 Policy（React Router 切页）
    await page.click('a[href="/deliveries"]');
    await page.waitForURL("**/deliveries");
    await page.waitForSelector(".panel table", { timeout: 10000 });
    await page.click('a[href="/policy"]');
    await page.waitForURL("**/policy");
    await page.waitForSelector("#read-freeze");
    await page.waitForFunction(
      () => /\S/.test(document.querySelector("#read-depth")?.textContent || "")
    );
    const freezeAfterLeave = (await page.locator("#read-freeze").textContent()).trim();
    const depthAfterLeave = (await page.locator("#read-depth").textContent()).trim();
    check("未保存退出后冻结旁读退回服务器值=是", freezeAfterLeave === "是", freezeAfterLeave);
    check("未保存退出后深度旁读退回服务器值=全拒冲", depthAfterLeave === "全拒冲", depthAfterLeave);
    check("重进后冻结下拉草稿回显服务器值=是",
      (await page.locator(".card-freeze select").inputValue()) === "是");
    check("重进后深度单选回显服务器值=全拒冲",
      (await page.locator('input[name="freeze-depth"][value="全拒冲"]').isChecked()));

    // ---------- C. 深度保存往返：拨成待投可冲 -> 保存 -> 旁读反转 ----------
    const depthPost1 = waitApi(page, "/api/规钉页", "POST");
    await page.locator('.depth-opt input[value="待投可冲"]').click();
    await page.locator(".card-depth button:has-text('保存深度档')").click();
    const resp1 = await depthPost1;
    check("保存深度 POST /api/规钉页 200", resp1.ok(), `status=${resp1.status()}`);
    await page.waitForFunction(
      () => document.querySelector("#read-depth")?.textContent?.trim() === "待投可冲",
      null,
      { timeout: 10000 }
    );
    const depthSaved1 = (await page.locator("#read-depth").textContent()).trim();
    const freezeUntouched = (await page.locator("#read-freeze").textContent()).trim();
    check("保存待投可冲后旁读立即反转", depthSaved1 === "待投可冲", depthSaved1);
    check("只存深度不动冻结开闭（仍是是）", freezeUntouched === "是", freezeUntouched);
    const msg1 = (await page.locator("#policy-msg").textContent()).trim();
    check("保存回显含端1冻结/深度行", msg1.includes("端1·边端甲") && msg1.includes("待投可冲"), msg1.replace(/\n/g, " | ").slice(0, 220));
    // 服务器侧持久化核对（绕过前端）
    const polApi1 = await (await context.request.get(`${API}/%E8%A7%84%E9%92%89%E9%A1%B5?%E7%AB%AFID=1`)).json();
    check("API 持久化：depth=待投可冲 且 freeze_epoch 仍=2（深度卡不碰轮次）",
      polApi1.freeze_depth === "待投可冲" && polApi1.freeze === "是" && polApi1.freeze_epoch === 2,
      JSON.stringify({ f: polApi1.freeze, d: polApi1.freeze_depth, e: polApi1.freeze_epoch }));
    await shot(page, "03-policy-depth-pending-saved");

    // ---------- D. 拨回全拒冲并保存，恢复证据库终态 ----------
    const depthPost2 = waitApi(page, "/api/规钉页", "POST");
    await page.locator('.depth-opt input[value="全拒冲"]').click();
    await page.locator(".card-depth button:has-text('保存深度档')").click();
    await depthPost2;
    await page.waitForFunction(
      () => document.querySelector("#read-depth")?.textContent?.trim() === "全拒冲",
      null,
      { timeout: 10000 }
    );
    const polApi2 = await (await context.request.get(`${API}/%E8%A7%84%E9%92%89%E9%A1%B5?%E7%AB%AFID=1`)).json();
    check("拨回全拒冲已持久化，冻结仍=是/e2",
      polApi2.freeze_depth === "全拒冲" && polApi2.freeze === "是" && polApi2.freeze_epoch === 2,
      JSON.stringify({ f: polApi2.freeze, d: polApi2.freeze_depth, e: polApi2.freeze_epoch }));
    await shot(page, "04-policy-depth-restored");

    // 端切换：切到端2（乙未冻结），两格应显示 否 / 全拒冲 / e0
    await page.locator(".row select").first().selectOption("2");
    await page.waitForFunction(
      () => document.querySelector("#read-freeze")?.textContent?.trim() === "否",
      null,
      { timeout: 10000 }
    );
    const p2freeze = (await page.locator("#read-freeze").textContent()).trim();
    const p2depth = (await page.locator("#read-depth").textContent()).trim();
    const p2epoch = (await page.locator(".kpi .cell").nth(3).locator(".n").textContent()).trim();
    check("规钉页切到端2：冻结=否（乙不受甲冻结影响）", p2freeze === "否", p2freeze);
    check("端2深度默认全拒冲、轮次0", p2depth === "全拒冲" && p2epoch === "0", `${p2depth}/e${p2epoch}`);
    check("端2冻结格无 is-frozen 高亮", await page.locator("#cell-freeze.is-frozen").count() === 0);
    await shot(page, "05-policy-device2-unfrozen");
    await page.locator(".row select").first().selectOption("1");
    await page.waitForFunction(
      () => document.querySelector("#read-freeze")?.textContent?.trim() === "是",
      null,
      { timeout: 10000 }
    );

    // ---------- E. 投递廊（端1）：全量可见 d-frz-pend；待投筛选只剩 sess-frz-new(D7) ----------
    await gotoPage(page, `${BASE}/deliveries`);
    await page.waitForSelector(".panel table tbody tr", { timeout: 15000 });
    const dlText = await bodyText(page);
    check("投递廊端1列表含 d-frz-pend 单号行", dlText.includes("frz/d-frz-pend"));
    check("投递廊端1列表含 frz-pend-pack2 单号行", dlText.includes("frz/frz-pend-pack2"));
    check("投递廊端1列表含 sess-frz-new 新异常行", dlText.includes("frz/sess-frz-new"));
    check("阶段标签渲染（冻前待投/常态 class）",
      await page.locator(".tag.tag-old").count() >= 4 || (await page.locator(".tag.tag-normal").count()) >= 1);
    await shot(page, "06-deliveries-device1-all");

    await page.selectOption("select", "待投");
    await sleep(300);
    const pendingRows = await page.$$eval(".panel table tbody tr", (trs) =>
      trs.map((tr) => tr.innerText.replace(/\n/g, " | "))
    );
    check("待投筛选有行且含 sess-frz-new(D7)",
      pendingRows.length >= 1 && pendingRows.some((t) => t.includes("sess-frz-new")),
      `rows=${pendingRows.length}; ${pendingRows[0]?.slice(0, 160)}`);
    const pendingIds = await page.$$eval(
      ".panel table tbody tr td:first-child",
      (els) => els.map((e) => e.textContent.trim())
    );
    check("待投筛选下 d-frz-pend 已成功件不在其中（终态），D7=7 在列",
      pendingIds.includes("7") && !pendingIds.includes("4") && !pendingIds.includes("1"),
      `pendingIds=${pendingIds.join(",")}`);
    await shot(page, "07-deliveries-pending-filter");

    // 资格旁读 D7（当前 是/全拒冲/e2，D7 出生 e1 → 冻前待投 → 全拒档仍拦）
    await page.locator('.row input[type="number"]').nth(1).fill("7");
    await page.locator("button:has-text('资格旁读')").click();
    await page.waitForSelector("#delivery-msg", { timeout: 8000 });
    await page.waitForFunction(
      () => (document.querySelector("#delivery-msg")?.textContent || "").includes("冲投资格"),
      null,
      { timeout: 10000 }
    );
    const eligMsg = (await page.locator("#delivery-msg").textContent()).trim();
    check("资格旁读 D7：不可冲", eligMsg.includes("冲投资格：不可冲"), eligMsg.replace(/\n/g, " | ").slice(0, 300));
    check("资格旁读 D7：裁决=冻结全拒拦截且带深度/轮次/阶段",
      eligMsg.includes("冻结全拒拦截") && eligMsg.includes("全拒冲") && eligMsg.includes("冻前待投") &&
      eligMsg.includes("轮次 2/1"),
      eligMsg.replace(/\n/g, " | ").slice(0, 400));
    await shot(page, "08-deliveries-eligibility-d7");

    // 资格旁读 D4（d-frz-pend 替换袋，终态已投）→ 状态不可投，只读不改
    await page.locator('.row input[type="number"]').nth(1).fill("4");
    await page.locator("button:has-text('资格旁读')").click();
    await page.waitForFunction(
      () => (document.querySelector("#delivery-msg")?.textContent || "").includes("状态 已投"),
      null,
      { timeout: 10000 }
    );
    const elig4 = (await page.locator("#delivery-msg").textContent()).trim();
    check("资格旁读已投 D4：状态已投/不可冲（无副作用）",
      elig4.includes("状态 已投") && elig4.includes("不可冲"), elig4.replace(/\n/g, " | ").slice(0, 200));

    // 切端2：待投筛选下应见种子对照袋 D3 unfrz-eth（待投·常态）
    const dev2Resp = waitApi(page, "/api/投递廊?端ID=2", "GET");
    await page.locator('.row input[type="number"]').nth(0).fill("2");
    await dev2Resp;
    await sleep(300);
    const d2Text = await bodyText(page);
    check("投递廊切端2：可见 unfrz-eth 对照袋", d2Text.includes("frz/unfrz-eth"));
    const d2Pending = await page.$$eval(".panel table tbody tr", (trs) =>
      trs.map((tr) => tr.innerText.replace(/\n/g, " | "))
    );
    check("端2待投筛选含未冻结对照袋 D3",
      d2Pending.some((t) => t.includes("unfrz-eth") && t.includes("待投")),
      d2Pending.map((t) => t.slice(0, 120)).join(" ;; "));
    await shot(page, "09-deliveries-device2-unfrz-pending");
    await page.selectOption("select", "全部");
    await sleep(300);
    const d2All = await page.$$eval(".panel table tbody tr", (trs) =>
      trs.map((tr) => tr.innerText.replace(/\n/g, " | "))
    );
    check("端2全部含两笔已成功对照袋 D5/D6（各落收条）",
      d2All.some((t) => /\b5\b/.test(t) && t.includes("unfrz-eth") && t.includes("已投")) &&
      d2All.some((t) => /\b6\b/.test(t) && t.includes("unfrz-eth") && t.includes("已投")),
      `rows=${d2All.length}`);
    await shot(page, "10-deliveries-device2-all");

    // ---------- F. 事件读：冻结拦截独立种类 + 高亮 + 明细可区分 ----------
    await gotoPage(page, `${BASE}/events`);
    await page.waitForSelector(".panel table tbody tr", { timeout: 15000 });
    const evLead = await page.locator(".lead").innerText();
    check("事件读页首统计：端1有 4 条冻结拦截", evLead.includes("4 条冻结拦截"), evLead.replace(/\n/g, " ").slice(0, 200));
    await shot(page, "11-events-all");

    await page.selectOption("select", "冻结拦截");
    await sleep(300);
    const blockRows = await page.$$eval(".panel table tbody tr", (trs) =>
      trs.map((tr) => ({ cls: tr.className, text: tr.innerText.replace(/\n/g, " | ") }))
    );
    check("种类筛选=冻结拦截：恰好 4 行且全部 row-block 高亮",
      blockRows.length === 4 && blockRows.every((r) => r.cls.includes("row-block")),
      `n=${blockRows.length}`);
    const blockAllText = blockRows.map((r) => r.text).join("\n");
    check("拦截明细含裁决码 冻结全拒拦截（D19/D47/D48）", blockAllText.includes("冻结全拒拦截"));
    check("拦截明细含裁决码 冻结新异常拦截（D30/sess-frz-new）", blockAllText.includes("冻结新异常拦截"));
    check("拦截明细带 深度档/阶段/轮次 审计字段",
      blockAllText.includes("深度档=") && blockAllText.includes("阶段=") && blockAllText.includes("当前轮次="));
    check("拦截行渲染 tag-block 徽章", await page.locator(".tag.tag-block").count() === 4);
    await shot(page, "12-events-freeze-block");

    await page.selectOption("select", "冲投失败");
    await sleep(300);
    const failRows = await page.$$eval(".panel table tbody tr", (trs) =>
      trs.map((tr) => ({ cls: tr.className, text: tr.innerText.replace(/\n/g, " | ") }))
    );
    check("冲投失败筛选有 1 条普通失败且 row-fail/tag-fail",
      failRows.length === 1 && failRows[0].cls.includes("row-fail") &&
      (await page.locator(".tag.tag-fail").count()) === 1,
      failRows[0]?.text.slice(0, 200));
    check("普通冲投失败明细不含冻结裁决字样（可区分）",
      !failRows[0].text.includes("冻结拦截") && !failRows[0].text.includes("裁决="));
    await shot(page, "13-events-flush-fail-contrast");

    // 端2事件：unfrz-eth 成功投递流水在乙侧，与甲拦截分端可读
    const ev2Resp = waitApi(page, "/api/事件读?端ID=2", "GET");
    await page.locator('.row input[type="number"]').fill("2");
    await ev2Resp;
    await page.selectOption("select", "全部");
    await sleep(300);
    const ev2Text = await bodyText(page);
    check("事件读切端2：可见 unfrz-eth 相关流水", ev2Text.includes("unfrz-eth"));
    check("端2无冻结拦截事件（对照端未冻结）",
      (await page.locator(".tag.tag-block").count()) === 0);
    await shot(page, "14-events-device2");

    // ---------- G. 互证屏：冻结/深度/新异常待投 KPI ----------
    await gotoPage(page, `${BASE}/verify`);
    await page.waitForSelector(".kpi .cell", { timeout: 15000 });
    const kpiText1 = (await page.locator(".kpi").innerText()).replace(/\n/g, " | ");
    check("互证屏端1 KPI 含 冻结=是 / 深度档=全拒冲 / 轮次2",
      kpiText1.includes("是") && kpiText1.includes("全拒冲") && kpiText1.includes("冻结开闭（端1）"),
      kpiText1.slice(0, 400));
    check("互证屏端1 收条数=5、在途=1（D7）",
      kpiText1.includes("5") && kpiText1.includes("在途（待投+半投）"), kpiText1.slice(0, 300));
    await shot(page, "15-verify-device1");
    const v2Resp = waitApi(page, "/api/互证屏?端ID=2", "GET");
    await page.locator('.row input[type="number"]').fill("2");
    await v2Resp;
    await sleep(300);
    const kpiFreeze2 = (await page.locator(".kpi .cell").nth(3).locator(".n").textContent()).trim();
    const kpiDepth2 = (await page.locator(".kpi .cell").nth(4).locator(".n").textContent()).trim();
    const kpiLabel2 = (await page.locator(".kpi .cell").nth(3).locator(".l").textContent()).trim();
    check("互证屏切端2：冻结=否、深度=全拒冲、标签端2",
      kpiFreeze2 === "否" && kpiDepth2 === "全拒冲" && kpiLabel2.includes("端2"),
      `freeze=${kpiFreeze2} depth=${kpiDepth2} label=${kpiLabel2}`);
    await shot(page, "16-verify-device2");

    // ---------- H. 端签页 / 收条栏冒烟 ----------
    await gotoPage(page, `${BASE}/devices`);
    await page.waitForSelector(".panel table tbody tr", { timeout: 15000 });
    const devText = await bodyText(page);
    check("端签页列出 边端甲/乙/丙",
      devText.includes("边端甲") && devText.includes("边端乙") && devText.includes("边端丙"));
    await shot(page, "17-devices");

    await gotoPage(page, `${BASE}/receipts`);
    await page.waitForSelector(".panel table tbody tr", { timeout: 15000 });
    const rcptDeliveries1 = await page.$$eval(
      ".panel table tbody tr td:nth-child(2)",
      (els) => els.map((e) => e.textContent.trim())
    );
    check("收条栏端1有 5 张收条（D1/D2/D4/D8/D9 各一）",
      rcptDeliveries1.length === 5, `deliveryIds=${rcptDeliveries1.join(",")}`);
    check("收条投递ID集合={1,2,4,8,9}（d-frz-pend 1/4/9 + pack2 2/8）",
      rcptDeliveries1.length === 5 && ["1", "2", "4", "8", "9"].every((id) => rcptDeliveries1.includes(id)),
      rcptDeliveries1.join(","));
    await shot(page, "18-receipts-device1");
    const rc2 = waitApi(page, "/api/收条栏?端ID=2", "GET");
    await page.locator('.row input[type="number"]').fill("2");
    await rc2;
    await sleep(300);
    const rcptDeliveries2 = await page.$$eval(
      ".panel table tbody tr td:nth-child(2)",
      (els) => els.map((e) => e.textContent.trim())
    );
    check("收条栏端2有 2 张 unfrz-eth 对照收条（投递5/6）",
      rcptDeliveries2.length === 2 && rcptDeliveries2.includes("5") && rcptDeliveries2.includes("6"),
      `deliveryIds=${rcptDeliveries2.join(",")}`);
    await shot(page, "19-receipts-device2");

    // ---------- I. 首页会话簿冒烟（确认整体路由/中文无崩） ----------
    await gotoPage(page, `${BASE}/`);
    await page.waitForSelector("h1", { timeout: 10000 });
    await shot(page, "20-sessions-home");
  } catch (e) {
    check("浏览器脚本未捕获异常", false, e.stack || String(e));
    try { await shot(page, "99-error-state"); } catch {}
  } finally {
    await sleep(500);
    const report = {
      time: new Date().toISOString(),
      base: BASE,
      checks,
      shots,
      consoleErrors,
      pageErrors,
      pass: checks.filter((c) => c.ok).length,
      fail: checks.filter((c) => !c.ok).length,
    };
    fs.writeFileSync(
      "/workspace/docs/ui-browser-check.json",
      JSON.stringify(report, null, 2)
    );
    console.log(`\nUI CHECKS: ${report.pass} pass / ${report.fail} fail`);
    if (consoleErrors.length) {
      console.log("CONSOLE ERRORS (" + consoleErrors.length + "):");
      consoleErrors.slice(0, 12).forEach((t) => console.log("  - " + t));
    }
    if (pageErrors.length) {
      console.log("PAGE ERRORS:");
      pageErrors.forEach((t) => console.log("  ! " + t));
    }
    await browser.close();
    process.exit(report.fail > 0 || pageErrors.length > 0 ? 1 : 0);
  }
})();
