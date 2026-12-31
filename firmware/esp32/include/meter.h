#pragma once

// Platform-independent meter logic. Both ESP32 images and the host test use this file.
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

namespace dc {

constexpr uint32_t periodMs = 1000;
constexpr uint32_t heartbeatMs = 5000;
constexpr uint32_t retryMs = 1000;
constexpr uint32_t retentionMs = 20000;
constexpr uint32_t clockBudgetMs = 150;
constexpr uint32_t maxDelayMs = 100;
constexpr size_t capacity = 16;
constexpr size_t wireSize = 768;
constexpr char topicRoot[] = "gridguard/telemetry/meters/v1/";

enum class ClockState { waiting, ready, step };

class ClockGuard {
    uint64_t lastUtc = 0, lastTick = 0;
public:
    ClockState update(uint64_t now, uint64_t tick, bool synchronized) {
        if (now < 1735689600000ULL || now >= 10000000000000ULL) {
            bool reset = lastUtc != 0;
            lastUtc = 0;
            return reset ? ClockState::step : ClockState::waiting;
        }
        if (lastUtc) {
            uint64_t expected = lastUtc + (tick - lastTick);
            if (now + clockBudgetMs < expected || now > expected + clockBudgetMs) {
                lastUtc = 0;
                return ClockState::step;
            }
        }
        if (synchronized) {
            lastUtc = now;
            lastTick = tick;
        }
        return lastUtc && tick - lastTick <= 600000 ? ClockState::ready : ClockState::waiting;
    }
};

inline bool validDevice(const char *name, bool mock) {
    const char *prefix = mock ? "MOCK_DC_" : "DC_";
    size_t length = strlen(prefix);
    if (strncmp(name, prefix, length) || !name[length] || strlen(name) > 32) return false;
    for (const char *p = name + length; *p; ++p)
        if (!((*p >= 'A' && *p <= 'Z') || (*p >= '0' && *p <= '9'))) return false;
    return true;
}

enum class Status { ok, io, notReady, overflow, range, reverse };

struct Sample {
    Status status;
    uint16_t millivolts;
    uint16_t tenthsMa;

    bool good() const { return status == Status::ok; }
    // Raw bus and shunt units make the result exact in tenths of a microwatt.
    uint32_t power() const { return uint32_t(millivolts) * tenthsMa; }
};

inline Sample convert(uint16_t bus, int16_t shunt) {
    if (!(bus & 2)) return {Status::notReady, 0, 0};
    if (bus & 1) return {Status::overflow, 0, 0};
    uint16_t mv = (bus >> 3) * 4;
    // 10 uV per bit across 0.100 ohm. This prototype supports one-way loads only.
    if (shunt < 0) return {Status::reverse, 0, 0};
    if (mv > 5500 || shunt > 2000) return {Status::range, 0, 0};
    return {Status::ok, mv, uint16_t(shunt)};
}

inline Sample mockSample(uint32_t sequence) {
    constexpr uint16_t bus5V = (1250 << 3) | 2;
    switch (sequence % 8) {
        case 2: return convert(bus5V, 0);
        case 3: return {Status::io, 0, 0};
        case 4: return convert(bus5V | 1, 10);
        case 5: return convert(bus5V, -1);
        case 6: return convert(2, 0);
        default: return convert(bus5V, 1000);
    }
}

struct Reading {
    uint32_t sequence;
    uint64_t timestamp;
    Sample sample;
    bool energyValid;
    double kwh;
};

class Meter {
    Reading queue[capacity] = {};
    size_t head = 0, count = 0;
    uint64_t anchor = 0, nextSend = 0;
    Reading previous = {};
    bool havePrevious = false;
    char session[48] = {};
    bool simulated = true;

    void pop() {
        head = (head + 1) % capacity;
        --count;
        nextSend = 0;
    }

public:
    uint32_t dropped = 0;

    void begin(bool mock, uint64_t generation, uint64_t firstEnd) {
        dropped += count;
        simulated = mock;
        anchor = firstEnd;
        head = count = nextSend = 0;
        havePrevious = false;
        snprintf(session, sizeof(session), "dc%" PRIu64 "_%" PRIu64, generation, firstEnd);
    }

    size_t depth() const { return count; }
    const Reading *front() const { return count ? &queue[head] : nullptr; }

