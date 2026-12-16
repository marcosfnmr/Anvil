import assert from "node:assert/strict";
import test from "node:test";

import { DeploymentElapsedClock, formatElapsedMilliseconds } from "../static/deployment-timer.mjs";

test("formats elapsed time in seconds and minute-second pairs", () => {
  assert.equal(formatElapsedMilliseconds(-1), "0 s");
  assert.equal(formatElapsedMilliseconds(59_999), "59 s");
  assert.equal(formatElapsedMilliseconds(60_000), "1 min 00 s");
  assert.equal(formatElapsedMilliseconds(125_900), "2 min 05 s");
});

test("emits elapsed monotonic time and cancels its interval on stop", () => {
  let now = 125;
  let nextHandle = 0;
  const scheduled = new Map();
  const cancelled = [];
  const samples = [];
  const clock = new DeploymentElapsedClock((elapsed) => samples.push(elapsed), {
    now: () => now,
    schedule: (callback, intervalMs) => {
      const handle = ++nextHandle;
      scheduled.set(handle, { callback, intervalMs });
      return handle;
    },
    cancel: (handle) => { cancelled.push(handle); scheduled.delete(handle); },
  });

  clock.start();
  assert.deepEqual(samples, [0]);
  assert.equal(scheduled.get(1).intervalMs, 1000);
  now = 1625;
  scheduled.get(1).callback();
  assert.deepEqual(samples, [0, 1500]);
  clock.stop();
  assert.deepEqual(cancelled, [1]);
  scheduled.get(1)?.callback();
  assert.deepEqual(samples, [0, 1500]);
});

test("restarting the clock cancels the previous interval and resets elapsed time", () => {
  let now = 10;
  let nextHandle = 0;
  const callbacks = new Map();
  const cancelled = [];
  const samples = [];
  const clock = new DeploymentElapsedClock((elapsed) => samples.push(elapsed), {
    now: () => now,
    schedule: (callback) => { callbacks.set(++nextHandle, callback); return nextHandle; },
    cancel: (handle) => cancelled.push(handle),
  });

  clock.start();
  now = 2010;
  clock.start();
  callbacks.get(1)();
  callbacks.get(2)();
  assert.deepEqual(cancelled, [1]);
  assert.deepEqual(samples, [0, 0, 0]);
  now = 3010;
  callbacks.get(2)();
  assert.deepEqual(samples, [0, 0, 0, 1000]);
});

test("uses the platform interval functions with the global receiver by default", () => {
  const originalSchedule = globalThis.setInterval;
  const originalCancel = globalThis.clearInterval;
  let scheduled;
  let cancelled;
  globalThis.setInterval = function schedule(callback, intervalMs) {
    assert.equal(this, globalThis);
    scheduled = { callback, intervalMs };
    return 17;
  };
  globalThis.clearInterval = function cancel(handle) {
    assert.equal(this, globalThis);
    cancelled = handle;
  };
  try {
    const clock = new DeploymentElapsedClock(() => {});
    clock.start();
    assert.equal(scheduled.intervalMs, 1000);
    clock.stop();
    assert.equal(cancelled, 17);
  } finally {
    globalThis.setInterval = originalSchedule;
    globalThis.clearInterval = originalCancel;
  }
});
