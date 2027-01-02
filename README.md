# GridGuard AI

**Local smart-meter monitoring and electrical investigation**

GridGuard helps an engineer answer a practical question. When consumption falls, did a meter report zero, did the network stop delivering readings, or is there evidence of a change in supply? It retains the readings, flags gaps, ranks possible explanations and shows what to verify next.

[Run locally](docs/setup.md) · [Walk through the demo](docs/demo.md) · [Architecture](docs/architecture.md) · [Data and ML results](docs/evidence.md) · [Final audit](reports/phase_12_completion.md)

![Grid Command Center showing four simulated meters, a missing-telemetry episode, pending ESP32 validation and two failed offline research criteria](docs/screenshots/command-center.webp)

*The four virtual meters are back online after a restart. The 392 missed slots remain visible. Meter contact, diagnostic progress and broker status are different signals.*

> [!IMPORTANT]
> **Local software prototype. Physical validation is pending.** All 11 dashboards were exercised with authorized local inputs. Both frozen ML confirmation tracks failed their acceptance criteria. Scores, residuals and electrical screens support review only. They cannot establish theft, prove a fault or authorize enforcement.

## Try it without private data

Use a trusted Windows machine with Python 3.12 and Node.js 24. In PowerShell at the repository root, start the local API.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

In a second terminal, start the dashboard.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run build
npm.cmd run start -- --hostname 127.0.0.1 --port 3000
```

Open the [Virtual IoT Streaming Monitor](http://127.0.0.1:3000/streaming). Try `PROLONGED_ZERO` and `COMMUNICATION_BLACKOUT` with the same meter count and duration. One trace reaches zero. The other has a gap. Stop each service with Ctrl+C.

The daily simulator needs no broker, key, raw data or trained model. For the live AC demo, follow the [Mosquitto and operator setup](docs/setup.md#run-the-simulated-ac-fleet). The [provisioning table](docs/setup.md#optional-local-inputs) explains unavailable views in a fresh checkout. Keep **both** services on loopback. Some legacy routes, including reports and review history, have no operator-key guard.

![Virtual IoT Streaming Monitor showing a sustained drop and the delayed change in anomaly score](docs/screenshots/streaming.webp)

*Five simulated meters over 40 days. In this run a 70% injected reduction took ten simulated days to elevate the displayed score. This is a daily simulation, separate from the MQTT service.*

## What is measured

| Evidence | What the software does | Boundary |
|---|---|---|
| CEEW field observations | Reconciles three-minute energy, screens voltage and frequency, compares daily forecasts | Two district pilots. No adjudicated fault labels |
| Virtual AC fleet | Delivers MQTT readings into SQLite, closes 180-second windows and tracks alerts | Simulated devices on one computer. Late or lost readings can leave gaps |
| Synthetic electrical studies | Exercises transformer loads, feeder residuals, harmonics, uncertainty and competing diagnoses | Known scenarios, no field topology inferred |
| SGCC and external B | Compares saved retrospective rankings against undated proxy flags | Offline research. No influence on live alerts or operational scoring |
| ESP32 and INA219 | Builds two firmware images and tests shared C++ logic on the host | Separate low-voltage DC path. No board or sensor validation |

## How the pieces fit

```mermaid
flowchart LR
    V[Virtual AC meters] --> M[Loopback Mosquitto]
    M --> J[(SQLite journal)]
    J --> W[Electrical windows and reasoning]
    W --> D[(Diagnostic reports)]
    D --> P[Private FastAPI reads]
    J --> P
    C[CEEW field screens] --> P
    R[Frozen research tables] --> P
    S[Daily simulator and operational files] --> A[Legacy FastAPI routes]
    A --> U[Next.js dashboards]
    P --> U
    H[Host DC exercise] --> T[Separate TLS broker]
    T --> B[(DC store only)]
```

The [architecture guide](docs/architecture.md) maps modules, data flow, storage, access controls and electrical assumptions. Python, FastAPI, SQLite, Paho and Mosquitto support the services. Next.js, React, TypeScript, Tailwind CSS and Recharts power the operator interface. The [firmware guide](docs/hardware.md) covers PlatformIO, ESP32 and the outstanding bench tests.

## Frozen research outcome

The clean blend combines a MiniROCKET and LightGBM reference with a masked convolutional network. Average precision (AP) summarizes ranking against proxy labels. P@100 is the fraction of proxy positives in the first 100 positions.

| SGCC history | Development AP | Confirmation AP | Confirmation ROC-AUC | Confirmation P@100 | Failed checks |
|---|---:|---:|---:|---:|---:|
| 365 days | 0.36236 | 0.31203 | 0.75709 | 55% | 4 of 16 |
| 1,035 days | 0.58117 | 0.50007 | 0.88365 | 75% | 6 of 20 |

The longer cohort is a subset. Earlier studies had already used these data. In long confirmation only 307 proxy positives were available, so even perfect ordering could reach only 61.4% at 500 reviews. The original 70% requirement remains failed. See [all three models, uncertainty and gap stress](docs/evidence.md).

![ML Research Lab showing the three frozen model rows for the long confirmation cohort and performance under missing data](docs/screenshots/research.webp)

*The lab reads saved results. The chart on the right shows the decline in AP when recent observations are removed.*

## Verification and next steps

- [Installation, shutdown and regression commands](docs/setup.md) cover the application and isolated research environments.
- [Demonstration guide](docs/demo.md) covers all 11 routes and what to check when a service or archive is unavailable.
- [Completion report](reports/phase_12_completion.md) records the audit, known dependency advisories, reliability limits and remaining work. [Project handoff](reports/project_status_handoff.md) records the approval boundaries.
- [Interview preparation](docs/interview.md) explains the design decisions and their trade-offs.

The three screenshots are actual desktop captures from the Phase 12 production build. They show disposable simulation sessions and aggregate research results. Raw records, private archives, access keys, case reports and browser profiles stay local.

## Use and redistribution

The repository contains no project-wide licence granting redistribution. Dataset terms are separate. CEEW v2.0 records CC0. Rights for the exact SGCC and external files are unresolved. See [provenance and publication limits](docs/evidence.md#sources-and-publication). No dataset, model bundle or hardware image is distributed here.
