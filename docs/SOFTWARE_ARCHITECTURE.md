# Software Architecture

## Runtime topology

```text
ESP32 -- USB serial --> Python acquisition --> existing calibration + detection --> SQLite
                                  |                              |
                                  +----------- FastAPI -----------+
                                                   REST + WebSocket
                                                           |
                                                           v
                                                   React + Vite UI
```

The browser never owns a serial port and never computes an independent anomaly result. Python's existing `app/core/detection_engine.py` is the evaluator used by hardware, simulation, manual measurements, CSV replay, and API tests.

## Python backend

- `backend/main.py`: FastAPI REST routes, WebSocket fanout, experiment/calibration/settings operations, source ingestion, replay, and process lifecycle.
- `app/core/serial_manager.py`: one threaded owner for PySerial. The async service drains its bounded queue and broadcasts validated records.
- `app/core/detection_engine.py`: deterministic residual comparison and explicit invalid, uncalibrated, disconnected, and insufficient-data statuses.
- `app/core/sensor_calibration.py`: multi-point linear fitting and temperature offset logic.
- `app/core/simulation.py`: repeatable seeded simulation and sensor fault state.
- `app/core/history_manager.py`: existing SQLite database and additive experiment lifecycle schema migration.
- `app/core/csv_manager.py` / `data_processing.py`: existing CSV and protocol validation utilities. The frontend maps CSV columns then posts normalized rows to the replay API.

WebSocket `/ws/live` broadcasts measurement results and device events. Slow clients receive a bounded queue that drops the oldest pending event. The serial connection is opened once by `/api/device/connect` and closed on disconnect or backend shutdown.

## Frontend

`frontend/` is a strict TypeScript Vite application. React Router owns navigation; TanStack Query fetches REST state; Zustand stores the live stream and bounded UI history; a reconnecting WebSocket hook streams new results. Framer Motion animates page/instrument transitions. Apache ECharts renders interactive measurement series; React Flow renders the selectable system topology; Lucide provides icons.

Reusable UI code lives under `src/instruments`, `src/charts`, `src/components`, `src/layout`, and `src/pages`. Responsive tokens and custom styles are in `src/styles/global.css`. Vite proxies local API and WebSocket paths to port 8000.

## API

REST is rooted at `/api`; OpenAPI docs are `/docs`. Main groups include device ports/status/connect, measurements, experiments and lifecycle, process profiles, calibration, events, simulation, manual entry, CSV replay, and settings. `/ws/live` streams measurements and device events.

Sensor evaluation distinguishes `SENSOR_ERROR` (explicit invalid signal), `NO_DATA` (no value without an invalid flag), `UNCALIBRATED`, and `DEVICE_DISCONNECTED`. Residuals are null unless a reading is connected, valid, present, and calibrated where required. Sensor fault state is persisted per source and sensor; `sensor_fault` and `sensor_recovered` events are written only on state transitions. Chemical anomaly history records anomaly entry and recovery transitions, not every sample in a persistent state.

Firmware telemetry includes a `diagnostics` object with the GPIO map, ADC resolution, raw counts and millivolts for analog channels, plus DS18B20 count, discovered ROM address, and read result. Error codes are in `errors`. These diagnostics do not assert that unknown transmitter outputs are electrically safe.

## Calibration and units

The host applies the latest `verified_by_user` voltage fit to valid firmware voltages when device conversion is uncalibrated. EC conversion respects the saved µS/cm or mS/cm unit and converts to the active experiment unit. Temperature verification offsets are applied by the host. Coefficients are not pushed to firmware.

## Storage and migration

SQLite remains at `data/chemical_truth.db`, retaining measurements, experiments, profiles, calibrations, events, and settings. Startup adds `status`, `started_at`, `ended_at`, and `units_json` columns to existing experiment tables when absent. History rows retain their source labels.

## Limitations

The frontend is new, while Streamlit is retained only as a migration reference and is not required for the React app. No pump control, chemical dosing, attack attribution, or validated chemical method is implemented. Actual pH/EC transmitter output ranges remain unverified; do not wire unknown analog outputs into the ESP32.
