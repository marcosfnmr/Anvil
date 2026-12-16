export function formatElapsedMilliseconds(milliseconds) {
  const seconds = Math.max(0, Math.floor(milliseconds / 1000));
  if (seconds < 60) return `${seconds} s`;
  return `${Math.floor(seconds / 60)} min ${String(seconds % 60).padStart(2, "0")} s`;
}

export class DeploymentElapsedClock {
  constructor(onTick, {
    now = () => performance.now(),
    schedule = (callback, intervalMs) => globalThis.setInterval(callback, intervalMs),
    cancel = (handle) => globalThis.clearInterval(handle),
    intervalMs = 1000,
  } = {}) {
    this.onTick = onTick;
    this.now = now;
    this.schedule = schedule;
    this.cancel = cancel;
    this.intervalMs = intervalMs;
    this.startedAt = null;
    this.interval = null;
    this.generation = 0;
  }

  start() {
    this.stop();
    const generation = ++this.generation;
    this.startedAt = this.now();
    const tick = () => {
      if (generation === this.generation && this.startedAt !== null) {
        this.onTick(Math.max(0, this.now() - this.startedAt));
      }
    };
    tick();
    this.interval = this.schedule(tick, this.intervalMs);
  }

  stop() {
    this.generation += 1;
    if (this.interval !== null) this.cancel(this.interval);
    this.interval = null;
    this.startedAt = null;
  }
}
