#include <Arduino.h>
#include <math.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include "include/config.h"

OneWire oneWire(TEMP_PIN);
DallasTemperature temperatureBus(&oneWire);
uint32_t seqNo = 0;
uint32_t lastSample = 0;
uint32_t sampleIntervalMs = SAMPLE_INTERVAL_MS;
char commandBuffer[192];
size_t commandLength = 0;

DeviceAddress cachedTempAddress{};
bool hasCachedTempAddress = false;
bool tempFirstReadPending = false;
uint8_t cachedTempCount = 0;
bool cachedTempCrcValid = false;
bool cachedTempFamilyValid = false;
uint8_t cachedTempFamilyCode = 0;
bool cachedBusIdleHigh = false;
bool cachedParasiteMode = false;

struct AnalogReading {
  int raw;
  int rawMin;
  int rawMax;
  float rawMedian;
  float rawStddev;
  int millivolts;
  float millivoltsMedian;
  float volts;
  float value;
  bool acquisitionOk;
  bool valid;
  bool calibrated;
  const char* signalState;
  const char* errorCode;
};

void sortInts(int* arr, int count) {
  for (int i = 1; i < count; ++i) {
    const int key = arr[i];
    int j = i - 1;
    while (j >= 0 && arr[j] > key) {
      arr[j + 1] = arr[j];
      j--;
    }
    arr[j + 1] = key;
  }
}

AnalogReading readAnalog(uint8_t pin, bool calibrated, float slope, float intercept) {
  int rawSamples[ADC_SAMPLE_COUNT];
  int mvSamples[ADC_SAMPLE_COUNT];
  uint32_t rawSum = 0;
  uint32_t mvSum = 0;
  int rawMin = ADC_MAX_COUNTS;
  int rawMax = 0;

  for (int i = 0; i < ADC_SAMPLE_COUNT; ++i) {
    const int r = analogRead(pin);
    const int mv = analogReadMilliVolts(pin);
    rawSamples[i] = r;
    mvSamples[i] = mv;
    rawSum += static_cast<uint32_t>(r);
    mvSum += static_cast<uint32_t>(mv);
    if (r < rawMin) rawMin = r;
    if (r > rawMax) rawMax = r;
    delay(2);
  }

  const float rawMean = static_cast<float>(rawSum) / ADC_SAMPLE_COUNT;
  const int raw = static_cast<int>(lroundf(rawMean));
  const int millivolts = static_cast<int>(mvSum / ADC_SAMPLE_COUNT);
  const float volts = static_cast<float>(millivolts) / 1000.0f;

  float varSum = 0.0f;
  for (int i = 0; i < ADC_SAMPLE_COUNT; ++i) {
    const float diff = static_cast<float>(rawSamples[i]) - rawMean;
    varSum += diff * diff;
  }
  const float rawStddev = sqrtf(varSum / ADC_SAMPLE_COUNT);

  sortInts(rawSamples, ADC_SAMPLE_COUNT);
  sortInts(mvSamples, ADC_SAMPLE_COUNT);
  const float rawMedian = (ADC_SAMPLE_COUNT % 2 == 0)
      ? (rawSamples[ADC_SAMPLE_COUNT / 2 - 1] + rawSamples[ADC_SAMPLE_COUNT / 2]) / 2.0f
      : static_cast<float>(rawSamples[ADC_SAMPLE_COUNT / 2]);
  const float mvMedian = (ADC_SAMPLE_COUNT % 2 == 0)
      ? (mvSamples[ADC_SAMPLE_COUNT / 2 - 1] + mvSamples[ADC_SAMPLE_COUNT / 2]) / 2.0f
      : static_cast<float>(mvSamples[ADC_SAMPLE_COUNT / 2]);

  const bool acquisitionOk = raw >= 0 && raw <= ADC_MAX_COUNTS && volts >= ANALOG_MIN_V && volts <= ANALOG_MAX_V;
  const char* signalState = "SIGNAL_AVAILABLE";
  const char* errorCode = nullptr;
  bool valid = false;

  if (raw == 0) {
    signalState = "SIGNAL_AT_ZERO";
    errorCode = "adc_at_zero";
  } else if (raw >= ADC_MAX_COUNTS) {
    signalState = "SIGNAL_AT_FULL_SCALE";
    errorCode = "adc_at_full_scale";
  } else if (volts < ANALOG_MIN_V || volts > ANALOG_MAX_V) {
    signalState = "SIGNAL_OUT_OF_RANGE";
    errorCode = "voltage_out_of_range";
  } else if (rawStddev > ADC_UNSTABLE_STDDEV_COUNTS) {
    signalState = "SIGNAL_REQUIRES_INSPECTION";
    errorCode = "signal_requires_inspection";
  } else if (raw <= ADC_LOW_INSPECT_COUNTS) {
    signalState = "SIGNAL_REQUIRES_INSPECTION";
    errorCode = "signal_requires_inspection";
  } else {
    valid = true;
  }

  const float value = (valid && calibrated) ? (slope * volts + intercept) : NAN;
  return {
      raw, rawMin, rawMax, rawMedian, rawStddev,
      millivolts, mvMedian, volts, value,
      acquisitionOk, valid, calibrated, signalState, errorCode
  };
}

