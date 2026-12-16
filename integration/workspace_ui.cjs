/* Verify full workspace views, drafts, keyboard navigation and responsive forms. */
const assert = require("node:assert/strict");
const { chromium } = require(process.env.ANVIL_PLAYWRIGHT_PATH || "playwright");
const base = process.env.ANVIL_BASE_URL || "http://127.0.0.1:8004";
(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.ANVIL_BROWSER_CHANNEL ? { channel: process.env.ANVIL_BROWSER_CHANNEL } : {}) });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  const requests = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("request", (request) => requests.push(`${request.method()} ${new URL(request.url()).pathname}`));
  page.on("dialog", (dialog) => dialog.accept());
  const nav = (view) => page.locator(`.workspace-navigation [data-workspace-view="${view}"]`);
  async function check(view) {
    assert.equal(await page.locator("body").getAttribute("data-workspace"), view);
    assert.equal(await page.locator("[data-workspace-page]:visible").count(), 1);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "no horizontal page overflow");
    if (process.env.ANVIL_AXE_PATH) {
      await page.addScriptTag({ path: process.env.ANVIL_AXE_PATH });
      const result = await page.evaluate(() => axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } }));
      assert.deepEqual(result.violations.map((item) => ({ id: item.id, targets: item.nodes.map((node) => node.target) })), [], `accessibility: ${view}`);
    }
  }
  try {
    await page.route("**/api/auth/status", (route) => route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ auth_required: false, setup_required: false, authenticated: true, user: { id: "ui-admin", email: "admin@example.test", role: "admin", active: true } }),
    }));
    await page.goto(base);
    await page.waitForFunction(() => document.querySelector("#api-indicator").textContent === "API conectada");
    const fieldError = await page.evaluate(async () => {
      const { scenarioApi } = await import("/api.js");
      const originalFetch = window.fetch;
      window.fetch = async () => new Response(JSON.stringify({ detail: [
        { loc: ["body", "devices", 0, "config", "rack"], msg: "Field required" },
        { loc: ["body", "devices", 1, "config", "slot"], msg: "Input should be greater than or equal to 0" },
      ] }), { status: 422, headers: { "Content-Type": "application/json" } });
      try {
        await scenarioApi.create({});
        return "request unexpectedly succeeded";
      } catch (error) {
        return error.message;
      } finally {
        window.fetch = originalFetch;
      }
    });
    assert.equal(fieldError, "devices[0].config.rack: Field required · devices[1].config.slot: Input should be greater than or equal to 0", "validation errors retain the field path to edit");
    await check("projects");
    await page.locator("#new-scenario-button").click();
    await page.locator("#scenario-name").fill("Borrador conservado");
    await check("editor");
    assert(!(await page.locator("#node-palette").isVisible()));
    await nav("catalog").focus();
    await page.keyboard.press("Enter");
    await check("catalog");
    await page.locator('[data-node-type="plc-s7"]').click();
    await check("config");
    assert(!(await page.locator("#runtime-panel").isVisible()));
    assert(!(await page.locator('[data-device-field="config.rack"]').isVisible()));
    await page.locator(".protocol-settings summary").click();
    await page.locator('[data-device-field="config.slot"]').fill("2");
    await page.locator("[data-component-type]").selectOption("io_channel");
    await page.locator('[data-add-component="selected"]').click();
    await page.locator('[data-component-field="data_type"]').selectOption("REAL");
    await page.locator("[data-component-type]").selectOption("io_channel");
    await page.locator('[data-add-component="selected"]').click();
    const createResponse = page.waitForResponse((response) =>
      response.url().endsWith("/api/scenarios") && response.request().method() === "POST");
    await page.locator("#save-button").click();
    const createdScenario = await createResponse;
    assert.equal(createdScenario.status(), 201, `scenario save failed: ${await createdScenario.text()}`);
    const createdScenarioId = (await createdScenario.json()).id;
    await nav("editor").click();
    const deployPath = `**/api/scenarios/${createdScenarioId}/deploy`;
    await page.route(deployPath, (route) => route.fulfill({
      status: 422,
      contentType: "application/json",
      body: JSON.stringify({ detail: {
        message: "El escenario no supera la validación previa al despliegue.",
        errors: [
          { path: "devices[0].config.rack", message: "Invalid rack value" },
          { path: "devices[0].config.slot", message: "Invalid slot value" },
        ],
      } }),
    }));
    const failedDeploy = page.waitForResponse((response) =>
      response.url().endsWith(`/api/scenarios/${createdScenarioId}/deploy`) && response.request().method() === "POST",
    { timeout: 10000 });
    await page.locator("#deploy-button").click();
    let failedDeployResponse;
    try {
      failedDeployResponse = await failedDeploy;
    } catch (error) {
      const buttonState = await page.locator("#deploy-button").evaluate((button) => ({ disabled: button.disabled, text: button.textContent }));
      const status = await page.locator("#scenario-status").innerText().catch(() => "unavailable");
      const toast = await page.locator("#toast").innerText().catch(() => "unavailable");
      throw new Error(`Deployment request was not sent: status=${status}; button=${JSON.stringify(buttonState)}; toast=${toast}; pageErrors=${errors.join(" | ")}; recentRequests=${requests.slice(-12).join(" | ")}; ${error.message}`);
    }
    assert.equal(failedDeployResponse.status(), 422);
    await page.locator("#toast.visible").waitFor();
    const actionableError = "devices[0].config.rack: Invalid rack value · devices[0].config.slot: Invalid slot value";
    assert.equal((await page.locator("#toast").textContent()).trim(), actionableError, "deployment error toast identifies both invalid device fields");
    await nav("telemetry").click();
    await page.locator('[data-runtime-tab="activity"]').click();
    assert((await page.locator("#event-log").textContent()).includes(actionableError), "deployment error is retained in scenario activity");
    await page.unroute(deployPath);
    await nav("editor").click();
    await check("editor");
    assert.equal(await page.locator("#scenario-name").inputValue(), "Borrador conservado");
    const canvas = await page.locator(".canvas-panel").boundingBox();
    assert(canvas.height > 650 && canvas.width > 900, "editor gets the full work area");
    await page.locator('.page-editor [data-workspace-view="config"]').click();
    assert.equal(await page.locator('[data-device-field="config.slot"]').inputValue(), "2");
    const profileScenario = await (await page.request.get(`${base}/api/scenarios/${createdScenarioId}`)).json();
    const profileDeviceId = profileScenario.devices.find((device) => device.device_type === "plc-s7")?.node_id;
    assert(profileDeviceId, "saved scenario contains the S7 PLC used for profile export");
    const profileCsvResponse = page.waitForResponse((response) =>
      response.url().endsWith(`/api/scenarios/${createdScenarioId}/devices/${profileDeviceId}/profile.csv`)
      && response.request().method() === "GET", { timeout: 10000 });
    const profileCsvDownload = page.waitForEvent("download", { timeout: 10000 });
    await page.locator("[data-export-device-profile-csv]").click();
    let profileCsv, downloadedProfileMap;
    try {
      [profileCsv, downloadedProfileMap] = await Promise.all([profileCsvResponse, profileCsvDownload]);
    } catch (error) {
      const button = await page.locator("[data-export-device-profile-csv]").evaluate((element) => ({
        html: element.outerHTML,
        disabled: element.disabled,
        visible: Boolean(element.getClientRects().length),
        owner: element.closest("#inspector")?.textContent.slice(-500),
      })).catch(() => null);
      throw new Error(`Device profile CSV UI did not complete: button=${JSON.stringify(button)}; recentRequests=${requests.slice(-12).join(" | ")}; pageErrors=${errors.join(" | ")}; ${error.message}`);
    }
    assert.equal(profileCsv.status(), 200, `device profile CSV failed: ${await profileCsv.text()}`);
    const profileCsvText = await profileCsv.text();
    const profileJson = await (await page.request.get(`${base}/api/scenarios/${createdScenarioId}/devices/${profileDeviceId}/profile`)).json();
    const resolvedAddresses = profileJson.resolved_mapping.map((point) => point.address);
    assert(profileCsvText.includes("component_name") && resolvedAddresses.length > 0, "CSV includes the resolved S7 map columns and points");
    for (const address of resolvedAddresses) assert(profileCsvText.includes(address), `CSV includes resolved address ${address}`);
    assert.equal(downloadedProfileMap.suggestedFilename(), `anvil-device-${profileDeviceId}-map.csv`);
    await downloadedProfileMap.delete();
    await nav("catalog").click();
    await page.locator('[data-node-type="field-pipe"]').click();
    await page.locator('[data-field-prop="loss_model"]').selectOption("darcy_weisbach");
    await page.locator('[data-field-prop="diameter_mm"]').fill("80");
    await page.locator('[data-field-prop="length_m"]').fill("120");
    await page.locator('[data-field-prop="roughness_mm"]').fill("0.15");
    const pipeUpdate = page.waitForResponse((response) =>
      response.url().endsWith(`/api/scenarios/${createdScenarioId}`)
      && response.request().method() === "PUT");
    await page.locator("#save-button").click();
    const pipeUpdateResponse = await pipeUpdate;
    assert.equal(pipeUpdateResponse.status(), 200, `geometry pipe save failed: ${await pipeUpdateResponse.text()}`);
    const savedPipeScenario = await (await page.request.get(`${base}/api/scenarios/${createdScenarioId}`)).json();
    const savedPipe = (savedPipeScenario.field_objects || []).find((field) => field.type === "pipe");
    assert(savedPipe, "new process pipe is persisted by the scenario API");
    assert.equal(savedPipe.loss_model, "darcy_weisbach");
    assert.equal(savedPipe.diameter_mm, 80);
    assert.equal(savedPipe.length_m, 120);
    assert.equal(savedPipe.roughness_mm, 0.15);
    await nav("telemetry").click();
    await check("telemetry");
    await page.locator('[data-runtime-tab="exercise"]').click();
    await page.locator("[data-exercise-add-objective]").click();
    await page.locator('[data-exercise-objective-index="0"][data-exercise-objective-field="kind"]')
      .selectOption("field_value");
    await page.locator('[data-exercise-objective-index="0"][data-exercise-objective-field="target"]')
      .selectOption(savedPipe.object_id);
    await page.locator('[data-exercise-objective-index="0"][data-exercise-objective-field="property"]')
      .selectOption("pressure_drop_kpa");
    await page.locator("[data-exercise-add-objective]").click();
    await page.locator('[data-exercise-objective-index="1"][data-exercise-objective-field="kind"]')
      .selectOption("field_trend");
    await page.locator('[data-exercise-objective-index="1"][data-exercise-objective-field="target"]')
      .selectOption(savedPipe.object_id);
    await page.locator('[data-exercise-objective-index="1"][data-exercise-objective-field="property"]')
      .selectOption("pressure_drop_kpa");
    const fieldExerciseResponse = page.waitForResponse((response) =>
      response.url().endsWith(`/api/scenarios/${createdScenarioId}/exercises`)
      && response.request().method() === "POST");
    await page.locator("[data-exercise-create]").click();
    const fieldExercise = await fieldExerciseResponse;
    assert.equal(fieldExercise.status(), 201, `field objective was rejected: ${await fieldExercise.text()}`);
    const fieldDefinition = await fieldExercise.json();
    assert.equal(fieldDefinition.definition.objectives[0].object_id, savedPipe.object_id);
    assert.equal(fieldDefinition.definition.objectives[0].property, "pressure_drop_kpa");
    assert.equal(fieldDefinition.definition.objectives[1].kind, "field_trend");
    assert.equal(fieldDefinition.definition.objectives[1].property, "pressure_drop_kpa");
    await page.locator('[data-runtime-tab="activity"]').click();
    assert(await page.locator("#event-log").isVisible());
    await page.locator('[data-runtime-tab="capture"]').click();
    assert(await page.locator("[data-evidence-export]").isVisible(), "evidence ZIP export is available in telemetry for instructors");
    assert.equal(await page.locator("[data-evidence-include-capture]").isChecked(), false, "active capture is excluded unless explicitly selected");
    assert.equal(await page.locator("[data-evidence-include-capture]").isDisabled(), true, "capture cannot be selected when none is active");
    assert((await page.locator(".capture-consumption-note").textContent()).includes("detendrá y consumirá"), "UI explains that bundling consumes the selected capture");
    const runtime = await page.locator("#runtime-panel").boundingBox();
    assert(runtime.height > 650 && runtime.width > 900, "telemetry gets the full work area");
    await nav("catalog").click();
    await page.locator('[data-node-type="hmi"]').click();
    assert(await nav("hmi").isVisible(), "adding an HMI exposes its operator view");
    await nav("editor").click();
    await page.locator('.page-editor [data-workspace-view="config"]').click();
    await page.locator("[data-hmi-target]").check();
    await page.locator("[data-hmi-add-alarm]").click();
    assert.equal(await page.locator("[data-hmi-alarm-rule-field='address']").first().locator("option").count(), 3, "HMI alarm editor offers the selected PLC's numeric and digital tags");
    await page.locator("[data-hmi-alarm-rule-field='address']").selectOption({ index: 1 });
    await page.locator("[data-hmi-alarm-rule-field='above']").fill("6.5");
    await page.locator("[data-hmi-add-alarm]").click();
    await page.locator("[data-hmi-alarm-rule-field='address']").nth(1).selectOption({ index: 2 });
    await page.locator("[data-hmi-alarm-rule-field='expected_state']").selectOption("true");
    assert.equal(await page.locator("[data-hmi-remove-alarm]").count(), 2, "HMI numeric and BOOL alarm rules can be edited and removed");
    await nav("hmi").click();
    await check("hmi");
    assert.equal(await page.locator("[data-hmi-console-device] option").count(), 2, "operator view selects the configured HMI");
    await page.waitForFunction(() => document.querySelector("[data-hmi-console-status]").textContent.includes("Guarda"));
    assert(await page.locator("[data-hmi-console-status]").textContent().then((value) => value.includes("Guarda")), "unsaved changes block HMI operation");
    const synoptic = await page.evaluate(async () => {
      const { buildHmiSynoptic } = await import("/hmi-synoptic.js");
      return buildHmiSynoptic({
        hmi: { config: { target_node_ids: "plc-1" } },
        fieldObjects: [
          { object_id: "pump-1", type: "pump", name: "Bomba <A>", unit: "L/min", position: { x: 10, y: 20 } },
          { object_id: "tank-1", type: "tank", name: "Depósito", capacity_liters: 1000, position: { x: 360, y: 20 } },
          { object_id: "level-sensor", type: "analog_sensor", name: "Nivel", unit: "%", position: { x: 700, y: 20 } },
          { object_id: "hidden-valve", type: "valve", name: "No seleccionada", position: { x: 720, y: 20 } },
        ],
        signalConnections: [
          { connection_id: "s1", source: { kind: "device", node_id: "plc-1", address: "DB1.DBX0.0" }, target: { kind: "field", object_id: "pump-1", port: "command" } },
          { connection_id: "s2", source: { kind: "field", object_id: "pump-1", port: "flow" }, target: { kind: "device", node_id: "plc-1", address: "DB1.DBD4" } },
          { connection_id: "s3", source: { kind: "field", object_id: "level-sensor", port: "value" }, target: { kind: "device", node_id: "plc-1", address: "DB1.DBD8" } },
        ],
        processConnections: [
          { connection_id: "p1", source: { object_id: "pump-1", port: "flow" }, target: { object_id: "tank-1", port: "inlet" } },
          { connection_id: "p2", source: { object_id: "tank-1", port: "level" }, target: { object_id: "level-sensor", port: "measurement" } },
        ],
        snapshot: { values: [
          { node_id: "plc-1", address: "DB1.DBX0.0", data_type: "BOOL", value: true },
          { node_id: "plc-1", address: "DB1.DBD4", data_type: "REAL", value: 35.5, unit: "L/min" },
          { node_id: "plc-1", address: "DB1.DBD8", data_type: "REAL", value: 55.2, unit: "%" },
        ] },
      });
    });
    assert(synoptic.includes("hmi-process-link"), "synoptic draws the physical process connection");
    assert(synoptic.includes("55,2 %") && synoptic.includes("35,5 L/min"), "synoptic displays values returned by the selected PLC");
    assert(synoptic.includes("Bomba &lt;A&gt;"), "synoptic escapes field names");
    assert(!synoptic.includes("No seleccionada"), "synoptic hides field objects outside the HMI target scope");
    await page.locator("[data-hmi-console-values]").evaluate((root, html) => { root.innerHTML = html; }, synoptic);
    assert.equal(await page.locator(".hmi-synoptic-node").count(), 3, "synoptic renders only the process objects in the selected target graph");
    assert.equal(await page.locator(".hmi-process-link").count(), 2, "synoptic renders physical connections as SVG paths");
    assert((await page.locator(".hmi-synoptic-stage").evaluate((stage) => stage.getBoundingClientRect().width)) > 600, "process diagram has a scrollable layout area");
    await check("hmi");
    const hmiRefresh = await page.evaluate(async () => {
      const { clearHmiInputEdited, markHmiInputEdited, setHmiFreshness, updateHmiLiveView, updateHmiSynoptic } = await import("/hmi-live-view.js");
      const panel = document.createElement("section");
      panel.className = "hmi-console";
      panel.innerHTML = '<p data-hmi-console-status role="status"></p><p data-hmi-read-time>Sin lecturas</p><div data-hmi-console-values></div>';
      document.body.append(panel);
      const output = panel.querySelector("[data-hmi-console-values]");
      const markup = (value, inputValue, feedback = "") => `<div class="hmi-live-grid"><article class="hmi-point" data-hmi-live-key="point:plc:DB1"><output aria-label="Valor actual de Caudal">${value}</output><details><summary>Detalles</summary><span>Configuración</span></details><div data-hmi-action-feedback>${feedback}</div><input data-hmi-value type="number" value="${inputValue}"><button data-hmi-write type="button">Escribir</button><button data-hmi-ack type="button">Reconocer</button></article></div>`;
      const synopticMarkup = (value) => `<section class="hmi-synoptic"><article data-hmi-object="tank"><output>${value}</output></article></section>`;
      updateHmiLiveView(output, markup("10", "1"));
      updateHmiSynoptic(output, synopticMarkup("nivel 10"));
      const grid = output.querySelector(".hmi-live-grid");
      const card = output.querySelector(".hmi-point");
      const input = output.querySelector("input[data-hmi-value]");
      const synoptic = output.querySelector(".hmi-synoptic");
      const details = output.querySelector("details");
      const feedback = output.querySelector("[data-hmi-action-feedback]");
      details.open = true;
      feedback.textContent = "Escritura completada";
      markHmiInputEdited(input);
      input.value = "7";
      input.focus();
      updateHmiLiveView(output, markup("20", "2"));
      const retainedAcrossValuesOnlyUpdate = output.querySelector(".hmi-synoptic") === synoptic;
      updateHmiSynoptic(output, synopticMarkup("nivel 20"));
      const keptDraft = input.value === "7" && document.activeElement === input;
      const retainedOperatorState = details.open && output.querySelector("details") === details
        && output.querySelector("[data-hmi-action-feedback]") === feedback
        && feedback.textContent === "Escritura completada";
      const retained = output.querySelector(".hmi-live-grid") === grid
        && output.querySelector(".hmi-point") === card
        && output.querySelector("input[data-hmi-value]") === input
        && output.querySelector(".hmi-synoptic") === synoptic;
      const freshValues = output.querySelector(".hmi-point output").textContent === "20"
        && output.querySelector(".hmi-synoptic output").textContent === "nivel 20";
      clearHmiInputEdited(input);
      updateHmiLiveView(output, markup("30", "3"));
      const draftUpdatesAfterWrite = input.value === "3";
      const control = output.querySelector("[data-hmi-value]");
      setHmiFreshness(output, false, "Escenario detenido · despliega para actualizar.");
      const staleControlsBlocked = control.disabled
        && output.querySelector("[data-hmi-write]").disabled
        && output.querySelector("[data-hmi-ack]").disabled
        && output.dataset.stale === "true"
        && output.querySelector(".hmi-point").classList.contains("is-stale")
        && output.querySelector(":scope > .hmi-stale-banner")?.textContent.includes("Escenario detenido")
        && panel.querySelector("[data-hmi-console-status]").textContent.includes("Escenario detenido");
      setHmiFreshness(output, true);
      const freshControlsEnabled = !control.disabled && !output.querySelector("[data-hmi-write]").disabled
        && !output.querySelector("[data-hmi-ack]").disabled && !output.dataset.stale
        && !output.querySelector(".hmi-point").classList.contains("is-stale")
        && !output.querySelector(":scope > .hmi-stale-banner")
        && panel.querySelector("[data-hmi-read-time]").textContent.startsWith("Última lectura");
      return { retained, keptDraft, freshValues, draftUpdatesAfterWrite, retainedAcrossValuesOnlyUpdate, retainedOperatorState, staleControlsBlocked, freshControlsEnabled };
    });
    assert.deepEqual(hmiRefresh, { retained: true, keptDraft: true, freshValues: true, draftUpdatesAfterWrite: true, retainedAcrossValuesOnlyUpdate: true, retainedOperatorState: true, staleControlsBlocked: true, freshControlsEnabled: true }, "HMI refresh updates values without rebuilding cards, synoptic, focus, open details, action feedback or an in-progress draft; stale controls lock and recover with freshness");
    assert.equal(await page.getByRole("status", { name: "Valor actual de Caudal" }).count(), 1, "screen readers can identify the HMI point value after live refresh");
    await page.locator(".hmi-console").last().evaluate((panel) => panel.remove());
    await nav("catalog").click();
    await page.locator('[data-node-type="attacker-station"]').click();
    await nav("editor").click();
    await page.locator('.page-editor [data-workspace-view="config"]').click();
    await page.locator(".protocol-settings summary").click();
    const participantAccess = page.locator('[data-device-field="config.participant_access_enabled"]');
    assert.equal(await participantAccess.isChecked(), false, "participant network access is opt-in");
    await participantAccess.check();
    assert.equal(await participantAccess.isChecked(), true, "inspector enables participant access to its zone");
    await page.setViewportSize({ width: 390, height: 844 });
    for (const view of ["projects", "editor", "catalog", "telemetry", "hmi"]) {
      await nav(view).click();
      await check(view);
    }
    await nav("editor").click();
    await page.locator('.page-editor [data-workspace-view="config"]').click();
    await check("config");
    const clipped = await page.locator('.page-config input, .page-config select').evaluateAll((fields) => fields.filter((field) => field.getClientRects().length && field.getBoundingClientRect().right > innerWidth).map((field) => field.outerHTML));
    assert.deepEqual(clipped, [], "mobile form controls fit the viewport");
    assert.deepEqual(errors, []);
    console.log(`Workspace UI OK: full views, HMI selection, participant station opt-in, device-profile CSV download, desktop dimensions, drafts, keyboard, activity and mobile controls${process.env.ANVIL_AXE_PATH ? " plus axe accessibility audit" : ""}.`);
  } finally {
    await browser.close();
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });
