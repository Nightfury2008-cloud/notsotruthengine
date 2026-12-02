from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.core.detection_engine import evaluate
from app.core.history_manager import HistoryManager
from app.core.sensor_calibration import fit_linear
from app.core.serial_manager import SerialManager, available_ports
from app.core.simulation import Simulator

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("chemical-truth-api")
ROOT = Path(__file__).resolve().parents[1]
db = HistoryManager(ROOT / "data" / "chemical_truth.db")
serial_manager = SerialManager(max_buffer=2000)
simulator = Simulator()
subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
service_task: asyncio.Task | None = None
device_state: dict[str, Any] = {"state": "disconnected", "port": None, "baud": 115200,
                                "last_message_at": None, "last_seq": None, "events": [],
                                "sensor_health": {}}
replay_rows: list[dict[str, Any]] = []
replay_index = 0
replay_active = False
replay_pause = asyncio.Event()
replay_pause.set()
simulation_interval_seconds = 1.0


class DeviceConnect(BaseModel):
    port: str
    baud: int = Field(default=115200, ge=1200, le=921600)


class SamplingIntervalInput(BaseModel):
    interval_ms: int = Field(ge=250, le=60000)


class ExperimentInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    profile: str = "Custom"
    description: str = ""
    expected: dict[str, float | None]
    tolerances: dict[str, float | None]
    units: dict[str, str] = {"ec": "µS/cm"}


class ProfileInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    values: dict[str, Any]


class CalibrationInput(BaseModel):
    points: list[tuple[float, float]] = Field(min_length=2)
    unit: str | None = None
    temperature_c: float | None = Field(default=None, ge=-55, le=125)
    cell_constant: float | None = Field(default=None, gt=0)


class TemperatureCalibration(BaseModel):
    measured_c: float = Field(ge=-55, le=125)
    reference_c: float = Field(ge=-55, le=125)


class MeasurementInput(BaseModel):
    ph: float | None = Field(ge=0, le=14)
    ec: float | None = Field(ge=0)
    temperature: float | None = Field(ge=-55, le=125)
    timestamp: str | None = None
    notes: str = ""


class SettingsInput(BaseModel):
    values: dict[str, Any]


async def broadcast(message: dict[str, Any]) -> None:
    stale: list[asyncio.Queue[dict[str, Any]]] = []
    for client in subscribers:
        try:
            client.put_nowait(message)
        except asyncio.QueueFull:
            try:
                client.get_nowait()
                client.put_nowait(message)
            except (asyncio.QueueEmpty, asyncio.QueueFull):
                stale.append(client)
    for client in stale:
        subscribers.discard(client)


def _active_experiment() -> dict[str, Any] | None:
    try:
        return db.active_experiment()
    except Exception:
        log.exception("Could not load active experiment")
        return None


def _validate_experiment_values(body: ExperimentInput) -> None:
    expected = body.expected
    if expected.get("ph") is not None and not 0 <= expected["ph"] <= 14:
        raise HTTPException(422, "Expected pH must be between 0 and 14.")
    if expected.get("ec") is not None and expected["ec"] < 0:
        raise HTTPException(422, "Expected conductivity must be non-negative.")
    if expected.get("temperature") is not None and not -55 <= expected["temperature"] <= 125:
        raise HTTPException(422, "Expected temperature must be between -55 and 125 °C.")
    if any(value is not None and value < 0 for value in body.tolerances.values()):
        raise HTTPException(422, "Tolerances must be non-negative.")


