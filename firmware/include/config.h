#pragma once
#include <Arduino.h>

// Classic ESP32 DevKit V1 hardware pin map.
constexpr uint8_t PH_PIN = 34;
constexpr uint8_t EC_PIN = 35;
constexpr uint8_t TEMP_PIN = 18;
constexpr uint8_t PUMP_PIN = 26;      // Optional liquid-transfer pump driver only (disabled)
constexpr bool PUMP_ENABLED = false;  // Keep pump disabled until hardware driver is verified

constexpr uint32_t SERIAL_BAUD = 115200;
constexpr uint32_t SAMPLE_INTERVAL_MS = 1000;
constexpr float ADC_REFERENCE_V = 3.3f;  // Nominal only; board-specific characterization required
constexpr uint16_t ADC_MAX_COUNTS = 4095;
constexpr int ADC_SAMPLE_COUNT = 16;
// Classic ESP32 ADC1 with 11 dB attenuation has a ~140 mV bottom deadband (raw=0 -> ~142 mV).
// Near-floor readings or high-variance floating signals are flagged for electrical inspection.
constexpr uint16_t ADC_LOW_INSPECT_COUNTS = 40;
constexpr float ADC_UNSTABLE_STDDEV_COUNTS = 80.0f;

constexpr uint8_t DS18B20_RESOLUTION_BITS = 12;
constexpr uint16_t DS18B20_CONVERSION_WAIT_MS = 750;
constexpr const char* FIRMWARE_VERSION = "2.0.0";

// Configure only after transmitter output range, analog conditioning, and certified standards are verified.
constexpr bool PH_CALIBRATED = false;
constexpr float PH_SLOPE = 0.0f;
constexpr float PH_INTERCEPT = 0.0f;
constexpr bool EC_CALIBRATED = false;
constexpr float EC_SLOPE = 0.0f;
constexpr float EC_INTERCEPT = 0.0f;

// Nominal electrical bounds for ESP32 GPIO ADC inputs (non-5V tolerant).
constexpr float ANALOG_MIN_V = 0.0f;
constexpr float ANALOG_MAX_V = 3.3f;
