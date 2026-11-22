#include <Arduino.h>

namespace {
constexpr uint8_t BUZZER_PIN = 26;
constexpr unsigned long BUZZER_ON_MS = 1000UL;
constexpr unsigned long BUZZER_OFF_MS = 2000UL;
}

void setup() {
    Serial.begin(115200);

    // Set the output latch HIGH before enabling output to keep this active-low buzzer off.
    digitalWrite(BUZZER_PIN, HIGH);
    pinMode(BUZZER_PIN, OUTPUT);

    delay(100);
    Serial.println();
    Serial.println("ESP32 Active-Low Buzzer Diagnostic");
    Serial.println("GPIO26: LOW = buzzer ON; HIGH = buzzer OFF");
    Serial.println("Starting 1-second ON / 2-second OFF test.");
}

void loop() {
    digitalWrite(BUZZER_PIN, LOW);
    Serial.println("Buzzer ON (GPIO26 LOW)");
    delay(BUZZER_ON_MS);

    digitalWrite(BUZZER_PIN, HIGH);
    Serial.println("Buzzer OFF (GPIO26 HIGH)");
    delay(BUZZER_OFF_MS);
}
