#include <Arduino.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include "soc/gpio_struct.h"

namespace {
constexpr uint8_t PRIMARY_TEMP_PIN = 18;
constexpr uint8_t ALTERNATE_TEMP_PIN = 4;
constexpr uint8_t PH_PIN = 34;
constexpr uint8_t EC_PIN = 35;
constexpr uint32_t SERIAL_BAUD = 115200;

const char* familyName(uint8_t code) {
  switch (code) {
    case 0x10: return "DS18S20/DS1820";
    case 0x22: return "DS1822";
    case 0x28: return "DS18B20";
    case 0x3B: return "DS1825";
    case 0x42: return "DS28EA00";
    default: return "UNKNOWN";
  }
}

void printRomAddress(const uint8_t addr[8]) {
  for (uint8_t i = 0; i < 8; ++i) {
    if (addr[i] < 0x10) Serial.print('0');
    Serial.print(addr[i], HEX);
  }
}

void inspectAdcChannel(const char* label, uint8_t pin) {
  constexpr int SAMPLES = 16;
  int rawSamples[SAMPLES];
  int mvSamples[SAMPLES];
  long rawSum = 0;
  long mvSum = 0;
  int rawMin = 4095, rawMax = 0;
  int mvMin = 5000, mvMax = 0;

  for (int i = 0; i < SAMPLES; ++i) {
    int r = analogRead(pin);
    int mv = analogReadMilliVolts(pin);
    rawSamples[i] = r;
    mvSamples[i] = mv;
    rawSum += r;
    mvSum += mv;
    if (r < rawMin) rawMin = r;
    if (r > rawMax) rawMax = r;
    if (mv < mvMin) mvMin = mv;
    if (mv > mvMax) mvMax = mv;
    delay(5);
  }

  float rawMean = static_cast<float>(rawSum) / SAMPLES;
  float mvMean = static_cast<float>(mvSum) / SAMPLES;
  float rawVar = 0.0f;
  for (int i = 0; i < SAMPLES; ++i) {
    float d = static_cast<float>(rawSamples[i]) - rawMean;
    rawVar += d * d;
  }
  float rawStd = sqrtf(rawVar / SAMPLES);

  // Simple insertion sort for median
  for (int i = 1; i < SAMPLES; ++i) {
    int key = rawSamples[i];
    int mvKey = mvSamples[i];
    int j = i - 1;
    while (j >= 0 && rawSamples[j] > key) {
      rawSamples[j + 1] = rawSamples[j];
      mvSamples[j + 1] = mvSamples[j];
      j--;
    }
    rawSamples[j + 1] = key;
    mvSamples[j + 1] = mvKey;
  }
  float rawMedian = (rawSamples[SAMPLES / 2 - 1] + rawSamples[SAMPLES / 2]) / 2.0f;
  float mvMedian = (mvSamples[SAMPLES / 2 - 1] + mvSamples[SAMPLES / 2]) / 2.0f;

  Serial.printf("ADC[%s GPIO%u] min=%d max=%d mean=%.1f median=%.1f std=%.2f | mV min=%d max=%d mean=%.1f median=%.1f\n",
                label, pin, rawMin, rawMax, rawMean, rawMedian, rawStd, mvMin, mvMax, mvMean, mvMedian);
}

void diagnoseOneWirePin(uint8_t pin, const char* label) {
  Serial.printf("\n--- ONEWIRE DIAGNOSTIC: %s (GPIO%u) ---\n", label, pin);

  // 1. Check idle bus voltage BEFORE internal pull-up to detect external 4.7k pull-up vs floating/short
  pinMode(pin, INPUT);
  delay(5);
  int idleNoPullup = digitalRead(pin);
  Serial.printf("IDLE_LEVEL_EXTERNAL_ONLY (INPUT): %s\n", idleNoPullup == HIGH ? "HIGH (pull-up present or driven high)" : "LOW (missing pull-up, shorted to GND, or floating low)");

  // 1b. Active RC pull-up test: drive LOW briefly, release to INPUT (no internal pull-up), measure if external pull-up pulls it HIGH within 50us / 1ms
  pinMode(pin, OUTPUT);
  digitalWrite(pin, LOW);
  delayMicroseconds(100);
  pinMode(pin, INPUT);
  delayMicroseconds(50);
  int levelAfter50us = digitalRead(pin);
  delay(2);
  int levelAfter2ms = digitalRead(pin);
  Serial.printf("EXTERNAL_PULLUP_TEST (drive LOW -> release INPUT): after_50us=%s after_2ms=%s (%s)\n",
                levelAfter50us == HIGH ? "HIGH" : "LOW",
                levelAfter2ms == HIGH ? "HIGH" : "LOW",
                (levelAfter50us == HIGH) ? "EXTERNAL PULL-UP CONFIRMED" : "NO EXTERNAL PULL-UP DETECTED (floating or shorted)");

  // 2. Check with internal pull-up enabled (~45kohm)
  pinMode(pin, INPUT_PULLUP);
  delay(5);
  int idleInternalPullup = digitalRead(pin);
  Serial.printf("IDLE_LEVEL_WITH_INTERNAL_PULLUP (INPUT_PULLUP): %s\n", idleInternalPullup == HIGH ? "HIGH" : "LOW (likely shorted to GND or held low!)");

  // 3. Prime GPIO output matrix explicitly in case OneWire direct register writes need func_out_sel_cfg initialized
  pinMode(pin, OUTPUT);
  digitalWrite(pin, HIGH);
  pinMode(pin, INPUT);
  delay(5);

  OneWire ow(pin);
  DallasTemperature sensors(&ow);
  Serial.println("STATE: BUS_INITIALIZED");

  uint8_t presence = ow.reset();
  Serial.printf("ONEWIRE_RESET_PRESENCE: %s\n", presence ? "DETECTED (1)" : "NOT_DETECTED (0)");

  uint8_t addr[8];
  uint8_t romCount = 0;
  uint8_t validRomCount = 0;
  ow.reset_search();
  while (ow.search(addr)) {
    romCount++;
    bool crcOk = (OneWire::crc8(addr, 7) == addr[7]);
    bool allZero = true;
    for (uint8_t i = 0; i < 8; ++i) {
      if (addr[i] != 0) allZero = false;
    }
    Serial.print("STATE: DEVICE_FOUND ROM=");
    printRomAddress(addr);
    Serial.printf(" FAMILY=0x%02X (%s) CRC=%s\n",
                  addr[0], familyName(addr[0]), (crcOk && !allZero) ? "VALID" : "INVALID");
    if (crcOk && !allZero) {
      validRomCount++;
      Serial.println("STATE: ADDRESS_VALID");
    }
  }

  if (romCount == 0) {
    Serial.println("STATE: DEVICE_NOT_FOUND (wiring/pull-up/power/pin mismatch fault, NOT calibration fault)");
  }

  sensors.begin();
  sensors.setWaitForConversion(true);
  uint8_t dtCount = sensors.getDeviceCount();
  uint8_t dsCount = sensors.getDS18Count();
  bool parasite = sensors.isParasitePowerMode();
  Serial.printf("DALLAS_TEMP: device_count=%u ds18_count=%u parasite_mode=%s\n",
                dtCount, dsCount, parasite ? "true" : "false");

  if (dtCount > 0) {
    DeviceAddress devAddr;
    if (sensors.getAddress(devAddr, 0)) {
      sensors.setResolution(devAddr, 12);
      uint8_t res = sensors.getResolution(devAddr);
      Serial.printf("DALLAS_TEMP: resolution=%u bits, requesting conversion...\n", res);
      sensors.requestTemperatures();
      delay(750);
      float tempC = sensors.getTempC(devAddr);
      if (tempC == DEVICE_DISCONNECTED_C) {
        Serial.println("STATE: TEMPERATURE_READ_FAILED (-127.00 C DEVICE_DISCONNECTED_C)");
      } else if (!isfinite(tempC) || tempC < -55.0f || tempC > 125.0f) {
        Serial.printf("STATE: TEMPERATURE_READ_FAILED (out of range: %.2f C)\n", tempC);
      } else {
        Serial.printf("STATE: TEMPERATURE_READ_SUCCESS temp_c=%.2f%s\n",
                      tempC, (fabsf(tempC - 85.0f) < 0.01f) ? " [NOTE: 85.00 C power-on reset sentinel]" : "");
      }
    } else {
      Serial.println("STATE: TEMPERATURE_READ_FAILED (getAddress failed)");
    }
  }
}
}  // namespace

