/** 单次补拍：最终 format.js 下去重后的 D7 资格旁读消息（新文件名，避免读图缓存歧义）。 */
const { chromium } = require("/tmp/pw/node_modules/playwright");
process.env.LD_LIBRARY_PATH =
  "/tmp/chromelibs/usr/lib/x86_64-linux-gnu:/tmp/chromelibs/lib/x86_64-linux-gnu";
process.env.FONTCONFIG_FILE = "/tmp/chromefonts/fonts.conf";

(async () => {
  const browser = await chromium.launch({
    executablePath: "/home/node/.cache/ms-playwright/chromium-1148/chrome-linux/chrome",
    headless: true,
    args: ["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"],
  });
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: "zh-CN" })).newPage();
  await page.goto("http://127.0.0.1:5173/deliveries", { waitUntil: "domcontentloaded" });
  await page.waitForSelector(".panel table tbody tr", { timeout: 15000 });
  await page.selectOption("select", "待投");
  await page.locator('.row input[type="number"]').nth(1).fill("7");
  await page.locator("button:has-text('资格旁读')").click();
  await page.waitForFunction(
    () => (document.querySelector("#delivery-msg")?.textContent || "").includes("冲投资格"),
    null,
    { timeout: 10000 }
  );
  await page.waitForTimeout(300);
  const msg = await page.locator("#delivery-msg").innerText();
  console.log("MSG_LINES=" + JSON.stringify(msg.split("\n")));
  const dupCount = (msg.match(/说明：规钉深度/g) || []).length;
  console.log("SHUOMING_COUNT=" + dupCount);
  await page.screenshot({ path: "/workspace/docs/ui-shots/08b-eligibility-d7-final.png", fullPage: true });
  await browser.close();
  process.exit(dupCount === 1 ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(1); });
