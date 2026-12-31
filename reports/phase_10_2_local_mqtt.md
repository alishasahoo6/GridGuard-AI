# Phase 10.2 · MQTT and virtual smart meters

31 December 2026 · [Phase 10.1](phase_10_1_telemetry_reliability.md) accepted

Eight virtual meters delivered 192 paced readings and 384 burst readings over authenticated MQTT. Every original packet in both runs matched its committed SQLite record. At the 95th percentile, publish-to-commit latency rose from 31.5 ms under pacing to 1.27 s during the unpaced burst. The burst exercised queueing on a single local writer. It does not establish a sustainable production rate.

## Start locally

Use Python from the project environment. The Windows run used Python 3.12.16, SQLite 3.54.1, Paho MQTT 2.2.0 and Eclipse Mosquitto 2.1.4. Paho was already in [requirements.txt](../requirements.txt). No new Python dependency is required. The benchmark uses `psutil` for optional process measurements when available.

This workspace has an extracted, ignored broker under `scratch/mqtt-tools/mosquitto/`. Its Windows x64 package matched the [WinGet manifest](https://github.com/microsoft/winget-pkgs/blob/master/manifests/e/EclipseFoundation/Mosquitto/2.1.4/EclipseFoundation.Mosquitto.installer.yaml). The installer was unpacked without registering or starting a Windows service. A fresh checkout needs [Eclipse Mosquitto](https://mosquitto.org/download/), including `mosquitto_passwd` and the companion libraries. Set `GRIDGUARD_MOSQUITTO_DIR` to a trusted binary directory or put the two programs on PATH. The explicit directory takes precedence over the local portable copy. Use the managed broker below. No separately running broker is needed.

From the repository root, run the following in PowerShell.

```powershell
.\venv\python.exe -B -m src.telemetry.live --devices 4 --interval-ms 1000 --port 18883
```

Stop with Ctrl+C or add `--duration 30` for a timed run. The service owns and stops its broker child on normal exit. Rerun the same command to resume the original device identities and sequences from `database/virtual-telemetry.sqlite3`. Keep the same meter count and interval. An incompatible schedule fails closed. The allowed range is 1–32 meters and 100–60,000 ms per interval. These settings bound input configuration, with no throughput guarantee. Validation uses disposable databases, leaving operator history untouched.

### Private API

The [read-only router](../src/api/routers/telemetry.py) reuses the existing local research authorization check. Use a separate terminal with the existing `GRIDGUARD_RESEARCH_TOKEN` supplied privately in its environment. Launch the API on loopback with proxy header processing disabled.

```powershell
.\venv\python.exe -B -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

From a local PowerShell session with the same authorized environment, read the following endpoints. Keep the key out of arguments, code, browser storage and logs.

```powershell
$headers = @{ Authorization = "Bearer " + $env:GRIDGUARD_RESEARCH_TOKEN }
$base = "http://127.0.0.1:8000/api/v1/telemetry/simulated/devices"
Invoke-RestMethod -Headers $headers -Uri $base
Invoke-RestMethod -Headers $headers -Uri "$base/SIM_CONS_001/events?after=0&limit=25"
```

- `GET /api/v1/telemetry/simulated/devices` returns current contact state, heartbeat and usable-data age indicators, sequence position, buffered count, expired slots, retry backlog and aggregate receipt counts.
- `GET /api/v1/telemetry/simulated/devices/{device}/events` returns finalized readings, heartbeats and inclusive gap ranges with a stable `next_after` cursor. The default limit is 50 and maximum is 100. A missing database gives 503, an unknown device gives 404. A quiet timer can finalize gaps even when a meter sends nothing.
- Each request uses a SQLite read-only URI and query-only transaction. API startup and reads never launch MQTT or create a telemetry database. Authorization runs before database access. Proxy headers, remote clients and disabled access are denied. Responses use `private, no-store`.

## Architecture

```text
VirtualStreamGenerator profiles → interval sampler → durable publisher outbox
                                                      ↓
                                      one Paho client per virtual meter
                                                      ↓  QoS 1
                               Mosquitto on 127.0.0.1 only, per-user ACL
                                                      ↓  QoS 1
                 timer → Phase 10.1 receiver ← persistent Paho subscriber
                                    ↓
                SQLite commit of state, observations, gaps and retry disposition
                                    ↓                               ↓
                        manual subscriber PUBACK             GET-only API
```

The [simulation](../src/telemetry/live.py) uses existing consumer profiles to generate interval energy, voltage, current and frequency. A daily profile mean supplies a synthetic load scale. Each interval has its own timestamp and value. Missing intervals remain gaps. The [v1 contract](../src/telemetry/schema.py) adds the distinct source `simulated_stream_meter` with origin `virtual_fleet`. This permits fast playback without changing the fixed three-minute diagnostic cadence. Only provisioned simulated stream sessions can enter this database. Device telemetry, historical daily data, electrical validation, CEEW and offline SGCC remain isolated. The operational scorer and existing simulation API do not consume this stream.

### Broker and transport

The [broker manager](../src/telemetry/broker.py) fixes the listener to IPv4 loopback. Its local port defaults to 18883. The host cannot be widened through configuration. Anonymous and retained delivery are disabled. A meter may write only its own two literal topics, for example `gridguard/telemetry/meters/v1/SIM_CONS_001/reading` and the corresponding `/heartbeat`. The subscriber can read these two topic families. The broker binds client identity to the authenticated username.

Every service launch creates fresh random broker credentials. An owner-only temporary directory holds the ACL, broker configuration and the password file converted in place by `mosquitto_passwd -U`. No passwords appear in command arguments. The directory is removed on normal exit. A supervised broker restart reuses the active credentials. Broker authentication is separate from the API key. The trusted local machine is the security boundary. Traffic is unencrypted on loopback. Never port-forward this setup or treat it as remote device provisioning.

The [Paho clients](../src/telemetry/mqtt.py) use MQTT 3.1.1 and callback API v2. Each owns its network loop. The receiver requests a persistent session and renews both subscriptions on every successful connection. Readiness requires a QoS 1 grant for both. Reconnect delay grows from one to five seconds. Each client limits in-flight messages to 20 and the outgoing queue to 128. The receiver handles a delivery synchronously before acknowledging it. Malformed input produces a count without retaining its raw bytes. A database failure disconnects the receiver and leaves the delivery unacknowledged.

### SQLite and restart behavior

The [journal](../src/telemetry/journal.py) serializes writes and uses WAL with full synchronous commits. The virtual publishers and subscriber share this one local database. All observations must arrive through MQTT. The publisher outbox is the local completion signal and retry source.

| Table | Durable state |
|---|---|
| `devices` | Session identity, cadence, separate producer counters, receiver time, next sequence, missing-slot counts, pending observations, recent packets and last heartbeat |
| `outbox` | Original bytes for up to 64 outstanding packets per device, committed with publisher progress before sending |
| `events` | Ordered readings, heartbeats and gap ranges. A unique device, kind and sequence key protects this fixed-session database. |
| `counts` | Delivery dispositions and errors, including duplicates, conflicts, malformed payloads and queue saturation |

A publisher PUBACK establishes broker acceptance. Only the subscriber transaction retires the matching outbox bytes. The transaction records the outcome, [receiver checkpoint](../src/telemetry/receiver.py) and any finalized events together. Buffered packets are durable before the original retry is removed. Terminal rejections such as a late arrival are counted. Future and outside-window packets remain eligible for retry. The local publisher retries outstanding packets after one second. QoS 1 can deliver more than once. The unique keys, sequence position and deduplication cache prevent repeated observations from being counted twice.

The live schedule allows five seconds of lateness, eight sequence positions and a 20 ms timestamp budget. The timer checks for expiry about every 200 ms. The device sends a heartbeat every two seconds. Contact becomes late after two seconds and offline after six. Freshness of measurements is tracked independently. Observed zeros, absent channels, explicit nulls and quality flags survive storage and retrieval.

Broker session queues are in memory. They can bridge subscriber downtime while Mosquitto is running. The SQLite outbox also survives loss of broker state. On startup, the service restores the same logical meter sessions. The simulator produces the current interval and leaves missed intervals for gap handling. Late messages cannot reopen a finalized gap. An extended disconnection can exhaust the queue or exceed the five-second deadline. Check the queue, dispositions and missing counts after any outage. There is no automatic event retention policy. Back up or archive history with SQLite-aware tools while the service is stopped.

## Real broker validation

Run these checks with the broker binaries available. They use isolated temporary SQLite files and ephemeral loopback ports.

```powershell
.\venv\python.exe -B -m unittest -v tests.test_mqtt_telemetry tests.test_telemetry_api
.\venv\python.exe -B -m src.telemetry.validation
```

The [validation runner](../src/telemetry/validation.py) writes only aggregate results to `artifacts/mqtt-local/phase-10-2/summary.json`. An unavailable broker skips the two broker-dependent unit tests. The validation command requires real binaries and fails if they are unavailable. **All 16 focused tests ran and passed here**, including both live tests. All 307 earlier regression checks passed. The frozen research checksums, electrical files, 100 Phase 9.3 files and six Phase 10.1 files matched.

| Exercise | Observed result |
|---|---|
| Authentication and topic restrictions | Anonymous login and a wrong password both failed. A meter's attempt to publish on its neighbor's topic did not reach the subscriber. |
| Delay and receiver restart | Sequence 1 was buffered before 0. A new Paho subscriber and reopened SQLite connection recovered the pending value and the broker-queued earlier delivery. |
| Broker restart | Stopped the broker with all clients connected, staged a new reading while offline, restarted it on the same port, reconnected and committed the retry. Stored order was 0, 1, 2. |
| Duplication and invalid input | Three retries were suppressed across pending, committed and heartbeat state. One malformed message was counted. An intentionally late packet left a single gap. |
| Inactivity | Observed offline state, then a fresh heartbeat restored online status. A skipped heartbeat sequence remained flagged. |
| Storage failures | A forced SQLite transaction failure rolled back the observation and cursor, retained the outbox entry and allowed successful replay. The receiver withheld acknowledgment on storage failure. |
| Whole service restart | Two separate Python processes shared an isolated database. All four sessions persisted. The second run retained the first 28 readings, reaching 68 unique readings with eight missed slots across shutdown. The authenticated API served reads during ingestion. |

The whole-service check also stopped the first process's managed broker child. The supervisor replaced it. OS socket inspection before and after replacement and in the second service process showed a single listener on `127.0.0.1:18883`. This was a separate smoke check from the timed study.

### Measured traffic and resources

Eight publisher workers used distinct MQTT clients and the same receiver. Paced traffic sent 24 readings per device at 250 ms intervals. Burst traffic sent a pre-generated backlog of 48 per device with no delay. Both used a 60-second recovery allowance to measure transport and commits without deliberately expiring the backlog. The tests exclude unrelated malformed and deliberately late deliveries. Each committed packet was compared byte for byte with its input.

| Metric | Paced | Burst |
|---|---:|---:|
| Issued / committed / lost | 192 / 192 / 0 | 384 / 384 / 0 |
| Elapsed seconds | 5.796 | 2.232 |
| Committed readings per second | 33.13 | 172.02 |
| Publish to commit p50 | 23.78 ms | 1,000.25 ms |
| Publish to commit p95 | 31.48 ms | 1,271.17 ms |
| Publish to commit p99 | 36.29 ms | 1,308.33 ms |
| Maximum | 37.09 ms | 1,313.03 ms |
| Database growth after WAL checkpoint | 192,512 bytes | 323,584 bytes |
| Growth per reading | 1,003 bytes | 843 bytes |
| WAL before final checkpoint | 4,128,272 bytes | 4,148,872 bytes |
| Python CPU time / sampled peak RSS | 1.20 s / 92.87 MiB | 2.05 s / 93.13 MiB |
| Mosquitto CPU time / sampled peak RSS | 0.08 s / 10.72 MiB | 0.11 s / 11.05 MiB |

Throughput uses elapsed time from releasing the workers through the last committed reading. The first batch is sent immediately, so the short paced average slightly exceeds the nominal 32 readings per second. A monotonic timer measures latency from just before Paho publication through the subscriber's committed transaction. This includes client, broker and writer queues. It excludes sampling and initial outbox staging. Python resource measurements include the workers, test harness and receiver. RSS samples taken about every 20 ms can miss brief peaks. The empty provisioned database was 49,152 bytes. WAL size is temporary, and page allocation makes short-run per-reading growth approximate.

No loss was observed in the two timed runs. Unpaced bursts pushed latency past the live retry interval, so saturation can cause extra duplicate traffic. Measurements describe one local host. They do not establish field reliability, encrypted transport performance, production capacity or hardware behavior. A physical fleet would need independent publisher storage and a durable completion protocol across machines.

**Await approval before Phase 10.3.**
