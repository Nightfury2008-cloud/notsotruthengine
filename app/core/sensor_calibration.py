"""Explicit calibration models; no assumed sensor transfer functions."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class LinearCalibration:
    slope: float
    intercept: float
    points: int
    r_squared: float
    residuals: tuple[float, ...] = ()
    rmse: float = 0.0
    max_abs_residual: float = 0.0

    def convert(self, voltage: float) -> float:
        return self.slope * voltage + self.intercept


def fit_linear(points: Iterable[tuple[float, float]]) -> LinearCalibration:
    try:
        pairs = [(float(x), float(y)) for x, y in points]
    except (TypeError, ValueError) as exc:
        raise ValueError("Calibration points must contain numeric voltage and reference values.") from exc
    if len(pairs) < 2 or any(not _finite(x) or not _finite(y) for x, y in pairs):
        raise ValueError("At least two finite calibration points are required.")
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    x_mean, y_mean = sum(xs) / len(xs), sum(ys) / len(ys)
    ss_x = sum((x - x_mean) ** 2 for x in xs)
    if ss_x == 0:
        raise ValueError("Calibration voltages must not all be identical.")
    slope = sum((x - x_mean) * (y - y_mean) for x, y in pairs) / ss_x
    intercept = y_mean - slope * x_mean
    predicted = [slope * x + intercept for x in xs]
    residuals = tuple(float(y - pred) for y, pred in zip(ys, predicted))
    ss_tot = sum((y - y_mean) ** 2 for y in ys)
    ss_res = sum(r ** 2 for r in residuals)
    r2 = 1.0 if ss_tot == 0 else 1 - ss_res / ss_tot
    rmse = (ss_res / len(pairs)) ** 0.5
    max_abs_residual = max(abs(r) for r in residuals)
    if not _finite(slope) or not _finite(intercept):
        raise ValueError("Could not calculate finite calibration coefficients.")
    return LinearCalibration(
        float(slope), float(intercept), len(pairs), r2,
        residuals, float(rmse), float(max_abs_residual),
    )


def _finite(value: float) -> bool:
    return value == value and abs(value) != float("inf")


def apply_temperature_offset(measured_c: float, offset_c: float = 0.0) -> float:
    if not _finite(measured_c) or not _finite(offset_c):
        raise ValueError("Temperature and offset must be finite.")
    return float(measured_c + offset_c)
