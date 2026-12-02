# Wiring Reference

See also [HARDWARE_WIRING.md](HARDWARE_WIRING.md) and [hardware_pinout.svg](hardware_pinout.svg).

## ESP32 DevKit V1 Pin Mapping

| ESP32 GPIO / Pin | Connected Component | Signal Type | Status / Notes |
|---|---|---|---|
| `GPIO34` | pH transmitter `AO` (conditioned) | Analog input (ADC1_CH6) | Input-only, `ADC_11db`, 0–3.3 V max |
| `GPIO35` | EC transmitter `AO` (conditioned) | Analog input (ADC1_CH7) | Input-only, `ADC_11db`, 0–3.3 V max |
| `GPIO18` | DS18B20 `DATA` | OneWire digital bidirectional | External 4.7 kΩ pull-up to `3V3` confirmed |
| `3V3` | DS18B20 `VCC` | 3.3 V regulated power | Externally powered mode (no parasite power) |
| `GND` | Common ground reference | Ground | Shared for DS18B20 & non-isolated analog signals |
| `GPIO26` | Optional transfer pump driver | Digital output | Disabled in firmware (`PUMP_ENABLED = false`) |
| `USB` | Host computer (`CP2102`) | UART 115200 baud + ESP32 power | `/dev/ttyUSB0` on Linux |

## DS18B20 Wiring

```text
ESP32 3V3 --------+--------- DS18B20 VCC
                  |
                4.7kΩ
                  |
ESP32 GPIO18 -----+--------- DS18B20 DATA

ESP32 GND ------------------ DS18B20 GND
```

- External `3V3` power is required (`parasite_mode = false` verified on hardware).
- Do not rely solely on waterproof probe jacket wire colors; verify VCC/DATA/GND from probe documentation or continuity/diode check.

## Analog Signal Conditioning & Safety

- **ESP32 GPIOs are NOT 5 V tolerant.** Absolute input voltage at `GPIO34` and `GPIO35` must remain within `0.0 V – 3.3 V`.
- Never connect an unverified transmitter `AO` directly to `GPIO34` or `GPIO35` if the transmitter is powered from 5 V and can output > 3.3 V.
- Measure `AO` to module `GND` with a multimeter across the full sensor range before connecting to the ESP32.
- If a voltage divider is required after verifying `V_out_max`:
  `V_adc = V_out * R_bottom / (R_top + R_bottom)` — choose precision resistors based on the actual measured maximum output and ADC input impedance, and verify `V_adc` with a multimeter before connecting to the ESP32.
- Preserve isolation if an isolated transmitter module is used; only tie grounds for non-isolated analog outputs.

## Optional Liquid-Transfer Pump

- `GPIO26` is reserved only for an isolated relay or logic-level MOSFET driver with flyback protection, separate motor DC supply, and fuse.
- **Never** connect a DC pump directly to an ESP32 GPIO pin.
- Pump control remains disabled in firmware (`PUMP_ENABLED = false`).
