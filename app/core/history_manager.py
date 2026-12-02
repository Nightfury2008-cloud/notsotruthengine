"""SQLite persistence for measurements, profiles, calibration, and events."""
from __future__ import annotations
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class HistoryManager:
    def __init__(self, path: str | Path = "data/chemical_truth.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize(self) -> None:
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS measurements (
                  id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, source TEXT NOT NULL,
                  experiment_id INTEGER, seq INTEGER, ph REAL, ec REAL, temperature REAL,
                  validity_json TEXT NOT NULL, detection_json TEXT, raw_json TEXT);
                CREATE INDEX IF NOT EXISTS idx_measurements_time ON measurements(timestamp);
                CREATE INDEX IF NOT EXISTS idx_measurements_source ON measurements(source);
                CREATE TABLE IF NOT EXISTS experiments (
                  id INTEGER PRIMARY KEY, name TEXT NOT NULL, profile TEXT, description TEXT,
                  expected_json TEXT NOT NULL, tolerances_json TEXT NOT NULL,
                  units_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS process_profiles (
                  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, values_json TEXT NOT NULL,
                  updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS sensor_calibrations (
                  id INTEGER PRIMARY KEY, sensor TEXT NOT NULL, model TEXT NOT NULL,
                  coefficients_json TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS anomaly_events (
                  id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, experiment_id INTEGER,
                  source TEXT NOT NULL, status TEXT NOT NULL, details_json TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS device_events (
                  id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, event TEXT NOT NULL,
                  details TEXT);
                CREATE TABLE IF NOT EXISTS application_settings (
                  key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT NOT NULL);
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(experiments)")}
            if "units_json" not in columns:
                db.execute("ALTER TABLE experiments ADD COLUMN units_json TEXT NOT NULL DEFAULT '{}'")
            if "status" not in columns:
                db.execute("ALTER TABLE experiments ADD COLUMN status TEXT NOT NULL DEFAULT 'draft'")
            if "started_at" not in columns:
                db.execute("ALTER TABLE experiments ADD COLUMN started_at TEXT")
            if "ended_at" not in columns:
                db.execute("ALTER TABLE experiments ADD COLUMN ended_at TEXT")

    def save_measurement(self, record: dict[str, Any], detection: dict[str, Any] | None = None,
                         experiment_id: int | None = None) -> int:
        with self.connect() as db:
            cur = db.execute("""INSERT INTO measurements
              (timestamp,source,experiment_id,seq,ph,ec,temperature,validity_json,detection_json,raw_json)
              VALUES (?,?,?,?,?,?,?,?,?,?)""", (
                record.get("timestamp"), record.get("source", "unknown"), experiment_id,
                record.get("seq"), record.get("ph"), record.get("ec"), record.get("temperature"),
                json.dumps(record.get("validity", {})), json.dumps(detection) if detection else None,
                json.dumps(record, default=str)))
            mid = int(cur.lastrowid)
            status = detection.get("overall_status") if detection else None
            previous = db.execute("SELECT detection_json FROM measurements WHERE id < ? AND source=? ORDER BY id DESC LIMIT 1",
                                  (mid, record.get("source", "unknown"))).fetchone()
            previous_status = None
            if previous and previous[0]:
                try: previous_status = json.loads(previous[0]).get("overall_status")
                except (TypeError, ValueError): pass
            if status == "ANOMALY" and previous_status != "ANOMALY":
                db.execute("INSERT INTO anomaly_events(timestamp,experiment_id,source,status,details_json) VALUES(?,?,?,?,?)",
                           (record.get("timestamp"), experiment_id, record.get("source", "unknown"),
                            status, json.dumps(detection)))
            elif status == "NORMAL" and previous_status == "ANOMALY":
                db.execute("INSERT INTO anomaly_events(timestamp,experiment_id,source,status,details_json) VALUES(?,?,?,?,?)",
                           (record.get("timestamp"), experiment_id, record.get("source", "unknown"),
                            "RECOVERY", json.dumps(detection)))
            return mid

    def latest_measurement_status(self, source: str) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT detection_json FROM measurements WHERE source=? ORDER BY id DESC LIMIT 1", (source,)).fetchone()
        if not row or not row[0]:
            return None
        try:
            return json.loads(row[0]).get("overall_status")
        except (TypeError, ValueError):
            return None

    def save_calibration(self, sensor: str, model: str, coefficients: dict[str, Any], status: str) -> None:
        with self.connect() as db:
            db.execute("INSERT INTO sensor_calibrations(sensor,model,coefficients_json,status,created_at) VALUES(?,?,?,?,datetime('now'))",
                       (sensor, model, json.dumps(coefficients), status))

    def latest_calibration(self, sensor: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM sensor_calibrations WHERE sensor=? ORDER BY id DESC LIMIT 1", (sensor,)).fetchone()
            if not row:
                return None
            return {**dict(row), "coefficients": json.loads(row["coefficients_json"])}

    def save_profile(self, name: str, values: dict[str, Any]) -> None:
        with self.connect() as db:
            db.execute("INSERT INTO process_profiles(name,values_json,updated_at) VALUES(?,?,datetime('now')) ON CONFLICT(name) DO UPDATE SET values_json=excluded.values_json,updated_at=excluded.updated_at",
                       (name, json.dumps(values)))

    def profiles(self) -> dict[str, dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute("SELECT name,values_json FROM process_profiles ORDER BY name").fetchall()
            return {row["name"]: json.loads(row["values_json"]) for row in rows}

    def active_experiment(self) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM experiments WHERE active=1 ORDER BY id DESC LIMIT 1").fetchone()
            if not row: return None
            return {**dict(row), "expected": json.loads(row["expected_json"]),
                    "tolerances": json.loads(row["tolerances_json"]),
                    "units": json.loads(row["units_json"])}

    def save_setting(self, key: str, value: Any) -> None:
        with self.connect() as db:
            db.execute("INSERT INTO application_settings(key,value_json,updated_at) VALUES(?,?,datetime('now')) ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json,updated_at=excluded.updated_at",
                       (key, json.dumps(value)))

    def save_device_event(self, event: str, details: str | None = None, timestamp: str | None = None) -> None:
        with self.connect() as db:
            db.execute("INSERT INTO device_events(timestamp,event,details) VALUES(?,?,?)",
                       (timestamp or datetime.now(timezone.utc).isoformat(), event, details))

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self.connect() as db:
            row = db.execute("SELECT value_json FROM application_settings WHERE key=?", (key,)).fetchone()
            return json.loads(row[0]) if row else default

    def measurements(self, limit: int = 5000, source: str | None = None) -> pd.DataFrame:
        import pandas as pd
        query, args = "SELECT * FROM measurements", []
        if source:
            query += " WHERE source=?"; args.append(source)
        query += " ORDER BY timestamp DESC LIMIT ?"; args.append(int(limit))
        with self.connect() as db:
            return pd.read_sql_query(query, db, params=args).sort_values("timestamp")

    def anomalies(self, limit: int = 100) -> pd.DataFrame:
        import pandas as pd
        with self.connect() as db:
            return pd.read_sql_query("SELECT * FROM anomaly_events ORDER BY timestamp DESC LIMIT ?", db, params=(limit,))

    def device_events(self, limit: int = 200) -> pd.DataFrame:
        import pandas as pd
        with self.connect() as db:
            return pd.read_sql_query("SELECT * FROM device_events ORDER BY timestamp DESC LIMIT ?", db, params=(limit,))
