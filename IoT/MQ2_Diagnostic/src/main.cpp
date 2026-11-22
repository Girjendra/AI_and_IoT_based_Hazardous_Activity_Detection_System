#include <Arduino.h>

namespace {
constexpr uint8_t MQ2_ADC_PIN = 34;
constexpr uint8_t ADC_SAMPLE_COUNT = 10;
constexpr uint16_t CHANGE_THRESHOLD_COUNTS = 3;
constexpr uint32_t READ_INTERVAL_MS = 1000;
constexpr float AO_TO_GPIO_VOLTAGE_RATIO = 1.6f;

struct Reading {
    uint32_t rawAverage;
    uint16_t rawMinimum;
    uint16_t rawMaximum;
    uint32_t gpioMillivolts;
};

bool hasPreviousReading = false;
uint32_t previousRawAverage = 0;

Reading sampleMq2() {
    uint32_t rawSum = 0;
    uint32_t millivoltSum = 0;
    uint16_t rawMinimum = 4095;
    uint16_t rawMaximum = 0;

    for (uint8_t sample = 0; sample < ADC_SAMPLE_COUNT; ++sample) {
        const uint16_t raw = static_cast<uint16_t>(analogRead(MQ2_ADC_PIN));
        const uint16_t millivolts = static_cast<uint16_t>(analogReadMilliVolts(MQ2_ADC_PIN));

        rawSum += raw;
        millivoltSum += millivolts;
        if (raw < rawMinimum) {
            rawMinimum = raw;
        }
        if (raw > rawMaximum) {
            rawMaximum = raw;
        }
        delay(2);
    }

    return {
        (rawSum + ADC_SAMPLE_COUNT / 2) / ADC_SAMPLE_COUNT,
        rawMinimum,
        rawMaximum,
        (millivoltSum + ADC_SAMPLE_COUNT / 2) / ADC_SAMPLE_COUNT
    };
}
}

void setup() {
    Serial.begin(115200);
    delay(100);

    analogReadResolution(12);
    analogSetPinAttenuation(MQ2_ADC_PIN, ADC_11db);

    Serial.println();
    Serial.println("MQ-2 Diagnostic");
    Serial.println("GPIO: 34 (ADC1 input)");
    Serial.println("ADC: 12-bit, 10 samples per reading, 11 dB attenuation");
    Serial.println("GPIO voltage uses analogReadMilliVolts(); AO voltage is an estimate.");
    Serial.println("Estimated AO voltage = GPIO34 voltage x 1.6 (12k/20k divider).");
    Serial.println("No gas concentration or ppm is calculated.");

    // This 60-second observation period is not full MQ-2 preheating or calibration.
    Serial.println("Initial observation period: 60 seconds; not full preheating or calibration.");
    for (uint8_t secondsRemaining = 60; secondsRemaining > 0; secondsRemaining -= 10) {
        Serial.printf("Stabilizing: %u seconds remaining\n",
                      static_cast<unsigned int>(secondsRemaining));
        delay(10000);
    }
    Serial.println("Initial observation period complete; starting readings.");
}

void loop() {
    const Reading reading = sampleMq2();
    const uint16_t rawRange = reading.rawMaximum - reading.rawMinimum;
    const uint32_t estimatedAoMillivolts = static_cast<uint32_t>(
        reading.gpioMillivolts * AO_TO_GPIO_VOLTAGE_RATIO + 0.5f);

    const char* readingStatus = "BASELINE (no previous reading)";
    if (hasPreviousReading) {
        const uint32_t difference = reading.rawAverage > previousRawAverage
                                        ? reading.rawAverage - previousRawAverage
                                        : previousRawAverage - reading.rawAverage;
        readingStatus = difference >= CHANGE_THRESHOLD_COUNTS ? "CHANGING" : "STABLE";
    }

    Serial.println();
    Serial.printf("MQ-2 Diagnostic\n");
    Serial.printf("GPIO: %u\n", static_cast<unsigned int>(MQ2_ADC_PIN));
    Serial.printf("ADC Raw Average: %lu\n", static_cast<unsigned long>(reading.rawAverage));
    Serial.printf("ADC Raw Min: %u\n", static_cast<unsigned int>(reading.rawMinimum));
    Serial.printf("ADC Raw Max: %u\n", static_cast<unsigned int>(reading.rawMaximum));
    Serial.printf("ADC Range: %u\n", static_cast<unsigned int>(rawRange));
    Serial.printf("GPIO Voltage: %lu mV (ADC estimate)\n",
                  static_cast<unsigned long>(reading.gpioMillivolts));
    Serial.printf("Estimated MQ-2 AO Voltage: %lu mV (x1.6 divider estimate)\n",
                  static_cast<unsigned long>(estimatedAoMillivolts));
    Serial.printf("Reading Status: %s (change threshold: %u ADC counts)\n",
                  readingStatus,
                  static_cast<unsigned int>(CHANGE_THRESHOLD_COUNTS));

    previousRawAverage = reading.rawAverage;
    hasPreviousReading = true;
    delay(READ_INTERVAL_MS);
}
