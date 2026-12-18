// Isolated UI contract. All API requests are intercepted before opening the editor.
const assert = require("node:assert/strict");
const { chromium } = require(process.env.ANVIL_PLAYWRIGHT_PATH || "playwright");
const base = process.env.ANVIL_BASE_URL || "http://localhost:8000";

(async () => {
  const browser = await chromium.launch({ headless: true });
  const errors = [];
  try {
    for (const role of ["admin", "designer"]) {
      const page = await browser.newPage({ reducedMotion: "reduce" });
      page.on("pageerror", error => errors.push(error.message));
      await page.route("**/api/**", route => {
        const path = new URL(route.request().url()).pathname;
        const json = path === "/api/auth/status"
          ? { auth_required: true, authenticated: true, user: { role, email: "demo@example.invalid" } }
          : path === "/api/health" ? { status: "ok" } : [];
        return route.fulfill({ json });
      });
      await page.goto(base);
      await page.locator(".empty-list").waitFor();
      await page.locator("#new-scenario-button").click();
      const nav = view => page.locator(`.workspace-navigation [data-workspace-view="${view}"]`);
      await nav("catalog").click();
      await page.locator('[data-node-type="plc-s7"]').click();
      await nav("editor").click();
      await page.locator(".av-tree button").first().click();
      assert.match(await page.locator("#av-properties").innerText(), /PLC/);
      assert.equal(await page.locator("#deploy-button").isVisible(), role === "admin");
      assert.equal(await page.locator(".av-operation-note").isVisible(), role === "designer");
      const toggle = page.locator(".av-dock [aria-expanded]");
      const canvas = page.locator("#drawflow");
      const height = (await canvas.boundingBox()).height;
      await toggle.focus();
      await page.keyboard.press("Enter");
      assert.equal(await toggle.getAttribute("aria-expanded"), "false");
      assert.ok((await canvas.boundingBox()).height > height);
      await page.keyboard.press("Space");
      assert.equal(await toggle.getAttribute("aria-expanded"), "true");
      assert.ok(await toggle.evaluate(el => el.matches(":focus-visible")));
      await page.locator("#help-button").click();
      await page.locator("#help-dialog").waitFor();
      await page.keyboard.press("Escape");
      assert.equal(await page.locator("#help-dialog").isVisible(), false);
      for (const width of [1440,1024,768,390,320,720]) {
        await page.setViewportSize({width, height:width === 720 ? 450 : 900});
        const overflow = await page.evaluate(() => [...document.querySelectorAll(".topbar,.workspace-navigation,.page-editor,.canvas-toolbar")]
          .filter(el => el.scrollWidth > el.clientWidth + 1).map(el => el.className));
        assert.deepEqual(overflow, [], role + " " + width + " " + overflow);
        if (process.env.ANVIL_SCREENSHOTS && [1440,320].includes(width)) {
          await page.screenshot({path: `${process.env.ANVIL_SCREENSHOTS}/${role}-${width}.png`});
        }
      }
      await page.close();
    }
    const catalog = await browser.newPage({ reducedMotion: "reduce" });
    catalog.on("pageerror", error => errors.push(error.message));
    await catalog.goto(base + "/design-system/#mandos");
    const example = catalog.locator("#mandos");
    for (const [label, expected] of [["Desplegar", "En ejecución"], ["Pausar", "En pausa"],
      ["Reanudar", "En ejecución"], ["Detener", "Detenido"]]) {
      await example.getByRole("button", {name: label, exact: true}).click();
      assert.equal(await example.locator("[data-run-state]").innerText(), expected);
    }
    await example.locator(".av-disclosure").click();
    assert.equal(await example.locator("#sample-log").isVisible(), false);
    await catalog.close();
    assert.deepEqual(errors, []);
    console.log("Engineering UI passed");
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
