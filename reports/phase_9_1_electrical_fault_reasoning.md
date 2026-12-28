# Phase 9.1 • Explainable electrical fault reasoning

**29 December 2026.** Phase 8.4 is accepted and Phase 8 is closed. The new [reasoning engine](../src/fault_reasoning/engine.py) prepares engineering review cases from the accepted diagnostics. It found multiple simultaneous hypotheses in **2,909 field windows**. All **724 field windows with absent telemetry** remain unresolved. No independent fault labels are available. These counts describe review workload and cannot measure diagnostic accuracy.

## How to read a case

Each case records the source, equipment or fixture identity, run, observation window, provenance fingerprint, named measurements with units, limitations and zero or more hypotheses. Each hypothesis includes supporting evidence, contradictory evidence, missing measurements, severity, alternative explanations and a verification step. The [guidance catalog](../src/fault_reasoning/guidance.py) incorporates the earlier electrical and feeder engineering checks.

| Outcome | Meaning |
|---|---|
| `hypotheses` | One or more independent screens triggered. Inspect all of them, including any counterevidence |
| `insufficient_evidence` | Coverage, synchronization, uncertainty or missing inputs prevent a supported explanation |
| `no_rule_triggered` | Available checks were evaluable and none triggered. Other unobserved conditions remain possible |

An empty counterevidence list means that the case contains no specific opposing observation. It does not strengthen the hypothesis. Missing measurements are the independent observations still needed for verification. Severity orders engineering review. There is no fault probability, anomaly-score conversion, ML prediction, customer ranking, automatic action or attribution of theft.

## Evidence boundaries

The [input contract](../src/fault_reasoning/model.py) validates source-specific measurement names and units, finite magnitudes, signed quantities, count types, device identity, run identity and evidence fingerprints. A missing value cannot satisfy a predicate. Measured zeros remain usable. Incorrect units, duplicate keys, mixed scopes and unsupported sources raise errors before evaluation. Known incomplete data can produce an insufficient-evidence result. A malformed archive fails closed.

- **CEEW field records.** The [adapter](../src/fault_reasoning/field.py) checks the Phase 8.2 SQLite digest, the [Phase 8.4](phase_8_4_power_quality.md) snapshot and export digest, matching pilot input hashes, policy, district, meter alias, source-clock grid, duration, extreme and threshold. Only identical half-open windows may combine. Intersecting windows with different boundaries stay separate. Each voltage or frequency run must match its original deviation export, preventing double counting inside a shorter event. The only cross-window relation is an immediately preceding four-zero run on the same meter for recovery. The original event IDs remain local.
- **Simulated networks.** The [scenario adapter](../src/fault_reasoning/scenarios.py) reconstructs each [Phase 8.3](phase_8_3_transformer_feeder.md) topology and test window, compares the inlet, secondary and downstream inputs with the approved fixture, then calls the existing interval and event engines. It uses the four contiguous 15-minute slots from 01:00 to 02:00 UTC on the simulation clock. The same transformer name occurs in several runs. The run and evidence digest are required for isolation. An offset consumer clock withholds the comparison. No simulated truth field or scenario name supplies a rule trigger.
- **Synthetic power quality.** The eight regenerated Phase 8.4 cases must match the validated fixture and policy. No absolute clock or field asset is assigned. A fixture can be reviewed only as a standalone record, including when its name also appears in the network study.
- **Offline SGCC research.** No physical service mapping, synchronized window or common measurement basis is established. The contract rejects this source and model-score keys. No ML or research API calls enter case generation.

The field fingerprint binds the accepted event database and deviation export. A network fingerprint binds the run, topology, selected inputs and model error fraction. An undated fixture fingerprint binds its canonical record. These hashes check local consistency. A hash alone cannot authenticate the original meter. New sources need a verified adapter before their evidence can be used.

## Reasoning rules

| Hypothesis | Supporting rule and limits |
|---|---|
| Supply interruption | Complete observed coverage with all V, A, Hz and kWh zero. A gap or any positive channel prevents a four-zero inference. Verify power-down logs and upstream voltage |
| Supply recovery | A single three-minute slot with positive V and Hz immediately after the four-zero run. Zero demand is allowed. A restart may mimic recovery |
| Under/overvoltage and frequency deviation | Positive voltage outside 207–253 V or positive frequency outside 45–55 Hz. The [Phase 8.1 bands](phase_8_1_electrical_foundation.md) and [Phase 8.2 event detection](phase_8_2_electrical_diagnostics.md) apply. Supply-channel conflicts weaken the physical interpretation |
| Abnormal loading and phase overload | CEEW requires the meter-specific Q3 + 3 IQR current fence. It provides no compatible field rating. In the network simulation compare kVA and line current to nameplate. An individual winding can exceed 100% while total kVA remains below rating |
| Transformer or feeder technical loss | Require the Phase 8.3 high-loss event, above 6% of infeed at loading of at least 20% for at least 30 minutes. Compare window copper plus core kWh with conductor kWh. Review the larger modeled contribution first. A tie or missing decomposition leaves location unresolved |
| Phase imbalance | Require the three-phase magnitude index. Review current deviation above 15% or voltage deviation above 2%. Inspect phase allocation, neutral and calibration |
| Poor PF and harmonic distortion | True PF magnitude below 0.90, voltage THD above 5% or current THD above 10%. THD requires a verified waveform and positive corresponding fundamental. A normal displacement PF challenges a purely inductive explanation |
| Meter measurement inconsistency | Check inconsistent supply channels, positive kWh with zero A, or power identities outside supplied measurement bounds. Nominal scalar conflicts compatible with error bounds remain unresolved |
| Communication failure | Incomplete mapped consumer coverage while other synchronized consumers report supports a localized communication hypothesis. A missing field window alone cannot distinguish loss of supply, recorder downtime or a release gap |
| Unexplained energy imbalance | Require synchronized complete accounting and a signed residual outside the combined meter and model allowance. Both directions warrant checking the map, clocks, calibration and losses |

