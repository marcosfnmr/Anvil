import { registerComponentType } from "./registry.js?v=field-live-3";

registerComponentType("analog_sensor", {
  label: "Sensor analógico",
  deviceTypes: ["plc-s7"],
  icon: "AI",
  create(index = 1) {
    return {
      type: "analog_sensor",
      name: `sensor_${index}`,
      db: 1,
      unit: "bar",
      min_value: 0,
      max_value: 10,
      simulation: {
        mode: "sine_wave",
        period_seconds: 30,
        noise: 0,
        seed: 0,
      },
    };
  },
  fields: [
    { path: "name", label: "Nombre", type: "text", full: true },
    { path: "db", label: "DB", type: "number", min: 1 },
    { path: "byte_offset", label: "Byte DB · vacío = automático", type: "number", min: 0, step: 2, help: "REAL IEEE-754 big-endian; el byte debe ser par." },
    { path: "unit", label: "Unidad", type: "text" },
    { path: "min_value", label: "Mínimo", type: "number", step: "any" },
    { path: "max_value", label: "Máximo", type: "number", step: "any" },
    {
      path: "simulation.mode",
      label: "Simulación",
      type: "select",
      options: [
        { value: "constant", label: "Constante" },
        { value: "sine_wave", label: "Onda senoidal" },
      ],
      full: true,
    },
    {
      path: "simulation.period_seconds",
      label: "Periodo (s)",
      type: "number",
      min: 0.1,
      step: "any",
    },
    {
      path: "simulation.noise",
      label: "Ruido (0–1)",
      type: "number",
      min: 0,
      max: 1,
      step: 0.01,
    },
    {
      path: "simulation.seed",
      label: "Semilla reproducible",
      type: "number",
      min: 0,
      max: 4294967295,
      step: 1,
    },
  ],
});
