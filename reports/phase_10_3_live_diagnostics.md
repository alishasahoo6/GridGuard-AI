# Phase 10.3 · Live electrical diagnostics

31 December 2026 · [Phase 10.2](phase_10_2_local_mqtt.md) accepted

The MQTT worker reproduced the offline outcome, ordered hypotheses, ranks, severity and evidence points in all **96 paired simulations**. Each group of 48 had 44 decisions and four abstentions. One noisy control crossed the voltage threshold. The system treats ranked results as engineering leads. These simulations do not measure field accuracy or identify theft.

## Start and inspect the pipeline

Use the [Phase 10.2 broker setup](phase_10_2_local_mqtt.md) with the existing Python environment. The verified local runtime uses Eclipse Mosquitto 2.1.4, Paho MQTT 2.2.0 and SQLite 3.54.1. A fresh checkout needs Mosquitto and its password tool available through `GRIDGUARD_MOSQUITTO_DIR` or PATH. Broker executables and credentials stay out of Git.

From the repository root, start the service in PowerShell.

```powershell
.\venv\python.exe -B -m src.telemetry.live --devices 4 --interval-ms 1000 --port 18883
```

The [service](../src/telemetry/live.py) starts the private broker, receiver, publishers and diagnostic worker. It binds the broker only to `127.0.0.1`. Ctrl+C stops the service. Add `--duration 187` for a timed run that covers the first complete window of a fresh fleet. The first normal window produces a quiet investigation without an alert. Existing sessions resume with their original device count, cadence and timestamps.

Start the API separately with the operator's existing `GRIDGUARD_RESEARCH_TOKEN` supplied privately in its environment.

```powershell
.\venv\python.exe -B -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

From an authorized local PowerShell session, query the first virtual meter.

```powershell
$headers = @{ Authorization = "Bearer " + $env:GRIDGUARD_RESEARCH_TOKEN }
$base = "http://127.0.0.1:8000/api/v1/telemetry/simulated/devices/SIM_CONS_001"
Invoke-RestMethod -Headers $headers -Uri "$base/measurements?limit=10"
Invoke-RestMethod -Headers $headers -Uri "$base/diagnostic-events"
Invoke-RestMethod -Headers $headers -Uri "$base/alerts?state=active"
Invoke-RestMethod -Headers $headers -Uri "$base/investigations"
```

The [GET-only router](../src/api/routers/live_diagnostics.py) uses direct loopback checks, the private research key and read-only SQLite snapshots. Keep keys out of code, URLs, logs and screenshots. Requests are scoped to the current simulated fleet, device and session. Each successful response identifies the source, session and diagnostic cursor. `pending_journal_events` counts unprocessed journal rows across the fleet, including heartbeats.

| Suffix under `/api/v1/telemetry/simulated/devices/{device}` | Contents |
|---|---|
| `/measurements` | Finalized intervals and gap ranges. Each reading carries its source ID, UTC bounds, usable values, units, quality flags, mean active kW, voltage and frequency deviations. |
| `/diagnostic-events` | Persistent screen episodes with start and end times, severity, current status and linked report IDs. The existing `/events` still returns raw telemetry history. |
| `/alerts` | Hypothesis episodes. Filter by `state=active`, `unverified` or `recovered`. |
| `/alerts/{alert_id}/transitions` | State and severity changes ordered by source journal ID. |
| `/investigations` | Window bounds, quality, outcome and report ID. |
| `/investigations/{report_id}` | Evidence and provenance, ranked case, contradictory evidence, verification steps and Markdown report. |

List endpoints support `after` and `limit` (default 25, maximum 100) and return `next_after`. Refresh event and alert lists from zero to see updates to an existing row. A missing or mismatched store gives 503. An unknown device or another meter's report gives 404. The API never starts a broker or writes an investigation.

## Processing and recovery

```text
virtual meters → authenticated loopback MQTT → Phase 10.1 receiver
                                               ↓
                                   committed telemetry journal → PUBACK
                                               ↓   read-only polling
                                  measurements and sealed windows
                                               ↓
                       Phase 8 screens → Phase 9 reasoning, ranking and report
                                               ↓
                     diagnostic database, lifecycle transitions and cursor → GET API