For field reviews the new severity uses observed duration, with elevated priority from 15 minutes and high priority from 60 minutes. Recovery is informational. Phase 8.2 recurrence is retained as context without transferring a repeated flag to unrelated hypotheses. Simulated loading exceedances are elevated and become high when sustained for the Phase 8.3 duration. A local communication hypothesis has review priority. Other simulated screens are elevated. These choices govern review only.

## Results

The archive contains **118,688 cases** and **121,147 hypothesis entries**. The field input is the event-selected subset of the pilots. These figures cannot establish population prevalence. Counts can overlap across hypotheses, so they should not be added to estimate unique incidents.

| Evidence group | Cases | With hypotheses | With multiple hypotheses | Insufficient | No trigger |
|---|---:|---:|---:|---:|---:|
| Bareilly | 97,560 | 97,097 | 2,226 | 463 | 0 |
| Mathura | 21,108 | 20,847 | 683 | 261 | 0 |
| Simulated network | 12 | 8 | 2 | 1 | 3 |
| Synthetic power quality | 8 | 7 | 2 | 1 | 0 |

| Field hypothesis | Bareilly | Mathura |
|---|---:|---:|
| Supply interruption | 21,896 | 4,099 |
| Supply recovery | 21,795 | 3,983 |
| Undervoltage | 5,117 | 279 |
| Overvoltage | 34,182 | 8,967 |
| Frequency deviation | 888 | 12 |
| Abnormal loading | 12,585 | 4,061 |
| Meter inconsistency | 3,124 | 140 |

A measurement issue may occur within a longer window, so a case carrying a quality flag need not correspond to a distinct standalone inconsistency event. The field review makes no claim about transformer ratings, reactive loading, harmonics or power factor.

### Reproducible checks of competing explanations

- **Phase imbalance.** A 69.2% current imbalance and a phase reaching 110% of rating trigger two hypotheses. Total kVA peaked at 65%, counterevidence against aggregate overload. Verify phase currents, neutral current and thermal history.
- **Loss location.** The high-resistance feeder case allocates 3.575 kWh to the line and 0.893 kWh to the transformer. A separate synthetic sensitivity test replaces the normal unit's 1.4 kW rated winding loss with 9 kW, retaining the same secondary demand and recomputing inlet energy and its error bound. It gives 4.114 kWh transformer loss versus 0.662 kWh feeder loss. The deliberate stress value is not a field parameter. Location is a review priority, with no conclusion about damage.
- **Energy balance.** Simulated unmetered demand produces +11.256 ± 0.898 kWh. A meter reading high produces −2.444 ± 0.802 kWh. Both return the same unexplained-imbalance hypothesis. The normal, small-error and no-load cases trigger no rule. The clock mismatch blocks a balance.
- **Power quality.** The distorted waveform yields true PF 0.872 and displacement PF 0.980. Both poor true PF and harmonic distortion are supported. A capacitor recommendation would require separate verification. The within-uncertainty case remains unresolved.

## Reproduction and API

Use the existing environment and the accepted local Phase 8.2–8.4 archives. Run from the project root.

```powershell
python -B -m src.fault_reasoning.study
python -B -m unittest tests.test_fault_reasoning tests.test_fault_reasoning_api
```

The [offline builder](../src/fault_reasoning/study.py) publishes [summary.json](../artifacts/electrical-diagnostics/phase-9-1/summary.json), a checksum sidecar and [cases.sqlite3](../artifacts/electrical-diagnostics/phase-9-1/cases.sqlite3). Keep the archive local. The [read-only router](../src/api/routers/fault_reasoning.py) uses the existing [direct-loopback and bearer-key requirements](phase_7_9_research_api.md#using-the-local-api). Successful responses are private and no-store. Missing or corrupt artifacts return HTTP 503. No GET request generates cases.

| GET under `/api/v1/electrical/reasoning` | Use |
|---|---|
| `/overview` | Source labels, rule names, counts and example IDs |
| `/bareilly/cases?hypothesis=undervoltage&limit=10` | Choose one group from `bareilly`, `mathura`, `network` or `power_quality`. Filter by hypothesis, outcome, run or equipment. Pass next_after as after with unchanged filters, up to 100 cases per page |
| `/network/cases/{identifier}` | Inspect one saved case. Use the ID from the corresponding group in the overview. Cross-group lookups return 404 |

**Verification.** All 20 [reasoning](../tests/test_fault_reasoning.py) and [API](../tests/test_fault_reasoning_api.py) tests passed alongside 177 existing checks. A complete archive scan verified required fields, SQLite integrity and a one-to-one accounting of all 121,977 original event IDs. The hashes of 111 pre-existing files matched their starting values. All 67 Phase 7.7 lock entries and 22 Phase 7.8 evaluation entries matched. No new dependencies, retraining, operational scoring changes or frontend edits.
