#include "dht22_sensor.h"

#include "firmware_config.h"

void Dht22Sensor::begin() {
    sensor_.setup(FirmwareConfig::DHT22_DATA_PIN, DHTesp::DHT22);
    latest_.status = "initialized; first reading pending";
}

Dht22Reading Dht22Sensor::readIfDue(unsigned long nowMs) {
    if (lastReadMs_ != 0 && nowMs - lastReadMs_ < FirmwareConfig::DHT22_READ_INTERVAL_MS) {
        return latest_;
    }

    lastReadMs_ = nowMs;
    const TempAndHumidity data = sensor_.getTempAndHumidity();
    latest_.temperatureC = data.temperature;
    latest_.humidityPercent = data.humidity;
    latest_.valid = !isnan(data.temperature) && !isnan(data.humidity) &&
                    sensor_.getStatus() == DHTesp::ERROR_NONE;
    latest_.status = latest_.valid ? "ok" : sensor_.getStatusString();
    return latest_;
}

const Dht22Reading& Dht22Sensor::latest() const {
    return latest_;
}
