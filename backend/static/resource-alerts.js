const RESOURCE_SAMPLE_MAX_AGE_MS = 10_000;
const FUTURE_SAMPLE_TOLERANCE_MS = 60_000;

/** Return concise capacity warnings only for recent, valid Docker measurements. */
export function resourceWarnings(runtime, now = Date.now()) {
  if (runtime?.resource_metrics_status !== "good") return [];
  const sampledAt = Date.parse(runtime.resource_metrics_sampled_at || "");
  if (!Number.isFinite(sampledAt)) return [];
  const age = now - sampledAt;
  if (age > RESOURCE_SAMPLE_MAX_AGE_MS || age < -FUTURE_SAMPLE_TOLERANCE_MS) return [];

  const warnings = [];
  const memory = runtime.memory_usage_bytes;
  const limit = runtime.memory_limit_bytes;
  if (Number.isFinite(memory) && Number.isFinite(limit) && limit > 0 && memory / limit >= 0.9) {
    warnings.push("Memoria cerca del límite (90 % o más)");
  }
  if (Number.isFinite(runtime.cpu_percent) && runtime.cpu_percent >= 80) {
    warnings.push("CPU elevada en esta muestra (80 % o más)");
  }
  return warnings;
}