```

The [projection worker](../src/live_diagnostics/processor.py) follows the existing `database/virtual-telemetry.sqlite3` journal. It reads committed events in ID order, in batches of up to 32, polling every 20 ms when idle. SQLite writes for diagnostics go to `database/virtual-telemetry-diagnostics.sqlite3`. The subscriber can commit and acknowledge telemetry without waiting for a report. Both databases, WAL files and example reports stay local.

The worker stores the fleet signature and next expected sequence per meter. It checks device, session, simulated source, cadence, sequence and event identity before processing. A heartbeat advances the journal cursor without adding an electrical sample. A compact telemetry gap remains a compact range. The worker commits measurements, cases, episodes, transitions and cursor together under full SQLite synchronization. A crash rolls back the unfinished batch. On restart, completed work is skipped and a partial window is recovered from its persisted measurements. A second writer cannot commit from a stale cursor. Replacing the fleet with different sessions causes a signature mismatch. Preserve the database pair together when archiving a fleet.

### Electrical and evidence boundaries

- The [adapter](../src/live_diagnostics/engine.py) accepts only `simulated_stream_meter`. It uses [Phase 8 active-power calculations](../src/electrical/physics.py) on each interval's own kWh and elapsed seconds, and [engineering bands](../src/electrical/limits.py) on valid voltage and frequency. Average V and A do not establish RMS apparent power, reactive power, power factor, harmonics or transformer loading.
- Non-overlapping windows span 180,000 ms each, anchored to the session's first interval start. Equal-duration interval energies sum. Means use the complete, equal-duration samples for each available channel. A cadence that cannot divide 180 seconds exactly cannot support a diagnostic window. An off-grid reading, stale release, missing interval or mixed supply or conflict state blocks a full-window assertion. A short deviation remains visible on the individual measurement.
- The frozen meter engine uses a naive grid in three-minute steps. A single session offset maps the entire simulation to that grid. The original UTC millisecond bounds, raw timestamps and offset are retained. Individual timestamps must match their actual scheduled ends before the mapping. Transport tolerance alone cannot admit a shifted observation to electrical analysis.
- The [Phase 8 meter screens](../src/electrical/diagnostics.py) use the latest slot and at most 120 preceding contiguous complete slots. Statistical current screening requires the existing minimum sample count and a valid spread. No future sample or fabricated guard enters the live case. A gap or incomplete slot breaks the current baseline. Ratings remain unverified.
- Simultaneous screens share a case only over a continuous span with the same screen set, up to 20 slots (60 minutes). Changes start a new evidence window. Event and alert episodes can continue across those changes. The [Phase 9 rules](../src/fault_reasoning/engine.py), [ranking](../src/evidence_fusion/engine.py) and [report renderer](../src/diagnostic_validation/reporting.py) retain their original thresholds and tie treatment. Reports bind the device and session, source sequences, window evidence and causal context by SHA-256.
- A usable zero is observed. A missing, negative, suspect or invalid channel stays unavailable. Complete voltage or frequency can support independent checks when another channel is absent. A missing current cannot establish a meter defect. A supply interruption requires complete four-zero evidence. Lost telemetry never establishes interruption or restoration. No interpolation, backfill or power extrapolation is performed.

### Alert lifecycle

The [lifecycle code](../src/live_diagnostics/lifecycle.py) keeps one active event per device and screen and one unresolved alert per device and ranked hypothesis. A repeated finding updates the alert and its supporting report. Persistent review priority rises at 15 and 60 minutes under the existing duration policy. A quality gap can move an alert to `unverified`. A returning finding resumes that episode with a new continuous-duration count. Recovery requires compatible measured evidence. Restoration is informational and does not generate another fault alert. A recurrence after recovery opens a new episode. The transition ledger preserves earlier severity and uncertainty.

These local alerts are independent of the operational alert service, inspection priority, scoring, ML models and frontend. Physical telemetry, CEEW, the offline SGCC research archive and the simulated MQTT database remain separate.


## Reproduce the checks

Use the same environment and local broker prerequisites as above. Stop other runs of these validation commands first. They use temporary broker sessions and separate test databases. The last three commands refresh local validation outputs.

```powershell
.\venv\python.exe -B -m unittest -v tests.test_live_diagnostics
.\venv\python.exe -B -m src.live_diagnostics.validation
.\venv\python.exe -B -m src.live_diagnostics.stress
.\venv\python.exe -B -m src.live_diagnostics.examples
```

Under `artifacts/mqtt-local/phase-10-3/`, `comparison/` contains the protocol, trial ledger and metrics. `load/summary.json` contains the timings, counts and lifecycle checks. `examples/` contains six [sample investigations](../src/live_diagnostics/examples.py) and an alert timeline. Each directory has a SHA-256 manifest. Keep the contents private. Compare decisions and counts on replay. Absolute timings, transport identifiers and outage counts depend on scheduling.

### Paired diagnostic validation

The [comparison driver](../src/live_diagnostics/validation.py) used the frozen [Phase 9.3](phase_9_3_diagnostic_validation.md) meter generator and offline inference code with four new (seed, duration in slots) pairs, (127, 2), (157, 3), (173, 5) and (197, 7). They are disjoint from both reserved panels. No frozen validation inputs or thresholds changed. Each group used 12 MQTT clients on a real local broker with the same readings supplied to the offline path. The historical replay alone extends age and lateness limits so the original simulated timestamps can pass through MQTT. Deliberate gaps are sealed explicitly.

Each trial supplies prior readings, the focal interval and a trailing guard. The comparison takes the live decision at the end of the focal interval, before the guard. It compares outcome and the full ordered list of rank, hypothesis, severity and strength points. Case IDs, text and report hashes depend on provenance. The 96 trials cover occupied and vacant controls, a near-threshold control, interruption, restoration, low and high voltage, lost current, contradictory readings, heavy load with sag, low voltage with high frequency and complete loss of telemetry.

| Condition | Decisions | Abstentions | Covered labelled positives | Conditional top-1 / top-3 | All positives top-1 / top-3 | False alarms on controls | Paired matches |
|---|---:|---:|---:|---:|---:|---:|---:|
| Clean | 44/48 (91.67%) | 4/48 (8.33%) | 32/32 | 93.75% / 100% | 93.75% / 100% | 0/12 | 48/48 |
| Noise | 44/48 (91.67%) | 4/48 (8.33%) | 32/32 | 93.75% / 100% | 93.75% / 100% | 1/12 | 48/48 |

Coverage counts quiet and ranked decisions across all trials. All eight abstentions were the deliberate telemetry blackouts. Conditional accuracy counts only positive cases with a decision, including any quiet misses. Overall accuracy includes all labelled positives and gives abstentions zero credit. Controls and deliberate no-data cases have no primary fault label. The existing tie rule gives half top-1 credit when voltage and frequency tie for first in each `low_and_fast` case. The noisy `near_voltage` control at seed 197 produced an undervoltage lead in both paths. No threshold was adjusted. These are focal-window results on labelled meter simulations only.

A separate 187-second wall-clock run with four one-second meters processed 752 readings and 376 heartbeats. The four completed three-minute windows were quiet. There were no alerts, gaps or outstanding journal events. This checks actual acquisition at the default cadence. It does not establish a long-run false alarm rate.

### Latency, throughput and backlog

The [load experiment](../src/live_diagnostics/stress.py) used eight concurrent publishers. Each historical packet represents one complete three-minute observation so that every accepted reading incurs ranking, rendering and durable storage. A monotonic clock measures from just before Paho publication to the callback following the diagnostic commit. The ready clock starts at the scheduled send time, common to all messages in a burst. It includes publisher waiting and staging. Neither clock includes the time to acquire the three-minute sample. In the live service a fault can require a full consistent window before ranking, plus any wait for delayed packets.

| Eight-meter workload | Reports / sent | Reports/s | Publish to report p50 / p95 / p99 (ms) | Ready to report p95 (ms) | Publish to journal p95 (ms) | Journal to report p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Paced every 250 ms per meter, limit 4 | 192/192 | 32.80 | 63.29 / 82.60 / 93.42 | 103.65 | 53.91 | 49.17 |
| Burst, up to 48 per meter | 384/384 | 88.38 | 1,812.43 / 3,061.11 / 3,160.74 | 4,214.12 | 2,956.54 | 103.14 |
| Burst, limit 4 per meter | 384/384 | 86.10 | 402.77 / 477.37 / 493.16 | 4,322.32 | 429.07 | 72.77 |

| Workload | Peak published awaiting journal | Peak committed awaiting diagnostics | Peak published awaiting report | Final backlog |
|---|---:|---:|---:|---:|
| Paced | 8 | 8 | 8 | 0 |
| Burst | 337 | 13 | 337 | 0 |
| Limited burst | 32 | 11 | 40 | 0 |

All 960 readings yielded exactly one report. Segment percentiles and peaks occur at different times and cannot be added. The Phase 10.2 telemetry-only burst recorded 172.02 readings/s and 1,271.17 ms publish-to-commit p95. This run includes diagnostics and a different replay workload. The paired bursts here locate most waiting before the telemetry commit. The live publisher now keeps at most four distinct readings per meter in flight while allowing heartbeats through. Limiting outstanding readings reduced queue depth and publish-to-report p95, but moved waiting to the publisher. Ready-to-report p95 increased by 108 ms and measured throughput fell slightly. These single-host trials provide no sustained capacity guarantee.

### Outage and recovery

The service continues sampling and advancing its deadlines when the local broker stops. The [journal](../src/telemetry/journal.py) retires pending readings only when delivered or when their sequence range is finalized as missing. It counts expired retries in the same transaction as the gap. When staging another heartbeat it expires old heartbeats that can no longer prove recent contact. The existing outbox bound, late-arrival policy and broker persistence settings remain in force.

- Two one-second meters went offline during a real ten-second broker stop with five seconds of lateness allowance. There were 14 queued messages at the offline snapshot. After reconnect, 19 readings and 13 expired slots accounted for all 32 scheduled observations, including the restart interval. The receiver counted 13 expired reading retries, eight obsolete heartbeats and two stale deliveries. Both meters returned online. Final outbox and diagnostic backlog were zero. Longer failures can still lose readings beyond the acceptance deadline or queue capacity. Expired measurements stay missing.
- A separate test sent 47 one-minute readings and omitted one, restarted the diagnostic worker and delivered one packet twice. Exactly 16 windows persisted. Three abstained due to suspect voltage, residual clock error of 10 ms and a missing interval. A missing current still allowed an independent 190 V finding. The 190 V and 58 Hz case retained both leads. The 190 V and zero Hz case retained the competing meter explanation and contradictory evidence. A four-zero interval and subsequent valid measurements produced interruption and restoration.
- One undervoltage alert survived the restart and duplicate. It moved from review to elevated, became unverified, resumed at review, became unverified again, then recovered. A forced transaction failure, two consumers, partial-window restart, later recurrence and a million-slot silence were also checked in the [focused tests](../tests/test_live_diagnostics.py).

## Regression and preservation

All 19 focused tests and 323 regressions passed on the existing Python environment. The run covered telemetry, broker recovery, private APIs, electrical modules, reasoning, evidence fusion, validation, research, simulation and operational regression checks. The existing governance CSV reader issued a pandas compatibility warning. The frozen research archive pins, earlier electrical files, Phase 9.3 design and code lock, all 100 Phase 9.3 outputs, all six Phase 10.1 outputs and the Phase 10.2 benchmark matched. The three new local manifests verified. No new dependencies, model training, changes to electrical algorithms, operational scoring or frontend edits were required.

The combined regression command used for this run follows.

```powershell
.\venv\python.exe -B -m unittest tests.test_live_diagnostics tests.test_mqtt_telemetry tests.test_telemetry_api `
    tests.test_telemetry tests.test_diagnostic_validation tests.test_electrical_physics `
    tests.test_electrical_telemetry tests.test_electrical_energy tests.test_electrical_diagnostics `
    tests.test_electrical_diagnostics_api tests.test_electrical_power_quality tests.test_electrical_power_quality_api `
    tests.test_transformer_feeder tests.test_distribution_study tests.test_fault_reasoning `
    tests.test_fault_reasoning_api tests.test_energy_accounting tests.test_simulator `
    tests.test_scenario_evaluator tests.test_research_phase_6_4b tests.test_research_api `
    tests.test_research_evidence_api tests.test_api tests.test_app `
    tests.test_review_history tests.test_cause_assessment tests.test_alert_service `
    tests.test_inspection_priority tests.test_evidence_fusion tests.test_evidence_fusion_api
```

Await approval before Phase 10.4.
