#include <Arduino.h>

#include "dht22_sensor.h"
#include "firmware_config.h"
#include "flame_sensor.h"
#include "mq2_sensor.h"
#include "output_controller.h"

namespace {
Mq2Sensor mq2;
Dht22Sensor dht22;
FlameSensor flame;
OutputController outputs;
unsigned long lastDiagnosticsMs = 0;
}

void printDiagnostics() {
    const Mq2Reading gas = mq2.read();
    const Dht22Reading& climate = dht22.latest();
    const FlameReading fire = flame.read();

    Serial.println("--- Sensor diagnostics ---");
    Serial.printf("MQ-2: samples=10, adc_avg=%u, adc_min=%u, adc_max=%u, adc_range=%u, variation=%s, adc_pin_voltage_estimate=%.3f V, estimated_ao=%.3f V, warmup=%s",
                  gas.averageAdc,
                  gas.minimumAdc,
                  gas.maximumAdc,
                  gas.adcRange,
                  gas.largeVariation ? "large" : "normal",
                  gas.adcPinVoltage,
                  gas.estimatedSensorAoVoltage,
                  gas.warmupComplete ? "complete" : "pending");
    if (!gas.warmupComplete) {
        Serial.printf(" (%lu ms remaining)", mq2.warmupRemainingMs());
    }
    Serial.println();

    if (climate.valid) {
        Serial.printf("DHT22: temperature=%.1f C, humidity=%.1f %%, status=ok\n",
                      climate.temperatureC,
                      climate.humidityPercent);
    } else {
        Serial.printf("DHT22: invalid, temperature=%.1f C, humidity=%.1f %%, status=%s\n",
                      climate.temperatureC,
                      climate.humidityPercent,
                      climate.status.c_str());
    }

    Serial.printf("Flame: raw_digital=%u, detected=%s\n",
                  fire.rawDigital,
                  fire.detected ? "true" : "false");
    Serial.println("--------------------------");
}

void handleSerialCommand() {
    if (!Serial.available()) {
        return;
    }

    String normalized = Serial.readStringUntil('\n');
    normalized.trim();
    if (normalized == "red on") outputs.setRedLed(true);
    else if (normalized == "red off") outputs.setRedLed(false);
    else if (normalized == "yellow on") outputs.setYellowLed(true);
    else if (normalized == "yellow off") outputs.setYellowLed(false);
    else if (normalized == "green on") outputs.setGreenLed(true);
    else if (normalized == "green off") outputs.setGreenLed(false);
    else if (normalized == "buzzer on") outputs.setBuzzer(true);
    else if (normalized == "buzzer off") outputs.setBuzzer(false);
    else if (normalized == "all off") outputs.allOff();
    else {
        Serial.println("Commands: red/yellow/green on|off, buzzer on|off, all off");
        return;
    }
    Serial.printf("Applied command: %s\n", normalized.c_str());
}

void setup() {
    outputs.begin();
    Serial.begin(115200);
    delay(100);

    Serial.println();
    Serial.println("Hazardous Activity Detection ESP32 firmware starting");
    Serial.println("Software initialization does not verify physical wiring or sensor health.");

    mq2.begin();
    dht22.begin();
    flame.begin();
    dht22.readIfDue(millis());

    Serial.println("ESP32 GPIO and sensor interfaces initialized.");
    Serial.println("MQ-2 reports raw ADC and non-calibrated voltage estimates only; no PPM is calculated.");
    Serial.println("ADC/AO voltages and warm-up are estimates/indications, not proof of readiness.");
    Serial.println("Outputs are initialized OFF. Type 'all off' or an individual output command.");
    printDiagnostics();
}

void loop() {
    const unsigned long nowMs = millis();
    dht22.readIfDue(nowMs);
    handleSerialCommand();

    if (nowMs - lastDiagnosticsMs >= FirmwareConfig::DIAGNOSTIC_INTERVAL_MS) {
        lastDiagnosticsMs = nowMs;
        printDiagnostics();
    }
}
