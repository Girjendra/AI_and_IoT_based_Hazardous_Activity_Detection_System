#include "flame_sensor.h"

#include "firmware_config.h"

void FlameSensor::begin() {
    pinMode(FirmwareConfig::FLAME_SENSOR_DO_PIN, INPUT);
}

FlameReading FlameSensor::read() const {
    // The GPIO state is meaningful only when a compatible, powered module is
    // connected. It does not establish wiring, module health, or reliable
    // flame detection.
    FlameReading reading;
    reading.rawDigital = static_cast<uint8_t>(digitalRead(FirmwareConfig::FLAME_SENSOR_DO_PIN));
    reading.detected = FirmwareConfig::FLAME_ACTIVE_LOW
                           ? reading.rawDigital == LOW
                           : reading.rawDigital == HIGH;
    return reading;
}
