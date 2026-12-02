# Hardware Diagnostics

## Current Hardware Identification

- **MCU**: Classic ESP32 (`ESP32-D0WD-V3`, revision `3.1`, 240 MHz, 4 MB Flash, eFuse Vref calibration present) on USB-UART (`CP2102 USB to UART Bridge Controller`, `/dev/ttyUSB0`, 115200 baud).
- **Framework**: PlatformIO `espressif32 @ 9.0.0`, Arduino Core `4.0.0` (ESP-IDF SDK `v6.1.1-dirty`).
- **Confirmed GPIO Mapping**:
  - `GPIO34`: pH transmitter AO (ADC1 input-only, `ADC_11db`, 12-bit)
  - `GPIO35`: EC transmitter AO (ADC1 input-only, `ADC_11db`, 12-bit)
  - `GPIO18`: DS18B20 DATA (OneWire bus, external pull-up confirmed)
  - `GPIO26`: Optional pump driver output (`PUMP_ENABLED = false`, disabled)
- **Unknown Hardware Specifications (Requires Physical Inspection)**:
  - Exact pH transmitter board model, supply rail, analog output range, and whether external voltage divider/conditioning is installed.
  - Exact EC transmitter board model, supply rail, analog output range, cell constant (`K`), and probe connection details.

## Observed Telemetry Comparison

### Baseline (before recovery)
- `ph`: `raw_adc = 2829–2840`, `voltage_v = 2.496–2.498`, `valid = true`, `calibrated = false` (though database row `id=10` held unverified developer test coefficients `slope=15.0, intercept=-33.5`, which have now been cleared).
- `ec`: `raw_adc = 25–26`, `voltage_v = 0.160–0.161`, `valid = true`, `calibrated = false`.
- `ds18b20`: `device_count = 0`, `address = null`, `read_result = "no_device"`, `temperature_c = null`, `errors.temperature = "ds18b20_not_detected"`.

### Measured ESP32 ADC1 `ADC_11db` Bottom-Floor Characteristic
During standalone ADC diagnostics (`diag_onewire`), when `GPIO35` (and `GPIO34` at zero) read `raw_adc = 0`:
- `analogReadMilliVolts()` returned **`142 mV`** (`0.142 V`).
- Therefore, the earlier `ec` reading of `raw_adc = 25–26` (`160–161 mV`) and latest `raw_adc = 13` (`151 mV`) sit within **9–19 mV** of the ESP32 ADC1 `ADC_11db` zero-code floor (~142 mV), NOT necessarily indicating a healthy active conductivity signal.

## Sensor-by-Sensor Diagnosis

### 1. DS18B20 (`GPIO18`) — RESOLVED ON HARDWARE & FIRMWARE
- **Firmware defect found**: `temperatureBus.begin()` ran only once inside `setup()`. If the sensor was loose/disconnected at boot or reconnected later, `getDeviceCount()` remained `0` permanently until reset. Also `pinMode(TEMP_PIN, INPUT_PULLUP)` without priming GPIO output matrix could risk floating/uninitialized output drivers, and no mid-run disconnect/rescan or 85 °C power-on sentinel retry existed.
- **Hardware verification (`diag_onewire` & updated `esp32dev`)**:
  - `GPIO18` external pull-up confirmed (`drive LOW -> release INPUT` rises `HIGH` within 50 µs).
  - `GPIO4` checked as alternate pin: `NO EXTERNAL PULL-UP DETECTED`, `device_count = 0`.
  - Discovered device on `GPIO18`: ROM **`28424F7B000000BF`**, family **`0x28` (`DS18B20`)**, CRC **`VALID`**, `parasite_mode = false`, 12-bit resolution.
  - Live readings verified: `27.12 °C`, `27.06 °C`, `26.81 °C`, `26.75 °C` (`diag_onewire`); `26.06 °C`, `25.87 °C` (`esp32dev` JSON telemetry, `temperature_valid: true`).

### 2. EC Sensor (`GPIO35`) — SIGNAL LOW / REQUIRES PHYSICAL INSPECTION
- **Current observation**: `raw_adc = 13` (`0.151 V`) in latest `SerialManager` run (earlier `25–26` / `0.161 V`, `0` / `0.142 V` during bench changes).
- **Firmware behavior fixed**: Readings with `raw <= 40` (`ADC_LOW_INSPECT_COUNTS`) or `raw_stddev > 80` (`ADC_UNSTABLE_STDDEV_COUNTS`) now report `acquisition_ok: true`, `valid: false`, `signal_state: "SIGNAL_REQUIRES_INSPECTION"`, and `error: "signal_requires_inspection"`.
- **Required manual multimeter inspection**:
  1. Verify EC transmitter VCC and GND with a multimeter.
  2. Confirm signal wire connects to **AO** (analog output), NOT **DO** (digital comparator output).
  3. Measure EC transmitter AO relative to module GND with probe in air vs a test electrolyte / KCl standard.
  4. Measure voltage on the ESP32 side of any conditioning circuit and at `GPIO35` relative to ESP32 GND (must never exceed 3.3 V).

### 3. pH Sensor (`GPIO34`) — SIGNAL AVAILABLE, UNCALIBRATED
- **Current observation**: `raw_adc = 2591`, `voltage_v = 2.288 V` (earlier `2721–2840`, `2.392–2.498 V`). When transmitter was unpowered/disconnected during intermediate bench test, dropped to `raw_adc = 0..139` (`0.142–0.256 V`) and firmware properly flagged `SIGNAL_REQUIRES_INSPECTION`.
- **Calibration status**: Unverified developer test coefficients (`slope=15.0, intercept=-33.5`) were cleared via a `reset` record in `data/chemical_truth.db`. Currently `UNCALIBRATED` (`SIGNAL AVAILABLE · UNCALIBRATED`).
- **Required manual check**: Confirm pH transmitter model, maximum AO voltage over pH 0–14 (ensure safe <= 3.3 V conditioning), and calibrate with certified pH buffers.
