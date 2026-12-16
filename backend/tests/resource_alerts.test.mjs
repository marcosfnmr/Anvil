import assert from "node:assert/strict";
import test from "node:test";

import { resourceWarnings } from "../static/resource-alerts.js";

const now = Date.parse("2026-10-16T12:00:00.000Z");

test("warns at memory and CPU thresholds for a fresh Docker sample", () => {
  const warnings = resourceWarnings({
    resource_metrics_status: "good",
    resource_metrics_sampled_at: new Date(now - 3_000).toISOString(),
    memory_usage_bytes: 90,
    memory_limit_bytes: 100,
    cpu_percent: 80,
  }, now);

  assert.deepEqual(warnings, [
    "Memoria cerca del límite (90 % o más)",
    "CPU elevada en esta muestra (80 % o más)",
  ]);
});

test("does not warn below the thresholds", () => {
  assert.deepEqual(resourceWarnings({
    resource_metrics_status: "good",
    resource_metrics_sampled_at: new Date(now).toISOString(),
    memory_usage_bytes: 89,
    memory_limit_bytes: 100,
    cpu_percent: 79.99,
  }, now), []);
});

test("ignores unavailable, stale, invalid, and implausibly future samples", () => {
  const base = {
    resource_metrics_status: "good",
    resource_metrics_sampled_at: new Date(now - 11_000).toISOString(),
    memory_usage_bytes: 99,
    memory_limit_bytes: 100,
    cpu_percent: 99,
  };
  assert.deepEqual(resourceWarnings(base, now), []);
  assert.deepEqual(resourceWarnings({ ...base, resource_metrics_status: "unavailable" }, now), []);
  assert.deepEqual(resourceWarnings({ ...base, resource_metrics_sampled_at: "invalid" }, now), []);
  assert.deepEqual(resourceWarnings({ ...base, resource_metrics_sampled_at: new Date(now + 61_000).toISOString() }, now), []);
});

test("ignores missing or unlimited memory values while retaining CPU warning", () => {
  const warnings = resourceWarnings({
    resource_metrics_status: "good",
    resource_metrics_sampled_at: new Date(now).toISOString(),
    memory_usage_bytes: null,
    memory_limit_bytes: 0,
    cpu_percent: 85,
  }, now);
  assert.deepEqual(warnings, ["CPU elevada en esta muestra (80 % o más)"]);
});