String addressText(const DeviceAddress address) {
  char text[17];
  for (uint8_t i = 0; i < 8; ++i) snprintf(text + (i * 2), 3, "%02X", address[i]);
  text[16] = '\0';
  return String(text);
}

void primeOneWirePin(uint8_t pin) {
  // Ensure GPIO output matrix is bound before OneWire direct register toggles,
  // then check idle bus state without enabling internal pull-up.
  pinMode(pin, OUTPUT);
  digitalWrite(pin, HIGH);
  pinMode(pin, INPUT);
  delayMicroseconds(100);
  cachedBusIdleHigh = (digitalRead(pin) == HIGH);
}

void scanTemperatureBus() {
  primeOneWirePin(TEMP_PIN);
  temperatureBus.begin();
  temperatureBus.setWaitForConversion(true);
  cachedTempCount = temperatureBus.getDeviceCount();
  cachedParasiteMode = temperatureBus.isParasitePowerMode();

  DeviceAddress addr{};
  if (cachedTempCount > 0 && temperatureBus.getAddress(addr, 0)) {
    const bool addrChanged = !hasCachedTempAddress || memcmp(addr, cachedTempAddress, sizeof(DeviceAddress)) != 0;
    memcpy(cachedTempAddress, addr, sizeof(DeviceAddress));
    hasCachedTempAddress = true;
    cachedTempFamilyCode = addr[0];
    cachedTempCrcValid = temperatureBus.validAddress(cachedTempAddress);
    cachedTempFamilyValid = temperatureBus.validFamily(cachedTempAddress);
    if (cachedTempCrcValid && cachedTempFamilyValid) {
      temperatureBus.setResolution(cachedTempAddress, DS18B20_RESOLUTION_BITS);
      if (addrChanged) {
        tempFirstReadPending = true;
      }
    }
  } else {
    hasCachedTempAddress = false;
    cachedTempCrcValid = false;
    cachedTempFamilyValid = false;
    cachedTempFamilyCode = 0;
    tempFirstReadPending = false;
  }
}

void emitAnalogJson(const char* name, const AnalogReading& reading) {
  Serial.print('"'); Serial.print(name); Serial.print(F("\":{\"raw_adc\":"));
  Serial.print(reading.raw);
  Serial.print(F(",\"voltage_v\":")); Serial.print(reading.volts, 4);
  Serial.print(F(",\"acquisition_ok\":")); Serial.print(reading.acquisitionOk ? F("true") : F("false"));
  Serial.print(F(",\"value\":"));
  if (reading.valid && reading.calibrated && isfinite(reading.value)) Serial.print(reading.value, 4);
  else Serial.print(F("null"));
  Serial.print(F(",\"valid\":")); Serial.print(reading.valid ? F("true") : F("false"));
  Serial.print(F(",\"calibrated\":")); Serial.print(reading.calibrated ? F("true") : F("false"));
  Serial.print(F(",\"calibration_status\":\"")); Serial.print(reading.calibrated ? F("verified") : F("missing"));
  Serial.print(F("\",\"signal_state\":\"")); Serial.print(reading.signalState);
  Serial.print(F("\",\"error\":"));
  if (reading.errorCode != nullptr) { Serial.print('"'); Serial.print(reading.errorCode); Serial.print('"'); }
  else Serial.print(F("null"));
  Serial.print('}');
}

void emitAnalogDiagJson(const char* name, const AnalogReading& reading) {
  Serial.print('"'); Serial.print(name); Serial.print(F("\":{\"raw_adc\":"));
  Serial.print(reading.raw);
  Serial.print(F(",\"raw_min\":")); Serial.print(reading.rawMin);
  Serial.print(F(",\"raw_max\":")); Serial.print(reading.rawMax);
  Serial.print(F(",\"raw_median\":")); Serial.print(reading.rawMedian, 1);
  Serial.print(F(",\"raw_stddev\":")); Serial.print(reading.rawStddev, 2);
  Serial.print(F(",\"millivolts\":")); Serial.print(reading.millivolts);
  Serial.print(F(",\"millivolts_median\":")); Serial.print(reading.millivoltsMedian, 1);
  Serial.print('}');
}