    bool sample(uint32_t sequence, uint64_t timestamp, Sample value) {
        uint64_t due = anchor + uint64_t(sequence) * periodMs;
        if (!anchor || timestamp < due || timestamp - due > maxDelayMs ||
            (havePrevious && sequence <= previous.sequence)) return false;
        Reading r = {sequence, timestamp, value, false, 0};
        if (havePrevious && sequence == previous.sequence + 1 &&
            value.good() && previous.sample.good()) {
            // Trapezoidal integral over adjacent observed endpoints. Never bridge a gap.
            double meanW = (value.power() + previous.sample.power()) / 2.0e7;
            r.kwh = meanW * (timestamp - previous.timestamp) / 3.6e9;
            r.energyValid = true;
        }
        previous = r;
        havePrevious = true;
        if (count == capacity) {
            pop();
            ++dropped;
        }
        queue[(head + count++) % capacity] = r;
        return true;
    }

    void expire(uint64_t now) {
        while (count && now > anchor + uint64_t(front()->sequence) * periodMs + retentionMs) {
            pop();
            ++dropped;
        }
    }

    bool due(uint64_t monotonicMs) const { return count && monotonicMs >= nextSend; }
    void sent(uint64_t monotonicMs) { nextSend = monotonicMs + retryMs; }
    void reconnect() { nextSend = 0; }

    // Only an exact receiver receipt can retire a reading early. A broker PUBACK
    // alone cannot establish whether SQLite has durably recorded the packet.
    bool acknowledge(const char *data, size_t length) {
        if (!count) return false;
        char expected[72];
        int n = snprintf(expected, sizeof(expected), "%s/%lu", session, (unsigned long)front()->sequence);
        if (n <= 0 || size_t(n) != length || length >= sizeof(expected) ||
            memcmp(expected, data, length)) return false;
        pop();
        return true;
    }

    bool encode(char *out, size_t limit, const char *device, const Reading *r,
                uint32_t beat = 0, uint64_t now = 0) const {
        if (!anchor || !validDevice(device, simulated)) return false;
        char fields[384] = "{}";
        if (r) {
            char volts[24] = "null", amps[24] = "null", energy[40] = "null";
            const Sample &s = r->sample;
            const char *quality = s.good() ? "ok" : (s.status == Status::reverse ? "suspect" : "invalid");
            if (s.good()) {
                snprintf(volts, sizeof(volts), "%.3f", s.millivolts / 1000.0);
                snprintf(amps, sizeof(amps), "%.4f", s.tenthsMa / 10000.0);
            }
            if (r->energyValid) snprintf(energy, sizeof(energy), "%.12g", r->kwh);
            int len = snprintf(fields, sizeof(fields),
                "{\"voltage\":{\"unit\":\"V\",\"value\":%s,\"quality\":\"%s\"},"
                "\"current\":{\"unit\":\"A\",\"value\":%s,\"quality\":\"%s\"},"
                "\"energy\":{\"unit\":\"kWh\",\"value\":%s,\"quality\":\"%s\"},"
                "\"frequency\":{\"unit\":\"Hz\",\"value\":null,\"quality\":\"invalid\"}}",
                volts, quality, amps, quality, energy, r->energyValid ? "ok" : "invalid");
            if (len <= 0 || size_t(len) >= sizeof(fields)) return false;
        }
        int n = snprintf(out, limit,
            "{\"schema\":\"gridguard.telemetry.v1\",\"device_id\":\"%s\",\"session_id\":\"%s\","
            "\"source\":\"%s\",\"origin\":\"%s\",\"kind\":\"%s\",\"sequence\":%lu,"
            "\"timestamp_ms\":%" PRIu64 ",\"interval_ms\":%u,\"clock_error_ms\":%u,\"measurements\":%s}",
            device, session, simulated ? "simulated_stream_meter" : "device_meter",
            simulated ? "esp32_mock_dc" : "esp32_ina219_dc", r ? "reading" : "heartbeat",
            (unsigned long)(r ? r->sequence : beat), (r ? r->timestamp : now),
            unsigned(r ? periodMs : 0), unsigned(clockBudgetMs), fields);
        return n > 0 && size_t(n) < limit;
    }
};

}  // namespace dc
