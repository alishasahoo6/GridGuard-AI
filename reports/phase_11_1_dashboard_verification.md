# Phase 11.1 dashboard verification

1 January 2027 · [Project handoff](project_status_handoff.md) · [Private telemetry contract](phase_11_telemetry_contract.md)

The existing 11 dashboards retain their navigation, semantic dark and light themes and shared operator session. Changes are confined to the frontend, tests, documentation and Git exclusions. The FastAPI routes, electrical algorithms, operational scoring, model archives, decision thresholds and Streamlit application are unchanged.

## Run locally

Use the existing provisioned datasets, frozen archives and Windows environments described in the [handoff](project_status_handoff.md). Check for listeners on ports 18883, 8000 and 3000 before starting anything. Reuse the matching services when available. Only one writer should own the virtual meter journal.

1. From the project root, run `.\venv\python.exe -B -m src.telemetry.live` with the [private Mosquitto runtime](phase_10_2_local_mqtt.md). The default four virtual meters report every second. Reuse the paired telemetry and diagnostic databases. Downtime can produce genuine gaps in the simulation.
2. In another terminal, supply `GRIDGUARD_RESEARCH_TOKEN` to the API process using the [local access instructions](phase_7_9_research_api.md#using-the-local-api). Run `.\venv\python.exe -B -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log`. Keep the key out of command history, frontend configuration, logs and screenshots.
3. In a third terminal, run the following from the project root with the installed dependencies.

```powershell
Set-Location frontend
node --test --test-isolation=none tests/*.test.cjs
npm.cmd run lint -- --max-warnings=0
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
npm.cmd run start -- --hostname 127.0.0.1 --port 3000
```

4. Open the [command center](http://127.0.0.1:3000/command-center) and enter the operator key in the password field. Use the sidebar for subsequent navigation. The key lives in React memory. Clear, lab lock, reload and rejected credentials remove access. A browser refresh starts a new session. Verify a window report after the diagnostic worker has sealed a 180-second interval.

## What changed

- [Private telemetry reads](../frontend/src/lib/telemetryApi.ts) use direct loopback with redirects blocked, a timeout, no referrer and no caching. They check the simulated source, meter, session, origin, cadence and safe integer identifiers. The configurable operational API target never receives the bearer key.
- The [shared snapshot hook](../frontend/src/lib/useTelemetrySnapshot.ts) publishes a meter and its measurements, episodes, alerts and report summaries together. Measurements widen the search for sparse journal IDs. Diagnostic lists follow the exclusive cursor across pages and display newest first. Switching meters drops old details. An interrupted refresh retains a visibly stale snapshot. The first failed request shows a retry state. Automatic refresh waits for completion and backs off on failure.
- The API health badge samples the health endpoint about every ten seconds. It can lag a connection change. The dashboard distinguishes last meter contact, measurement freshness, diagnostic backlog and broker observability. A readable journal cannot establish that Mosquitto is running.
- KPI captions and controls wrap on narrow screens. Long categories use horizontal bars. Tables and reports scroll within their panels. Power quality includes current in A and interval energy in kWh. Unknowns stay unavailable and observed zeros remain numeric. The daily simulator, CEEW observations, live simulated AC diagnostics and offline SGCC evidence retain separate views.

## Browser verification

An isolated headless Chrome 159 profile used the local production build and an ephemeral API key. The existing browser profile was left alone. The test authenticated through the UI, followed the same navigation as an operator, toggled both themes and captured each dashboard at 1440 × 960, 820 × 1180 and 390 × 844 CSS pixels. All 66 combinations passed. Checks covered active session, computed background, viewport overflow, loading and error states, and nonempty geometry across 114 chart instances. The normal route run had no console errors, warnings or uncaught exceptions.

The [local matrix](../artifacts/ui-review/phase11.1/final/verification.json) records measurements per route, viewport and theme. The final route and interaction runs produced 85 screenshots plus four contact sheets for visual inspection. Review the [mobile report](../artifacts/ui-review/phase11.1/final/telemetry-report-mobile.png), [tablet command center](../artifacts/ui-review/phase11.1/final/command-center-tablet-light.png) and [disconnected snapshot](../artifacts/ui-review/phase11.1/checks/stale-telemetry.png) locally.

| Route | Evidence checked |
| --- | --- |
| `/command-center` | Four simulated meters online, voltage and current traces, first-meter episodes and both confirmation summaries |
| `/telemetry` | Four plotted series, auto-refresh, meter switch, power-quality rows, episodes, report details and pending hardware status |
| `/` | Rankings, selected dossier and consumption history |
| `/accounting` | Simulated topology, transformer balance and feeder comparison |
| `/ceew` | District and meter selectors, actual versus forecast, slot counts, signed contributions and a missing-data case |
| `/streaming` | Daily simulated load, anomaly score, zero-reading and communication-blackout scenarios |
| `/fp-audit` | Threshold sensitivity, confusion counts, driver labels and cohort table |
| `/benchmark` | Legacy ROC and precision-recall curves and comparison bars |
| `/research` | Frozen model table, performance and gap charts, all 36 acceptance checks and lab lock |
| `/data-health` | Missing and zero rates, coverage and quarantine ledger |
| `/exports` | Local report index and preview controls. No case export was published. |

Separate negative checks confirmed HTTP 401 for missing and incorrect keys and 403 for forwarded or foreign-origin requests. Chrome cleared a rejected key and allowed reauthentication. Browser offline emulation preserved all four existing traces under a stale warning. On an initial failure it showed a retry panel. Restoring connectivity and retrying recovered the snapshot. A meter change cleared the previous report. The rendered text matched the authenticated API for both `insufficient_evidence` and `no_rule_triggered`. The live run did not produce a new ranked fault or a recovered alert transition. The existing simulation and lifecycle regression tests cover those cases.

For the daily simulator, compare `PROLONGED_ZERO` with `COMMUNICATION_BLACKOUT`. The former draws measured zero load after injection. The latter leaves the load trace absent. On CEEW, select a gap case and check that unavailable scores and quantities are distinct from measured zeros.

### Frozen confirmation results

The command center uses the clean blend on intact histories. The figures below were checked against the authenticated archive responses and the lab.

| SGCC confirmation history | Consumers | Average precision | ROC-AUC | Precision at 100 | Failed checks |
| --- | ---: | ---: | ---: | ---: | ---: |
| 365 days | 7,036 | 31.20% | 0.7571 | 55.0% | 4 of 16 |
| 1,035 days | 4,222 | 50.01% | 0.8837 | 75.0% | 6 of 20 |

Both tracks failed their frozen criteria. These are retrospective proxy labels. Deployment and automatic enforcement remain blocked. No training, evaluation replay or retuning took place.

## Regression and integrity checks

All 10 frontend tests, ESLint with zero warnings, standalone TypeScript and the production build passed. The [new tests](../frontend/tests/telemetry.test.cjs) exercise routing, authorization failures, empty and sparse results, gaps, zeros, pagination, session drift and unsafe cursors. Run the [two-environment Python split](phase_10_5_iot_validation.md#verification-and-handoff) with the installed application and isolated research environments. All 468 application and 119 research tests passed, 587 total. Existing pandas deprecation warnings remain.

Read-only SHA-256 verification matched the Phase 7.7 lock and all 98 entries in [Archive.expected](../src/api/research_artifacts.py). The [Phase 9.3 design and code lock](../src/diagnostic_validation/study.py) passed `verify_lock()`. All 97 files listed in the three Phase 9.3 manifests matched. The manifests themselves bring the directory total to 100 files.

Screenshots, browser profiles and local verification logs may contain private case information. Keep them outside Git. The [local capture directory](../artifacts/ui-review/phase11.1/) holds the final route matrix and separate interaction checks. Chrome emulation covers the listed viewport sizes only. Physical ESP32, DC sensor and power-loss testing remain pending. **Phase 11.1 accepted and Phase 11 closed.** See the [Phase 12 completion report](phase_12_completion.md).