def _calibrate_hardware(record: dict[str, Any]) -> tuple[dict[str, float | None], dict[str, bool], dict[str, bool]]:
    active = _active_experiment() or {}
    actual: dict[str, float | None] = {}
    valid: dict[str, bool] = {}
    calibrated: dict[str, bool] = {}
    for sensor in ("ph", "ec"):
        item = record.get(sensor) or {}
        value = item.get("value")
        calibrated[sensor] = bool(item.get("calibrated"))
        saved = db.latest_calibration(sensor)
        if item.get("valid") and not calibrated[sensor] and saved and saved.get("status") == "verified_by_user":
            coeff = saved.get("coefficients", {})
            if item.get("voltage_v") is not None and "slope" in coeff and "intercept" in coeff:
                value = float(coeff["slope"]) * float(item["voltage_v"]) + float(coeff["intercept"])
                calibrated[sensor] = True
                if sensor == "ec":
                    src = coeff.get("unit", "µS/cm")
                    dst = active.get("units", {}).get("ec", "µS/cm")
                    if src == "mS/cm" and dst == "µS/cm": value *= 1000
                    elif src == "µS/cm" and dst == "mS/cm": value /= 1000
        actual[sensor] = float(value) if value is not None else None
        valid[sensor] = bool(item.get("valid"))
    temp = record.get("temperature_c")
    temp_valid = bool(record.get("temperature_valid"))
    saved_temp = db.latest_calibration("temperature")
    if temp_valid and temp is not None and saved_temp and saved_temp.get("status") == "verified_by_user":
        temp += float(saved_temp.get("coefficients", {}).get("offset_c", 0))
    actual["temperature"] = float(temp) if temp is not None else None
    valid["temperature"] = temp_valid
    return actual, valid, calibrated


def process_record(record: dict[str, Any], source: str) -> dict[str, Any]:
    active = _active_experiment() or {
        "expected": {"ph": None, "ec": None, "temperature": None},
        "tolerances": {"ph": None, "ec": None, "temperature": None},
    }
    if source == "hardware":
        actual, valid, calibrated = _calibrate_hardware(record)
    else:
        actual = {key: record.get(key) for key in ("ph", "ec", "temperature")}
        valid = record.get("validity", {key: actual[key] is not None for key in actual})
        calibrated = record.get("calibrated", {"ph": source != "hardware", "ec": source != "hardware"})
    result = evaluate(actual, active.get("expected", {}), active.get("tolerances", {}),
                      validity=valid, calibration=calibrated,
                      connected=(source != "hardware" or device_state["state"] == "connected"),
                      timestamp=record.get("timestamp"))
    timestamp = record.get("timestamp") or datetime.now(timezone.utc).isoformat()
    sensor_health, transition_events = _update_sensor_health(source, record, actual, valid, calibrated, timestamp)
    previous_status = db.latest_measurement_status(source)
    flat = {**actual, "timestamp": record.get("timestamp") or datetime.now(timezone.utc).isoformat(),
            "source": source, "seq": record.get("seq"), "validity": valid,
            "calibrated": calibrated, "expected": active.get("expected", {}),
            "tolerances": active.get("tolerances", {}),
            "sensor_health": sensor_health, "errors": record.get("errors", {}),
            "diagnostics": record.get("diagnostics", {}),
            "experiment": {"id": active.get("id"), "name": active.get("name")}}
    detection = result.to_dict()
    db.save_measurement({**flat, "raw": record}, detection, active.get("id"))
    if detection["overall_status"] == "ANOMALY" and previous_status != "ANOMALY":
        transition_events.append(_record_status_event(source, "anomaly", detection["explanation"], timestamp, detection))
    elif detection["overall_status"] == "NORMAL" and previous_status == "ANOMALY":
        transition_events.append(_record_status_event(source, "recovery", "Measurements returned within configured tolerances.", timestamp, detection))
    event = {"type": "measurement", **flat, "detection": detection,
             "expected": active.get("expected", {}), "tolerances": active.get("tolerances", {}),
             "experiment": {"id": active.get("id"), "name": active.get("name")},
             "events": transition_events}
    return event


def _record_status_event(source: str, category: str, message: str, timestamp: str,
                         details: dict[str, Any]) -> dict[str, Any]:
    payload = {"type": "device_event", "timestamp": timestamp, "category": category,
               "source": source, "message": message, "details": details}
    db.save_device_event(category, json.dumps({"source": source, "message": message, "details": details}), timestamp)
    return payload


