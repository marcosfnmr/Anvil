"""Reproducible bounded jitter for protocol responses and PLC scan scheduling."""

from __future__ import annotations

import math
import random
import time
from typing import Literal


class ResponseJitter:
    """Return seeded delays in [0, maximum_ms] using a selectable profile.

    The normal profile is centered at half the configured maximum, with a
    standard deviation of maximum/6, then clipped to the configured bounds.
    """

    def __init__(self, maximum_ms: int, seed: int = 0,
                 distribution: Literal["deterministic", "uniform", "normal"] = "deterministic") -> None:
        if distribution not in {"deterministic", "uniform", "normal"}:
            raise ValueError(f"unsupported response jitter distribution: {distribution}")
        self.maximum_ms = maximum_ms
        self.distribution = distribution
        self._state = seed & 0x7FFFFFFF
        self._random = random.Random(seed)

    def next_ms(self) -> int:
        if not self.maximum_ms:
            return 0
        if self.distribution == "deterministic":
            self._state = (1103515245 * self._state + 12345) & 0x7FFFFFFF
            return self._state % (self.maximum_ms + 1)
        if self.distribution == "uniform":
            return self._random.randint(0, self.maximum_ms)
        value = self._random.gauss(self.maximum_ms / 2, self.maximum_ms / 6)
        return min(self.maximum_ms, max(0, round(value)))


# Backwards-compatible name for existing tests and callers.
DeterministicJitter = ResponseJitter


class FixedRateCycle:
    """Schedule software cycles against monotonic deadlines without catch-up bursts."""

    def __init__(self, period_seconds: float, clock=None, jitter_ms: int = 0,
                 jitter_seed: int = 0,
                 jitter_distribution: Literal["deterministic", "uniform", "normal"] = "deterministic") -> None:
        if type(period_seconds) not in (int, float) or not math.isfinite(period_seconds) or period_seconds <= 0:
            raise ValueError("cycle period must be a finite positive number")
        if type(jitter_ms) is not int or jitter_ms < 0 or jitter_ms > 10000:
            raise ValueError("cycle jitter must be an integer from 0 to 10000 ms")
        self.period_seconds = float(period_seconds)
        self.clock = clock or time.monotonic
        self.jitter = ResponseJitter(jitter_ms, jitter_seed, jitter_distribution)
        self.next_deadline = self.clock() + self._next_interval()
        self.missed_cycles = 0

    def _next_interval(self) -> float:
        return self.period_seconds + self.jitter.next_ms() / 1000.0

    def wait_next(self, stop_event) -> int:
        """Wait for the next future slot and return how many expired slots were skipped."""
        now = self.clock()
        skipped = 0
        if now > self.next_deadline:
            if self.jitter.maximum_ms:
                # Advance past scheduled jittered deadlines; never run overdue
                # scans in a catch-up burst. Bound the loop after long suspension.
                deadline = self.next_deadline
                while deadline <= now and skipped < 10000:
                    skipped += 1
                    deadline += self._next_interval()
                if deadline <= now:
                    skipped += int((now - deadline) / self.period_seconds) + 1
                    deadline = now + self._next_interval()
                self.next_deadline = deadline
            else:
                skipped = int((now - self.next_deadline) / self.period_seconds) + 1
                self.next_deadline += skipped * self.period_seconds
            self.missed_cycles += skipped
        deadline = self.next_deadline
        self.next_deadline = deadline + self._next_interval()
        stop_event.wait(max(0.0, deadline - now))
        return skipped
