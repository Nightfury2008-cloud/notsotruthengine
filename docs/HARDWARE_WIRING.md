# Hardware Wiring and Electrical Constraints

## Pin map

| ESP32 DevKit V1 | Signal | Notes |
|---|---|---|
| GPIO34 | pH transmitter analog OUT, conditioned | ADC1 input-only pin |
| GPIO35 | EC transmitter analog OUT, conditioned | ADC1 input-only pin |
| GPIO18 | DS18B20 DATA | External 4.7 kΩ pull-up to 3V3 |
| 3V3 | DS18B20 VCC | Verify sensor pinout; external powered mode |
| GND | DS18B20 GND | Common reference |
| GND | transmitter grounds | Only for non-isolated analog outputs; preserve isolation barriers |
| USB | ESP32 to computer | Firmware, power during development, serial telemetry |
| GPIO26 | Optional pump driver input | Not implemented; remains unused |

## Analog front-end: unresolved and mandatory before connection

The pH and EC transmitter models and voltage ranges are not provided. Their supply range, output range, output impedance, isolation, accuracy, and response are unresolved. **Do not connect an unknown output to GPIO34/35.** The ESP32 is not 5 V tolerant.

First obtain the transmitter datasheet and verify its output with a meter over the full operating range. Check the classic ESP32 ADC absolute limits and attenuation range against the exact board/chip documentation. Ensure margin under worst-case supply/fault conditions. Use a protected buffer or calculated divider only after Vout(max) is known. A divider calculation, if appropriate, is `Vadc = Vout × Rbottom / (Rtop + Rbottom)`; choose resistors to satisfy ADC range and source-impedance/sample-and-hold requirements, and account for resistor tolerance. These unknowns mean no resistor values are specified here. For precision measurements, consider an external ADC and suitable analog front end; select after defining resolution, input range, reference, isolation, and noise requirements.

Firmware voltage conversion is nominal `raw × 3.3 / 4095` and is for acquisition diagnostics only. Board-specific calibration is required before interpreting voltage quantitatively.

## DS18B20

Use normal externally powered mode. DATA to GPIO18; fit a 4.7 kΩ pull-up from DATA to 3V3. VCC to 3V3 and GND to ESP32 GND. Waterproof sensor wire colors are not guaranteed; identify the leads from the exact probe documentation or meter before connection.

## Power and grounding

Power the ESP32 from USB during development. Power transmitter boards from supplies matching their own datasheets; do not assume the ESP32 3V3 rail can supply them. Non-isolated analog outputs need a compatible signal reference ground. Do not bridge isolation barriers. No mains wiring belongs in this prototype.

## Optional transfer pump

The pump only transfers liquid between the reaction vessel and a separate measurement chamber; it is not a dosing pump. Direct immersion requires no pump. No pump control is implemented. If later added, use GPIO26 only as a driver input, a separately rated DC supply, appropriately rated relay or documented logic-level MOSFET, motor suppression and fuse. Verify polarity and ratings; default off. Never power a motor from an ESP32 GPIO.

## Wiring concept

```text
Reaction vessel --(manual transfer or optional pump)--> measurement chamber
                                                      | pH probe -> pH transmitter -> verified analog conditioning -> GPIO34
                                                      | EC probe -> EC transmitter -> verified analog conditioning -> GPIO35
                                                      | DS18B20 DATA -> GPIO18; 4.7k pull-up to 3V3
                                                      + grounds/reference as required by isolation design
ESP32 USB --------------------------------------------------------------> Computer
```

This is a functional wiring reference, not a complete circuit schematic: transmitter models and analog protection values must be supplied before an electrically complete schematic can be responsibly specified.