def _update_sensor_health(source: str, record: dict[str, Any], actual: dict[str, float | None],
                          validity: dict[str, bool], calibration: dict[str, bool], timestamp: str
                          ) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    health: dict[str, dict[str, Any]] = {}
    transitions: list[dict[str, Any]] = []
    errors = record.get("errors") or {}
    diagnostics = record.get("diagnostics") or {}
    for sensor in ("ph", "ec", "temperature"):
        raw_sensor = record.get(sensor) if sensor in ("ph", "ec") else None
        reported_valid = raw_sensor.get("valid") if isinstance(raw_sensor, dict) else record.get("temperature_valid")
        signal_state = raw_sensor.get("signal_state") if isinstance(raw_sensor, dict) else None
        acquisition_ok = raw_sensor.get("acquisition_ok") if isinstance(raw_sensor, dict) else None
        sensor_error = errors.get(sensor) or (raw_sensor.get("error") if isinstance(raw_sensor, dict) else None)
        temp_diagnostics = diagnostics.get("ds18b20", {})
        if reported_valid is False:
            if sensor == "temperature" and (sensor_error in ("ds18b20_not_detected", "ds18b20_missing_or_invalid", "no_device")
                    or isinstance(temp_diagnostics, dict) and temp_diagnostics.get("device_count") == 0):
                status, label = "SENSOR_NOT_DETECTED", "SENSOR NOT DETECTED"
            elif sensor == "temperature":
                status, label = "SIGNAL_INVALID", "READING INVALID"
            elif signal_state == "SIGNAL_REQUIRES_INSPECTION" or sensor_error == "signal_requires_inspection":
                raw_adc_val = raw_sensor.get("raw_adc") if isinstance(raw_sensor, dict) else None
                if raw_adc_val is not None and raw_adc_val <= 40:
                    status, label = "SIGNAL_REQUIRES_INSPECTION", "SIGNAL LOW · REQUIRES INSPECTION"
                else:
                    status, label = "SIGNAL_REQUIRES_INSPECTION", "SIGNAL REQUIRES INSPECTION"
            else:
                status, label = "SIGNAL_INVALID", "SIGNAL INVALID"
        elif sensor in ("ph", "ec") and not calibration.get(sensor, False):
            status, label = "UNCALIBRATED", "SIGNAL AVAILABLE · UNCALIBRATED"
        elif actual.get(sensor) is None and (sensor == "temperature" or calibration.get(sensor, False)):
            status, label = "NO_DATA", "NO DATA"
        else:
            status, label = "ONLINE", ("READING VALID" if sensor == "temperature" else "VERIFIED")
        detail: dict[str, Any] = {"sensor": sensor, "source": source, "status": status,
            "label": label, "valid": validity.get(sensor, False),
            "calibrated": calibration.get(sensor, True), "error_code": sensor_error,
            "timestamp": timestamp}
        if sensor in ("ph", "ec"):
            detail["raw_adc"] = raw_sensor.get("raw_adc") if isinstance(raw_sensor, dict) else None
            detail["voltage_v"] = raw_sensor.get("voltage_v") if isinstance(raw_sensor, dict) else None
            detail["acquisition_ok"] = acquisition_ok if acquisition_ok is not None else (detail["raw_adc"] is not None)
            detail["signal_state"] = signal_state
            diag_sensor = diagnostics.get(sensor, {})
            if isinstance(diag_sensor, dict):
                detail["millivolts"] = diag_sensor.get("millivolts")
                detail["raw_min"] = diag_sensor.get("raw_min")
                detail["raw_max"] = diag_sensor.get("raw_max")
                detail["raw_stddev"] = diag_sensor.get("raw_stddev")
            else:
                detail["millivolts"] = None
            detail["pin"] = (diagnostics.get("gpio") or {}).get(sensor) if isinstance(diagnostics.get("gpio"), dict) else None
        else:
            detail["diagnostics"] = temp_diagnostics
            gpio_map = diagnostics.get("gpio") or {}
            detail["pin"] = gpio_map.get("temperature") if isinstance(gpio_map, dict) else None
            detail["error_code"] = sensor_error or (detail["diagnostics"].get("read_result") if isinstance(detail["diagnostics"], dict) else None)
        health[sensor] = detail
        if source == "hardware":
            device_state["sensor_health"][sensor] = detail

        fault_state = status if status != "ONLINE" else "ONLINE"
        state_key = f"sensor_fault_state:{source}:{sensor}"
        previous = db.get_setting(state_key, "ONLINE")
        if fault_state != previous:
            if fault_state == "ONLINE":
                category = "sensor_recovered"
                message = f"{sensor.upper()} sensor recovered and is reporting a valid signal."
            else:
                category = "sensor_fault"
                message = f"{sensor.upper()} sensor state: {label}."
            event_details = {**detail, "previous_status": previous, "message": message}
            db.save_device_event(category, json.dumps(event_details), timestamp)
            transitions.append({"type": "device_event", "timestamp": timestamp,
                "category": category, "source": source, "sensor": sensor,
                "status": fault_state, "message": message, "details": event_details})
            db.save_setting(state_key, fault_state)
    return health, transitions