void setup() {
  Serial.begin(SERIAL_BAUD);
  delay(1000);
  Serial.println("\n========================================");
  Serial.println("CTE 2.0 STANDALONE HARDWARE DIAGNOSTIC");
  Serial.printf("Chip: %s rev %u | SDK: %s | CPU: %lu MHz\n",
                ESP.getChipModel(), ESP.getChipRevision(), ESP.getSdkVersion(),
                static_cast<unsigned long>(ESP.getCpuFreqMHz()));
  Serial.println("========================================");

  analogReadResolution(12);
  analogSetPinAttenuation(PH_PIN, ADC_11db);
  analogSetPinAttenuation(EC_PIN, ADC_11db);
  pinMode(PH_PIN, INPUT);
  pinMode(EC_PIN, INPUT);
}

void loop() {
  static uint32_t cycle = 0;
  Serial.printf("\n[DIAG CYCLE %lu | uptime_ms=%lu]\n", static_cast<unsigned long>(++cycle), static_cast<unsigned long>(millis()));
  diagnoseOneWirePin(PRIMARY_TEMP_PIN, "PRIMARY_TEMP_PIN");
  diagnoseOneWirePin(ALTERNATE_TEMP_PIN, "ALTERNATE_TEST_PIN");
  Serial.println("\n--- ADC CHANNELS ---");
  inspectAdcChannel("pH", PH_PIN);
  inspectAdcChannel("EC", EC_PIN);
  delay(3000);
}
