#include <Arduino.h>

namespace {
constexpr uint8_t RED_LED_PIN = 25;
constexpr uint8_t YELLOW_LED_PIN = 32;
constexpr uint8_t GREEN_LED_PIN = 33;
constexpr unsigned long LED_STEP_MS = 2000UL;

void testLed(uint8_t pin, const char* color) {
    Serial.printf("%s LED ON\n", color);
    digitalWrite(pin, HIGH);
    delay(LED_STEP_MS);

    digitalWrite(pin, LOW);
    Serial.printf("%s LED OFF\n", color);
}
}

void setup() {
    Serial.begin(115200);

    pinMode(RED_LED_PIN, OUTPUT);
    pinMode(YELLOW_LED_PIN, OUTPUT);
    pinMode(GREEN_LED_PIN, OUTPUT);

    // This diagnostic assumes the LEDs are wired active-high.
    digitalWrite(RED_LED_PIN, LOW);
    digitalWrite(YELLOW_LED_PIN, LOW);
    digitalWrite(GREEN_LED_PIN, LOW);

    delay(100);
    Serial.println();
    Serial.println("ESP32 LED Output Diagnostic");
    Serial.println("Testing red GPIO25, yellow GPIO32, and green GPIO33.");
    Serial.println("No sensors or buzzer are used.");
}

void loop() {
    testLed(RED_LED_PIN, "Red");
    testLed(YELLOW_LED_PIN, "Yellow");
    testLed(GREEN_LED_PIN, "Green");

    Serial.println("All LEDs ON");
    digitalWrite(RED_LED_PIN, HIGH);
    digitalWrite(YELLOW_LED_PIN, HIGH);
    digitalWrite(GREEN_LED_PIN, HIGH);
    delay(LED_STEP_MS);

    Serial.println("All LEDs OFF");
    digitalWrite(RED_LED_PIN, LOW);
    digitalWrite(YELLOW_LED_PIN, LOW);
    digitalWrite(GREEN_LED_PIN, LOW);
    delay(LED_STEP_MS);
}
