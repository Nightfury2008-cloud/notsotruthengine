"""CSV replay helpers."""
from __future__ import annotations
from io import BytesIO
import pandas as pd
from .data_processing import normalize_csv


def load_csv(data: bytes, mapping: dict[str, str]) -> pd.DataFrame:
    try:
        frame = pd.read_csv(BytesIO(data))
    except Exception as exc:
        raise ValueError(f"Could not read CSV: {exc}") from exc
    return normalize_csv(frame, mapping)


def export_csv(frame: pd.DataFrame) -> bytes:
    return frame.to_csv(index=False).encode("utf-8")