void emitMeasurement() {
  const AnalogReading ph = readAnalog(PH_PIN, PH_CALIBRATED, PH_SLOPE, PH_INTERCEPT);
  const AnalogReading ec = readAnalog(EC_PIN, EC_CALIBRATED, EC_SLOPE, EC_INTERCEPT);

  if (cachedTempCount == 0 || !hasCachedTempAddress) {
    scanTemperatureBus();
  }

  float tempC = DEVICE_DISCONNECTED_C;
  bool connectedNow = false;

  if (hasCachedTempAddress && cachedTempCrcValid && cachedTempFamilyValid) {
    const uint32_t convStart = millis();
    temperatureBus.requestTemperaturesByAddress(cachedTempAddress);
    const uint32_t elapsed = millis() - convStart;
    if (elapsed < DS18B20_CONVERSION_WAIT_MS) {
      delay(DS18B20_CONVERSION_WAIT_MS - elapsed);
    }
    connectedNow = temperatureBus.isConnected(cachedTempAddress);
    tempC = connectedNow ? temperatureBus.getTempC(cachedTempAddress) : DEVICE_DISCONNECTED_C;

    // Guard against the DS18B20 power-on reset sentinel (85.0 C) on the very first read after discovery.
    if (tempFirstReadPending && connectedNow && fabsf(tempC - 85.0f) < 0.01f) {
      temperatureBus.requestTemperaturesByAddress(cachedTempAddress);
      delay(DS18B20_CONVERSION_WAIT_MS);
      tempC = temperatureBus.getTempC(cachedTempAddress);
    }
    tempFirstReadPending = false;

    // If the sensor disconnected mid-run, rescan immediately so state reflects absence accurately.
    if (!connectedNow || tempC == DEVICE_DISCONNECTED_C) {
      scanTemperatureBus();
      if (hasCachedTempAddress && cachedTempCrcValid && cachedTempFamilyValid) {
        temperatureBus.requestTemperaturesByAddress(cachedTempAddress);
        delay(DS18B20_CONVERSION_WAIT_MS);
        connectedNow = temperatureBus.isConnected(cachedTempAddress);
        tempC = connectedNow ? temperatureBus.getTempC(cachedTempAddress) : DEVICE_DISCONNECTED_C;
      }
    }
  }

  const bool tempValid = cachedTempCount > 0 && hasCachedTempAddress && cachedTempCrcValid &&
                         cachedTempFamilyValid && connectedNow &&
                         tempC != DEVICE_DISCONNECTED_C && isfinite(tempC) &&
                         tempC >= -55.0f && tempC <= 125.0f;

  const char* tempReadResult =
      cachedTempCount == 0 ? "no_device" :
      !hasCachedTempAddress ? "address_read_failed" :
      !cachedTempCrcValid ? "crc_failed" :
      !cachedTempFamilyValid ? "unsupported_family" :
      (!connectedNow || tempC == DEVICE_DISCONNECTED_C) ? "disconnected" :
      (!isfinite(tempC) || tempC < -55.0f || tempC > 125.0f) ? "out_of_range" : "ok";

  const char* tempError =
      tempValid ? nullptr :
      (cachedTempCount == 0 ? "ds18b20_not_detected" : tempReadResult);

  // JSON only on the telemetry channel; use null for unknown/unconfigured conversions.
  Serial.print(F("{\"type\":\"measurement\",\"schema_version\":1,\"seq\":")); Serial.print(seqNo++);
  Serial.print(F(",\"uptime_ms\":")); Serial.print(millis());
  Serial.print(F(",\"firmware_version\":\"")); Serial.print(FIRMWARE_VERSION); Serial.print(F("\","));
  emitAnalogJson("ph", ph);
  Serial.print(',');
  emitAnalogJson("ec", ec);
  Serial.print(F(",\"temperature_c\":")); if (tempValid) Serial.print(tempC, 2); else Serial.print(F("null"));
  Serial.print(F(",\"temperature_valid\":")); Serial.print(tempValid ? F("true") : F("false"));
  Serial.print(F(",\"errors\":{\"ph\":"));
  if (ph.errorCode == nullptr) Serial.print(F("null")); else { Serial.print('"'); Serial.print(ph.errorCode); Serial.print('"'); }
  Serial.print(F(",\"ec\":"));
  if (ec.errorCode == nullptr) Serial.print(F("null")); else { Serial.print('"'); Serial.print(ec.errorCode); Serial.print('"'); }
  Serial.print(F(",\"temperature\":"));
  if (tempError == nullptr) Serial.print(F("null")); else { Serial.print('"'); Serial.print(tempError); Serial.print('"'); }
  Serial.print(F("},\"diagnostics\":{\"gpio\":{\"ph\":")); Serial.print(PH_PIN);
  Serial.print(F(",\"ec\":")); Serial.print(EC_PIN);
  Serial.print(F(",\"temperature\":")); Serial.print(TEMP_PIN);
  Serial.print(F(",\"pump\":")); Serial.print(PUMP_PIN);
  Serial.print(F(",\"pump_enabled\":")); Serial.print(PUMP_ENABLED ? F("true") : F("false"));
  Serial.print(F("},\"adc_resolution_bits\":12,"));
  emitAnalogDiagJson("ph", ph);
  Serial.print(',');
  emitAnalogDiagJson("ec", ec);
  Serial.print(F(",\"ds18b20\":{\"device_count\":")); Serial.print(cachedTempCount);
  Serial.print(F(",\"address\":"));
  if (hasCachedTempAddress) { Serial.print('"'); Serial.print(addressText(cachedTempAddress)); Serial.print('"'); }
  else Serial.print(F("null"));
  Serial.print(F(",\"crc_valid\":")); Serial.print(cachedTempCrcValid ? F("true") : F("false"));
  Serial.print(F(",\"family_code\":"));
  if (hasCachedTempAddress) {
    char fam[5];
    snprintf(fam, sizeof(fam), "0x%02X", cachedTempFamilyCode);
    Serial.print('"'); Serial.print(fam); Serial.print('"');
  } else {
    Serial.print(F("null"));
  }
  Serial.print(F(",\"bus_idle_high\":")); Serial.print(cachedBusIdleHigh ? F("true") : F("false"));
  Serial.print(F(",\"parasite_mode\":")); Serial.print(cachedParasiteMode ? F("true") : F("false"));
  Serial.print(F(",\"read_result\":\"")); Serial.print(tempReadResult); Serial.print(F("\",\"temperature_c\":"));
  if (tempValid) Serial.print(tempC, 2); else Serial.print(F("null"));
  Serial.print(F("}}"));
  Serial.println(F("}"));
}

