# Phase 10.4 · ESP32 and INA219 DC meter prototype

31 December 2026 · [Phase 10.3](phase_10_3_live_diagnostics.md) accepted

**Both ESP32 images compiled and linked.** The shared C++ code ran on a host and sent v1 packets through an authenticated TLS Mosquitto session using a Paho transport adapter. No serial device was detected. No board was flashed, powered or purchased. Sensor accuracy, Wi-Fi, ESP-MQTT on the board, flash persistence and wiring remain physically unverified.

## What was validated

| Layer | Result | Boundary |
|---|---|---|
| Mock firmware | ESP32 image built, 47,532 B static RAM (14.5%), 898,545 B flash (68.6%) | Compiled with empty credentials |
| INA219 firmware | ESP32 image built, 47,860 B static RAM (14.6%), 918,001 B flash (70.0%) | Includes Wire, Wi-Fi, TLS MQTT and NVS code |
| Portable C++ | Sensor conversion, timing, energy, JSON, receipt and retry assertions passed | Scripted I²C registers and mock samples on the host |
| Authenticated TLS MQTT | Broker stop, two client reconnects, receiver restart, lost receipt and simulated boot change passed | Real loopback Mosquitto, Paho and SQLite. The ESP32 radio and MQTT stack were compiled only |
| Hardware | Pending | No claim of electrical accuracy, field safety certification or board runtime reliability |

The compiler reported 327,680 B of RAM and a 1,310,720 B application partition. Static RAM excludes peak heap, task stacks and the live TLS session. Image sizes can change with credentials or a different toolchain. The test build used PlatformIO Core 6.1.18, Espressif32 6.10.0, Arduino-ESP32 2.0.17, Xtensa GCC 8.4.0 and the `esp32dev` board profile. The application Python environment and dependency lists were left intact.

## Build and reproduce without a board

