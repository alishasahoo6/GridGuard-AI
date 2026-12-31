# Phase 10.5 · End-to-end IoT validation

1 January 2027 · Phase 10.4 software and firmware accepted at `d8309d2`. Physical validation remains pending. [Phase 11 API contract](phase_11_telemetry_contract.md) prepared for review. Phase 11 requires approval.

## What the test established

Authenticated MQTT, SQLite and the diagnostic worker carried all **11,520** scheduled readings from 64 concurrent virtual meters over one three-minute window. Scheduled-to-calculation p95 was **771 ms**. Report p95 was **1.42 s** from the final reading's due time. Both queues drained. Results varied with producer scheduling. One 32-meter run missed 1,248 readings before first publication and correctly withheld all 32 decisions. Its separate repeat delivered 5,760 of 5,760.

The live system still has two material limits. A large, simultaneous backlog takes seconds to publish and process. A prolonged disconnect can exhaust the event-time allowance even with queue capacity available. The queue limits, clock tolerances, electrical rules and scoring policy are unchanged. These are single-host simulations, with no field accuracy or physical ESP32 claims.

## Start the existing services

Use PowerShell at the repository root. Follow [broker provisioning](phase_10_2_local_mqtt.md) for Mosquitto and its password tool, and [Phase 10.4 host prerequisites](phase_10_4_esp32_dc.md) for OpenSSL with `req -addext` and C++11 g++. The recorded host used Windows 11 x64, 12 logical CPUs, 15.3 GiB RAM, Python 3.12.16, SQLite 3.54.1, Mosquitto 2.1.4, Paho 2.2.0, FastAPI 0.166.0, Uvicorn 0.56.0 and psutil 7.1.3. No dependencies were added. Set `GRIDGUARD_MOSQUITTO_DIR` to the installed binary directory if the existing portable runtime or PATH is unavailable.

In the first terminal run the virtual AC service. Use the existing registered count and cadence for a previously provisioned database. A fresh session takes about three minutes to seal its first report.

```powershell
.\venv\python.exe -B -m src.telemetry.live --devices 8 --interval-ms 1000 --port 18883
```

In a second terminal supply the operator's existing `GRIDGUARD_RESEARCH_TOKEN` privately in the environment, then run the API on loopback. See the [private access guide](phase_7_9_research_api.md#using-the-local-api). Keep keys outside commands, logs, files under version control and browser storage.

