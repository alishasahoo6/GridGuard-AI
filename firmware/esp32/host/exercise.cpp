// Host driver for the exact firmware headers. No emulation of Wi-Fi or ESP-IDF.
#include <cassert>
#include <cmath>
#include <iostream>
#include <string>
#include "ina219.h"
#ifdef NDEBUG
#error This test driver requires assertions
#endif

namespace {
constexpr uint64_t start = 1767225600000ULL;
constexpr const char *device = "MOCK_DC_001";
constexpr uint16_t bus5V = (1250 << 3) | 2;

struct ScriptedBus {
    bool connected = true;
    bool shuntOk = true;
    uint16_t bus = bus5V, shunt = 1000;
    int waits = 0;

    bool write(uint8_t reg, uint16_t config) {
        assert(reg == 0 && config == 0x019b);
        return connected;
    }
    bool read(uint8_t reg, uint16_t &value) {
        assert(reg == 1 || reg == 2);
        value = reg == 1 ? shunt : bus;
        return reg != 1 || shuntOk;
    }
    void waitMs(unsigned ms) { assert(ms == 1); ++waits; }
};

void selfTest() {
    using namespace dc;
    ClockGuard clock;
    assert(clock.update(0, 0, true) == ClockState::waiting);
    assert(clock.update(start, 0, false) == ClockState::waiting);
    assert(clock.update(start, 0, true) == ClockState::ready);
    assert(clock.update(start + 600001, 600001, false) == ClockState::waiting);
    assert(clock.update(start + 600002, 600002, true) == ClockState::ready);
    assert(clock.update(start + 600300, 600003, true) == ClockState::step);
    assert(clock.update(start + 600301, 600004, false) == ClockState::waiting);
    assert(clock.update(start + 601000, 600703, true) == ClockState::ready);
    assert(clock.update(start, 600704, false) == ClockState::step);
    ScriptedBus i2c;
    Sample s = readIna219(i2c);
    assert(s.good() && s.millivolts == 5000 && s.tenthsMa == 1000 && s.power() == 5000000);
    i2c.connected = false;
    assert(readIna219(i2c).status == Status::io);
    i2c.connected = true;
    i2c.shuntOk = false;
    assert(readIna219(i2c).status == Status::io);
    i2c.shuntOk = true;
    i2c.shunt = 65535;
    assert(readIna219(i2c).status == Status::reverse);
    i2c.bus = bus5V | 1;
    assert(readIna219(i2c).status == Status::overflow);
    i2c.bus = i2c.waits = 0;
    assert(readIna219(i2c).status == Status::notReady && i2c.waits == 6);
    assert(convert(bus5V, 2001).status == Status::range);
    assert(convert((1376 << 3) | 2, 0).status == Status::range);
    assert(convert(2, 0).good() && convert(2, 0).power() == 0);

    Meter m;
    char out[wireSize], retry[wireSize];
    assert(!m.sample(0, start, s));
    m.begin(true, 1, start);
    assert(m.sample(0, start, s) && !m.front()->energyValid);
    assert(!m.sample(0, start, s));
    assert(!m.sample(1, start + 1101, s));
    assert(!m.encode(out, 10, device, m.front()));
    assert(!m.encode(out, sizeof(out), "DC_001", m.front()));
    assert(!m.encode(out, sizeof(out), "MOCK_DC_+/bad", m.front()));
    assert(m.encode(out, sizeof(out), device, m.front()));
    m.sent(10);
    assert(!m.due(1009) && m.due(1010));
    m.reconnect();
    assert(m.due(11) && m.encode(retry, sizeof(retry), device, m.front()));
    assert(strcmp(out, retry) == 0);
    std::string receipt = "dc1_1767225600000/0";
    assert(!m.acknowledge(receipt.data(), receipt.size() - 1));
    assert(m.acknowledge(receipt.data(), receipt.size()));
    assert(m.sample(1, start + 1020, s));
    assert(m.front()->energyValid && std::abs(m.front()->kwh - 0.5 * 1020 / 3.6e9) < 1e-18);
    receipt.back() = '1';
    assert(m.acknowledge(receipt.data(), receipt.size()));
    assert(m.sample(3, start + 3000, s) && !m.front()->energyValid);
    m.begin(false, 2, start + 10000);
    assert(!m.depth() && m.dropped == 1);
    assert(m.sample(0, start + 10000, s));
    assert(!m.acknowledge(receipt.data(), receipt.size()));
    assert(m.encode(out, sizeof(out), "DC_001", m.front()));
    assert(strstr(out, "esp32_ina219_dc") && strstr(out, "device_meter"));
    m.expire(start + 30000);
    assert(m.depth() == 1);
    m.expire(start + 30001);
    assert(!m.depth() && m.dropped == 2);
}
}  // namespace

int main() {
    selfTest();
    std::cout << "ready" << std::endl;
    std::string command;
    dc::Meter meter;
    uint64_t anchor = 0;
    while (std::cin >> command) {
        char out[dc::wireSize];
        if (command == "begin") {
            uint32_t boot;
            std::cin >> boot >> anchor;
            meter.begin(true, boot, anchor);
            std::cout << "ok";
        } else if (command == "sample") {
            uint32_t seq;
            std::cin >> seq;
            std::cout << meter.sample(seq, anchor + uint64_t(seq) * dc::periodMs, dc::mockSample(seq));
        } else if (command == "send") {
            uint64_t tick;
            std::cin >> tick;
            if (meter.due(tick)) {
                assert(meter.encode(out, sizeof(out), device, meter.front()));
                meter.sent(tick);
                std::cout << out;
            } else {
                std::cout << "wait";
            }
        } else if (command == "beat") {
            uint32_t seq;
            std::cin >> seq;
            assert(meter.encode(out, sizeof(out), device, nullptr, seq,
                                anchor + uint64_t(seq) * dc::heartbeatMs));
            std::cout << out;
        } else if (command == "ack") {
            std::string value;
            std::cin >> value;
            std::cout << meter.acknowledge(value.data(), value.size());
        } else if (command == "reconnect") {
            meter.reconnect();
            std::cout << "ok";
        } else if (command == "expire") {
            uint64_t now;
            std::cin >> now;
            meter.expire(now);
            std::cout << "ok";
        } else if (command == "state") {
            std::cout << meter.depth() << " " << meter.dropped;
        } else {
            return 2;
        }
        std::cout << std::endl;
    }
}
