# System architecture and diagnostic reasoning

[Run locally](setup.md) · [Data provenance](evidence.md) · [Firmware and bench plan](hardware.md) · [Operator walkthrough](demo.md)

GridGuard runs on one workstation. A browser opens the Next.js client. FastAPI serves operational files, calls the daily simulator and reads independent evidence stores. A separate Python process owns the virtual fleet, its broker and the diagnostic worker. Opening a chart never starts MQTT.

## Components and trust boundaries

```mermaid
flowchart TB
    subgraph Browser
        UI["11 Next.js routes"]
        Key["Operator key in React memory"]
        Key --> UI
    end
    subgraph Local_API
        A["Legacy operations and reviews"]
        G["Direct loopback and bearer check"]
        R["Research, electrical and telemetry GETs"]
        G --> R
    end
    UI -->|HTTP| A
    UI -->|Private reads| G
    A --> S["Daily simulator and feeder demo"]
    A --> O["Operational tables and earlier evidence"]
    A <--> H[(Human reviews)]
    R --> M["Sealed ML results"]
    R --> E["Field and simulated electrical archives"]
    R --> J[(AC journal)]
    R --> D[(AC diagnostics)]
    subgraph Virtual_AC
        V["Virtual meters and local outbox"] --> B["Mosquitto on loopback"]
        B --> RX["Paho receiver"]
        RX --> J
        J --> P["Window worker"]
        P --> D
    end
    subgraph Isolated_DC
        X["Host test or future ESP32"] --> T["Dedicated TLS MQTT"]
        T --> Y["DC receiver"]
        Y --> Z[(Separate DC store)]
    end
```

| Module | Responsibility and design choice |
|---|---|
| [Data](../src/data/), [features](../src/features/), [detection](../src/detection/) | Parse wide calendars, preserve quality flags, build consumer profiles and causal features. Historical statistical and Isolation Forest scores remain separate from research scripts |
| [Classification](../src/classification/), [explainability](../src/explainability/) | Convert anomalies into review hypotheses, priorities, evidence and local dossiers. Cause probabilities are unavailable |
| [Simulator](../src/simulator/), [alerts](../src/services/alert_service.py) | Seeded daily profiles, injections, causal rolling buffers, duplicate handling, alerts and cooldown. This API runs a bounded simulation per request |
| [Energy accounting](../src/energy_accounting/), [electrical](../src/electrical/) | Legacy daily reconciliation, separate synchronized simulations, interval energy, measurement consistency, quality screens and waveform calculations |
| [Reasoning](../src/fault_reasoning/), [fusion](../src/evidence_fusion/), [validation](../src/diagnostic_validation/) | Assemble alternatives, retain contradictions, rank checks within one case and independently evaluate labelled simulations |
| [Telemetry](../src/telemetry/), [live diagnostics](../src/live_diagnostics/), [IoT validation](../src/iot_validation/) | MQTT v3.1.1, schedules and durable state, diagnostic projection, alert lifecycle and isolated end-to-end exercises |
| [Firmware](../firmware/esp32/) | PlatformIO and Arduino C++ share meter and queue logic with a host harness. The DC receiver uses distinct identities and databases |
| [FastAPI](../src/api/), [settings](../config/settings.py) | Uvicorn, Pydantic models, read-only snapshot endpoints, SQLite reviews and file-based reports |
| [Next.js client](../frontend/src/) | React, TypeScript, Tailwind CSS, Lucide and Recharts. Client polling, coherent per-meter state, responsive plots and theme controls |
| [Earlier UI](../app.py) and [UI components](../src/ui/) | Optional Streamlit interface with Plotly. Its embedded administration tools are outside the validation workflow |

## From a reading to an investigation

```mermaid
sequenceDiagram
    participant M as Virtual meter
    participant B as Mosquitto
    participant R as Receiver
    participant J as SQLite journal
    participant W as Window worker
    participant D as Diagnostics SQLite
    participant A as API and dashboard
    M->>J: Stage scheduled packet in local outbox
    M->>B: Publish reading or heartbeat at QoS 1
    B->>R: Deliver under account and topic ACL
    R->>R: Check identity, units, sequence and time
    R->>J: Commit state and finalized events
    R-->>B: Acknowledge subscriber delivery after commit
    J-->>W: Read committed rows after cursor
    W->>W: Calculate channels and close eligible windows
    W->>D: Commit projection, report, transitions and cursor
    A->>J: Read device and transport status
    A->>D: Read measurements, events and reports
```

1. **Identity.** The [v1 schema](../src/telemetry/schema.py) binds a device, session, source, origin, sequence, event time, duration and qualified channels. Reading and heartbeat sequences are independent. The topic is `gridguard/telemetry/meters/v1/{device}/{reading|heartbeat}`. The virtual source is `simulated_stream_meter` with origin `virtual_fleet`. DC origins are rejected by the AC path.
2. **Delivery.** The [broker](../src/telemetry/broker.py) uses temporary accounts, per-device topic permissions, no anonymous login, no retained messages and volatile queues. The local AC connection is plain MQTT on loopback. QoS 1 permits retries. A broker acknowledgement alone cannot establish a database commit. The AC publisher and receiver share a local SQLite outbox. That assumption does not transfer to remote devices.
3. **Time.** The receiver checks the schedule and clock evidence, buffers bounded reordering, suppresses duplicate delivery and advances the deadline during silence. A missing range never becomes zero. With the default fleet the cadence is 1 s, heartbeat 2 s and lateness allowance 5 s. One overdue contact interval marks a device late, three mark it offline. Contact says little about measurement quality.
4. **Projection.** The [worker](../src/live_diagnostics/processor.py) reads the committed journal without writing to it. It checks fleet and session identity, derives measurements, and seals 180 s windows. A heartbeat adds no electrical sample. A gap can span multiple windows. Reports, alert changes and progress commit together. After restart the cursor and stored partial history bound recovery.
5. **Display.** The API returns independent snapshots. The client checks session, origin and source, pages with exclusive `after` cursors and rejects unsafe JavaScript integer IDs. Journal IDs can skip between meters. A failed refresh retains a marked stale snapshot. Switching meters clears the old detail. A quiet report means no rule triggered, while insufficient evidence means a decision was withheld.

