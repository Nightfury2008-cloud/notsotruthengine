# Chemical Truth Engine 2.0

**Let Chemistry Verify the Computer.** A local scientific measurement and physical-integrity platform. It compares calibrated pH, electrical conductivity, and temperature observations against independently configured experiment references. An out-of-tolerance reading is a process discrepancy; it is not proof of malicious activity.

## Current architecture

```text
ESP32 --USB serial--> Python acquisition + calibration + detection --> SQLite
                                                                    | REST + WebSocket
                                                                    v
                                                          React + Vite dashboard
```

The Python modules in `app/core/` remain the source of truth for residual evaluation, calibration, serial parsing, simulation, CSV normalization, and history. `backend/main.py` provides the local FastAPI boundary. `frontend/` is the primary user interface. The old `app/app.py` Streamlit interface is retained temporarily for migration reference; it is not needed to run the React dashboard.

## Features

- Overview with custom pH, conductivity, and temperature instruments, expected-versus-observed comparison, system state, and a live telemetry chart.
- Live monitor, experiment management, calibration records, deterministic detection analysis, source-filtered history and CSV export.
- Device manager, serial diagnostics, interactive React Flow topology, repeatable simulation, manual entry, and CSV replay.
- WebSocket measurement/event stream, REST configuration and data endpoints, SQLite persistence.
- Offline operation after dependencies are installed. The frontend uses local system font fallbacks and does not fetch remote assets.

## Install

Python 3.10+ and Node.js 20+ are recommended. From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\\Scripts\\activate
python -m pip install -r requirements.txt

cd frontend
npm install
```

Package installation requires access to the Python and npm registries. Once installed, the application itself does not need internet access.

## Run the backend and frontend

Start the backend from the repository root:

```bash
source .venv/bin/activate
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` and `/ws` to the local FastAPI process. The API docs are at `http://127.0.0.1:8000/docs`.

Production frontend build:

```bash
cd frontend
npm run build
npm run preview
```

The preview server still expects the API at `http://127.0.0.1:8000`; configure `VITE_API_BASE` if serving the frontend and API on different origins.

## Hardware and serial

The ESP32 firmware is in `firmware/`. Default pins are GPIO34 pH analog, GPIO35 EC analog, GPIO18 DS18B20 DATA, 3V3/GND for the temperature sensor, and USB serial at 115200 baud. The firmware accepts only a bounded sampling-interval command (250–60000 ms). Pump control is not implemented.

Build and flash with PlatformIO:

```bash
cd firmware
pio run -e esp32dev
pio run -e esp32dev -t upload --upload-port /dev/ttyUSB0
pio device monitor -b 115200 --port /dev/ttyUSB0
```

Use the Device Manager in the UI to scan and connect a serial port. Python owns the device connection; the browser does not access serial hardware.

**Do not connect unknown transmitter outputs to GPIO34/GPIO35.** The pH and EC transmitter models and analog voltage limits are unresolved. Verify the actual output range and suitable conditioning first. See [hardware wiring](docs/HARDWARE_WIRING.md) and [component BOM](docs/COMPONENT_BOM.md).

## Experiments, calibration, and detection

Create and start an experiment before interpreting samples. Its expected values and tolerances are independent from sensor calibration. Example profiles are explicitly illustrative.

Calibration accepts known pH/EC standards with measured transmitter voltages. A verified host-side linear model is applied when firmware provides valid voltage but no converted value. Temperature verification records a host-side offset. Linear calibration is only suitable where the sensor/transmitter response supports it; validate against additional standards.

For each parameter the Python detection engine computes `residual = actual - expected`. A result is normal when the absolute residual is less than or equal to tolerance; invalid, uncalibrated, disconnected, and insufficient-data states remain distinct. JavaScript presents backend results and does not implement a second detector.

## Simulation and replay

Select Simulation in the top bar or open Simulation Lab. Start a repeatable scenario, set relative noise, and optionally inject a pH discrepancy or sensor fault. Simulation samples are marked `simulation` in the database. CSV Replay maps columns in the browser and sends normalized rows to the Python replay service; it supports start, pause, resume, stop, interval control, and live charting.

Manual Entry submits a single observation to the same Python evaluation path. Hardware, simulation, manual, and replay sources are stored with each sample.

## API surface

REST endpoints are rooted at `/api`: health, device ports/status/connect/disconnect and sampling interval, measurements, experiments, profiles, calibration, events, simulation, manual samples, replay, and settings. Live measurements and device events are broadcast at `/ws/live`. OpenAPI documentation is available at `/docs`.

SQLite initializes at `data/chemical_truth.db`. Existing history and calibration tables are retained; experiment lifecycle columns are added with safe additive schema migration.

## Tests

```bash
python -m pytest -q
```

The Python tests cover detection, calibration, serial parsing/sequence handling, simulation, CSV normalization, database persistence, and API flows. Frontend checks:

```bash
cd frontend
npm run build
```

## Legacy Streamlit UI

For temporary comparison only, install `requirements-legacy-streamlit.txt` and run `streamlit run app/app.py`. The React application is the primary UI.

## Known hardware limitations

No pH/EC transmitter model, analog output range, or verified analog protection network has been supplied. No module-specific divider values are asserted. The ESP32 ADC voltage conversion is nominal and requires board-specific characterization for metrology. No physical hardware test is claimed. See [software architecture](docs/SOFTWARE_ARCHITECTURE.md) and [testing guide](docs/TESTING.md).
