#pragma once

#include <Arduino.h>

namespace FirmwareConfig {

// Hardware pins. GPIO34 is input-only and is used only for MQ-2 AO.
constexpr uint8_t MQ2_AO_PIN = 34;
constexpr uint8_t DHT22_DATA_PIN = 4;
constexpr uint8_t FLAME_SENSOR_DO_PIN = 27;
constexpr uint8_t BUZZER_PIN = 26;
constexpr uint8_t RED_LED_PIN = 25;
constexpr uint8_t YELLOW_LED_PIN = 32;
constexpr uint8_t GREEN_LED_PIN = 33;

// ADC and voltage-divider configuration.
// ADC_REFERENCE_VOLTAGE is a nominal reference used for an estimate. It is
// not a calibrated or precision measurement of the GPIO voltage.
constexpr uint8_t ADC_RESOLUTION_BITS = 12;
constexpr float ADC_REFERENCE_VOLTAGE = 3.3F;
constexpr float MQ2_UPPER_RESISTANCE_OHMS = 12000.0F;
constexpr float MQ2_LOWER_RESISTANCE_OHMS = 20000.0F;

// These values are configuration assumptions, not physical verification.
constexpr bool FLAME_ACTIVE_LOW = true;
constexpr bool BUZZER_ACTIVE_LOW = true;

// Software indication only. This does not prove MQ-2 conditioning,
// calibration, physical connection, or sensor readiness.
constexpr unsigned long MQ2_WARMUP_MS = 60000UL;
constexpr unsigned long DHT22_READ_INTERVAL_MS = 2000UL;
constexpr unsigned long DIAGNOSTIC_INTERVAL_MS = 2000UL;

}  // namespace FirmwareConfig
