# Component BOM and Unresolved Specifications

| Component | Qty | Function | Requirements / known model |
|---|---:|---|---|
| ESP32 DevKit V1 | 1 | Acquisition and JSON serial | Classic ESP32-WROOM board; exact vendor revision verify |
| pH electrode | 1 | Chemical pH sensing | Model, range, temperature behavior, connector unknown |
| pH transmitter/interface | 1 | High-impedance electrode interface | Model, supply and output range unknown; must verify |
| EC probe | 1 | Conductivity sensing | Cell constant/range unknown |
| EC transmitter/interface | 1 | Excitation and signal conditioning | Model, supply, output range, temperature compensation unknown |
| DS18B20 waterproof probe | 1 | Temperature | Externally powered; identify wire pinout from actual part |
| 4.7 kΩ resistor | 1 | DS18B20 DATA pull-up | DATA to 3V3 |
| Regulated supplies | As needed | Sensor module power | Exact rails/currents depend on transmitter datasheets |
| Protected analog buffer/divider or external ADC | 2 channels as needed | Safe analog interface | Select only after measuring module output range/accuracy needs |
| Reaction container | 1 | Experiment vessel | Chemically compatible material |
| Measurement chamber/tubing | Optional | Separate measurement | Chemical compatibility and flow path verify |
| USB data cable | 1 | Power/upload/serial | Data-capable cable |
| DC transfer pump/driver/supply | Optional, omitted in software | Manual liquid transfer arrangement | No model chosen; no firmware pump control |

No module-specific divider or supply values are supplied because the transmitter models are unknown. Do not substitute generic values without checking the actual datasheets and measured ranges.