async def acquisition_loop() -> None:
    global replay_index, replay_active
    next_sim_at = 0.0
    while True:
        try:
            for message in serial_manager.drain(200):
                stamp = datetime.now(timezone.utc).isoformat()
                message["timestamp"] = stamp
                device_state.update(state="connected", last_message_at=stamp,
                                    last_seq=message.get("seq"), firmware_version=message.get("firmware_version"))
                await broadcast(process_record(message, "hardware"))
            while not serial_manager.events.empty():
                event_text = serial_manager.events.get_nowait()
                db.save_device_event(event_text)
                category = "connected" if event_text.startswith("connected:") else "error" if event_text.startswith("error:") else "disconnected" if event_text == "disconnected" else "diagnostic"
                if category == "connected":
                    device_state["state"] = "connected"
                    device_state["sensor_health"] = {sensor: {"sensor": sensor, "status": "WAITING_FOR_TELEMETRY",
                        "label": "WAITING FOR TELEMETRY", "timestamp": datetime.now(timezone.utc).isoformat()}
                        for sensor in ("ph", "ec", "temperature")}
                if category == "error": device_state["state"] = "error"
                if category == "disconnected" and serial_manager.error:
                    device_state["state"] = "error"
                    health_status, health_label = "DEVICE_ERROR", "DEVICE ERROR"
                elif category == "disconnected":
                    device_state["state"] = "disconnected"
                    health_status, health_label = "DEVICE_DISCONNECTED", "DEVICE DISCONNECTED"
                else:
                    health_status, health_label = "", ""
                if category == "disconnected":
                    device_state["sensor_health"] = {sensor: {"sensor": sensor, "status": health_status,
                        "label": health_label, "timestamp": datetime.now(timezone.utc).isoformat()}
                        for sensor in ("ph", "ec", "temperature")}
                event = {"type": "device_event", "timestamp": datetime.now(timezone.utc).isoformat(),
                         "category": category, "message": event_text}
                device_state["events"] = (device_state["events"] + [event])[-200:]
                await broadcast(event)
            now = asyncio.get_running_loop().time()
            if simulator.running and not simulator.paused and now >= next_sim_at:
                active = _active_experiment()
                exp = (active or {}).get("expected", {})
                if active and all(exp.get(k) is not None for k in ("ph", "ec", "temperature")):
                    sample = simulator.next(exp)
                    await broadcast(process_record(sample, "simulation"))
                next_sim_at = now + simulation_interval_seconds
            if replay_active and replay_index < len(replay_rows) and replay_pause.is_set():
                sample = replay_rows[replay_index]
                replay_index += 1
                await broadcast(process_record(sample, "csv_replay"))
                await asyncio.sleep(float(db.get_setting("replay_interval_seconds", 0.25)))
            elif replay_active and replay_index >= len(replay_rows):
                replay_active = False
                await broadcast({"type":"device_event","timestamp":datetime.now(timezone.utc).isoformat(),
                                 "category":"replay","message":"CSV replay complete"})
            else:
                await asyncio.sleep(0.05)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Acquisition service loop error")
            await asyncio.sleep(0.5)


