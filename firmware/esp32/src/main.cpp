#include <Arduino.h>
#include <Preferences.h>
#include <WiFi.h>
#include <Wire.h>
#include <atomic>
#include <esp_sntp.h>
#include <esp_timer.h>
#include <mqtt_client.h>
#include <sys/time.h>

#include "ina219.h"
#include "settings.h"

namespace {
constexpr bool mockMode = GRIDGUARD_MOCK != 0;
dc::Meter meter;
esp_mqtt_client_handle_t mqtt = nullptr;
std::atomic<bool> subscribed{false};
std::atomic<bool> synchronizedTime{false};
dc::ClockGuard clockGuard;
struct Receipt { char data[72]; size_t length; };
QueueHandle_t receipts;
char readingTopic[96], heartbeatTopic[96], receiptTopic[96];
char wire[dc::wireSize];
uint64_t firstEnd = 0, nextSample = 0, nextBeat = 0, reconnectAt = 0;
bool enabled = false, wasReady = false, configuredTime = false;

uint64_t uptime() { return esp_timer_get_time() / 1000; }

uint64_t utcMs() {
    timeval tv = {};
    gettimeofday(&tv, nullptr);
    return uint64_t(tv.tv_sec) * 1000 + tv.tv_usec / 1000;
}

#if !GRIDGUARD_MOCK
struct I2c {
    bool write(uint8_t reg, uint16_t value) {
        Wire.beginTransmission(dc::address);
        Wire.write(reg);
        Wire.write(uint8_t(value >> 8));
        Wire.write(uint8_t(value));
        return Wire.endTransmission() == 0;
    }
    bool read(uint8_t reg, uint16_t &value) {
        Wire.beginTransmission(dc::address);
        Wire.write(reg);
        if (Wire.endTransmission(false) != 0 ||
            Wire.requestFrom(dc::address, size_t(2), true) != 2) return false;
        int hi = Wire.read(), lo = Wire.read();
        if (hi < 0 || lo < 0) return false;
        value = uint16_t((hi << 8) | lo);
        return true;
    }
    void waitMs(unsigned ms) { delay(ms); }
} sensor;
#endif

// ESP-MQTT runs on another task. Only the Arduino loop mutates the queue.
void mqttEvent(void *, esp_event_base_t, int32_t type, void *data) {
    auto event = static_cast<esp_mqtt_event_handle_t>(data);
    switch (type) {
        case MQTT_EVENT_CONNECTED:
            esp_mqtt_client_subscribe(event->client, receiptTopic, 1);
            break;
        case MQTT_EVENT_SUBSCRIBED:
            subscribed.store(true);
            break;
        case MQTT_EVENT_DISCONNECTED:
            subscribed.store(false);
            break;
        case MQTT_EVENT_DATA: {
            Receipt receipt = {};
            if (event->retain || event->qos != 1 || event->current_data_offset ||
                event->data_len != event->total_data_len || event->data_len <= 0 ||
                size_t(event->data_len) >= sizeof(receipt.data) ||
                size_t(event->topic_len) != strlen(receiptTopic) ||
                memcmp(event->topic, receiptTopic, event->topic_len)) break;
            receipt.length = event->data_len;
            memcpy(receipt.data, event->data, receipt.length);
            xQueueSend(receipts, &receipt, 0);
            break;
        }
        default: break;
    }
}

bool startMqtt() {
    esp_mqtt_client_config_t config = {};
    config.host = settings::brokerHost;
    config.port = settings::brokerPort;
    config.transport = MQTT_TRANSPORT_OVER_SSL;
    config.cert_pem = settings::brokerCa;
    config.client_id = settings::device;
    config.username = settings::device;
    config.password = settings::mqttPass;
    config.protocol_ver = MQTT_PROTOCOL_V_3_1_1;
    config.keepalive = 15;
    config.reconnect_timeout_ms = 3000;
    config.network_timeout_ms = 5000;
    mqtt = esp_mqtt_client_init(&config);
    return mqtt &&
        esp_mqtt_client_register_event(mqtt, MQTT_EVENT_ANY, mqttEvent, nullptr) == ESP_OK &&
        esp_mqtt_client_start(mqtt) == ESP_OK;
}

bool session(uint64_t now) {
    // Reserve the generation before using sequence zero. No per-sample flash writes.
    Preferences prefs;
    if (!prefs.begin("gridguard", false)) return false;
    uint64_t last = prefs.isKey("boot") ? prefs.getULong64("boot", UINT64_MAX) : 0;
    if (last >= UINT32_MAX || prefs.putULong64("boot", last + 1) != sizeof(last)) {
        prefs.end();
        return false;
    }
    prefs.end();
    firstEnd = nextSample = nextBeat = (now / dc::periodMs + 1) * dc::periodMs;
    meter.begin(mockMode, last + 1, firstEnd);
    Serial.println(mockMode ? "Mock DC session started" : "INA219 DC session started");
    return true;
}

void send(uint64_t now, uint64_t mono) {
    Receipt receipt;
    while (xQueueReceive(receipts, &receipt, 0))
        meter.acknowledge(receipt.data, receipt.length);
    meter.expire(now);
    bool ready = subscribed.load() && WiFi.status() == WL_CONNECTED;
    if (ready != wasReady) Serial.println(ready ? "MQTT subscribed" : "MQTT offline");
    if (ready && !wasReady) meter.reconnect();
    wasReady = ready;
    if (!ready || now < firstEnd) return;
    // Bound the client's own QoS retries as well as the application ring.
    if (esp_mqtt_client_get_outbox_size(mqtt) >= 2048) return;
    if (now >= nextBeat) {
        uint32_t beat = (now - firstEnd) / dc::heartbeatMs;
        if (meter.encode(wire, sizeof(wire), settings::device, nullptr, beat, now) &&
            esp_mqtt_client_enqueue(mqtt, heartbeatTopic, wire, 0, 1, 0, true) >= 0)
            nextBeat = firstEnd + (uint64_t(beat) + 1) * dc::heartbeatMs;
    }
    if (meter.due(mono) && meter.encode(wire, sizeof(wire), settings::device, meter.front()) &&
        esp_mqtt_client_enqueue(mqtt, readingTopic, wire, 0, 1, 0, true) >= 0)
        meter.sent(mono);
}

void disable() {
    enabled = false;
    Serial.println("Meter disabled. Check local settings, time, NVS and hardware.");
}

}  // namespace

