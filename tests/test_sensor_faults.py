from app.core.history_manager import HistoryManager
import backend.main as backend


def test_sensor_fault_transitions_are_persisted_once_and_recovery_is_emitted(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "db", HistoryManager(tmp_path / "faults.sqlite"))
    invalid = {
        "ph": {"raw_adc": 0, "voltage_v": 0.0, "valid": False},
        "ec": {"raw_adc": 0, "voltage_v": 0.0, "valid": False},
        "temperature_c": None,
        "temperature_valid": False,
        "errors": {"ph": "adc_at_zero", "ec": "adc_at_zero", "temperature": "ds18b20_not_detected"},
        "diagnostics": {"gpio": {"ph": 34, "ec": 35, "temperature": 18},
                        "ds18b20": {"device_count": 0, "read_result": "no_device"}},
    }
    actual = {"ph": None, "ec": None, "temperature": None}
    validity = {"ph": False, "ec": False, "temperature": False}
    calibration = {"ph": False, "ec": False}

    _, first = backend._update_sensor_health("hardware", invalid, actual, validity, calibration, "t1")
    _, repeated = backend._update_sensor_health("hardware", invalid, actual, validity, calibration, "t2")
    assert len(first) == 3
    assert repeated == []
    assert [event["message"] for event in first if event["sensor"] == "temperature"] == [
        "TEMPERATURE sensor state: SENSOR NOT DETECTED."
    ]

    recovered = {"ph": {"raw_adc": 1200, "voltage_v": 1.0, "valid": True},
                 "ec": {"raw_adc": 1300, "voltage_v": 1.1, "valid": True},
                 "temperature_c": 25.0, "temperature_valid": True}
    _, recovery_events = backend._update_sensor_health("hardware", recovered,
        {"ph": 7.0, "ec": 500.0, "temperature": 25.0},
        {"ph": True, "ec": True, "temperature": True},
        {"ph": True, "ec": True}, "t3")
    assert len(recovery_events) == 3
    assert all(event["category"] == "sensor_recovered" for event in recovery_events)
    with backend.db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM device_events WHERE event='sensor_fault'").fetchone()[0] == 3
        assert conn.execute("SELECT COUNT(*) FROM device_events WHERE event='sensor_recovered'").fetchone()[0] == 3


def test_invalid_hardware_samples_have_no_residual_then_detection_resumes(tmp_path, monkeypatch):
    db = HistoryManager(tmp_path / "measurements.sqlite")
    monkeypatch.setattr(backend, "db", db)
    monkeypatch.setattr(backend, "device_state", {"state": "connected", "sensor_health": {}})
    with db.connect() as conn:
        conn.execute("""INSERT INTO experiments
            (name,profile,description,expected_json,tolerances_json,units_json,created_at,active)
            VALUES(?,?,?,?,?,?,?,1)""", ("fault test", "Custom", "", '{"ph":7,"ec":500,"temperature":25}',
            '{"ph":0.5,"ec":10,"temperature":1}', '{"ec":"µS/cm"}', "t0"))
    invalid = {"type": "measurement", "seq": 1,
        "ph": {"raw_adc": 0, "voltage_v": 0.0, "value": None, "valid": False, "calibrated": False},
        "ec": {"raw_adc": 0, "voltage_v": 0.0, "value": None, "valid": False, "calibrated": False},
        "temperature_c": None, "temperature_valid": False,
        "errors": {"ph": "adc_at_zero", "ec": "adc_at_zero", "temperature": "ds18b20_not_detected"},
        "diagnostics": {"gpio": {"ph": 34, "ec": 35, "temperature": 18}, "ds18b20": {"device_count": 0}}}
    first = backend.process_record(invalid, "hardware")
    repeated = backend.process_record({**invalid, "seq": 2}, "hardware")
    assert first["detection"]["overall_status"] == "SENSOR_ERROR"
    assert all(result["residual"] is None for result in first["detection"]["parameters"].values())
    assert len(first["events"]) == 3 and repeated["events"] == []
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM anomaly_events").fetchone()[0] == 0

    valid_anomaly = {"type": "measurement", "seq": 3,
        "ph": {"raw_adc": 1200, "voltage_v": 1.0, "value": 8.0, "valid": True, "calibrated": True},
        "ec": {"raw_adc": 1300, "voltage_v": 1.1, "value": 500.0, "valid": True, "calibrated": True},
        "temperature_c": 25.0, "temperature_valid": True}
    resumed = backend.process_record(valid_anomaly, "hardware")
    repeated_anomaly = backend.process_record({**valid_anomaly, "seq": 4}, "hardware")
    assert resumed["detection"]["overall_status"] == "ANOMALY"
    assert any(event["category"] == "sensor_recovered" for event in resumed["events"])
    assert sum(event["category"] == "anomaly" for event in resumed["events"]) == 1
    assert repeated_anomaly["events"] == []
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM anomaly_events WHERE status='ANOMALY'").fetchone()[0] == 1