@asynccontextmanager
async def lifespan(_: FastAPI):
    global service_task
    service_task = asyncio.create_task(acquisition_loop(), name="cte-acquisition")
    yield
    if service_task:
        service_task.cancel()
        try:
            await service_task
        except asyncio.CancelledError:
            pass
    serial_manager.disconnect()


app = FastAPI(title="Chemical Truth Engine API", version="2.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "chemical-truth-engine", "version": "2.0.0"}


@app.get("/api/device/ports")
def ports() -> list[dict[str, str]]:
    return [{"port": port, "description": description} for port, description in available_ports()]


@app.get("/api/device/status")
def device_status() -> dict[str, Any]:
    return {**device_state, "connected": serial_manager.connected, "error": serial_manager.error,
            "baud": device_state["baud"], "stats": dict(serial_manager.stats)}


@app.post("/api/device/connect")
def connect_device(body: DeviceConnect) -> dict[str, Any]:
    if serial_manager.connected:
        serial_manager.disconnect()
    device_state.update(state="connecting", port=body.port, baud=body.baud)
    serial_manager.connect(body.port, body.baud)
    return device_status()


@app.post("/api/device/disconnect")
def disconnect_device() -> dict[str, Any]:
    serial_manager.disconnect()
    device_state.update(state="disconnected", port=None)
    return device_status()


@app.post("/api/device/sampling-interval")
def set_sampling_interval(body: SamplingIntervalInput) -> dict[str, Any]:
    if not serial_manager.connected:
        raise HTTPException(409, "Connect to the ESP32 before changing its sampling interval.")
    try:
        serial_manager.set_sampling_interval(body.interval_ms)
    except Exception as exc:
        raise HTTPException(503, f"Could not queue the firmware command: {exc}") from exc
    db.save_setting("sampling_interval_ms", body.interval_ms)
    db.save_device_event("sampling_interval_requested", str(body.interval_ms))
    return {"status": "queued", "interval_ms": body.interval_ms}


@app.post("/api/device/rescan-onewire")
def rescan_onewire() -> dict[str, str]:
    if not serial_manager.connected:
        raise HTTPException(409, "Connect to the ESP32 before scanning the OneWire bus.")
    try:
        serial_manager.rescan_onewire()
    except Exception as exc:
        raise HTTPException(503, f"Could not queue the OneWire scan command: {exc}") from exc
    db.save_device_event("onewire_rescan_requested", None)
    return {"status": "queued"}


def _decode_measurement(row: Any) -> dict[str, Any]:
    obj = dict(row)
    for key in ("validity_json", "detection_json", "raw_json"):
        if obj.get(key):
            try: obj[key.removesuffix("_json")] = json.loads(obj[key])
            except ValueError: obj[key.removesuffix("_json")] = None
    raw = obj.get("raw")
    if isinstance(raw, dict):
        for key in ("calibrated", "expected", "tolerances", "experiment", "sensor_health", "errors", "diagnostics"):
            if key in raw: obj[key] = raw[key]
    return obj


@app.get("/api/measurements/latest")
def latest_measurement() -> dict[str, Any] | None:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM measurements ORDER BY id DESC LIMIT 1").fetchone()
    return _decode_measurement(row) if row else None


@app.get("/api/measurements")
def measurements(limit: int = 1000, source: str | None = None, experiment_id: int | None = None) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 20000))
    clauses, args = [], []
    if source: clauses.append("source=?"); args.append(source)
    if experiment_id is not None: clauses.append("experiment_id=?"); args.append(experiment_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with db.connect() as conn:
        rows = conn.execute(f"SELECT * FROM measurements{where} ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
    return [_decode_measurement(row) for row in reversed(rows)]


@app.get("/api/experiments")
def experiments() -> list[dict[str, Any]]:
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM experiments ORDER BY id DESC").fetchall()
        counts = {r["experiment_id"]: r["n"] for r in conn.execute("SELECT experiment_id,COUNT(*) n FROM measurements GROUP BY experiment_id")}
    out = []
    for row in rows:
        obj = dict(row)
        for key, target in (("expected_json", "expected"), ("tolerances_json", "tolerances"), ("units_json", "units")):
            obj[target] = json.loads(obj.pop(key) or "{}")
        obj["measurement_count"] = counts.get(obj["id"], 0)
        out.append(obj)
    return out


@app.post("/api/experiments")
def create_experiment(body: ExperimentInput) -> dict[str, Any]:
    _validate_experiment_values(body)
    with db.connect() as conn:
        cur = conn.execute("INSERT INTO experiments(name,profile,description,expected_json,tolerances_json,units_json,created_at,active) VALUES(?,?,?,?,?,?,?,0)",
                           (body.name, body.profile, body.description, json.dumps(body.expected), json.dumps(body.tolerances),
                            json.dumps(body.units), datetime.now(timezone.utc).isoformat()))
    return next(item for item in experiments() if item["id"] == cur.lastrowid)


@app.put("/api/experiments/{experiment_id}")
def update_experiment(experiment_id: int, body: ExperimentInput) -> dict[str, Any]:
    _validate_experiment_values(body)
    with db.connect() as conn:
        cur = conn.execute("UPDATE experiments SET name=?,profile=?,description=?,expected_json=?,tolerances_json=?,units_json=? WHERE id=?",
                           (body.name, body.profile, body.description, json.dumps(body.expected), json.dumps(body.tolerances),
                            json.dumps(body.units), experiment_id))
        if not cur.rowcount: raise HTTPException(404, "Experiment not found")
    return next(item for item in experiments() if item["id"] == experiment_id)


@app.post("/api/experiments/{experiment_id}/start")
def start_experiment(experiment_id: int) -> dict[str, Any]:
    with db.connect() as conn:
        if not conn.execute("SELECT id FROM experiments WHERE id=?", (experiment_id,)).fetchone():
            raise HTTPException(404, "Experiment not found")
        now = datetime.now(timezone.utc).isoformat()
        conn.execute("UPDATE experiments SET active=0,status=CASE WHEN active=1 THEN 'stopped' ELSE status END,ended_at=CASE WHEN active=1 THEN ? ELSE ended_at END", (now,))
        conn.execute("UPDATE experiments SET active=1,status='running',started_at=?,ended_at=NULL WHERE id=?", (now, experiment_id))
    db.save_device_event("experiment_started", str(experiment_id))
    return next(item for item in experiments() if item["id"] == experiment_id)


@app.post("/api/experiments/{experiment_id}/stop")
def stop_experiment(experiment_id: int) -> dict[str, Any]:
    with db.connect() as conn:
        cur = conn.execute("UPDATE experiments SET active=0,status='completed',ended_at=? WHERE id=? AND active=1",
                           (datetime.now(timezone.utc).isoformat(), experiment_id))
        if not cur.rowcount:
            exists = conn.execute("SELECT id FROM experiments WHERE id=?", (experiment_id,)).fetchone()
            raise HTTPException(409 if exists else 404, "Experiment is not active" if exists else "Experiment not found")
    db.save_device_event("experiment_stopped", str(experiment_id))
    return next(item for item in experiments() if item["id"] == experiment_id)


@app.post("/api/experiments/{experiment_id}/archive")
def archive_experiment(experiment_id: int) -> dict[str, str]:
    with db.connect() as conn:
        cur = conn.execute("UPDATE experiments SET active=0,status='archived' WHERE id=? AND active=0", (experiment_id,))
        if not cur.rowcount: raise HTTPException(409, "Stop the active experiment before archiving it.")
    db.save_device_event("experiment_archived", str(experiment_id))
    return {"status":"archived","id":str(experiment_id)}


@app.get("/api/profiles")
def get_profiles() -> list[dict[str, Any]]:
    profiles: dict[str, Any] = {}
    example_path = ROOT / "data" / "example_process_profiles.json"
    try:
        for profile in json.loads(example_path.read_text(encoding="utf-8")):
            profiles[profile["name"]] = profile
    except (OSError, ValueError, KeyError):
        log.warning("Example profile file could not be loaded")
    profiles.update(db.profiles())
    return [{"name": name, "values": values} for name, values in profiles.items()]


@app.post("/api/profiles")
def save_profile(body: ProfileInput) -> dict[str, Any]:
    db.save_profile(body.name, body.values)
    return {"name": body.name, "values": body.values}


@app.get("/api/calibrations")
def get_calibrations() -> list[dict[str, Any]]:
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM sensor_calibrations ORDER BY id DESC LIMIT 200").fetchall()
    return [{**dict(row), "coefficients": json.loads(row["coefficients_json"])} for row in rows]


@app.post("/api/calibrations/{sensor}")
def save_linear_calibration(sensor: str, body: CalibrationInput) -> dict[str, Any]:
    if sensor not in ("ph", "ec"): raise HTTPException(404, "Unknown sensor")
    try: model = fit_linear(body.points)
    except ValueError as exc: raise HTTPException(422, str(exc)) from exc
    coeff: dict[str, Any] = {
        "slope": model.slope,
        "intercept": model.intercept,
        "points": model.points,
        "r_squared": model.r_squared,
        "rmse": model.rmse,
        "max_abs_residual": model.max_abs_residual,
        "residuals": list(model.residuals),
    }
    if body.unit: coeff["unit"] = body.unit
    if body.temperature_c is not None: coeff["temperature_c"] = body.temperature_c
    if body.cell_constant is not None: coeff["cell_constant"] = body.cell_constant
    db.save_calibration(sensor, "linear_voltage", coeff, "verified_by_user")
    return {"sensor": sensor, "model": "linear_voltage", "coefficients": coeff, "status": "verified_by_user"}


@app.post("/api/calibrations/temperature/verify")
def verify_temperature(body: TemperatureCalibration) -> dict[str, Any]:
    coeff = {"measured_c": body.measured_c, "reference_c": body.reference_c,
             "difference_c": body.measured_c - body.reference_c,
             "offset_c": body.reference_c - body.measured_c}
    db.save_calibration("temperature", "offset_verification", coeff, "verified_by_user")
    return {"sensor": "temperature", "coefficients": coeff, "status": "verified_by_user"}


@app.post("/api/calibrations/{sensor}/reset")
def reset_calibration(sensor: str) -> dict[str, str]:
    if sensor not in ("ph", "ec", "temperature"): raise HTTPException(404, "Unknown sensor")
    db.save_calibration(sensor, "reset", {}, "reset")
    return {"sensor": sensor, "status": "reset"}


@app.get("/api/events")
def events(limit: int = 200) -> dict[str, list[dict[str, Any]]]:
    limit = max(1, min(limit, 2000))
    with db.connect() as conn:
        anomalies = conn.execute("SELECT * FROM anomaly_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        devices = conn.execute("SELECT * FROM device_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return {"anomalies": [dict(row) for row in anomalies], "device": [dict(row) for row in devices]}


@app.post("/api/simulation/start")
def start_simulation(noise: float = 0.002, seed: int = 7, interval_seconds: float = 1.0) -> dict[str, Any]:
    global simulation_interval_seconds
    active = _active_experiment()
    if not active or any(active.get("expected", {}).get(key) is None for key in ("ph", "ec", "temperature")):
        raise HTTPException(409, "Start an experiment with expected values for pH, EC, and temperature before simulation.")
    simulator.noise = max(0, min(float(noise), 0.2)); simulator.seed = int(seed); simulator.reset(); simulator.start()
    simulation_interval_seconds=max(.1,min(float(interval_seconds),60))
    return {"running": simulator.running, "noise": simulator.noise, "seed": simulator.seed,
            "interval_seconds":simulation_interval_seconds}


@app.post("/api/simulation/pause")
def pause_simulation() -> dict[str, bool]:
    simulator.pause(); return {"running": simulator.running, "paused": simulator.paused}


@app.post("/api/simulation/resume")
def resume_simulation() -> dict[str, bool]:
    simulator.resume(); return {"running": simulator.running, "paused": simulator.paused}


@app.post("/api/simulation/stop")
def stop_simulation() -> dict[str, bool]:
    simulator.stop(); return {"running": False}


@app.post("/api/simulation/anomaly")
def simulation_anomaly(enabled: bool = True) -> dict[str, bool]:
    simulator.inject_anomaly = enabled; return {"anomaly_injected": enabled}


@app.post("/api/simulation/fault/{sensor}")
def simulation_fault(sensor: str, mode: str = "invalid") -> dict[str, Any]:
    if sensor not in ("ph", "ec", "temperature") or mode not in ("invalid", "disconnected", "clear"):
        raise HTTPException(422, "Choose a supported sensor and fault mode.")
    simulator.invalid.discard(sensor); simulator.disconnected.discard(sensor)
    if mode == "invalid": simulator.invalid.add(sensor)
    elif mode == "disconnected": simulator.disconnected.add(sensor)
    return {"sensor": sensor, "mode": mode}


@app.post("/api/manual")
async def manual_measurement(body: MeasurementInput) -> dict[str, Any]:
    timestamp = body.timestamp or datetime.now(timezone.utc).isoformat()
    record = {"timestamp": timestamp, "ph": body.ph, "ec": body.ec, "temperature": body.temperature,
              "validity": {"ph": body.ph is not None, "ec": body.ec is not None, "temperature": body.temperature is not None},
              "calibrated": {"ph": True, "ec": True}, "notes": body.notes}
    active = _active_experiment()
    if not active: raise HTTPException(409, "Create and start an experiment before entering measurements.")
    result = process_record(record, "manual")
    await broadcast(result)
    return result


@app.post("/api/replay/upload")
def upload_replay(rows: list[dict[str, Any]]) -> dict[str, Any]:
    global replay_rows, replay_index, replay_active
    if not rows: raise HTTPException(422, "CSV replay contains no data rows")
    required = {"ph", "ec", "temperature"}
    if any(not required.issubset(row) for row in rows): raise HTTPException(422, "Rows must include mapped ph, ec, and temperature fields")
    replay_rows = rows; replay_index = 0; replay_active = False; replay_pause.set()
    return {"rows": len(rows), "status": "ready"}


@app.post("/api/replay/start")
def start_replay(interval_seconds: float = 0.25) -> dict[str, Any]:
    global replay_active
    if not replay_rows: raise HTTPException(409, "Upload a CSV dataset first")
    db.save_setting("replay_interval_seconds", max(0, min(interval_seconds, 10)))
    replay_active = True; replay_pause.set()
    return {"status": "running", "rows": len(replay_rows), "index": replay_index}


@app.post("/api/replay/pause")
def pause_replay() -> dict[str, str]:
    replay_pause.clear(); return {"status": "paused"}


@app.post("/api/replay/resume")
def resume_replay() -> dict[str, str]:
    replay_pause.set(); return {"status": "running"}


@app.post("/api/replay/stop")
def stop_replay() -> dict[str, str]:
    global replay_active, replay_index
    replay_active = False; replay_index = 0; replay_pause.set()
    return {"status": "stopped"}


@app.get("/api/replay/status")
def replay_status() -> dict[str, Any]:
    return {"status":"running" if replay_active else "paused" if replay_rows and replay_index < len(replay_rows) else "complete" if replay_rows else "empty",
            "index":replay_index,"total":len(replay_rows)}


@app.get("/api/settings")
def settings() -> dict[str, Any]:
    with db.connect() as conn:
        rows = conn.execute("SELECT key,value_json FROM application_settings").fetchall()
    return {row["key"]: json.loads(row["value_json"]) for row in rows}


@app.put("/api/settings")
def update_settings(body: SettingsInput) -> dict[str, Any]:
    for key, value in body.values.items(): db.save_setting(key, value)
    return settings()


@app.websocket("/ws/live")
async def live_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
    subscribers.add(queue)
    await websocket.send_json({"type": "connection", "status": "connected", "timestamp": datetime.now(timezone.utc).isoformat()})
    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=15)
                await websocket.send_json(event)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "heartbeat", "timestamp": datetime.now(timezone.utc).isoformat()})
    except WebSocketDisconnect:
        pass
    finally:
        subscribers.discard(queue)
