"""FastAPI integration checks; run with the optional httpx test dependency installed."""
import pytest
from fastapi.testclient import TestClient

from app.core.history_manager import HistoryManager
import backend.main as backend


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "db", HistoryManager(tmp_path / "api.sqlite"))
    with TestClient(backend.app) as test_client:
        yield test_client


def test_api_experiment_manual_evaluation_and_history(client):
    assert client.get("/api/health").json()["status"] == "ok"
    created = client.post("/api/experiments", json={
        "name":"API check", "profile":"Custom", "description":"test",
        "expected":{"ph":7.0,"ec":500.0,"temperature":25.0},
        "tolerances":{"ph":0.5,"ec":20.0,"temperature":1.0}, "units":{"ec":"µS/cm"},
    })
    assert created.status_code == 200
    experiment_id = created.json()["id"]
    assert client.post(f"/api/experiments/{experiment_id}/start").status_code == 200
    observed = client.post("/api/manual", json={"ph":6.0,"ec":500,"temperature":25})
    assert observed.status_code == 200
    assert observed.json()["detection"]["overall_status"] == "ANOMALY"
    rows = client.get("/api/measurements?source=manual").json()
    assert len(rows) == 1 and rows[0]["detection"]["overall_status"] == "ANOMALY"


def test_api_rejects_negative_tolerance(client):
    response = client.post("/api/experiments", json={
        "name":"Invalid", "expected":{"ph":7,"ec":20,"temperature":25},
        "tolerances":{"ph":-1,"ec":1,"temperature":1},
    })
    assert response.status_code == 422


def test_api_calibration_metadata_and_rescan_guard(client):
    ec_cal = client.post("/api/calibrations/ec", json={
        "points": [[0.2, 84.0], [1.6, 1413.0]],
        "unit": "µS/cm",
        "temperature_c": 25.0,
        "cell_constant": 1.0,
    })
    assert ec_cal.status_code == 200
    coeff = ec_cal.json()["coefficients"]
    assert coeff["unit"] == "µS/cm"
    assert coeff["temperature_c"] == 25.0
    assert coeff["cell_constant"] == 1.0
    assert "rmse" in coeff and "max_abs_residual" in coeff

    rescan = client.post("/api/device/rescan-onewire")
    assert rescan.status_code == 409
