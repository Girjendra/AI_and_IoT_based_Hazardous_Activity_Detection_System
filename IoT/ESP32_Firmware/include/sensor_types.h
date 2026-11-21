#pragma once

#include <Arduino.h>

struct Mq2Reading {
    uint16_t rawAdc = 0;
    // Both voltage fields are estimates, not calibrated measurements.
    float adcPinVoltage = 0.0F;
    float estimatedSensorAoVoltage = 0.0F;
    // Software timer state only; not proof of sensor readiness.
    bool warmupComplete = false;
};

struct Dht22Reading {
    float temperatureC = NAN;
    float humidityPercent = NAN;
    bool valid = false;
    String status = "not-read";
};

struct FlameReading {
    uint8_t rawDigital = HIGH;
    bool detected = false;
};
