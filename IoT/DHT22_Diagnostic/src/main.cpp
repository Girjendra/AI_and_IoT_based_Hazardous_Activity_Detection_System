#include <Arduino.h>
#include <DHTesp.h>
#include <math.h>

namespace {
constexpr unsigned long READING_INTERVAL_MS = 2000UL;
DHTesp dht22;
}

void setup() {
    Serial.begin(115200);
    delay(100);

    Serial.println();
    Serial.println("ESP32 DHT22 temperature and humidity diagnostic (DATA: GPIO18)");

    dht22.setup(18, DHTesp::DHT22);
    Serial.println("Waiting 2 seconds for DHT22 sensor stabilization...");
    delay(READING_INTERVAL_MS);
    Serial.println("Starting DHT22 readings every 2 seconds.");
}

void loop() {
    const TempAndHumidity reading = dht22.getTempAndHumidity();
    const DHTesp::DHT_ERROR_t status = dht22.getStatus();

    if (status == DHTesp::ERROR_NONE &&
        isfinite(reading.temperature) && isfinite(reading.humidity)) {
        Serial.printf("Temperature: %.1f °C | Humidity: %.1f %%\n",
                      reading.temperature,
                      reading.humidity);
    } else {
        Serial.printf("DHT22 read failed: status=%u, description=%s\n",
                      static_cast<unsigned int>(status),
                      dht22.getStatusString());
    }

    delay(READING_INTERVAL_MS);
}