void processCommand(const char* line) {
  if (strstr(line, "\"type\":\"command\"") == nullptr ||
      strstr(line, "\"schema_version\":1") == nullptr) return;

  if (strstr(line, "\"command\":\"rescan_onewire\"") != nullptr) {
    scanTemperatureBus();
    Serial.print(F("{\"type\":\"ack\",\"schema_version\":1,\"command\":\"rescan_onewire\",\"accepted\":true,\"device_count\":"));
    Serial.print(cachedTempCount);
    Serial.println('}');
    return;
  }

  if (strstr(line, "\"command\":\"set_sampling_interval\"") == nullptr) return;
  const char* field = strstr(line, "\"interval_ms\"");
  if (field == nullptr) { Serial.println(F("{\"type\":\"ack\",\"schema_version\":1,\"accepted\":false,\"error\":\"missing_interval\"}")); return; }
  const char* colon = strchr(field, ':');
  if (colon == nullptr) return;
  char* end = nullptr;
  const unsigned long requested = strtoul(colon + 1, &end, 10);
  const bool valid = end != colon + 1 && requested >= 250 && requested <= 60000;
  if (valid) sampleIntervalMs = static_cast<uint32_t>(requested);
  Serial.print(F("{\"type\":\"ack\",\"schema_version\":1,\"command\":\"set_sampling_interval\",\"accepted\":"));
  Serial.print(valid ? F("true") : F("false"));
  Serial.print(F(",\"interval_ms\":")); Serial.print(sampleIntervalMs); Serial.println('}');
}

void readCommands() {
  while (Serial.available() > 0) {
    const char c = static_cast<char>(Serial.read());
    if (c == '\n') {
      commandBuffer[commandLength] = '\0';
      if (commandLength > 0) processCommand(commandBuffer);
      commandLength = 0;
    } else if (c != '\r') {
      if (commandLength + 1 < sizeof(commandBuffer)) commandBuffer[commandLength++] = c;
      else commandLength = 0;  // overlong input is discarded
    }
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD);
  analogReadResolution(12);
  analogSetPinAttenuation(PH_PIN, ADC_11db);
  analogSetPinAttenuation(EC_PIN, ADC_11db);
  pinMode(PH_PIN, INPUT);
  pinMode(EC_PIN, INPUT);
  scanTemperatureBus();
}

void loop() {
  readCommands();
  const uint32_t now = millis();
  if (static_cast<uint32_t>(now - lastSample) >= sampleIntervalMs) {
    lastSample = now;
    emitMeasurement();
  }
}
