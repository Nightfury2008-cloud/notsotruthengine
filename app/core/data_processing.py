"""Measurement validation and common data transformations."""
from __future__ import annotations
from datetime import datetime
from typing import Any

REQUIRED = ("timestamp", "ph", "ec", "temperature")


def validate_measurement(message: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(message, dict):
        raise ValueError("Telemetry must be a JSON object.")
    if message.get("type") != "measurement":
        raise ValueError("Message type is not measurement.")
    if message.get("schema_version") != 1:
        raise ValueError("Unsupported or missing telemetry schema version.")
    if type(message.get("seq")) is not int or message["seq"] < 0:
        raise ValueError("Measurement requires a non-negative integer sequence number.")
    for key in ("ph", "ec"):
        item = message.get(key)
        if not isinstance(item, dict) or not isinstance(item.get("valid"), bool):
            raise ValueError(f"Missing or invalid {key} sensor object.")
        if item.get("raw_adc") is not None and (type(item["raw_adc"]) is not int or not 0 <= item["raw_adc"] <= 4095):
            raise ValueError(f"Invalid {key} raw ADC count.")
        for field in ("voltage_v", "value"):
            value = item.get(field)
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
                raise ValueError(f"Invalid {key} {field} value.")
    if not isinstance(message.get("temperature_valid"), bool):
        raise ValueError("Missing temperature validity flag.")
    temp = message.get("temperature_c")
    if temp is not None and (isinstance(temp, bool) or not isinstance(temp, (int, float))):
        raise ValueError("Invalid temperature value.")
    return message


def normalize_csv(frame: pd.DataFrame, mapping: dict[str, str]) -> pd.DataFrame:
    import pandas as pd
    required = set(REQUIRED)
    if not required.issubset(mapping):
        raise ValueError("Map timestamp, pH, EC, and temperature columns before replay.")
    missing = [column for column in mapping.values() if column not in frame.columns]
    if missing:
        raise ValueError(f"Mapped columns not found: {', '.join(missing)}")
    output = frame[[mapping[k] for k in REQUIRED]].copy()
    output.columns = REQUIRED
    output["timestamp"] = pd.to_datetime(output["timestamp"], errors="coerce", utc=True)
    for name in ("ph", "ec", "temperature"):
        output[name] = pd.to_numeric(output[name], errors="coerce")
    return output
