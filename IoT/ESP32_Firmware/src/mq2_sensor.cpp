#include "mq2_sensor.h"

#include "firmware_config.h"

namespace {
constexpr uint8_t MQ2_SAMPLE_COUNT = 10;
// Diagnostic heuristic only; the value is not a sensor fault threshold.
constexpr uint16_t MQ2_LARGE_VARIATION_THRESHOLD_RAW = 250;
}

void Mq2Sensor::begin() {
    pinMode(FirmwareConfig::MQ2_AO_PIN, INPUT);
    analogReadResolution(FirmwareConfig::ADC_RESOLUTION_BITS);
    analogSetPinAttenuation(FirmwareConfig::MQ2_AO_PIN, ADC_11db);
    startedAtMs_ = millis();
}

Mq2Reading Mq2Sensor::read() const {
    Mq2Reading reading;
    uint16_t minimumAdc = 4095;
    uint16_t maximumAdc = 0;
    uint32_t sumAdc = 0;

    for (uint8_t sampleIndex = 0; sampleIndex < MQ2_SAMPLE_COUNT; ++sampleIndex) {
        const uint16_t sample =
            static_cast<uint16_t>(analogRead(FirmwareConfig::MQ2_AO_PIN));
        minimumAdc = min(minimumAdc, sample);
        maximumAdc = max(maximumAdc, sample);
        sumAdc += sample;
    }

    reading.minimumAdc = minimumAdc;
    reading.maximumAdc = maximumAdc;
    reading.averageAdc = static_cast<uint16_t>(sumAdc / MQ2_SAMPLE_COUNT);
    reading.rawAdc = reading.averageAdc;
    reading.adcRange = reading.maximumAdc - reading.minimumAdc;
    reading.largeVariation =
        reading.adcRange >= MQ2_LARGE_VARIATION_THRESHOLD_RAW;

    // analogRead() is non-calibrated. This converts the raw code using the
    // average sample and configured nominal reference only; it is not a
    // precision voltage read.
    reading.adcPinVoltage =
        (static_cast<float>(reading.averageAdc) /
         static_cast<float>((1UL << FirmwareConfig::ADC_RESOLUTION_BITS) - 1UL)) *
        FirmwareConfig::ADC_REFERENCE_VOLTAGE;

    const float dividerTotal = FirmwareConfig::MQ2_UPPER_RESISTANCE_OHMS +
                               FirmwareConfig::MQ2_LOWER_RESISTANCE_OHMS;
    // This is separate from the ADC-pin estimate and reverses the configured
    // divider ratio to estimate the MQ-2 AO voltage. It is not calibrated.
    reading.estimatedSensorAoVoltage =
        reading.adcPinVoltage * dividerTotal /
        FirmwareConfig::MQ2_LOWER_RESISTANCE_OHMS;
    reading.warmupComplete = isWarmupComplete();
    return reading;
}

bool Mq2Sensor::isWarmupComplete() const {
    // This timer is only a software indication and does not establish MQ-2
    // conditioning, calibration, physical connection, or sensor health.
    return millis() - startedAtMs_ >= FirmwareConfig::MQ2_WARMUP_MS;
}

unsigned long Mq2Sensor::warmupRemainingMs() const {
    if (isWarmupComplete()) {
        return 0;
    }
    return FirmwareConfig::MQ2_WARMUP_MS - (millis() - startedAtMs_);
}
