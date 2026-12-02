# Sensor Calibration

## Chemical & Calibration Policy

- **Experimental chemical**: Sodium hydroxide (`NaOH`) of unestablished concentration.
- **Strict rule**: **Never use `NaOH` as a pH calibration buffer or an EC calibration standard.**
- Calibrations are stored in SQLite (`sensor_calibrations`) and only applied by the Python host (`backend/main.py`) when `status == "verified_by_user"` AND the live sensor acquisition is valid (`valid == True`).
- Developer sample coefficients (`slope=15.0, intercept=-33.5`) were reset and are not used in production.

## 1. pH Sensor Calibration

### Required Certified Standards
- Certified pH **7.00** buffer (zero/neutral point)
- Certified pH **4.01** buffer (acid slope)
- Certified pH **10.01** buffer (alkaline slope — especially recommended before NaOH experiments)

### Procedure
1. Verify pH transmitter power, ground reference, and safe <= 3.3 V conditioning at `GPIO34`.
2. Ensure `Device Manager` shows `SIGNAL AVAILABLE · UNCALIBRATED` with low `raw_stddev`.
3. Rinse probe with deionized/distilled water and blot dry between buffers.
4. Immerse in pH 7.00 buffer, wait for voltage stabilization, and capture measured voltage (`V_7.00`).
5. Repeat for pH 4.01 (`V_4.01`) and/or pH 10.01 (`V_10.01`) for 2-point or 3-point calibration.
6. In the **Calibration** page (`pH electrode` tab), enter or capture each live voltage and standard pH value, then click **Calculate & save**.

### Model & Metrics (`app/core/sensor_calibration.py`)
- Linear model (`fit_linear`): `pH = slope * voltage_v + intercept`
- Recorded quality metrics: `points`, `r_squared`, `residuals`, `rmse`, `max_abs_residual`, `created_at`, `status = "verified_by_user"`.
- Verify fit linearity against an independent buffer check point; if the transmitter is non-linear across pH 4–10, restrict calibration to the working alkaline/neutral bracket or add a model-specific curve.

## 2. Electrical Conductivity (EC) Calibration

### Missing Dependency / Blocker
- Exact EC transmitter specifications and certified **KCl** conductivity standards are not yet confirmed on site.
- Calibration cannot be verified until the `SIGNAL LOW · REQUIRES INSPECTION` electrical fault on `GPIO35` is diagnosed and resolved.

### Required Standards
- Certified KCl standards matched to the transmitter/probe range (e.g., `84 µS/cm`, `1413 µS/cm`, `12.88 mS/cm`).

### Procedure
1. Resolve `GPIO35` low-signal inspection first (confirm AO voltage responds to a conductive solution).
2. In the **Calibration** page (`Conductivity cell` tab), select the standard unit (`µS/cm` or `mS/cm`), optionally record `Standard temp (°C)` and `Cell constant K`.
3. Capture at least two calibration points (e.g., two KCl standards, or verified zero baseline + KCl standard) and click **Calculate & save**.
4. Host conversion (`_calibrate_hardware`) automatically converts between `µS/cm` and `mS/cm` to match the active experiment unit.

## 3. Temperature Verification (DS18B20)

- DS18B20 is factory-calibrated digitally (`±0.5 °C` typical) and does not use voltage-slope calibration.
- **Prerequisite**: `GPIO18` DS18B20 must be detected (`device_count >= 1`, `temperature_valid == true`).
- **Procedure**: Place the DS18B20 and a calibrated reference thermometer in a stirred, thermally equilibrated water bath; enter the reference temperature on the **Calibration -> DS18B20** tab; click **Calculate & save** to store `measured_c`, `reference_c`, `difference_c`, and `offset_c = reference_c - measured_c`.
