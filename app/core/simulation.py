"""Repeatable offline measurements with controllable faults."""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
import random


@dataclass
class Simulator:
    noise: float = 0.02
    seed: int = 7
    running: bool = False
    paused: bool = False
    inject_anomaly: bool = False
    disconnected: set[str] = field(default_factory=set)
    invalid: set[str] = field(default_factory=set)
    _rng: random.Random = field(init=False, repr=False)
    _seq: int = 0

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    def start(self) -> None:
        self.running, self.paused = True, False

    def pause(self) -> None:
        self.paused = True

    def resume(self) -> None:
        if self.running:
            self.paused = False

    def stop(self) -> None:
        self.running, self.paused = False, False

    def reset(self) -> None:
        self.stop(); self._seq = 0; self._rng = random.Random(self.seed)
        self.inject_anomaly = False; self.disconnected.clear(); self.invalid.clear()

    def next(self, expected: dict[str, float]) -> dict:
        if not self.running or self.paused:
            raise RuntimeError("Simulation is stopped or paused.")
        self._seq += 1
        # Interpret noise as a relative standard deviation so unlike units receive
        # appropriately scaled perturbations (e.g. 2 µS around 1000 µS).
        values = {k: float(expected[k]) + self._rng.gauss(0, abs(float(expected[k])) * self.noise)
                  for k in ("ph", "ec", "temperature")}
        if self.inject_anomaly:
            values["ph"] += max(1.0, self.noise * 10)
        validity = {k: k not in self.disconnected and k not in self.invalid for k in values}
        return {"timestamp": datetime.now(timezone.utc).isoformat(), "seq": self._seq,
                **values, "validity": validity, "calibrated": {"ph": True, "ec": True},
                "source": "simulation"}
