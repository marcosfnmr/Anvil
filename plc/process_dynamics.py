"""Optional physical effects expressed in simulated seconds, never wall time."""
from collections import deque
import math


def approach(current, target, dt, tau):
    """Exact response of a first-order actuator at constant setpoint."""
    return target if not tau else current + (target - current) * -math.expm1(-dt / tau)


class Instrument:
    def __init__(self):
        self.samples = deque()
        self.indicated = None

    def read(self, raw, settings, now, lo, hi):
        delay = settings.get("delay_seconds", 0)
        if delay:
            self.samples.append((now, raw))
            while len(self.samples) > 1 and self.samples[1][0] <= now - delay + 1e-10:
                self.samples.popleft()
            raw = self.samples[0][1]
        calibrated = raw * settings.get("gain", 1) + settings.get("offset", 0)
        calibrated += settings.get("drift_per_hour", 0) * now / 3600
        value = min(hi, max(lo, calibrated))
        if self.indicated is None or abs(value - self.indicated) >= settings.get("deadband", 0):
            self.indicated = value
        return self.indicated


def ambient_temperature(item, now):
    return item.get("ambient_temperature_c", 20.0) + item.get("ambient_amplitude_c", 0) * math.sin(
        2 * math.pi * now / item.get("ambient_period_seconds", 86400)
    )


def cycle_balance(objects, states, dt):
    """Per-cycle water storage and hydraulic work. kPa × L = J."""
    tanks = [states[k] for k, item in objects.items() if item["type"] == "tank"]
    sources = [states[k] for k, item in objects.items() if item["type"] in ("variable_speed_drive", "pump")]
    return {
        "stored_liters": sum(t["volume_liters"] for t in tanks),
        "overflow_liters": sum(t["overflow_liters"] for t in tanks),
        "max_tank_error_liters": max((abs(t.get("balance_error_liters", 0)) for t in tanks), default=0),
        "hydraulic_work_j": sum(s["pressure_kpa"] * s["flow"] for s in sources) * dt / 60,
        "heater_input_j": sum(s["heat_kw"] for s in states.values()) * dt * 1000,
    }


class ThermalLine:
    """FIFO water parcels in a full supply line. Retain enthalpy when coalescing."""
    def __init__(self, liters, initial_c):
        self.parcels = deque([(liters, initial_c)])

    def transfer(self, liters, temperature):
        if liters <= 0:
            return self.parcels[0][1]
        remaining = liters
        delivered = 0.0
        while remaining > 0 and self.parcels:
            volume, degrees = self.parcels.popleft()
            moved = min(volume, remaining)
            delivered += moved * degrees
            remaining -= moved
            if volume > moved:
                self.parcels.appendleft((volume - moved, degrees))
        delivered += remaining * temperature
        self.parcels.append((liters - remaining, temperature))
        if len(self.parcels) > 256:
            a, ta = self.parcels.popleft()
            b, tb = self.parcels.popleft()
            self.parcels.appendleft((a + b, (a * ta + b * tb) / (a + b)))
        return delivered / liters


def thermal_sources(objects, links):
    """Trace unbranched inlet paths to the upstream tank, stopping at mixers."""
    upstream = {link["target"]["object_id"]: link["source"]["object_id"] for link in links}
    result = {}
    for oid, item in objects.items():
        if not item.get("supply_line_liters"):
            continue
        seen = {oid}
        node = upstream.get(oid)
        while node and node not in seen:
            kind = objects[node]["type"]
            if kind == "tank":
                result[oid] = node
                break
            if kind not in {"valve", "proportional_valve", "pipe", "pump", "variable_speed_drive"}:
                break
            seen.add(node)
            node = upstream.get(node)
    return result
