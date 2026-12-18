import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const read = path => readFile(new URL("../backend/static/" + path, import.meta.url), "utf8");
const tokens = new Map([...((await read("ui/tokens.css")).matchAll(/--anvil-([\w-]+):\s*([^;]+);/g))]
  .map(([, key, value]) => [key, value]));
const css = (await Promise.all(["application","tokens","controls","shell","editor","operations","engineering","components"].map(name => read("ui/" + name + ".css")))).join("\n") + await read("design-system/catalog.css");

function luminance(key) {
  const color = tokens.get(key);
  assert.match(color, /^#[\da-f]{6}$/i);
  const [r, g, b] = color.slice(1).match(/../g).map(hex => parseInt(hex, 16) / 255)
    .map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a, b, min) {
  const [dark, light] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  const ratio = (light + 0.05) / (dark + 0.05);
  assert.ok(ratio >= min, a + " / " + b + " = " + ratio);
}

test("Cada referencia CSS tiene un token declarado", () => {
  for (const [, key] of css.matchAll(/var\(--anvil-([\w-]+)/g)) assert.ok(tokens.has(key), key);
});

test("Contraste de texto, estados y límites de controles", () => {
  for (const bg of ["bg", "panel", "raised"]) {
    for (const fg of ["text", "muted", "accent", "success", "info", "warning", "danger"]) contrast(fg, bg, 4.5);
    for (const fg of ["control", "focus"]) contrast(fg, bg, 3);
  }
  for (const bg of ["accent", "hover", "pressed", "brand"]) contrast("ink", bg, 4.5);
});

test("El catálogo no usa la API ni los módulos del editor", async () => {
  const source = await read("design-system/index.html") + await read("design-system/catalog.js");
  assert.doesNotMatch(source, /\/api\/|\bfetch\s*\(|\bWebSocket\s*\(|bootstrap\.js|app\.js/);
  const ids = [...source.matchAll(/\bid="([^"]+)"/g)].map(([, id]) => id);
  assert.equal(new Set(ids).size, ids.length);
  for (const [, id] of source.matchAll(/href="#([^"]+)"/g)) assert.ok(ids.includes(id), id);
});

test("Los símbolos de ingeniería tienen una caja común e identificadores únicos", async () => {
  const sprite = await read("ui/equipment.svg");
  const ids = [...sprite.matchAll(/<symbol id="([\w-]+)" viewBox="0 0 96 64">/g)].map(m => m[1]);
  assert.equal(new Set(ids).size, ids.length);
  assert.equal(ids.length, (sprite.match(/<symbol /g) || []).length);
  for (const id of ["scada","hmi","switch","plc","io","tank","pump","valve","sensor"]) {
    assert.ok(ids.includes(id), id);
  }
  contrast("wire", "bg", 3);
  contrast("symbol", "selection", 4.5);
});

test("El catálogo y el lienzo comparten referencias seguras a los símbolos", async () => {
  const { equipmentIcon } = await import("../backend/static/ui/equipment.mjs");
  const svg = await read("ui/equipment.svg");
  for (const type of ["plc-s7","hmi","scada","modbus-tcp","ethernet-switch","field-tank","field-pump","field-valve","field-proportional_valve","field-analog_sensor","field-motor","field-variable_speed_drive","field-heater","field-pipe","field-flow_splitter","field-flow_mixer","field-reactor","field-digital_input","field-alarm","gateway","firewall","attacker-station","engineering-station"]) {
    const icon = equipmentIcon(type);
    const id = icon.match(/equipment\.svg#([a-z-]+)/)?.[1];
    assert.ok(id && svg.includes(`<symbol id="${id}"`), type);
  }
  for (const type of ["__proto__", "other", '"><script>']) assert.equal(equipmentIcon(type), "");
});

test("La aplicación utiliza una única entrada de diseño y conserva Drawflow", async () => {
  const page = await read("index.html");
  const links = [...page.matchAll(/rel="stylesheet" href="([^"]+)"/g)].map(m => m[1]);
  assert.deepEqual(links, ["/vendor/drawflow.min.css", "/ui/application.css"]);
  const entry = await read("ui/application.css");
  for (const layer of ["components","controls","shell","editor","operations"]) {
    assert.ok(entry.includes("./" + layer + ".css"));
    assert.ok((await read("ui/" + layer + ".css")).trim());
  }
  assert.match(css, /height:\s*var\(--hmi-stage-height\)/);
  assert.match(css, /width:\s*var\(--hmi-stage-width\)/);
  assert.match(css, /data-stale=true[^{}]*data-hmi-ack[^{}]*\{[^}]*pointer-events:\s*none/);
});

test("El catálogo incluye todos los símbolos del producto", async () => {
  const catalog = await read("design-system/catalog.js");
  const markup = await read("ui/equipment.svg");
  for (const [, id] of markup.matchAll(/<symbol id="([\w-]+)"/g)) {
    assert.ok(catalog.includes("['" + id + "',"), id);
  }
});