Use PowerShell at the repository root. [PlatformIO's ESP32 platform](https://docs.platformio.org/en/latest/platforms/espressif32.html) supplies Arduino, Wire, Wi-Fi, Preferences and ESP-MQTT. The [project configuration](../firmware/esp32/platformio.ini) pins the platform and builds both profiles by default. These commands keep the tools in ignored workspace storage. Skip environment creation and installation if already present.

```powershell
.\venv\python.exe -B -m venv .\scratch\esp32-tools
$pio = ".\scratch\esp32-tools\Scripts\python.exe"
$env:PLATFORMIO_CORE_DIR = Join-Path (Get-Location) "scratch\pio-core"
& $pio -m pip install platformio==6.1.18
& $pio -m platformio run --project-dir .\firmware\esp32 -j 4
& $pio -m serial.tools.list_ports
```

The images stay in `firmware/esp32/.pio/build/mock/` and `firmware/esp32/.pio/build/ina219/`. The build works with blank settings. The firmware then stays disabled. Keep all binaries private, especially after adding credentials.

For the [host exercise](../src/telemetry/dc_validation.py), use the existing Paho 2.x environment, a C++11 `g++` compiler, OpenSSL CLI with `req -addext`, and [Mosquitto and its password tool](phase_10_2_local_mqtt.md). The verified host used MinGW GCC 6.3.0 and Mosquitto 2.1.4. Run the following commands.

```powershell
.\venv\python.exe -B -m src.telemetry.dc_validation
.\venv\python.exe -B -m unittest -v tests.test_esp32_dc
```

The standalone exercise requires all three tools. The unittest integration case reports a skip if one is unavailable. A successful run here included the integration case. The exercise uses an isolated temporary SQLite store, an ephemeral loopback port, one-use credentials and a short-lived TLS certificate. It leaves the virtual AC fleet and its saved history alone. It does not start a listener on any LAN interface.

## Measurement and transport design

```text
INA219 via Wire  ─┐
                  ├─ DC samples → power and interval energy → bounded queue
mock registers ───┘                                              ↓
                                     Wi-Fi → TLS MQTT QoS 1 → private Mosquitto
                                                                  ↓
                          v1 decoder → provisioned receiver → DC SQLite commit
                                            ↑                     ↓
                         device retires the head ← scoped receipt topic
```

### DC sensor and energy

The [INA219 driver](../firmware/esp32/include/ina219.h) triggers one paired 12-bit conversion per second at I²C address `0x40`. It polls conversion readiness with a bounded wait and reads the bus and signed shunt registers. The hardware setup assumes a **0.100 Ω shunt** marked R100. The bus register measures load-side voltage referenced to ground. Each bus count after the three status bits represents 4 mV. Each signed shunt count represents 10 µV, or 0.1 mA at that resistance. These conversions use raw registers and the configured shunt. See the [TI INA219 datasheet, sections 8.5–8.6](https://www.ti.com/lit/ds/symlink/ina219.pdf).

The [shared meter](../firmware/esp32/include/meter.h) calculates instantaneous DC load power as `V × A`. It estimates interval energy in kWh as `(previous W + current W) × elapsed ms / 7,200,000,000`. Both endpoints must be valid and adjacent. The first sample, sequence gaps, sensor errors and a new session break the integral. There is no interpolation across unknown readings. A zero remains a measurement. A power change within the sample interval is unresolved.

The prototype accepts one-way readings from 0 to 5.5 V and 0 to 0.2 A. These software gates do not provide electrical protection. I²C failures, not-ready timeouts, overflow and out-of-range inputs produce null values with invalid quality. Reverse current produces null values marked suspect. Unsupported or missing input never selects the mock sensor automatically.

| Quantity | v1 wire value | DC event storage |
|---|---|---|
| Voltage and current | `voltage` in V, `current` in A | `voltage_v` and `current_a` |
| Instantaneous DC power | Calculated at the device. The existing v1 channel list has no watts field | `power_w` derived from the same valid V and A pair |
| Interval energy | `energy` in kWh, null if unavailable | `energy_kwh` |
| Frequency | `frequency` in Hz with `value=null` and `quality=invalid` | Unavailable |
| Harmonics, reactive power and power factor | Absent from v1 | Explicit unsupported flags, no numeric values |

Each DC reading stores all four AC-specific limitations as unsupported flags in addition to the receiver's channel flags. The gateway preserves the normalized v1 packet, measured timestamp, receipt time, boot identity and sequence range. Missing ranges are compact gap rows. Counts record rejected packets without logging their bodies.

### Identity, ordering and restarts

The [ESP32 application](../firmware/esp32/src/main.cpp) uses [Espressif time synchronization](https://docs.espressif.com/projects/esp-idf/en/v4.4.7/esp32/api-reference/system/system_time.html) and [Preferences](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/preferences.html). It waits for an SNTP callback before starting TLS or sampling. The device uses UTC Unix milliseconds with a one-second nominal reading cadence and five-second heartbeat cadence. Heartbeats have a separate sequence, zero interval and empty measurements.

A session ID combines a boot generation reserved in NVS with the scheduled first UTC second, for example `dc3_1767225600000`. The counter advances once per new session. The [DC journal](../src/telemetry/dc.py) binds one device, source and origin to a database. It accepts a new session only with a higher generation, a later non-overlapping start and valid incoming evidence. It closes the prior schedule, releases any acknowledged buffered readings and preserves holes. A delayed prior generation cannot reopen it. After erasing NVS, provision a new device identity and database or restore the known matching state. Preserve old history.

| Profile | Account example | Source | Origin | Local store |
|---|---|---|---|---|
| Mock | `MOCK_DC_001` | `simulated_stream_meter` | `esp32_mock_dc` | `database/esp32-MOCK_DC_001.sqlite3` |
| Sensor | `DC_001` | `device_meter` | `esp32_ina219_dc` | `database/esp32-DC_001.sqlite3` |

Mock and physical profiles have separate accounts and stores. Device suffixes are uppercase letters and digits, with a maximum total length of 32. The virtual journal and live AC adapter reject DC profiles. The existing AC screens, research archives, scoring and dashboards never consume these observations.

The meter requests SNTP refresh every minute. Its clock budget of 150 ms is an engineering assumption pending measurement on a board. It allows up to 100 ms of conversion and scheduling delay and sends the actual observation time. The receiver allows 250 ms including the clock budget. Sampling pauses after ten minutes without a fresh sync. A larger clock step against monotonic time suspends delivery until another sync starts a new session. Late conversions leave gaps.

### Reliable delivery

The firmware uses [ESP-MQTT](https://docs.espressif.com/projects/esp-idf/en/v4.4.7/esp32/api-reference/protocols/mqtt.html) with TLS server verification, username and password authentication, non-retained QoS 1 messages, Wi-Fi reconnect and MQTT resubscription. The [gateway](../src/telemetry/dc_mqtt.py) subscribes only to the configured reading and heartbeat topics. The backend reuses the [v1 decoder](../src/telemetry/schema.py), [receiver](../src/telemetry/receiver.py) and Paho connection logic. A 32-slot receiver window, 20-second lateness deadline and 21-second age limit bound delayed delivery.

- The device keeps 16 readings in RAM, retires the oldest at capacity and expires entries past the receiver deadline. Heartbeats describe current contact and are never replayed from the reading ring. The client also suspends new enqueue operations when its MQTT outbox reaches 2 KiB.
- A broker PUBACK establishes transport acceptance. The gateway sends a separate `session_id/sequence` receipt after it commits a reading or pending packet and its receiver checkpoint in SQLite. The device matches the entire receipt against its oldest reading. Missing receipts trigger a retry with the same identity, timestamp and bytes. Duplicates return the same receipt. Conflicts receive none.
- Receiver restart restores pending and recent packets from SQLite. A device reset loses readings still in RAM and starts another generation. Power loss before the first successful transmission can leave no record of that boot. Bounded buffering cannot provide unlimited outage recovery.

## Proposed bench setup for later physical validation

**Use only a current-limited, isolated low-voltage DC bench supply. Keep the entire assembly away from household mains, distribution panels and utility wiring.** The INA219 breakout shares its ground with the ESP32. It provides no safety isolation. Use a resistive dummy load, avoid batteries and inductive loads, and disconnect USB and the test supply before changing connections.

| Proposed component | Purpose |
|---|---|
| Classic ESP32-DevKitC with ESP32-WROOM-32, USB data cable | `esp32dev` target, USB power and serial |
| INA219 breakout with 0.100 Ω shunt, 3.3 V-compatible I²C, default address 0x40 | High-side DC measurement |
| Isolated 5 V DC bench source with current limit, 100 Ω resistor rated at least 1 W | At 5 V the nominal load takes 50 mA and dissipates about 0.25 W. Set the current limit to 0.1 A before enabling output |
| Insulated leads, secure terminals and a reference DC multimeter | Continuity, polarity and comparison checks |
| Isolated test Wi-Fi network, private TLS broker and reachable time server | Board communication, independent of the virtual fleet |

No purchases are required for the software checks. Confirm the exact breakout's shunt value, jumper settings and pull-up connections before energizing it. Use the [Espressif DevKitC guide](https://docs.espressif.com/projects/esp-idf/en/v4.4.7/esp32/hw-reference/esp32/get-started-devkitc.html), [Arduino-ESP32 I²C reference](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/i2c.html) and [Adafruit's INA219 wiring guide](https://learn.adafruit.com/adafruit-ina219-current-sensor-breakout/wiring) alongside the board-specific schematic.

| From | To |
|---|---|
| ESP32 3V3 | INA219 VCC and I²C pull-ups to 3.3 V only |
| ESP32 GND | INA219 GND and isolated test supply negative |
| ESP32 GPIO21 / GPIO22 | INA219 SDA / SCL respectively |
| Test supply positive | INA219 VIN+ |
| INA219 VIN− | One end of the load resistor |
| Other end of the load resistor | Test supply negative |

Keep the shunt in series with the positive load lead. Connecting VIN+ and VIN− directly across the supply would short it through the shunt. Use USB as the board's sole power input. Never feed the test supply into GPIO or the board power pins. Keep the resistor clear of heat-sensitive material. Check wiring and polarity with all power removed, then power USB first and enable the current-limited load last. Stop if current limiting, abnormal heat or unstable connections occur.

### Optional private lab broker

The Phase 10.2 loopback listener remains private to the host. A separate board cannot reach the host using `127.0.0.1`. For future board tests use a dedicated, firewalled broker on an isolated lab subnet. Bind only to the broker's private interface and restrict inbound access to the intended ESP32 and gateway. Disable port forwarding and public access. Do not change the existing virtual service.

Use an operator-managed CA and server certificate whose subject alternative names cover the board's private DNS name and the gateway's private IPv4 address. Keep the CA signing key offline and server key on the broker. The gateway verifies the IP address. Configure the board with the matching host name and CA certificate. The following example assumes the lab broker owns `192.168.50.10`. Replace that example with the actual private address. Keep broker files in a protected directory outside the repository. See the [Mosquitto configuration reference](https://mosquitto.org/man/mosquitto-conf-5.html).

```text
listener 8883 192.168.50.10
allow_anonymous false
password_file passwd
acl_file acl
use_username_as_clientid true
retain_available false
max_qos 1
message_size_limit 4096
certfile server-chain.pem
keyfile server.key
tls_version tlsv1.2
```

For the mock profile use these ACLs. For the sensor profile replace all four references to `MOCK_DC_001` in the device section and all matching reader paths with `DC_001`. Use one active receiver account and one profile per lab broker.

```text
user gridguard_receiver
topic read gridguard/telemetry/meters/v1/MOCK_DC_001/reading
topic read gridguard/telemetry/meters/v1/MOCK_DC_001/heartbeat
topic write gridguard/telemetry/meters/v1/MOCK_DC_001/receipt

user MOCK_DC_001
topic write gridguard/telemetry/meters/v1/MOCK_DC_001/reading
topic write gridguard/telemetry/meters/v1/MOCK_DC_001/heartbeat
topic read gridguard/telemetry/meters/v1/MOCK_DC_001/receipt
```

Provision unique strong account credentials interactively using [mosquitto_passwd](https://mosquitto.org/man/mosquitto_passwd-1.html). Use `-c` only when creating a new file because it overwrites existing accounts. From the protected directory with the ACL, configuration and TLS files in place, an operator can start the broker with these commands.

```powershell
if (-not (Test-Path -LiteralPath .\passwd)) { mosquitto_passwd -c passwd gridguard_receiver }
mosquitto_passwd passwd MOCK_DC_001
mosquitto -c broker.conf
```

Keep the receiver password private in `GRIDGUARD_DC_READER_PASSWORD`. Use a separate shell at the repository root. Point `GRIDGUARD_DC_CA` at the trusted CA certificate file. Start the mock gateway first.

```powershell
.\venv\python.exe -B -m src.telemetry.dc_mqtt --mode mock --device MOCK_DC_001 --host 192.168.50.10 --port 8883 --ca $env:GRIDGUARD_DC_CA
```

For the sensor profile, stop the mock gateway and use `--mode ina219 --device DC_001` with the corresponding dedicated broker account and ACL. The client opens no listener. Never share broker credentials with the research API or put tokens into shell arguments.

### Configure and flash a board when available

1. Confirm the board variant, USB serial driver and port. Keep the load disconnected. Copy [config.example.h](../firmware/esp32/include/config.example.h) to `firmware/esp32/include/local_config.h`. Populate Wi-Fi details, trusted SNTP server, private host, broker port, PEM CA and the selected device's own MQTT password. For the CA certificate, use a C++ raw string such as `R"PEM(...)PEM"` and replace the dots with the full PEM text. Use an account that matches the selected mode. Never put a server private key on the board.
2. Keep the local header and generated images private. This prototype embeds credentials in flash. Access to a device or its binaries can expose them. Use isolated development credentials and rotate them after tests. The prototype does not enable flash encryption or secure boot.
3. Use the `$pio` and `PLATFORMIO_CORE_DIR` setup from the build section. Replace `COM7` with the actual serial port. A clean rebuild after configuring the header prevents stale settings. The upload command writes to the selected board and was not run in this phase. See the [PlatformIO run options](https://docs.platformio.org/en/latest/core/userguide/cmd_run.html) and [Espressif boot instructions](https://docs.espressif.com/projects/esptool/en/latest/esp32/advanced-topics/boot-mode-selection.html).

```powershell
& $pio -m platformio run -d .\firmware\esp32 -e mock -t clean
& $pio -m platformio run -d .\firmware\esp32 -e mock -t upload --upload-port COM7
& $pio -m platformio device monitor --port COM7 --baud 115200
```

4. Confirm the mock session starts after time sync, MQTT subscribes, and the queue drains. Serial status reports sensor availability and queue counts. Verify the local events in the mock database with read-only access. Stop the monitor before another upload.
5. After the bench review, follow the same commands with `-e ina219` and the sensor profile. Compare load-side bus voltage and the drop across the known shunt with reference measurements. Validate power and elapsed energy against a known load. Repeat with the sensor disconnected, network off, receiver restarted and board power cycled. Check the generation changes, missing intervals, unavailable quality and duplicate suppression. Record instrument uncertainty before claiming accuracy.

## Validation results

The [native driver](../firmware/esp32/host/exercise.cpp) compiled the production headers and exercised a scripted sensor bus, C++ clock guard, bounded queue, receipt parser, power calculation, energy integral, v1 serializer and mock sensor. It supplies bytes to Paho over standard input and output. The test sends those bytes unchanged over MQTT. The C++ code processes returned receipts. Host transport replaces the ESP32 network stack only in this test.

| Exercise | Observed result |
|---|---|
| Nominal and zero | 5.000 V × 0.1000 A gave 0.5 W and approximately 0.000000138889 kWh over one second. Zero current and zero voltage remained numeric |
| Fault injection | Read/write failure, readiness timeout, overflow, out-of-range and reverse-current paths passed. The three injected bad MQTT samples had null V, A, W and kWh |
| Clock and sequence | Unset time, expired synchronization, forward and backward steps, delayed conversion, sequence gaps, wrong session receipt and duplicate sample assertions passed |
| Accelerated outage | 24 source slots, 16 queued readings and eight oldest evictions. The restarted receiver finalized 16 readings and eight explicit missing slots |
| Live TLS broker stop | One deliberate lost receipt and three further samples left four pending. Both clients connected twice, recovered and drained the queue |
| Persistence | Receiver restart, identical duplicate and simulated boot change produced nine unique readings, one heartbeat, one duplicate classification and one retired-session rejection. Six readings had valid power and three had integrable energy |
| Access and isolation | Invalid topics, QoS, units, retained data, clock evidence, account mismatches, unsupported frequency values and AC routing failed closed. A forced transaction failure produced no receipt |

The TLS run exercised the mock source. The physical source contract was checked only with isolated fixtures. The board, private LAN deployment and actual electrical signals remain unverified. Timing in the broker exercise depends on local process scheduling.

All **13 focused tests and 342 regressions passed**, including the real broker exercise. The regression command is the [Phase 10.3 combined suite](phase_10_3_live_diagnostics.md#regression-and-preservation) with `tests.test_esp32_dc` added. Existing Starlette TestClient and pandas CSV compatibility warnings remain. Research pins, prior electrical files, the Phase 9.3 design and code lock, all 100 saved Phase 9.3 outputs, all six Phase 10.1 outputs, the Phase 10.2 benchmark and the three Phase 10.3 manifests matched.

No model retraining, changes to electrical calculations, operational scoring or frontend edits. Only the AC admission checks changed to reject the DC profile. Keep SGCC offline, CEEW separate and all device databases and credentials local.

**Await approval before Phase 10.5.**
