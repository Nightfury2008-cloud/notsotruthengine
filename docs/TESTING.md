# Testing and Verification

## Backend and Python core

Install Python requirements, then run:

```bash
python -m pytest -q
```

Tests cover residual boundaries and invalid-data gating, calibration fitting, serial JSON validation and duplicate detection, bounded sampling commands, simulation controls, CSV validation, SQLite persistence, anomaly transition deduplication, and sensor-fault/recovery transitions. FastAPI experiment/manual/history paths are also covered by `tests/test_api.py`.

## Frontend

```bash
cd frontend
npm install
npm run build
```

No frontend build result is claimed until the npm dependencies are installed and the TypeScript/Vite build completes.

## Local API and UI smoke test

Start the API with `uvicorn backend.main:app --host 127.0.0.1 --port 8000`, then start Vite with `npm run dev` in `frontend/`. Check `/api/health`, create and start an experiment, start simulation, and verify WebSocket samples appear with source `simulation`. Inject a pH discrepancy and confirm the UI displays the backend-provided ANOMALY result and stores it in History. Stop simulation and confirm telemetry stops.

## Hardware procedure

1. Inspect supply and grounding with USB disconnected.
2. Verify transmitter output ranges and analog conditioning independently; keep GPIO34/35 disconnected until verified.
3. Connect the DS18B20 at GPIO18 with the documented external pull-up and verify temperature JSON.
4. Connect conditioned analog outputs only after range validation; inspect raw ADC and voltage values.
5. Calibrate with appropriate known standards and verify against independent points.
6. Connect through Device Manager at 115200 baud. Unplug/reconnect and confirm the API and UI recover.

No physical ESP32, pH/EC model, or safe front end was supplied; hardware tests are not claimed. Nominal ESP32 ADC count-to-voltage values require board-specific characterization. The replay API supports interval-controlled playback and pause/resume; tests should verify source separation and history persistence.