```powershell
.\venv\python.exe -B -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Start at `GET /api/v1/telemetry/simulated/devices` with the operator bearer header. The [contract](phase_11_telemetry_contract.md) specifies request paths, schemas, pagination, provenance, clock semantics, units, lifecycle and errors. Stop each process with Ctrl+C. Preserve `database/virtual-telemetry.sqlite3` and `database/virtual-telemetry-diagnostics.sqlite3` together. Live operation is capped at 32 meters. The benchmark directly instantiates the same broker, MQTT clients, producer, journal and worker at 64 without raising the launcher limit.

## Reproduce the experiments

No live service or board is needed. Each benchmark starts a private broker on a temporary loopback port with generated credentials. Test stores are temporary. The [HTTP probe](../src/iot_validation/support.py) runs the two actual routers in a local Uvicorn thread with a temporary bearer. It fetches JSON over TCP and checks the private cache policy. It does not run a browser. The full application has separate regression coverage.

```powershell
$py = ".\venv\python.exe"
& $py -B -m unittest -v tests.test_iot_validation
foreach ($mode in "single", "grouped", "cached") {
    foreach ($meters in 8, 32, 64) {
        & $py -B -m src.iot_validation.load $mode $meters
        if ($LASTEXITCODE -ne 0) { throw "Burst validation failed" }
    }
}
foreach ($meters in 64, 32, 8) {
    & $py -B -m src.iot_validation.load live $meters
    if ($LASTEXITCODE -ne 0) { throw "Live validation failed" }
}
& $py -B -m src.iot_validation.load live 32 --trial 2
& $py -B -m src.iot_validation.recovery
& $py -B -m src.iot_validation.panel
& $py -B -m src.iot_validation.load cached 64 --trial 2
& $py -B -m src.iot_validation.load single 64 --trial 2
& $py -B -m src.iot_validation.load single 64 --trial 3
& $py -B -m src.iot_validation.load cached 64 --trial 3
```

[Load runs](../src/iot_validation/load.py) record `summary.json` and SHA-256 manifests under ignored `artifacts/mqtt-local/phase-10-5/<mode>-<meters>/`. Additional `--trial N` runs use a numbered suffix. The first 32-meter result here was preserved in `live-32-first` before the repeat. [Recovery](../src/iot_validation/recovery.py) records its own summary and [comparison](../src/iot_validation/panel.py) records the protocol, four local trial tables, metrics and manifest. A repeat of the same output name replaces its local results. Counts and accounting invariants are checked. Wall-clock performance, exact outage losses and credential material vary. Run benchmarks serially on an otherwise idle host for comparisons.

## Workload and timing definitions

* Each virtual meter has its own concurrent Paho connection and QoS 1 reading and heartbeat topics. The producer schedules meters in one process. The normal virtual fleet uses an authenticated, unencrypted loopback listener. TLS is exercised separately on the paired trials, access probes, AC overflow, process restart and DC transport. These scale numbers exclude TLS overhead.
* Sustained runs schedule 180 real-time one-second intervals per meter, heartbeats every two seconds and the live five-second lateness budget. The burst runner prepares 24 complete historical 180-second slots per meter, all ready together, with replay-only age limits. It interleaves clients in groups of up to 16 and allows four outstanding readings per meter. The two workloads perform different numbers of diagnoses per packet.
* A monotonic clock tracks readiness, first successful publish call, return from the SQLite receipt transaction and the diagnostic worker's post-commit callback. A reading and its closing investigation commit together. The reporting interval itself is excluded from the closing latency. Rates use first scheduled time through the final measurement commit, excluding setup, offline data preparation and HTTP reads. At 1 Hz the 180 due times span 179 seconds. Percentiles use nearest rank on matched IDs only. Missing observations receive no latency credit and are counted separately.
* One authenticated detail GET is submitted after the first meter's final investigation commits. The HTTP sample measures connection through JSON decoding. The end-to-HTTP sample includes readiness, transport, processing, dispatch and HTTP. One sample per run cannot estimate HTTP tail latency. Other meters can close later.
* Backlog peaks count reading IDs between stages, excluding heartbeats. SQLite outbox depth and unprojected journal rows are checked separately at drain. A publisher deficit includes scheduled slots that were skipped. It differs from a physical retry queue. Inter-stage p95s do not sum to the total p95.
* CPU is Python plus broker user and system time as percent of **one core** during the processing interval, including the worker and monitoring. The monitor samples process RSS and total SQLite directory size every 200 ms. Peaks can miss short spikes. Database sizes after close include schema and indexes. Disk peaks include WAL and shared-memory files. These figures exclude provisioning and do not predict long-term growth or power-loss behavior.

## Sustained delivery

| Meters | Slots due | Published and calculated | Gaps | Readings/s | Quiet reports | Withheld | Alerts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 1,440 | 1,440 | 0 | 8.04 | 8 | 0 | 0 |
| 32 first | 5,760 | 4,512 | 1,248 | 25.11 | 0 | 32 | 0 |
| 32 repeat | 5,760 | 5,760 | 0 | 32.05 | 32 | 0 | 0 |
| 64 | 11,520 | 11,520 | 0 | 63.85 | 64 | 0 | 0 |

The first 32-meter run lost 21.67% of scheduled opportunities. Every published ID reached a calculation. The deficits arose **before publication**. The fleet samples only the current slot when it wakes. A scheduler stall can therefore leave a range entirely unobserved. The exact host cause was not captured. A separate test jumps the producer clock from slot 0 to 40 and confirms that slots 1–39 remain gaps. Repeating the run in isolation recovered full coverage. Both results are retained. There is no continuous-service guarantee from one successful window.

Times below are milliseconds. “Calculation” includes persistence in the diagnostic store. “Close” starts with the due time of the last interval in the window. The two HTTP numbers are the request duration and total time from that due time for the probed device.

| Meters | Due → publish p95 | Publish → journal p95 | Journal → calculation p95 | Due → calculation p50 / p95 / p99 | Close p95 | HTTP / total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 50.1 | 49.8 | 26.7 | 64.4 / 100.9 / 129.2 | 164.8 | 124.0 / 290.2 |
| 32 first | 149.2 | 226.8 | 31.3 | 186.2 / 400.5 / 3,147.0 | 666.6 | 179.9 / 327.0 |
| 32 repeat | 145.9 | 215.4 | 24.2 | 191.8 / 365.5 / 405.6 | 734.8 | 188.1 / 336.6 |
| 64 | 285.2 | 484.0 | 28.4 | 383.3 / 771.3 / 889.8 | 1,420.7 | 290.4 / 482.6 |

## Burst latency and checkpoint reuse

All nine initial burst runs produced one quiet report per reading, **7,488 reports** in all, with zero missing readings or alerts. All work drained. Each mode offered 192, 768 and 1,536 readings. The journal uses WAL and full synchronous commits. `single` reconstructs the receiver from SQLite every time. `grouped` does the same with experimental publisher transactions of up to 16 packets. `cached` uses the retained [journal optimization](../src/telemetry/journal.py) and normal per-packet publisher commits.

| Mode | Meters | Reports/s | Total drain s | Ready → publish p95 ms | Publish → report p95 ms | Ready → report p95 ms | Peak awaiting receipt |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| single | 8 | 117.50 | 1.634 | 1,431.8 | 114.5 | 1,554.7 | 10 |
| grouped | 8 | 137.64 | 1.395 | 1,067.6 | 257.9 | 1,321.5 | 32 |
| cached | 8 | 138.71 | 1.384 | 1,149.4 | 167.0 | 1,322.1 | 21 |
| single | 32 | 126.88 | 6.053 | 5,554.1 | 148.7 | 5,648.4 | 18 |
| grouped | 32 | 137.78 | 5.574 | 4,144.2 | 1,138.3 | 5,253.3 | 128 |
| cached | 32 | 144.46 | 5.316 | 4,704.4 | 297.0 | 5,002.1 | 39 |
| single | 64 | 128.67 | 11.938 | 11,125.6 | 159.6 | 11,195.2 | 20 |
| grouped | 64 | 128.29 | 11.973 | 8,587.4 | 2,756.3 | 11,225.8 | 256 |
| cached | 64 | 141.71 | 10.839 | 9,650.8 | 678.5 | 10,196.4 | 86 |

Most end-to-end waiting preceded the publish call. Grouping writes filled all 256 allowed in-flight positions at 64 meters, caused 40 suppressed retries and gave no net improvement at that size. It stays confined to the benchmark. A PUBACK alone never retires an AC reading. Durable receipt or explicit disposition in the journal does.

The only runtime optimization retains up to 64 decoded checkpoints. A cache hit requires an exact match to the SQLite checkpoint read inside the transaction. The [receiver](../src/telemetry/receiver.py) copies mutable queues and deduplication state before work. A rollback or an independent writer cannot silently advance the authoritative state. Cold restarts decode from SQLite. Replays against the uncached implementation compare committed rows, including out-of-order arrivals, duplicates, partial input, heartbeat and clock rejection.

The initial cached bursts reduced total p95 by 15.0%, 11.4% and 8.9%, respectively. More work accumulated after publication. At 64 meters publish-to-report p95 rose from 160 to 678 ms. Time saved before publishing cannot be counted as an improvement in downstream tail latency.

Two further 64-meter trials reversed the order in the second pair, then restored it in the third. Each process started with a fresh store. All additional 6,144 readings were delivered once at the application level, with zero alerts or gaps. Each pair favored the cache on readiness-to-report p95. The median of three run-level p95s fell from 13.94 s to 12.70 s (8.9%). The median throughput rose from 103.90 to 115.39 reports/s. The spread between runs and the mixed ordering after publication warrant caution about extrapolating these savings.

| Trial | Order | Ready → report p95 s, single / cached | Publish → report p95 ms, single / cached | Suppressed duplicates, single / cached |
| --- | --- | ---: | ---: | ---: |
| 1 | single first | 11.195 / 10.196 | 159.6 / 678.5 | 0 / 0 |
| 2 | cached first | 13.942 / 12.701 | 2,018.9 / 1,644.4 | 29 / 40 |
| 3 | single first | 14.539 / 13.963 | 2,453.7 / 2,792.3 | 31 / 37 |

## Resource use and backlog

Peaks are counts of readings awaiting journal commit, awaiting projection and awaiting either after publication, measured independently. The last two columns show MiB. The principal live and cached burst workloads are listed here. Per-run summaries also contain the experimental policies and raw CPU seconds.

| Workload | Meters | Commit / projection / either | CPU % | Python / broker peak RSS MiB | Telemetry / diagnostics after close | Peak disk |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Live | 8 | 8 / 8 / 8 | 19.77 | 182.04 / 10.73 | 1.29 / 1.11 | 10.24 |
| Live | 32 first | 63 / 140 / 160 | 35.56 | 193.85 / 11.02 | 4.09 / 3.41 | 15.52 |
| Live | 32 repeat | 32 / 30 / 32 | 47.37 | 197.82 / 11.00 | 5.10 / 4.22 | 17.25 |
| Live | 64 | 63 / 57 / 64 | 83.78 | 212.52 / 11.30 | 10.16 / 8.38 | 26.18 |
| Burst | 8 | 21 / 9 / 25 | 146.14 | 181.66 / 10.74 | 0.23 / 0.97 | 8.09 |
| Burst | 32 | 39 / 21 / 43 | 143.42 | 191.11 / 10.96 | 0.77 / 3.66 | 12.17 |
| Burst | 64 | 86 / 29 / 97 | 143.47 | 203.12 / 11.22 | 1.50 / 7.23 | 16.45 |

The peak difference between scheduled and published counts was 8, 1,312, 32 and 64 for the live rows above. The bursts began with the entire offered load waiting. Final outbox and diagnostic backlog were zero in each run. No database compaction or pruning policy was added.

## Disconnection, clocks and restart

Eight AC meters continued scheduling at 1 Hz around a stopped broker. Reconnect time includes the stop and negotiation until the subscriber and all publishers were ready. Queue counts just before restart include readings and heartbeats. Finalized observations plus missing slots equal the schedule through the recovery snapshot.

| Stop s | Lateness s | Reconnected after s | Offline devices at stop end | Queued | Observed / scheduled | Gaps | Final outbox / backlog |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.6 | 5 | 1.219 | 0 | 16 | 48 / 48 | 0 | 0 / 0 |
| 10 | 5 | 11.297 | 8 | 48 | 74 / 128 | 54 | 0 / 0 |
| 10 | 20 | 11.265 | 8 | 96 | 128 / 128 | 0 | 0 / 0 |

All devices returned online. No outage produced an electrical alarm. These short trials verify transport and projection, with too little elapsed time for a full three-minute decision. Under default timing, 54 queued readings expired when gaps became final. Both longer stops expired 32 obsolete queued heartbeats. The 20-second trial also raised the paired age bound from 6 to 21 s through the existing schedule constructor. It retained more data at the cost of delayed missing-data detection. Neither a longer allowance nor a larger queue is enabled by default. Retention across minutes or power loss has not been demonstrated.

| Check | Injected condition | Verified result |
| --- | --- | --- |
| AC overflow | 64 stored retries, one rejected admission, another packet shifted by 100 ms | After reopen, 70 of 72 readings, six initially buffered, one inclusive gap at sequences 64–65. One quiet and one withheld report, no alert or invented power |
| Receiver and broker | Persistent subscription while receiver closed, reordered traffic, malformed input, late reading, duplicates, then broker restart | Sequences 0–2 stored once, three duplicate dispositions, one missing slot, offline status recovered, retry queue empty |
| Whole process | Two independently launched Python processes with new brokers, credentials, clients and database connections | Recovered one pending projection, one unsent packet and one buffered successor. A further retransmission produced one duplicate disposition. Both SQLite integrity checks passed |
| Quality gate | A 10 ms residual within 20 ms transport tolerance | Stored with `off_grid` and unusable time, null calculated power, insufficient evidence. An independent zero-valued interruption retained zero power |
| Lifecycle | Persistent sag, frequency excursion, contradictory evidence, normal service, recurrence and interruption | 16 focal investigations, five alerts across hypotheses, two sag episodes with 10 and 1 hits, three sag screen segments, all alerts recovered |

The first sag progressed from active/review to active/elevated, unverified/elevated, active/review and recovered/review. Incomplete evidence interrupted a screen without clearing the alert. A later sag received a distinct episode. The authenticated API linked measurements to journal events and report IDs, preserved cursors through empty pages, exposed both simultaneous hypotheses and both contradictory-case leads, and recorded supply interruption and recovery separately. The restart test uses orderly exits with deliberately pending work. It does not simulate torn writes, filesystem damage or a physical reset.

## Authentication and DC isolation

* The [broker](../src/telemetry/broker.py) binds to `127.0.0.1`. Temporary passwords and topic ACLs restrict each publisher to its own meter. The [TLS fixture](../src/telemetry/dc_validation.py) creates an ephemeral server certificate with a loopback IP SAN and requires server verification. The test rejected the untrusted certificate, anonymous login and an incorrect password. Two legitimate meters were accepted. No cross-device write or unauthorized read reached the recipient. An identity/topic mismatch and a DC payload were rejected at AC ingestion, and malformed JSON was counted separately. These checks cover the configured local listener, with no mutual TLS or production certificate provisioning claim.
* HTTP probes verified missing and invalid bearer denial, blocked forwarded and external-origin requests, read-only method enforcement, invalid page limits and absent DC resources. Another meter's report and alert history returned 404 under the wrong device route. Authorization uses the existing fleet-wide research key. ACLs separate MQTT clients. HTTP users with that key can read all simulated devices.
* The existing [C++ host driver](../firmware/esp32/host/exercise.cpp) sent ESP32-compatible packets through a Paho transport adapter to the dedicated TLS receiver. Nine readings persisted once. Six had valid DC V/A/W and three had integrable interval energy. At 5 V and 0.1 A the stored power was 0.5 W. The first sample lacked interval energy. Sensor failures remained null, and valid zeros remained zero. A lost receipt, duplicate, reconnect, subscriber restart and simulated boot change left one duplicate, one rejected retired-session packet and no pending work.
* A separate accelerated offline exercise submitted 24 samples to the volatile firmware ring and replayed the surviving 16 directly to the DC journal. It recorded eight missing slots. Mock and physical origins and SQLite stores stay separate. DC lacks AC frequency, harmonics, reactive power and power factor. No AC diagnoses, alerts or public DC routes are generated from it. Wi-Fi, board MQTT, INA219 accuracy, wiring, NVS and power interruption on hardware remain unverified. No hardware was purchased or connected.

## Paired offline and streaming diagnoses

[Four new configurations](../src/iot_validation/panel.py) pair seeds 139, 163, 181 and 211 with 2, 3, 5 and 7 focal slots. The comparison checks disjoint seeds against Phase 9.3 preview and held-out configurations and the Phase 10.3 panel. Each condition has 48 labelled simulations from the unchanged meter catalogue. Each seed contributes eight primary positives, three controls (normal, vacant, near voltage) and one blackout of data. Restoration uses one interval. Observations include 120 preceding slots and one following boundary slot. Report selection uses the focal end before the boundary sample. No thresholds or labels were adjusted to match the results.

For each condition the frozen offline engine receives the original raw series. Twelve concurrent AC clients per configuration deliver corresponding v1 packets over authenticated TLS. The replay uses historical event-time allowances and advances the final watermark to expose any gaps. Every stored sequence and gap is compared to the original schedule. The skew condition retains original sequence positions and shifts the focal timestamps by 60 seconds. The missing-input trial removes the whole focal reading range. Both retain the original gaps without interpolation. A fresh authenticated HTTP request obtains each investigation for comparison.

Coverage is the fraction of all trials with a decision, including quiet screens. Conditional top-k accuracy uses **covered primary positives only**. Overall accuracy gives withheld positives zero credit. Exact ties split credit uniformly over the available rank positions. Blackouts count toward abstention and never enter control or primary denominators. A false alarm is any ranked hypothesis in a labelled control. The separate alert query checks whether those controls ever opened an alert. Agreement compares outcome and the full ordered list of rank, hypothesis, severity and evidence points. It does not require identical session-specific hashes.

| Inputs | Decisions / 48 | Abstentions | Positive coverage | Conditional top-1 / top-3 | Overall top-1 / top-3 | False alarms / covered controls | Controls with alerts / 12 | Outcome / ranking matches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Clean | 44 (91.67%) | 4 | 32/32 | 93.75% / 100% | 93.75% / 100% | 0/12 | 0 | 48 / 48 |
| Noise | 44 (91.67%) | 4 | 32/32 | 84.38% / 87.50% | 84.38% / 87.50% | 3/12 | 3 | 48 / 48 |
| Missing | 0 (0%) | 48 | 0/32 | Undefined | 0% / 0% | Undefined (0 covered) | 0 | 48 / 48 |
| Clock +60 s | 0 (0%) | 48 | 0/32 | Undefined | 0% / 0% | Undefined (0 covered) | 0 | 48 / 48 |

In clean cases, frequency deviation tied with undervoltage four times. With noise, two such ties remained. Four primary sags were missed because 207.213 V and 207.988 V moved inside the band for the ordinary and high-current scenarios. The two high-current cases still raised abnormal loading. Near-limit controls moved to 256.078 V, 203.576 V and 254.408 V and generated the three false alerts. No ordinary normal or vacant control raised an alert. The agreement check therefore reproduces both successes and mistakes. Clock rejection affected **174** packets. The 96 missing or skewed trials offer no conditional accuracy estimate.

These metrics concern synthetic AC meter windows only. The suite does not score real CEEW evidence, physical or mock DC readings, network-level diagnostics or SGCC predictions. Frozen models remain offline. No retraining, policy change or frontend implementation occurred.

## Verification and handoff

All **13 focused tests** passed. The full suite includes them. All **587 tests** across 59 modules passed, with 468 in the application environment and 119 in the existing isolated research environment. No tests were skipped. Run the split below from the root with the same provisioned environments and local data. It invokes unit tests only, including temporary synthetic fixtures.

```powershell
$all = @(Get-ChildItem tests -Filter 'test_*.py' -File)
$advanced = @($all | Where-Object { $_.BaseName -match '^test_research_phase_7_[234578]' } | ForEach-Object { "tests.$($_.BaseName)" })
$application = @($all | Where-Object { $_.BaseName -notmatch '^test_research_phase_7_[234578]' } | ForEach-Object { "tests.$($_.BaseName)" })
.\venv\python.exe -B -m unittest -v @application
if ($LASTEXITCODE -ne 0) { throw "Application tests failed" }
$env:NUMBA_CACHE_DIR = Join-Path (Get-Location) 'scratch\phase105-numba'
.\scratch\phase72-env\Scripts\python.exe -B -m unittest -v @advanced
if ($LASTEXITCODE -ne 0) { throw "Research regressions failed" }
```

Integrity checks matched the research archive locks and pins, 15 earlier electrical artifacts, six Phase 9.2 files, the [Phase 9.3 lock](../config/phase_9_3_frozen.json) and all 100 Phase 9.3 files, Phase 10.1 baseline and replay manifests, the Phase 10.2 summary and the Phase 10.3 manifests. The Phase 10.5 manifests were checked locally. Databases, comparison ledgers, diagnostic exports, certificates, keys and generated artifacts remain outside Git.

Use the [project handoff](project_status_handoff.md) and [frontend integration contract](phase_11_telemetry_contract.md) for review. **Await approval before Phase 11.**