Outbox capacity, retry deadlines and host scheduling limit recovery. An alert can move from active to unverified during a gap. Clearing evidence is needed for recovery. A recurrence opens another episode. The command center has no direct broker probe. See the [delivery study](../reports/phase_10_2_local_mqtt.md), [lifecycle](../reports/phase_10_3_live_diagnostics.md) and [load and outage measurements](../reports/phase_10_5_iot_validation.md).

## Electrical reasoning

| Question | Calculation and necessary evidence |
|---|---|
| How much power did the interval represent? | Mean active power in kW is interval kWh divided by elapsed hours. A valid 0.025 kWh over 3 min is 0.5 kW. Partial sums retain coverage. A missing interval supplies no power estimate |
| Does voltage depart from nominal? | Deviation is measured minus nominal. Percent deviation divides this difference by nominal. The pilot uses 230 V and an inclusive 207–253 V band. Frequency uses 50 Hz and a broad 45–55 Hz plausibility screen. These are project screens, with zero and missing handled separately |
| Can V and A establish AC power? | Single-phase apparent VA requires compatible co-timed RMS voltage and current. True PF is active W divided by VA for nonzero VA. Displacement PF uses the fundamental phase angle. Distortion can separate them. CEEW averages cannot establish those RMS pairs or harmonics |
| Is a transformer overloaded? | Compare kVA with nameplate and each phase current with its rating. A simulated phase reached 110% at only 65% total kVA. The balanced three-phase formula uses √3 times line voltage times line current. An unbalanced case needs phase information |
| Where did the energy go? | Align inlet and outlet windows and mapping. Subtract metered energy and modeled technical energy from input. Resistive watts sum RMS current squared times conductor resistance over the actual paths. Integrate over time, include applicable transformer losses and compare the signed residual with uncertainty. Missing topology or timing can invalidate the balance |

The [legacy accounting demo](../src/energy_accounting/reconciliation.py) generates transformer groupings and inlet values. It can sample local consumer records when provisioned and falls back to generated histories otherwise. Its kWh display is a demonstration assumption for daily files with undocumented units. Treat its screenshots as private. The [synchronized feeder study](../reports/phase_8_3_transformer_feeder.md) instead defines synthetic equipment, topology and error bounds. Neither measures field losses.

**Example investigation.** Suppose adjacent field intervals report positive energy but zero mean current. Keep both measurements. Check timing, channel resolution, scaling and meter identity before investigating supply or equipment. In the [CEEW analysis](../reports/phase_8_2_electrical_diagnostics.md) two meters supplied 36,718 of 38,255 such intervals. Shifting current by one or two slots increased district-level mismatches. The evidence does not justify shifting timestamps or assigning a cause.

The [fault engine](../reports/phase_9_1_electrical_fault_reasoning.md) records support, contradictions, missing evidence and alternatives. The [ranking rubric](../reports/phase_9_2_evidence_fusion.md) gives direct screens 3 points and indirect evidence 2, adds 1 for sustained verified evidence, and can deduct 2 for contradictions or 1 each for uncertainty and missing context. Shared observations do not earn multiple votes. Ties survive. Ordinal support orders checks in one case. Severity indicates review urgency. Neither quantity estimates fault probability or updates the operational score.

## HTTP contract

Use [OpenAPI](http://127.0.0.1:8000/docs) on the local service. The API exposes 52 operations on 51 paths. The following 33 are GET-only with [direct local authorization](../src/api/routers/research.py). Successful responses carry `Cache-Control: private, no-store`.

| Prefix | Operations | Scope |
|---|---:|---|
| `/api/v1/research` | 9 | Overview, fits, metrics, comparisons, budgets, robustness, subgroups, acceptance and exact saved prediction. [Track and query rules](../reports/phase_7_9_research_api.md) |
| `/api/v1/electrical/diagnostics` | 3 | Field overview, events and zero-current investigation |
| `/api/v1/electrical/feeders` | 3 | Synthetic overview, scenarios and events |
| `/api/v1/electrical/power-quality` | 4 | District summary and events, separate simulations and scenario detail |
| `/api/v1/electrical/reasoning` and `/api/v1/electrical/fusion` | 3 each | Overview, paginated source group and case detail. Group and ID jointly select evidence |
| `/api/v1/telemetry/simulated/devices` | 8 | Fleet, raw events, measurements, episodes, alerts, transitions, investigations and detail. [Full cursor and response contract](../reports/phase_11_telemetry_contract.md) |

The guard checks the peer, host, origin and forwarded headers before comparing a bearer credential. Remaining routes include health, consumers, accounting, daily simulation, legacy models, governance, `/research-evidence` and `/reviews`. **The shared operator key does not protect those routes.** CORS does not authenticate native callers. Keep the application on a trusted workstation. Exact lookup URLs and exception logs may contain identifiers.

Review history is keyed by cohort, subject and mode. A SQLite transaction checks the revision before appending a server-timestamped row. Stale writes return 409. Demonstrations cannot attest to an inspection. A self-reported reviewer and an evidence reference do not authenticate a field outcome. There is no path from these records to model training.
