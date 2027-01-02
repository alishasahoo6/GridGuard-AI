# ESP32 and INA219 bench plan

[Implementation and private broker instructions](../reports/phase_10_4_esp32_dc.md) · [Firmware](../firmware/esp32/) · [DC gateway](../src/telemetry/dc_mqtt.py)

**Physical validation is pending.** Both `esp32dev` profiles compile and link. The host harness exercised shared C++ and a Paho transport through a real authenticated TLS broker. The board's Wi-Fi, ESP-MQTT implementation, flash, sensor and electrical performance still require bench tests. The checked-in configuration disables the radio. No hardware purchase, connection or flash is part of the software audit.

## Reproduce the software checks

Use the local application environment, a C++11-capable `g++`, OpenSSL with `req -addext` and [Mosquitto](setup.md#run-the-simulated-ac-fleet). Use an independent PlatformIO environment. Skip creation and installation for an existing toolchain.

```powershell
.\.venv\Scripts\python.exe -m venv scratch\esp32-tools
$pio = '.\scratch\esp32-tools\Scripts\python.exe'
$env:PLATFORMIO_CORE_DIR = Join-Path (Get-Location) 'scratch\pio-core'
& $pio -m pip install --upgrade pip
& $pio -m pip install platformio==6.1.18
& $pio -m platformio run --project-dir firmware\esp32 -j 2
.\.venv\Scripts\python.exe -B -m src.telemetry.dc_validation
```

The [PlatformIO configuration](../firmware/esp32/platformio.ini) pins Espressif32 6.10.0. Both `mock` and `ina219` should succeed. The host check expects nine unique readings, one duplicate, two publisher and receiver connections each, and zero remaining backlog. The 24-entry volatile ring overflow experiment preserves 16 readings and records eight missing slots. RAM queue contents can disappear on reset.

## Proposed isolated DC setup

**Use only a current-limited, isolated low-voltage DC source. Never connect to mains, a distribution board or utility wiring.** The sensor and controller share ground. The breakout provides no safety isolation. Disconnect USB and test power before changing wiring. Have a qualified person verify the actual board, shunt, jumpers, pull-ups and supply isolation.

Use a classic ESP32-DevKitC with USB data cable, a 3.3 V-compatible INA219 breakout with a verified R100 (0.100 Ω) shunt at address `0x40`, insulated leads, a reference multimeter and a 100 Ω resistive load rated at least 1 W. The proposed test is 5 V with the current limit set to 0.1 A before enabling output. The load should draw approximately 50 mA and dissipate 0.25 W. Keep it away from heat-sensitive materials.

| Connection | Destination |
|---|---|
| ESP32 3V3 | INA219 VCC and I²C pull-ups to 3.3 V only |
| ESP32 GND | INA219 GND and isolated source negative |
| ESP32 GPIO21 / GPIO22 | SDA / SCL respectively |
| Source positive | INA219 VIN+ |
| INA219 VIN− | Load resistor |
| Other resistor end | Source negative |

The shunt belongs **in series** with the positive load lead. Placing it across the supply creates a short. Use USB alone to power the ESP32. Keep the test supply off the board power pins and GPIO. Verify polarity and continuity with power removed. Power USB first and enable the isolated load last. Stop on heat, unexpected current limiting or unstable connections.

Confirm against the [Espressif DevKitC guide](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html), [TI INA219 datasheet](https://www.ti.com/lit/ds/symlink/ina219.pdf), [breakout wiring reference](https://learn.adafruit.com/adafruit-ina219-current-sensor-breakout/wiring) and the exact module schematic.

## What the device should report

The [driver](../firmware/esp32/include/ina219.h) measures load-side bus voltage and signed shunt voltage. Divide shunt voltage by verified resistance for current. Instantaneous DC load watts equal V × A. The [meter](../firmware/esp32/include/meter.h) estimates interval kWh as `(previous W + current W) × elapsed ms / 7,200,000,000`. It needs adjacent valid samples. The first sample, a gap, invalid reading or new session breaks integration. Preserve observed zero. Frequency is null. AC power factor, reactive power and harmonics are unavailable.

The firmware waits for clock synchronization. A new boot generation in nonvolatile storage and the first scheduled UTC second identify a session. A per-device receipt follows gateway commit. Unacknowledged packets may retry. The receiver rejects retired sessions. Test boot history before reusing an identity after any NVS reset.

A board cannot use the host's loopback broker. Use a **separate** isolated lab network, firewalled private TLS broker, trusted time source, certificate matching the broker identity, topic ACLs and distinct device and gateway accounts. Follow the [private setup and commands](../reports/phase_10_4_esp32_dc.md#optional-private-lab-broker). Copy [the example](../firmware/esp32/include/config.example.h) to ignored `local_config.h` only on the authorized build host. Keep credentials, certificates, serial output and compiled images private.

## Physical acceptance checklist

No box below is signed off. Record firmware revision, instrument identification, test conditions, agreed tolerances, measured errors, disconnect duration and any omitted samples in a private bench log.

- [ ] Confirm the board, USB data link, voltage levels, supply protection, shunt and wiring with a second reviewer.
- [ ] Build and flash the mock profile under separate bench authorization. Verify Wi-Fi, time sync, TLS trust, topic scope, serial behavior and the dedicated `MOCK_DC_001` store.
- [ ] With the correct receiver and account, flash the sensor profile. Confirm address, conversion readiness, polarity and actual `DC_001` origin. Mock and physical stores must remain separate from AC diagnostics.
- [ ] Compare no-load and multiple known resistive loads with a reference meter. Quantify offsets, drift and repeatability for V, A, W and integrated kWh against predeclared tolerances.
- [ ] Verify unavailable channels, sensor-disconnect behavior and gaps using safe, de-energized changes. No invalid interval may contribute invented energy.
- [ ] Exercise broker and Wi-Fi outages, reconnect, receipt loss, duplicates, queue overflow and gateway restart. Reconcile observations and missing ranges.
- [ ] Check cold boots, reset and controlled power interruption. Verify NVS generation continuity, loss of volatile state, clock recovery and rejection of old packets.
- [ ] Run a sustained test, inspect heap, reconnects, thermal behavior and time drift, and reconcile the final SQLite records. Document unresolved errors before considering any broader use.
