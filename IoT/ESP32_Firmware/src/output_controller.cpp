#include "output_controller.h"

#include "firmware_config.h"

void OutputController::begin() {
    // Preload safe output levels before switching pins to OUTPUT.
    digitalWrite(FirmwareConfig::RED_LED_PIN, LOW);
    digitalWrite(FirmwareConfig::YELLOW_LED_PIN, LOW);
    digitalWrite(FirmwareConfig::GREEN_LED_PIN, LOW);
    digitalWrite(
        FirmwareConfig::BUZZER_PIN,
        FirmwareConfig::BUZZER_ACTIVE_LOW ? HIGH : LOW
    );
    pinMode(FirmwareConfig::RED_LED_PIN, OUTPUT);
    pinMode(FirmwareConfig::YELLOW_LED_PIN, OUTPUT);
    pinMode(FirmwareConfig::GREEN_LED_PIN, OUTPUT);
    pinMode(FirmwareConfig::BUZZER_PIN, OUTPUT);
    allOff();
}

void OutputController::setRedLed(bool on) {
    setLed(FirmwareConfig::RED_LED_PIN, on);
}

void OutputController::setYellowLed(bool on) {
    setLed(FirmwareConfig::YELLOW_LED_PIN, on);
}

void OutputController::setGreenLed(bool on) {
    setLed(FirmwareConfig::GREEN_LED_PIN, on);
}

void OutputController::setBuzzer(bool on) {
    const uint8_t activeLevel = FirmwareConfig::BUZZER_ACTIVE_LOW ? LOW : HIGH;
    const uint8_t inactiveLevel = FirmwareConfig::BUZZER_ACTIVE_LOW ? HIGH : LOW;
    digitalWrite(FirmwareConfig::BUZZER_PIN, on ? activeLevel : inactiveLevel);
}

void OutputController::allOff() {
    setRedLed(false);
    setYellowLed(false);
    setGreenLed(false);
    setBuzzer(false);
}

void OutputController::setLed(uint8_t pin, bool on) {
    digitalWrite(pin, on ? HIGH : LOW);
}
