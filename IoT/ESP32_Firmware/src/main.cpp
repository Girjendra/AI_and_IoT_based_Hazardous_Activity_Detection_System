#include <Arduino.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <WiFi.h>
#include <WiFiClient.h>
#include <WebServer.h>
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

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
WebServer configurationServer(80);
unsigned long lastDiagnosticsMs = 0;
unsigned long lastTelemetryMs = 0;
unsigned long lastWiFiRetryMs = 0;
unsigned long wifiAttemptStartedMs = 0;
unsigned long lastPortalAttemptMs = 0;
unsigned long lastActuatorPollMs = 0;
unsigned long lastActuatorResponseMs = 0;
unsigned long actuatorStateStartedMs = 0;
unsigned long manualOutputOverrideUntilMs = 0;
bool ntpConfigured = false;
bool configurationPortalActive = false;
bool configurationRoutesRegistered = false;
bool closePortalWhenConnected = false;
bool applySavedNetworkConfiguration = false;
bool actuatorStateKnown = false;
bool actuatorCommunicationFailureReported = false;
bool physicalRedLed = false;
bool physicalYellowLed = false;
bool physicalGreenLed = false;
bool physicalBuzzer = false;
String currentActuatorSeverity = "UNKNOWN";
String currentActuatorStateId;

struct NetworkConfiguration {
    String ssid;
    String password;
    String backendIp;
    uint16_t backendPort = 5000;
};

NetworkConfiguration networkConfiguration;
bool networkConfigurationLoaded = false;

constexpr unsigned long TELEMETRY_INTERVAL_MS = 2000UL;
constexpr unsigned long WIFI_RETRY_INTERVAL_MS = 10000UL;
constexpr unsigned long WIFI_CONFIGURATION_TIMEOUT_MS = 20000UL;
constexpr uint16_t HTTP_CONNECT_TIMEOUT_MS = 1500;
constexpr uint16_t HTTP_RESPONSE_TIMEOUT_MS = 1500;
constexpr unsigned long ACTUATOR_POLL_INTERVAL_MS = 1000UL;
constexpr unsigned long ACTUATOR_STATE_STALE_MS = 5000UL;
constexpr uint16_t ACTUATOR_HTTP_TIMEOUT_MS = 500;
constexpr unsigned long MANUAL_OUTPUT_OVERRIDE_MS = 3000UL;
constexpr time_t MIN_VALID_UNIX_TIME = 1704067200;  // 2024-01-01 UTC
constexpr char DEVICE_ID[] = "esp32-main";
constexpr char CONFIGURATION_AP_SSID[] = "HazardDetector-Setup";
constexpr char CONFIGURATION_AP_IP[] = "192.168.4.1";
char readingsEndpoint[128] = {};
char actuatorStateEndpoint[128] = {};
}

void setRedLedOutput(bool on) {
    if (physicalRedLed == on) return;
    outputs.setRedLed(on);
    physicalRedLed = on;
}

void setYellowLedOutput(bool on) {
    if (physicalYellowLed == on) return;
    outputs.setYellowLed(on);
    physicalYellowLed = on;
}

void setGreenLedOutput(bool on) {
    if (physicalGreenLed == on) return;
    outputs.setGreenLed(on);
    physicalGreenLed = on;
}

void setBuzzerOutput(bool on) {
    if (physicalBuzzer == on) return;
    outputs.setBuzzer(on);
    physicalBuzzer = on;
}

