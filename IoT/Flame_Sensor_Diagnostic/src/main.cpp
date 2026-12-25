#include <Arduino.h>

namespace {
constexpr uint8_t FLAME_SENSOR_DO_PIN = 27;

// Change this to false if your module's DO output is active-high.
constexpr bool FLAME_ACTIVE_LOW = true;
}

void setup() {
    Serial.begin(115200);
    delay(100);

    pinMode(FLAME_SENSOR_DO_PIN, INPUT);

    Serial.println();
    Serial.println("Flame Sensor Diagnostic");
    Serial.printf("GPIO pin: %u (digital DO input)\n",
                  static_cast<unsigned int>(FLAME_SENSOR_DO_PIN));
    Serial.printf("Configured polarity: %s\n",
                  FLAME_ACTIVE_LOW ? "active-low" : "active-high");
}

void loop() {
    const int rawReading = digitalRead(FLAME_SENSOR_DO_PIN);
    const bool flameDetected = FLAME_ACTIVE_LOW
                                   ? rawReading == LOW
                                   : rawReading == HIGH;

    Serial.printf("GPIO %u | Raw: %s | Status: %s\n",
                  static_cast<unsigned int>(FLAME_SENSOR_DO_PIN),
                  rawReading == HIGH ? "HIGH" : "LOW",
                  flameDetected ? "FLAME DETECTED" : "NO FLAME DETECTED");

    delay(500);
}
