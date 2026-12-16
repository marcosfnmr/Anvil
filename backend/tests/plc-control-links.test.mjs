import assert from "node:assert/strict";
import test from "node:test";

import { plcControlLinks } from "../static/plc-control-links.mjs";

test("maps every configured PLC block input to its outputs", () => {
  const links = plcControlLinks({
    control_rules: [{ name: "On/off", input_component: "level", output_component: "pump" }],
    timers: [{ name: "TON", input_component: "start", output_component: "delayed" }],
    boolean_rules: [{ name: "Rung", input_a_component: "a", input_b_component: "b",
      extra_inputs: [{ component: "c" }],
      parallel_branches: [{ contacts: [{ component: "branch-a" }, { component: "branch-b" }] }],
      output_component: "rung-out" }],
    edge_triggers: [{ name: "R_TRIG", input_component: "edge-in", output_component: "pulse" }],
    latches: [{ name: "SR", set_component: "set", reset_component: "reset", output_component: "stored" }],
    counters: [{ name: "CTU", count_component: "count", reset_component: "clear", output_component: "done" }],
    sequences: [{ name: "Sequence", advance_component: "advance", reset_component: "home",
      steps: ["step-1", "step-2"] }],
  });

  assert.deepEqual(links.map(({ name }) => name), ["On/off", "TON", "Rung", "R_TRIG", "SR", "CTU", "Sequence"]);
  assert.deepEqual(links.find(({ name }) => name === "Rung").inputs,
    ["a", "b", "c", "branch-a", "branch-b"]);
  assert.deepEqual(links.find(({ name }) => name === "Sequence").outputs, ["step-1", "step-2"]);
  assert(links.every(({ inputs, outputs }) => inputs.length > 0 && outputs.length > 0));
});

test("ignores empty or incomplete logic blocks without producing diagram edges", () => {
  assert.deepEqual(plcControlLinks({
    boolean_rules: [{ name: "empty", input_a_component: "", input_b_component: null,
      output_component: "" }],
    sequences: [{ name: "no steps", advance_component: "advance", reset_component: "reset", steps: [] }],
  }), []);
  assert.deepEqual(plcControlLinks(), []);
});
