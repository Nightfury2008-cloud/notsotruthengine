# Test Results

## 1. Standalone Hardware Diagnostic (`diag_onewire` on `/dev/ttyUSB0`)

- **Chip detected**: `ESP32-D0WD-V3 rev 301`, SDK `v6.1.1-dirty`, `240 MHz`.
- **DS18B20 (`GPIO18`)**:
  - `IDLE_LEVEL_EXTERNAL_ONLY`: `HIGH`
  - `EXTERNAL_PULLUP_TEST`: `after_50us=HIGH after_2ms=HIGH (EXTERNAL PULL-UP CONFIRMED)`
  - `ONEWIRE_RESET_PRESENCE`: `DETECTED (1)`
  - `DEVICE_FOUND`: `ROM=28424F7B000000BF`, `FAMILY=0x28 (DS18B20)`, `CRC=VALID`, `parasite_mode=false`, 12-bit resolution
  - `TEMPERATURE_READ_SUCCESS`: `27.12 °C`, `27.06 °C`, `26.81 °C`, `26.75 °C`
- **Alternate Pin Check (`GPIO4`)**:
  - `IDLE_LEVEL_EXTERNAL_ONLY`: `LOW`, `NO EXTERNAL PULL-UP DETECTED`, `device_count=0`.
- **ADC Baseline Check**:
  - At `raw_adc = 0`, `analogReadMilliVolts()` consistently reported `142 mV` (`ADC_11db` zero-code floor on this chip).

## 2. Production Firmware (`esp32dev`) Live Serial Verification (`/dev/ttyUSB0`)

- Built cleanly (`RAM: 7.2%`, `Flash: 23.4%`) and flashed to `/dev/ttyUSB0`.
- Captured live JSON telemetry (`seq` incrementing, valid JSON lines):
  - **DS18B20 (`GPIO18`)**: `device_count=1`, `address="28424F7B000000BF"`, `crc_valid=true`, `family_code="0x28"`, `bus_idle_high=true`, `parasite_mode=false`, `read_result="ok"`, `temperature_c=26.06` / `25.87`, `temperature_valid=true`.
  - **pH (`GPIO34`)**: `raw_adc=2591`, `voltage_v=2.288`, `acquisition_ok=true`, `valid=true`, `calibrated=false`, backend status `UNCALIBRATED` (`SIGNAL AVAILABLE · UNCALIBRATED`).
  - **EC (`GPIO35`)**: `raw_adc=13`, `voltage_v=0.151`, `acquisition_ok=true`, `valid=false`, `signal_state="SIGNAL_REQUIRES_INSPECTION"`, backend status `SIGNAL_REQUIRES_INSPECTION` (`SIGNAL LOW · REQUIRES INSPECTION`).
  - **Command test**: `{"type":"command","schema_version":1,"command":"rescan_onewire"}` returned `{"type":"ack","schema_version":1,"command":"rescan_onewire","accepted":true,"device_count":1}`.

## 3. Python SerialManager & Backend Integration (`tmp_path` DB + Live `/dev/ttyUSB0`)

- Connected `SerialManager` to `/dev/ttyUSB0` at `115200` baud for 3.5 s, drained 2 live frames, disconnected cleanly (`error: None`, no `TypeError` on close).
- Processed live frame through `backend.process_record(..., "hardware")`:
  - `temperature`: `25.87 °C` (`ONLINE` / `READING VALID`)
  - `ph`: `UNCALIBRATED` (`SIGNAL AVAILABLE · UNCALIBRATED`)
  - `ec`: `SIGNAL_REQUIRES_INSPECTION` (`SIGNAL LOW · REQUIRES INSPECTION`, detection `SENSOR_ERROR`)
  - No anomaly event recorded from sensor fault (`anomaly_events` count = 0).

## 4. Automated Test Suites

- **Python (`pytest -v`)**: **26 passed** (`test_api.py`, `test_calibration.py`, `test_detection_engine.py`, `test_sensor_faults.py`, `test_serial_and_processing.py`, `test_simulation_history.py`).
- **Frontend (`cd frontend && npm run build`)**: `tsc -b && vite build` **passed** with 0 errors.

## 5. Remaining Manual / External Blockers

- **EC physical inspection**: Multimeter verification of EC transmitter supply, AO vs DO pin, and AO voltage in test solution is required before EC can be marked healthy.
- **Certified calibration standards**: Certified pH buffers (`4.01`, `7.00`, `10.01`) and certified KCl EC standards are required before calibrated measurements can be verified.
- **Running backend restart**: If a pre-existing `uvicorn` process was started before these edits, restart it so the FastAPI server loads the updated Python modules and serves the rebuilt `frontend/dist`.