def test_signal_requires_inspection_and_uncalibrated_states_are_distinct(tmp_path, monkeypatch):
    db = HistoryManager(tmp_path / "states.sqlite")
    monkeypatch.setattr(backend, "db", db)
    monkeypatch.setattr(backend, "device_state", {"state": "connected", "sensor_health": {}})
    with db.connect() as conn:
        conn.execute("""INSERT INTO experiments
            (name,profile,description,expected_json,tolerances_json,units_json,created_at,active)
            VALUES(?,?,?,?,?,?,?,1)""", ("inspect test", "Custom", "", '{"ph":7,"ec":500,"temperature":25}',
            '{"ph":0.5,"ec":10,"temperature":1}', '{"ec":"µS/cm"}', "t0"))
    sample = {
        "type": "measurement", "seq": 10,
        "ph": {"raw_adc": 2840, "voltage_v": 2.498, "acquisition_ok": True, "value": None,
               "valid": True, "calibrated": False, "signal_state": "SIGNAL_AVAILABLE", "error": None},
        "ec": {"raw_adc": 26, "voltage_v": 0.161, "acquisition_ok": True, "value": None,
               "valid": False, "calibrated": False, "signal_state": "SIGNAL_REQUIRES_INSPECTION",
               "error": "signal_requires_inspection"},
        "temperature_c": 26.06, "temperature_valid": True,
        "errors": {"ph": None, "ec": "signal_requires_inspection", "temperature": None},
        "diagnostics": {"gpio": {"ph": 34, "ec": 35, "temperature": 18},
                        "ph": {"raw_adc": 2840, "millivolts": 2498},
                        "ec": {"raw_adc": 26, "millivolts": 161},
                        "ds18b20": {"device_count": 1, "address": "28424F7B000000BF", "read_result": "ok"}},
    }
    processed = backend.process_record(sample, "hardware")
    assert processed["sensor_health"]["ph"]["status"] == "UNCALIBRATED"
    assert processed["sensor_health"]["ph"]["label"] == "SIGNAL AVAILABLE · UNCALIBRATED"
    assert processed["sensor_health"]["ec"]["status"] == "SIGNAL_REQUIRES_INSPECTION"
    assert processed["sensor_health"]["ec"]["label"] == "SIGNAL LOW · REQUIRES INSPECTION"
    assert processed["sensor_health"]["temperature"]["status"] == "ONLINE"
    assert processed["sensor_health"]["temperature"]["label"] == "READING VALID"
    assert processed["detection"]["parameters"]["ph"]["status"] == "UNCALIBRATED"
    assert processed["detection"]["parameters"]["ec"]["status"] == "SENSOR_ERROR"
    assert processed["detection"]["parameters"]["temperature"]["status"] == "ANOMALY"
    assert processed["detection"]["overall_status"] == "SENSOR_ERROR"
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM anomaly_events").fetchone()[0] == 0