void setup() {
    Serial.begin(115200);
    if (!dc::validDevice(settings::device, mockMode) || !*settings::wifiName ||
        !*settings::wifiPass || !*settings::brokerHost || !*settings::brokerCa ||
        !*settings::mqttPass || !*settings::timeHost || !settings::brokerPort ||
        settings::brokerPort > 65535) return disable();
    receipts = xQueueCreate(4, sizeof(Receipt));
    if (!receipts) return disable();
#if !GRIDGUARD_MOCK
    if (!Wire.begin(21, 22, 100000)) return disable();
    Wire.setTimeOut(15);
#endif
    snprintf(readingTopic, sizeof(readingTopic), "%s%s/reading", dc::topicRoot, settings::device);
    snprintf(heartbeatTopic, sizeof(heartbeatTopic), "%s%s/heartbeat", dc::topicRoot, settings::device);
    snprintf(receiptTopic, sizeof(receiptTopic), "%s%s/receipt", dc::topicRoot, settings::device);
    WiFi.persistent(false);
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(settings::wifiName, settings::wifiPass);
    reconnectAt = uptime() + 10000;
    enabled = true;
}

void loop() {
    if (!enabled) { delay(1000); return; }
    delay(5);
    uint64_t mono = uptime();
    if (WiFi.status() != WL_CONNECTED) {
        if (mono >= reconnectAt) {
            WiFi.reconnect();
            reconnectAt = mono + 10000;
        }
    } else if (!configuredTime) {
        sntp_set_time_sync_notification_cb([](timeval *) { synchronizedTime.store(true); });
        configTime(0, 0, settings::timeHost);
        sntp_set_sync_interval(60000);
        configuredTime = true;
    }
    bool synchronized = synchronizedTime.exchange(false);
    uint64_t now = utcMs();
    mono = uptime();
    auto clockState = clockGuard.update(now, mono, synchronized);
    if (clockState == dc::ClockState::step) {
        Serial.println("Clock step detected. Waiting for fresh time.");
        firstEnd = 0;
        return;
    }
    if (clockState != dc::ClockState::ready) return;
    if (!firstEnd && !session(now)) return disable();
    if (!mqtt && !startMqtt()) return disable();
    if (now >= nextSample) {
        uint64_t slot = (now - firstEnd) / dc::periodMs;
        if (slot > UINT32_MAX) return disable();
        nextSample = firstEnd + (slot + 1) * dc::periodMs;
#if GRIDGUARD_MOCK
        dc::Sample value = dc::mockSample(slot);
#else
        dc::Sample value = dc::readIna219(sensor);
#endif
        // A late conversion leaves a sequence gap. Skipped slots are never synthesized.
        meter.sample(slot, utcMs(), value);
        if (slot % 15 == 0)
            Serial.printf("DC sensor %s, queued %u, dropped %lu\n", value.good() ? "ok" : "unavailable",
                          unsigned(meter.depth()), (unsigned long)meter.dropped);
    }
    send(now, mono);
}
