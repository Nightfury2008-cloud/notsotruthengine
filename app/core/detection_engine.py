"""Deterministic expected-versus-observed residual analysis."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

PARAMETERS = ("ph", "ec", "temperature")


@dataclass(frozen=True)
class ParameterResult:
    parameter: str
    expected: float | None
    actual: float | None
    tolerance: float | None
    residual: float | None
    status: str
    explanation: str


@dataclass(frozen=True)
class DetectionResult:
    overall_status: str
    timestamp: str
    parameters: dict[str, ParameterResult]
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {"overall_status": self.overall_status, "timestamp": self.timestamp,
                "parameters": {k: asdict(v) for k, v in self.parameters.items()},
                "explanation": self.explanation}


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if result == result and abs(result) != float("inf") else None
    except (TypeError, ValueError):
        return None


def evaluate(actual: Mapping[str, Any], expected: Mapping[str, Any],
             tolerances: Mapping[str, Any], *, validity: Mapping[str, bool] | None = None,
             calibration: Mapping[str, bool] | None = None,
             connected: bool = True, timestamp: str | None = None) -> DetectionResult:
    """Evaluate only measurements that are present, valid, and calibrated."""
    timestamp = timestamp or datetime.now(timezone.utc).isoformat()
    validity, calibration = validity or {}, calibration or {}
    results: dict[str, ParameterResult] = {}
    for p in PARAMETERS:
        exp, act, tol = _number(expected.get(p)), _number(actual.get(p)), _number(tolerances.get(p))
        valid = validity.get(p, act is not None)
        calibrated = p == "temperature" or calibration.get(p, False)
        if not connected:
            status, reason = "DEVICE_DISCONNECTED", "No live device connection."
        elif p in validity and valid is False:
            status, reason = "SENSOR_ERROR", "Sensor reported an invalid measurement. Check sensor wiring, power, and signal diagnostics."
        elif p in ("ph", "ec") and not calibrated and (act is not None or p in validity and valid):
            status, reason = "UNCALIBRATED", "Sensor signal is valid but its conversion calibration is incomplete."
        elif act is None:
            status, reason = "NO_DATA", "No numeric measurement was received for this sensor."
        elif not valid:
            status, reason = "SENSOR_ERROR", "Sensor reported an invalid measurement. Check sensor wiring, power, and signal diagnostics."
        elif exp is None or tol is None or tol < 0:
            status, reason = "INSUFFICIENT DATA", "Expected value or non-negative tolerance is missing."
        else:
            residual = act - exp
            outside = abs(residual) > tol
            status = "ANOMALY" if outside else "NORMAL"
            reason = (f"Residual {residual:.4g} exceeds tolerance ±{tol:.4g}." if outside
                      else f"Residual {residual:.4g} is within tolerance ±{tol:.4g}.")
        eligible = connected and valid is not False and act is not None and calibrated
        residual = act - exp if eligible and exp is not None else None
        results[p] = ParameterResult(p, exp, act, tol, residual, status, reason)

    statuses = {r.status for r in results.values()}
    if "DEVICE_DISCONNECTED" in statuses:
        overall = "DEVICE_DISCONNECTED"
    elif "SENSOR_ERROR" in statuses:
        overall = "SENSOR_ERROR"
    elif "NO_DATA" in statuses:
        overall = "NO_DATA"
    elif "UNCALIBRATED" in statuses:
        overall = "UNCALIBRATED"
    elif "ANOMALY" in statuses:
        overall = "ANOMALY"
    elif "INSUFFICIENT DATA" in statuses:
        overall = "INSUFFICIENT DATA"
    else:
        overall = "NORMAL"
    causes = [f"{p}: {r.status.replace('_', ' ').lower()}" for p, r in results.items() if r.status != "NORMAL"]
    if overall == "ANOMALY":
        explanation = ("Observed discrepancy: " + "; ".join(causes) +
                       ". An out-of-tolerance result does not establish malicious activity.")
    elif causes:
        explanation = "Measurement quality issue: " + "; ".join(causes) + ". Integrity comparison is unavailable for affected sensors."
    else:
        explanation = "All valid calibrated parameters are within configured tolerances."
    return DetectionResult(overall, timestamp, results, explanation)