void setAllOutputsOff() {
    setRedLedOutput(false);
    setYellowLedOutput(false);
    setGreenLedOutput(false);
    setBuzzerOutput(false);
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

void startConfigurationPortal();

void handleSerialCommand() {
    if (!Serial.available()) {
        return;
    }

    String normalized = Serial.readStringUntil('\n');
    normalized.trim();
    if (normalized == "wifi config") {
        closePortalWhenConnected = false;
        startConfigurationPortal();
        return;
    }
    const bool outputCommand =
        normalized == "red on" || normalized == "red off" ||
        normalized == "yellow on" || normalized == "yellow off" ||
        normalized == "green on" || normalized == "green off" ||
        normalized == "buzzer on" || normalized == "buzzer off" ||
        normalized == "all off";
    if (!outputCommand) {
        Serial.println("Commands: red/yellow/green on|off, buzzer on|off, all off, wifi config");
        return;
    }
    if (!actuatorStateKnown || currentActuatorSeverity != "NORMAL") {
        Serial.println("Manual output test refused: backend state is unknown or an alert is active.");
        return;
    }

    if (normalized == "red on") setRedLedOutput(true);
    else if (normalized == "red off") setRedLedOutput(false);
    else if (normalized == "yellow on") setYellowLedOutput(true);
    else if (normalized == "yellow off") setYellowLedOutput(false);
    else if (normalized == "green on") setGreenLedOutput(true);
    else if (normalized == "green off") setGreenLedOutput(false);
    else if (normalized == "buzzer on") setBuzzerOutput(true);
    else if (normalized == "buzzer off") setBuzzerOutput(false);
    else setAllOutputsOff();
    manualOutputOverrideUntilMs = millis() + MANUAL_OUTPUT_OVERRIDE_MS;
    Serial.printf("Applied command: %s (3-second diagnostic override; auto alerts remain enabled).\n",
                  normalized.c_str());
}

bool isValidIPv4(const String& value) {
    IPAddress address;
    return address.fromString(value.c_str());
}

bool isValidPort(const String& value, uint16_t& port) {
    if (value.length() == 0) return false;
    for (size_t index = 0; index < value.length(); ++index) {
        if (!isdigit(static_cast<unsigned char>(value[index]))) return false;
    }
    const long parsed = value.toInt();
    if (parsed <= 0 || parsed > 65535) return false;
    port = static_cast<uint16_t>(parsed);
    return true;
}

String htmlEscape(const String& value) {
    String escaped;
    escaped.reserve(value.length() + 8);
    for (size_t index = 0; index < value.length(); ++index) {
        switch (value[index]) {
            case '&': escaped += F("&amp;"); break;
            case '<': escaped += F("&lt;"); break;
            case '>': escaped += F("&gt;"); break;
            case '"': escaped += F("&quot;"); break;
            case '\'': escaped += F("&#39;"); break;
            default: escaped += value[index]; break;
        }
    }
    return escaped;
}

bool loadNetworkConfiguration() {
    Preferences preferences;
    if (!preferences.begin("network", true)) return false;
    networkConfiguration.ssid = preferences.getString("ssid", "");
    networkConfiguration.password = preferences.getString("password", "");
    networkConfiguration.backendIp = preferences.getString("backend_ip", "");
    networkConfiguration.backendPort = preferences.getUShort("backend_port", 5000);
    preferences.end();
    return networkConfiguration.ssid.length() > 0 &&
           isValidIPv4(networkConfiguration.backendIp) &&
           networkConfiguration.backendPort > 0;
}

bool saveNetworkConfiguration(const NetworkConfiguration& configuration) {
    Preferences preferences;
    if (!preferences.begin("network", false)) return false;
    const size_t ssidBytes = preferences.putString("ssid", configuration.ssid);
    const size_t passwordBytes = preferences.putString("password", configuration.password);
    const size_t backendBytes = preferences.putString("backend_ip", configuration.backendIp);
    const size_t portBytes = preferences.putUShort("backend_port", configuration.backendPort);
    const bool writesSucceeded =
        ssidBytes == configuration.ssid.length() &&
        passwordBytes == configuration.password.length() &&
        preferences.isKey("password") &&
        preferences.getString("password", "<missing>") == configuration.password &&
        backendBytes == configuration.backendIp.length() &&
        portBytes == sizeof(uint16_t);
    preferences.end();
    return writesSucceeded;
}

void updateReadingsEndpoint() {
    snprintf(readingsEndpoint,
             sizeof(readingsEndpoint),
             "http://%s:%u/api/iot/readings",
             networkConfiguration.backendIp.c_str(),
             static_cast<unsigned int>(networkConfiguration.backendPort));
    snprintf(actuatorStateEndpoint,
             sizeof(actuatorStateEndpoint),
             "http://%s:%u/api/iot/actuator-state",
             networkConfiguration.backendIp.c_str(),
             static_cast<unsigned int>(networkConfiguration.backendPort));
}

void sendConfigurationPage(const String& message = "") {
    String page = F(
        "<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>ESP32 Network Setup</title><style>body{font:16px sans-serif;max-width:520px;margin:2em auto;padding:0 1em}"
        "label{display:block;margin:1em 0 .3em}input{box-sizing:border-box;width:100%;padding:.65em}button{margin-top:1.2em;padding:.7em 1.2em}</style>"
        "</head><body><h1>ESP32 Network Setup</h1><p>Configure Wi-Fi and the Flask computer address."
        " Wi-Fi credentials are stored on this ESP32 and are never printed to Serial.</p>");
    if (message.length() > 0) {
        page += F("<p><strong>");
        page += htmlEscape(message);
        page += F("</strong></p>");
    }
    page += F("<form method='post' action='/save'>"
              "<label for='ssid'>Wi-Fi SSID</label><input id='ssid' name='ssid' maxlength='32' required value='");
    page += htmlEscape(networkConfiguration.ssid);
    page += F("'><label for='password'>Wi-Fi password</label>"
              "<input id='password' name='password' type='password' maxlength='63' autocomplete='new-password'>"
              "<small>Leave blank to keep the saved password for the same SSID. For a new open network, leave blank.</small>"
              "<label for='backend_ip'>Laptop backend IPv4 address</label><input id='backend_ip' name='backend_ip' type='text' inputmode='decimal' required value='");
    page += htmlEscape(networkConfiguration.backendIp);
    page += F("'><label for='backend_port'>Flask port</label><input id='backend_port' name='backend_port' type='number' min='1' max='65535' required value='");
    page += String(networkConfiguration.backendPort);
    page += F("'><button type='submit'>Save and connect</button></form>"
              "<p>Use the computer's current LAN IPv4 address and ensure Flask is listening on that network.</p></body></html>");
    configurationServer.send(200, "text/html; charset=utf-8", page);
}

void handleConfigurationSave() {
    NetworkConfiguration submitted;
    submitted.ssid = configurationServer.arg("ssid");
    submitted.backendIp = configurationServer.arg("backend_ip");
    submitted.backendIp.trim();
    String portText = configurationServer.arg("backend_port");
    portText.trim();

    if (submitted.ssid.length() == 0 || submitted.ssid.length() > 32) {
        sendConfigurationPage("SSID must contain 1 to 32 characters.");
        return;
    }
    if (!isValidIPv4(submitted.backendIp)) {
        sendConfigurationPage("Enter a valid laptop IPv4 address.");
        return;
    }
    if (!isValidPort(portText, submitted.backendPort)) {
        sendConfigurationPage("Enter a Flask port from 1 to 65535.");
        return;
    }

    submitted.password = configurationServer.arg("password");
    if (submitted.password.length() > 63) {
        sendConfigurationPage("Wi-Fi password must be no longer than 63 characters.");
        return;
    }
    if (submitted.password.length() == 0 && submitted.ssid == networkConfiguration.ssid) {
        submitted.password = networkConfiguration.password;
    }
    if (!saveNetworkConfiguration(submitted)) {
        sendConfigurationPage("Could not store settings in ESP32 non-volatile storage. Please retry.");
        return;
    }

    networkConfiguration = submitted;
    networkConfigurationLoaded = true;
    updateReadingsEndpoint();
    closePortalWhenConnected = true;
    configurationServer.send(200, "text/html; charset=utf-8",
        "<!doctype html><html><meta name='viewport' content='width=device-width'><body>"
        "<h1>Settings saved</h1><p>The ESP32 is connecting. The setup access point will close after Wi-Fi connects.</p></body></html>");
    applySavedNetworkConfiguration = true;
    Serial.println("Network settings saved to ESP32 storage; Wi-Fi password omitted.");
}

void startConfigurationPortal() {
    if (configurationPortalActive) return;
    const unsigned long nowMs = millis();
    if (lastPortalAttemptMs != 0 && nowMs - lastPortalAttemptMs < 5000UL) return;
    lastPortalAttemptMs = nowMs;
    WiFi.mode(WIFI_AP_STA);
    if (!WiFi.softAP(CONFIGURATION_AP_SSID)) {
        Serial.println("Could not start the Wi-Fi configuration access point; will retry while disconnected.");
        return;
    }

    if (!configurationRoutesRegistered) {
        configurationServer.on("/", HTTP_GET, []() { sendConfigurationPage(); });
        configurationServer.on("/save", HTTP_POST, handleConfigurationSave);
        configurationServer.onNotFound([]() {
            configurationServer.sendHeader("Location", String("http://") + CONFIGURATION_AP_IP + "/", true);
            configurationServer.send(302, "text/plain", "Open the ESP32 setup page.");
        });
        configurationRoutesRegistered = true;
    }
    configurationServer.begin();
    configurationPortalActive = true;
    Serial.println();
    Serial.println("Wi-Fi configuration portal is active.");
    Serial.printf("Connect to Wi-Fi access point: %s (open network)\n", CONFIGURATION_AP_SSID);
    Serial.printf("Then open this page: http://%s/\n", CONFIGURATION_AP_IP);
    Serial.println("Enter Wi-Fi SSID/password and laptop LAN IPv4 address. Passwords are not printed.");
}

void stopConfigurationPortal() {
    if (!configurationPortalActive) return;
    configurationServer.stop();
    WiFi.softAPdisconnect(true);
    WiFi.mode(WIFI_STA);
    configurationPortalActive = false;
    closePortalWhenConnected = false;
    Serial.println("Wi-Fi setup access point closed after station connection.");
}

void beginConfiguredWiFi() {
    updateReadingsEndpoint();
    WiFi.mode(configurationPortalActive ? WIFI_AP_STA : WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(networkConfiguration.ssid.c_str(), networkConfiguration.password.c_str());
    lastWiFiRetryMs = millis();
    wifiAttemptStartedMs = lastWiFiRetryMs;
    Serial.printf("Connecting to saved Wi-Fi. Flask target: %s\n", readingsEndpoint);
}

void beginWiFi() {
    networkConfigurationLoaded = loadNetworkConfiguration();
    if (!networkConfigurationLoaded) {
        Serial.println("No valid saved network settings; starting the Wi-Fi configuration portal.");
        startConfigurationPortal();
        return;
    }
    beginConfiguredWiFi();
}

void maintainWiFi() {
    if (WiFi.status() == WL_CONNECTED) {
        wifiAttemptStartedMs = 0;
        if (!ntpConfigured) {
            configTime(0, 0, "pool.ntp.org", "time.google.com");
            ntpConfigured = true;
            Serial.printf("Wi-Fi connected. ESP32 address: %s\n",
                          WiFi.localIP().toString().c_str());
            Serial.println("NTP time synchronization requested.");
        }
        if (closePortalWhenConnected) stopConfigurationPortal();
        return;
    }

    const unsigned long nowMs = millis();
    if (wifiAttemptStartedMs == 0) wifiAttemptStartedMs = nowMs;
    if (!configurationPortalActive &&
        nowMs - wifiAttemptStartedMs >= WIFI_CONFIGURATION_TIMEOUT_MS) {
        Serial.println("Saved Wi-Fi did not connect; opening the configuration portal.");
        startConfigurationPortal();
    }
    if (nowMs - lastWiFiRetryMs >= WIFI_RETRY_INTERVAL_MS) {
        lastWiFiRetryMs = nowMs;
        if (networkConfigurationLoaded) {
            Serial.println("Wi-Fi disconnected; requesting a reconnect.");
            WiFi.reconnect();
        }
    }
}

bool jsonStringField(const String& json, const char* field, String& value) {
    String key = "\"";
    key += field;
    key += "\"";
    const int keyIndex = json.indexOf(key);
    if (keyIndex < 0) return false;
    const int colonIndex = json.indexOf(':', keyIndex + key.length());
    if (colonIndex < 0) return false;
    const int quoteIndex = json.indexOf('"', colonIndex + 1);
    if (quoteIndex < 0) return false;
    const int endQuoteIndex = json.indexOf('"', quoteIndex + 1);
    if (endQuoteIndex < 0) return false;
    value = json.substring(quoteIndex + 1, endQuoteIndex);
    return true;
}

void applyActuatorSeverity(const String& severity, const String& stateId, unsigned long nowMs) {
    const bool changed = !actuatorStateKnown ||
                         currentActuatorStateId != stateId ||
                         currentActuatorSeverity != severity;
    actuatorStateKnown = true;
    if (!changed) return;

    currentActuatorSeverity = severity;
    currentActuatorStateId = stateId;
    actuatorStateStartedMs = nowMs;
    manualOutputOverrideUntilMs = 0;
    setAllOutputsOff();
    if (severity == "NORMAL") setGreenLedOutput(true);
    Serial.printf("Automatic actuator state: %s (%s).\n",
                  severity.c_str(),
                  stateId.c_str());
}

void markActuatorStateUnavailable() {
    const bool wasKnown = actuatorStateKnown;
    actuatorStateKnown = false;
    currentActuatorSeverity = "UNKNOWN";
    currentActuatorStateId = "";
    manualOutputOverrideUntilMs = 0;
    setAllOutputsOff();
    if (!actuatorCommunicationFailureReported) {
        Serial.println(wasKnown
            ? "Backend actuator state unavailable; outputs are OFF and alert status is UNKNOWN."
            : "No valid backend actuator state; outputs remain OFF and alert status is UNKNOWN.");
        actuatorCommunicationFailureReported = true;
    }
}

void pollActuatorState() {
    if (WiFi.status() != WL_CONNECTED || actuatorStateEndpoint[0] == '\0') return;

    WiFiClient client;
    HTTPClient http;
    http.setConnectTimeout(ACTUATOR_HTTP_TIMEOUT_MS);
    http.setTimeout(ACTUATOR_HTTP_TIMEOUT_MS);
    if (!http.begin(client, actuatorStateEndpoint)) {
        markActuatorStateUnavailable();
        return;
    }

    const int responseCode = http.GET();
    String response;
    if (responseCode == HTTP_CODE_OK) response = http.getString();
    http.end();

    String status;
    String severity;
    String stateId;
    const bool validResponse =
        responseCode == HTTP_CODE_OK &&
        jsonStringField(response, "status", status) &&
        status == "success" &&
        jsonStringField(response, "severity", severity) &&
        jsonStringField(response, "state_id", stateId) &&
        (severity == "NORMAL" || severity == "WARNING" || severity == "CRITICAL") &&
        stateId == String("actuator-v1-") + severity;
    if (!validResponse) {
        if (!actuatorCommunicationFailureReported) {
            Serial.printf("Actuator state poll failed (HTTP %d or invalid response).\n", responseCode);
        }
        markActuatorStateUnavailable();
        return;
    }

    const unsigned long nowMs = millis();
    lastActuatorResponseMs = nowMs;
    actuatorCommunicationFailureReported = false;
    applyActuatorSeverity(severity, stateId, nowMs);
}

void updateAlertOutputPattern(unsigned long nowMs) {
    if (!actuatorStateKnown) return;
    if (static_cast<int32_t>(manualOutputOverrideUntilMs - nowMs) > 0) return;
    manualOutputOverrideUntilMs = 0;

    if (currentActuatorSeverity == "NORMAL") {
        setRedLedOutput(false);
        setYellowLedOutput(false);
        setGreenLedOutput(true);
        setBuzzerOutput(false);
        return;
    }

    const unsigned long elapsedMs = nowMs - actuatorStateStartedMs;
    if (currentActuatorSeverity == "WARNING") {
        setGreenLedOutput(false);
        setRedLedOutput(false);
        setYellowLedOutput((elapsedMs / 500UL) % 2UL == 0UL);
        setBuzzerOutput(elapsedMs % 1200UL < 150UL);
        return;
    }

    setGreenLedOutput(false);
    setYellowLedOutput(false);
    setRedLedOutput(elapsedMs % 500UL < 250UL);
    setBuzzerOutput(elapsedMs % 240UL < 120UL);
}

void checkActuatorStateFreshness(unsigned long nowMs) {
    if (actuatorStateKnown &&
        (WiFi.status() != WL_CONNECTED ||
         nowMs - lastActuatorResponseMs > ACTUATOR_STATE_STALE_MS)) {
        markActuatorStateUnavailable();
    } else if (!actuatorStateKnown &&
               nowMs - lastActuatorResponseMs > ACTUATOR_STATE_STALE_MS &&
               !actuatorCommunicationFailureReported) {
        setAllOutputsOff();
        Serial.println("No current backend actuator state; outputs are OFF and alert status is UNKNOWN.");
        actuatorCommunicationFailureReported = true;
    }
}

bool makeUtcTimestamp(char* timestamp, size_t capacity) {
    const time_t now = time(nullptr);
    if (now < MIN_VALID_UNIX_TIME) {
        return false;
    }

    struct tm utcTime;
    if (gmtime_r(&now, &utcTime) == nullptr) {
        return false;
    }

    return strftime(timestamp, capacity, "%Y-%m-%dT%H:%M:%SZ", &utcTime) > 0;
}

void postSensorReading() {
    if (WiFi.status() != WL_CONNECTED) {
        return;
    }

    const Dht22Reading& climate = dht22.latest();
    const bool dht22Valid = climate.valid && isfinite(climate.temperatureC) &&
                            isfinite(climate.humidityPercent);
    if (!dht22Valid) {
        Serial.printf("DHT22 reading is invalid (%s); sending MQ-2 and flame readings only.\n",
                      climate.status.c_str());
    }

    char timestamp[25];
    if (!makeUtcTimestamp(timestamp, sizeof(timestamp))) {
        Serial.println("Skipping Flask POST: waiting for valid NTP time.");
        return;
    }

    const Mq2Reading gas = mq2.read();
    const FlameReading fire = flame.read();
    char payload[384];
    int payloadLength;
    if (dht22Valid) {
        payloadLength = snprintf(
            payload,
            sizeof(payload),
            "{\"device_id\":\"%s\",\"timestamp\":\"%s\",\"source\":\"esp32\","
            "\"readings\":{\"mq2\":{\"raw_adc\":%u},"
            "\"dht22\":{\"temperature_c\":%.2f,\"humidity_percent\":%.2f},"
            "\"flame\":{\"detected\":%s,\"raw_digital\":%u}}}",
            DEVICE_ID,
            timestamp,
            static_cast<unsigned int>(gas.rawAdc),
            static_cast<double>(climate.temperatureC),
            static_cast<double>(climate.humidityPercent),
            fire.detected ? "true" : "false",
            static_cast<unsigned int>(fire.rawDigital));
    } else {
        payloadLength = snprintf(
            payload,
            sizeof(payload),
            "{\"device_id\":\"%s\",\"timestamp\":\"%s\",\"source\":\"esp32\","
            "\"readings\":{\"mq2\":{\"raw_adc\":%u},"
            "\"flame\":{\"detected\":%s,\"raw_digital\":%u}}}",
            DEVICE_ID,
            timestamp,
            static_cast<unsigned int>(gas.rawAdc),
            fire.detected ? "true" : "false",
            static_cast<unsigned int>(fire.rawDigital));
    }

    if (payloadLength <= 0 || static_cast<size_t>(payloadLength) >= sizeof(payload)) {
        Serial.println("Flask POST skipped: sensor JSON payload did not fit the buffer.");
        return;
    }

    WiFiClient client;
    HTTPClient http;
    http.setConnectTimeout(HTTP_CONNECT_TIMEOUT_MS);
    http.setTimeout(HTTP_RESPONSE_TIMEOUT_MS);
    if (!http.begin(client, readingsEndpoint)) {
        Serial.println("Flask POST failed: HTTP client could not start.");
        return;
    }

    http.addHeader("Content-Type", "application/json");
    const int responseCode = http.POST(
        reinterpret_cast<uint8_t*>(payload),
        static_cast<size_t>(payloadLength));
    if (responseCode >= 200 && responseCode < 300) {
        Serial.printf("Flask sensor POST accepted (HTTP %d).\n", responseCode);
    } else if (responseCode < 0) {
        Serial.printf("Flask sensor POST transport error: %d (%s).\n",
                      responseCode,
                      HTTPClient::errorToString(responseCode).c_str());
    } else {
        Serial.printf("Flask sensor POST rejected (HTTP %d). Check ESP32 source mode and API logs.\n",
                      responseCode);
    }
    http.end();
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
    Serial.println("Outputs start OFF until Flask provides the current active-alert state.");
    Serial.println("Automatic actuator polling uses /api/iot/actuator-state every 1 second.");
    Serial.println("Manual output commands are allowed only in confirmed NORMAL state and expire after 3 seconds.");
    printDiagnostics();
    beginWiFi();
    lastActuatorResponseMs = millis();
    lastActuatorPollMs = millis() - ACTUATOR_POLL_INTERVAL_MS;
    Serial.println("To change Wi-Fi or backend settings later, enter 'wifi config' in Serial Monitor.");
}

void loop() {
    const unsigned long nowMs = millis();
    dht22.readIfDue(nowMs);
    handleSerialCommand();
    if (configurationPortalActive) configurationServer.handleClient();
    if (applySavedNetworkConfiguration) {
        applySavedNetworkConfiguration = false;
        WiFi.disconnect(false, false);
        beginConfiguredWiFi();
    }
    maintainWiFi();

    const unsigned long actuatorNowMs = millis();
    if (actuatorNowMs - lastActuatorPollMs >= ACTUATOR_POLL_INTERVAL_MS) {
        lastActuatorPollMs = actuatorNowMs;
        pollActuatorState();
    }
    checkActuatorStateFreshness(millis());
    updateAlertOutputPattern(millis());

    if (nowMs - lastDiagnosticsMs >= FirmwareConfig::DIAGNOSTIC_INTERVAL_MS) {
        lastDiagnosticsMs = nowMs;
        printDiagnostics();
    }

    const unsigned long telemetryNowMs = millis();
    if (telemetryNowMs - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
        lastTelemetryMs = telemetryNowMs;
        postSensorReading();
    }
}
