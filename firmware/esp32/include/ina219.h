#pragma once
#include "meter.h"

namespace dc {

// Trigger one paired 12-bit shunt and bus conversion, 16 V bus range,
// +/-40 mV shunt range. Read raw registers, independent of calibration RAM.
constexpr uint16_t trigger = 0x019b;
constexpr uint8_t address = 0x40;

template<class Bus>
Sample readIna219(Bus &bus) {
    if (!bus.write(0x00, trigger)) return {Status::io, 0, 0};
    uint16_t voltage, raw;
    for (unsigned i = 0; i < 6; ++i) {
        bus.waitMs(1);
        if (!bus.read(0x02, voltage)) return {Status::io, 0, 0};
        if (!(voltage & 2)) continue;
        if (!bus.read(0x01, raw)) return {Status::io, 0, 0};
        return convert(voltage, int16_t(raw));
    }
    return {Status::notReady, 0, 0};
}

}  // namespace dc
