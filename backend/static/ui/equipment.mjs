// Only registered symbols can become fragment URLs. Callers retain their escaped fallback.
const symbols = new Map([
  ['plc-s7', 'plc'], ['modbus-tcp', 'io'], ['hmi', 'hmi'], ['scada', 'scada'],
  ['ethernet-switch', 'switch'], ['field-valve', 'valve'],
  ['field-pump', 'pump'], ['field-tank', 'tank'], ['field-analog_sensor', 'sensor'],
  ['field-motor', 'motor'],
  ['field-variable_speed_drive', 'drive'],
  ['field-heater', 'heater'],
  ['field-pipe', 'pipe'],
  ['field-flow_splitter', 'split'],
  ['field-flow_mixer', 'merge'],
  ['field-reactor', 'reactor'],
  ['field-digital_input', 'di'],
  ['field-alarm', 'alarm'],
  ['gateway', 'gateway'],
  ['firewall', 'policy'],
  ['attacker-station', 'station'],
  ['engineering-station', 'engineering'],
  ['field-proportional_valve', 'control-valve'],
]);

export function equipmentIcon(type) {
  const symbol = symbols.get(type);
  if (!symbol) return '';
  return `<svg class="av-equipment" viewBox="0 0 96 64" aria-hidden="true" focusable="false"><use href="/ui/equipment.svg#${symbol}" width="96" height="64"/></svg>`;
}
