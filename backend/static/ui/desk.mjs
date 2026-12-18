import { bindDisclosure } from "./disclosure.mjs";
import { equipmentIcon } from "./equipment.mjs";

const paths = [
  "M3 5h7l2 3h9v12H3zM3 11h18",
  "M8 3h8v6H8zM3 16h6v5H3zM15 16h6v5h-6zM12 9v4M6 16v-3h12v3",
  "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  "M2 12h5l3-9 4 18 3-9h5",
  "M2 4h20v13H2zM12 17v4m-5 0h10M6 12l3-3 3 2 5-4",
];
export function navigationIcon(index) {
  return `<svg class="av-icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[index]}"/></svg>`;
}

const byId = id => document.getElementById(id);
const keyOf = item => item?.node_id || item?.object_id || "";
const typeOf = item => item.device_type || "field-" + item.type;

export function mountEngineeringDesk(page, nav) {
  nav.insertAdjacentHTML("beforeend", `<section class="av-tree" aria-label="Árbol del proyecto">
    <h2 class="av-pane-title">Árbol del proyecto</h2>
    <div id="av-branches"></div></section>`);
  page.insertAdjacentHTML("beforeend", `<aside class="av-inspect">
    <h2 class="av-pane-title">Inspector de equipo</h2>
    <div id="av-properties"></div></aside>
    <section class="av-dock" aria-label="Diagnóstico">
      <header class="av-pane-title">
        <button type="button" class="av-disclosure" aria-expanded="true" aria-controls="av-activity">Diagnóstico</button>
        <button type="button" data-workspace-view="telemetry">Ver telemetría →</button></header>
      <div id="av-activity"></div></section>`);
  page.querySelector(".av-inspect").append(page.querySelector('[data-workspace-view="config"]'));
  const display = document.createElement("button");
  display.type = "button";
  display.textContent = "Detalles de equipos";
  display.setAttribute("aria-pressed", "false");
  display.onclick = () => {
    const detailed = page.classList.toggle("av-detailed");
    display.setAttribute("aria-pressed", String(detailed));
    window.dispatchEvent(new Event("resize"));
  };
  page.querySelector(".page-actions").prepend(display);
  bindDisclosure(page.querySelector(".av-disclosure"));
  const log = byId("event-log");
  const refresh = () => byId("av-activity").replaceChildren(...Array.from(log.children, row => row.cloneNode(true)));
  new MutationObserver(refresh).observe(log, {childList:true});
  refresh();
  byId("av-branches").onclick = event => {
    const button = event.target.closest("button[data-equipment]");
    const picker = byId("device-selector");
    if (!button || picker.disabled) return;
    picker.value = button.dataset.equipment;
    picker.dispatchEvent(new Event("change", {bubbles:true}));
  };
  inspectEquipment(null);
}

export function renderProjectTree(devices, fields, selected) {
  const tree = byId("av-branches");
  const closed = new Set([...tree.querySelectorAll("details:not([open])")].map(d => d.dataset.group));
  const focus = document.activeElement?.dataset.equipment;
  const groups = new Map([["Supervisión", []], ["Control y red", []], ["Campo", fields]]);
  for (const device of devices) {
    groups.get(["hmi","scada"].includes(device.device_type) ? "Supervisión" : "Control y red").push(device);
  }
  tree.replaceChildren();
  for (const [label, items] of groups) {
    if (!items.length) continue;
    const branch = document.createElement("details");
    branch.dataset.group = label;
    branch.open = !closed.has(label);
    const summary = document.createElement("summary");
    summary.textContent = label + " · " + items.length;
    branch.append(summary);
    tree.append(branch);
    for (const item of items) {
      const row = document.createElement("button");
      row.type = "button";
      row.dataset.equipment = keyOf(item);
      row.innerHTML = equipmentIcon(typeOf(item)) || navigationIcon(2);
      const name = document.createElement("span");
      name.textContent = item.name;
      row.title = item.name;
      row.append(name);
      branch.append(row);
      if (row.dataset.equipment === focus) row.focus({preventScroll:true});
    }
  }
  if (!tree.childElementCount) tree.innerHTML = '<p>Sin equipos en el proyecto.</p>';
  inspectEquipment([...devices, ...fields].find(item => keyOf(item) === selected));
}

export function inspectEquipment(item) {
  const panel = byId("av-properties");
  if (!panel) return;
  for (const row of byId("av-branches").querySelectorAll("button")) {
    row.setAttribute("aria-pressed", String(row.dataset.equipment === keyOf(item)));
  }
  if (!item) {
    panel.innerHTML = '<p>Selecciona un equipo en el árbol o en el lienzo para consultar sus propiedades.</p>';
    return;
  }
  panel.innerHTML = '<header>' + (equipmentIcon(typeOf(item)) || navigationIcon(2)) +
    '<strong></strong></header><h3 class="av-pane-title">Propiedades</h3><dl></dl>';
  panel.querySelector("strong").textContent = item.name;
  for (const [key,value] of [["Tipo", item.device_type || item.type],["Dirección IP",item.ip],["Zona",item.zone_id],["Identificador",keyOf(item)]]) {
    if (!value) continue;
    const label = document.createElement("dt"), data = document.createElement("dd");
    label.textContent = key;
    data.textContent = value;
    panel.querySelector("dl").append(label,data);
  }
}
