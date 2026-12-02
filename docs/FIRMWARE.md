# Firmware Documentation

## Files

- `firmware/platformio.ini`: PlatformIO config with `[env:esp32dev]` (production telemetry) and `[env:diag_onewire]` (standalone hardware diagnostic).
- `firmware/include/config.h`: Pin definitions, ADC diagnostic thresholds, DS18B20 timing, and calibration flags (`PH_CALIBRATED = false`, `EC_CALIBRATED = false`).
- `firmware/chemical_truth_engine.ino`: Main acquisition and JSON-Lines serial telemetry sketch (compiled via `firmware/src/main.cpp`).
- `firmware/diagnostics/onewire_diag/onewire_diag.cpp`: Isolated OneWire pull-up rise-time, ROM scan, CRC/family validation, DS18B20 read, and 16-sample ADC statistical diagnostic sketch.

## Pin & ADC Configuration

- `PH_PIN = 34`, `EC_PIN = 35`, `TEMP_PIN = 18`, `PUMP_PIN = 26` (`PUMP_ENABLED = false`).
- `analogReadResolution(12)` (0–4095 counts), `analogSetPinAttenuation(..., ADC_11db)`.
- Sampling (`readAnalog`): 16 samples spaced 2 ms apart; computes `raw` (rounded mean), `raw_min`, `raw_max`, `raw_median`, `raw_stddev`, `millivolts` (via `analogReadMilliVolts()`), `millivolts_median`, and `voltage_v`.
- **Important hardware characterization**: On this `ESP32-D0WD-V3` with `ADC_11db`, `raw_adc = 0` maps to `142 mV` in `analogReadMilliVolts()`.

## Analog Signal Classification

| Condition | `acquisition_ok` | `valid` | `signal_state` | `error` |
|---|---|---|---|---|
| `raw == 0` | `true` | `false` | `SIGNAL_AT_ZERO` | `adc_at_zero` |
| `raw >= 4095` | `true` | `false` | `SIGNAL_AT_FULL_SCALE` | `adc_at_full_scale` |
| `volts < 0.0` or `> 3.3` | `false` | `false` | `SIGNAL_OUT_OF_RANGE` | `voltage_out_of_range` |
| `raw_stddev > 80.0` | `true` | `false` | `SIGNAL_REQUIRES_INSPECTION` | `signal_requires_inspection` |
| `raw <= 40` | `true` | `false` | `SIGNAL_REQUIRES_INSPECTION` | `signal_requires_inspection` |
| Otherwise | `true` | `true` | `SIGNAL_AVAILABLE` | `null` |

## DS18B20 OneWire Acquisition

- `primeOneWirePin(TEMP_PIN)` binds the GPIO output matrix, tests idle bus state without internal pull-up (`bus_idle_high`), and invokes `temperatureBus.begin()`.
- If `cachedTempCount == 0` or a read returns `DEVICE_DISCONNECTED_C` (`-127.0`), `scanTemperatureBus()` automatically rescans the bus to support hot-plug recovery and disconnection detection.
- Validates ROM CRC8 (`validAddress`) and family code (`validFamily`), sets 12-bit resolution, waits `750 ms` (`DS18B20_CONVERSION_WAIT_MS`), and retries once if the very first reading after discovery equals the `85.0 °C` power-on reset sentinel.

## Serial JSON Protocol (115200 baud, newline-delimited, `schema_version: 1`)

- Telemetry messages (`"type": "measurement"`) include `seq`, `uptime_ms`, `firmware_version`, `ph`, `ec`, `temperature_c`, `temperature_valid`, `errors`, and `diagnostics`.
- Supported host commands:
  - `{"type":"command","schema_version":1,"command":"set_sampling_interval","interval_ms":1000}` (250–60000 ms)
  - `{"type":"command","schema_version":1,"command":"rescan_onewire"}`
