# Phase 9.3 — End-to-end diagnostic validation

30 December 2026 · Offline engineering validation

**The first three positions included the primary simulated finding in 93.0% of clean positive trials after splitting credit for ties.** The primary appeared anywhere in 220 of 228. All eight misses involved a single register biased high or low while the signed feeder residual stayed inside the combined error allowance. Retain the allowance. A discrepancy inside it cannot distinguish that injection from measurement and model error.

Noise caused 16 false alarms in 84 control trials. All 16 were near a screening threshold. Prioritize independent measurement checks for marginal readings and maintain access to all simultaneous findings. These results describe the specified simulator and decision windows. There is no labelled field estimate, deployment approval or basis for an enforcement decision.

## What ran

The [scenario generator](../src/diagnostic_validation/signals.py) supplies instrument readings to the [diagnostic pipeline](../src/diagnostic_validation/pipeline.py). Only the source family, an opaque run identifier and measurements with their physical context reach inference. The [review renderer](../src/diagnostic_validation/reporting.py) records source, equipment, time basis, digest, inputs and units, support and counterevidence, limitations, alternatives, strength terms, severity and prioritized actions. Scoring happens after rendering.

| Input | Calculation and event path | Examples |
|---|---|---|
| Synthetic three-minute household readings | Shared interval conversion and quality flags, contiguous event detection, integrated voltage and frequency departures, then the meter rules and ranking | Occupied and vacant homes, near-limit voltage, interruption and recovery, sag, rise, lost current channel, conflicting supply channels, heavy load during a sag, simultaneous low voltage and high frequency, missing telemetry |
| Simulated transformer, conductors and registers | Four synchronized 15-minute intervals. Generate phase currents and receiving voltages, verify conservation before injection, then run transformer calculations, feeder balance, event runs, reasoning and ranking | Normal, near rating, aggregate or single-winding overload, high line or winding loss, register over- or under-reading, missing or shifted service, five concurrent findings |
| Synthetic synchronized waveform pairs | 6,400 samples/s at 50 Hz, whole cycles, harmonics through order 40. Calculate true and displacement power factor and distortion before ranking | Clean sinusoid, near-limit distortion, harmonics, lagging load and both effects together |

Household simulations have a distinct `simulated_interval_meter` source and explicit simulation mode. The original CEEW adapter and archive groups remain field-specific. A focal household watch has 120 preceding three-minute readings and a trailing observation to bound gaps. Its event runs share the watch boundaries. Restoration uses one slot immediately after a four-zero interval. The current fence uses the whole short trace as in the offline detector. This design does not test arbitrary overlaps or causal online estimation. Incomplete waveforms and off-grid timestamps lead to explicit acquisition checks. A valid independent phase observation can survive a rejected feeder balance.

## Label and holdout policy

The [protocol](../src/diagnostic_validation/protocol.py) specifies 28 source-specific scenarios, one primary question per positive scenario, other expected screens and two unresolved scenarios. Labels describe the observable electrical screens associated with an injection. For example, the register question asks for unexplained energy imbalance. The engine cannot identify meter gain as its unique cause.

Two preview configurations gave 224 development trials. Before final generation the [lock](../config/phase_9_3_frozen.json) recorded the source files, ordered trial design and labels. Twelve unseen configurations vary seeds, nameplate capacity (63–250 kVA), line voltage (376–430 V), watch duration (2–20 slots apart from restoration), harmonic order (3–29) and waveform length (6–20 cycles). Each parameter value is disjoint from its preview counterparts. The same scenario types recur. These are configured stress tests with shared models and paired perturbations, so trial counts do not represent independent customers or field prevalence. No threshold, weight, label or scenario was tuned after final evaluation.

Each configuration ran clean and with three separate perturbations.

- **Noise** applies a common offset up to ±5 V, ±4% current, ±0.5% frequency and ±1% energy variation to the meter watch, preserving observed zeros. Network measurements have up to ±2.6% current and ±0.4% register variation. Waveforms add coherent pickup up to 2.5 percentage points of the fundamental and Gaussian current noise with 0.02 A standard deviation.
- **Missing readings** remove the whole focal household watch, one of the downstream service readings or one current sample. A localized roster gap can support a communications check. Missing data alone cannot establish a loss of supply.
- **Clock mismatch** shifts household watch timestamps by one minute, a single service interval by four minutes or the waveform clock by one sample. The original missing and shifted controls retain their defects.

## Scoring and validation tables

Only labelled simulations enter these metrics. Each condition has 228 positive cases, 84 controls and 24 cases designed to be unresolved before perturbation. Top-k uses the original primary across all 228 positives, including misses and abstentions. A tie of size `t` with `b` candidates ahead earns `min(1, max(0, (k − b) / t))` when it includes the primary. This counts positions and gives the same result as averaging over all orderings of each tie. It prevents alphabetical order from deciding a diagnosis.

A separate check compares the **entire ranked set** with the expected observable findings under each perturbation. An unexpected ranked finding counts as an incorrect assertion. One control with one or more such findings counts as one false alarm. Exact cases also require the expected abstention decision. Missing or shifted evidence can therefore produce a correct abstention and still miss the original primary.

| Held-out condition | Top-1 | Top-3 | Primary anywhere | Exact cases / 336 | Incorrect / ranked | Missing / expected | False alarms / 84 | Correct / required abstentions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Clean | 80.70% | 92.98% | 220 | 328 | 0 / 340 | 8 / 348 | 0 | 24 / 24 |
| Noise | 78.51% | 90.35% | 214 | 302 | 21 / 351 | 18 / 348 | 16 | 24 / 24 |
| Missing readings | 10.53% | 15.79% | 36 | 336 | 0 / 204 | 0 / 204 | 0 | 216 / 216 |
| Clock mismatch | 5.26% | 10.53% | 24 | 336 | 0 / 84 | 0 / 84 | 0 | 300 / 300 |

All 564 required abstentions occurred. There were no additional abstentions. The missing-readings panel also produced 24 expected communications leads among the network controls. Counting all alerts would give 24 of 84 there. The drop to 36 and 24 surviving primary findings shows how much original diagnostic information was lost.

| Clean family | Cases | Labelled positives | Top-1 | Top-3 | First-place ties | Exact cases |
|---|---:|---:|---:|---:|---:|---:|
| Household | 144 | 96 | 93.75% | 100% | 12 | 144 |
| Network | 132 | 96 | 66.67% | 83.33% | 36 | 124 |
| Waveform | 60 | 36 | 83.33% | 100% | 12 | 60 |

Of the 84 noise-exposed controls, the 48 nominal or vacant runs had zero false alarms. Of the 36 near-limit controls, voltage triggered five, phase and transformer loading triggered together in five, and distortion triggered six. These 16 cases produced 21 incorrect assertions against the original state. The 18 missed findings comprise the eight register cases plus ten voltage findings in five scenario types. The study kept every such result.

## Representative investigations

The [held-out directory](../artifacts/electrical-diagnostics/phase-9-3/held_out/) contains 37 local reports, including the first clean run of each scenario and the first false alarm. Examples were selected in declared trial order.

- [Vacancy](../artifacts/electrical-diagnostics/phase-9-3/held_out/meter-vacant.md) retained live voltage and frequency with zero energy and current. No check triggered. Compare the [missing watch](../artifacts/electrical-diagnostics/phase-9-3/held_out/meter-blackout_of_data.md), where packet and supply records are needed.
- [Conflicting supply channels](../artifacts/electrical-diagnostics/phase-9-3/held_out/meter-conflict.md) placed meter inconsistency first and undervoltage second. Check the channel time bases before interpreting the low voltage.
- [Five concurrent findings](../artifacts/electrical-diagnostics/phase-9-3/held_out/network-compound.md) retained the injected feeder loss in all 12 runs. Phase imbalance and unexplained imbalance shared the first two positions. Three candidates shared the remaining position in the top three, so the designated feeder-loss question earned one third of a hit. Check the full list and preserve shared verification actions.
- [Distorted lagging load](../artifacts/electrical-diagnostics/phase-9-3/held_out/wave-distorted_lagging.md) gave equal priority to poor true power factor and distortion. Use a synchronized waveform to separate mechanisms.
- [First noisy false alarm](../artifacts/electrical-diagnostics/phase-9-3/held_out/first-false-alarm.md) recorded 256.34 V over two slots for a simulated 252 V control. The 253 V screen fired on the reported measurement. Compare an independent reference before attributing a supply issue.

## Separate CEEW replay

The [field validator](../src/diagnostic_validation/field.py) checked the original local publisher files and the accepted energy reconciliation gate. It replayed every meter trace through interval conversion and compared every event, evidence record and integrated deviation with the accepted Phase 8 archives. The verified records then fed the Phase 9.1 field adapter. Each reconstructed case matched its archived counterpart. Each Phase 9.2 ledger row matched the new ranks, severity, family, band, points and terms. Each case produced a report and contributed to a district digest. Eight private examples cover single findings, ordered alternatives, ties and gaps in the [field directory](../artifacts/electrical-diagnostics/phase-9-3/field/).

| Observed group | Meters | Observed slots | Missing slots | Observed four-zero slots | Events | Deviations | Windows | Ranked findings | Tied first | Unresolved gaps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Bareilly | 46 | 2,919,315 | 462,765 | 184,728 | 100,164 | 40,187 | 97,560 | 99,587 | 948 | 463 |
| Mathura | 35 | 550,560 | 254,400 | 66,550 | 21,813 | 9,258 | 21,108 | 21,541 | 412 | 261 |

The 118,668 windows are event-selected. The replay checks traceability and reproducibility. **No CEEW fault accuracy, false alarm rate or confirmed outage count can be inferred.** There are no verified fault labels or complete sampling frame of independently cleared visits. SGCC models and predictions stayed outside diagnostic inference.

## Runtime and reproducibility

A warm single-process run on this Windows host timed receipt of a generated block through validation, calculations, event detection, reasoning, ranking, input provenance and Markdown rendering. Generation, scoring, result hashing, file writes and the repeat pass were outside the timing. Timing includes early abstentions. The clean panel median was 7.30 ms and p95 was 12.53 ms. These are measurements for the specified window sizes on one host.

| All conditions | Trials | Median ms | p95 ms | p99 ms | Max ms | Largest traced allocation peak per call, KiB |
|---|---:|---:|---:|---:|---:|---:|
| Household | 576 | 8.81 | 13.05 | 16.03 | 24.32 | 24.68 |
| Network | 528 | 5.57 | 7.29 | 8.30 | 10.19 | 44.17 |
| Waveform | 240 | 6.63 | 11.72 | 13.30 | 14.54 | 199.91 |
| All | 1,344 | 6.32 | 12.19 | 14.07 | 24.32 | 199.91 |

The OS peak working set through the first simulation pass was 94.81 MiB including imports and accumulated results. A separate replay measured allocations with `tracemalloc`, which can omit native allocations. All 1,344 replayed input, case and report signatures matched. The independent field process used 129.55 MiB peak working set and recorded 903.79 seconds elapsed, including 808.53 seconds for raw checks. This wall time includes I/O and host delays. It is unsuitable as a per-event latency estimate.

The [runner](../src/diagnostic_validation/study.py) uses the existing Python 3.13.9 and NumPy 2.3.5 environment for this record. Use the checked-in lock for replay. The original one-time freeze preceded the first held-out run. Keep the panel fixed and use a new protocol and unseen configurations for any future rule changes.

```powershell
python -B -m src.diagnostic_validation.study
python -B -m src.diagnostic_validation.study --final
python -B -m src.diagnostic_validation.field
```

The first two commands need no private meter data. The field command needs the verified local Phase 6.4B inputs and Phase 8.2, 8.4, 9.1 and 9.2 field archives. Outputs stay under [phase-9-3](../artifacts/electrical-diagnostics/phase-9-3/) in separate preview, held-out and field directories. The simulation tables are `trials.csv`, `metrics.csv`, `scenarios.csv`, `timing.csv` and `resources.csv`. The field table is `field.csv`. Local summaries and manifests record checksums. Timing and resource outputs vary between runs. Keep all diagnostic files and per-case exports local.

Run the [16 focused tests](../tests/test_diagnostic_validation.py) and 269 regressions with the existing application interpreter and local archives.

```powershell
.\venv\python.exe -B -m unittest tests.test_diagnostic_validation
$regression = @(
    "tests.test_electrical_physics", "tests.test_electrical_telemetry", "tests.test_electrical_energy"
    "tests.test_electrical_diagnostics", "tests.test_electrical_diagnostics_api", "tests.test_electrical_power_quality"
    "tests.test_electrical_power_quality_api", "tests.test_transformer_feeder", "tests.test_distribution_study"
    "tests.test_fault_reasoning", "tests.test_fault_reasoning_api", "tests.test_energy_accounting"
    "tests.test_simulator", "tests.test_scenario_evaluator", "tests.test_research_phase_6_4b"
    "tests.test_research_api", "tests.test_research_evidence_api", "tests.test_api"
    "tests.test_app", "tests.test_review_history", "tests.test_cause_assessment"
    "tests.test_alert_service", "tests.test_inspection_priority", "tests.test_evidence_fusion"
    "tests.test_evidence_fusion_api"
)
.\venv\python.exe -B -m unittest @regression
```

All 285 tests passed. A separate calculation enumerated permutations of tied findings and reconciled the 16 aggregate and 112 scenario rows. All 21 earlier electrical files were unchanged. The 67 research lock entries, 22 evaluation entries and nine API pins matched. No new dependencies, retraining, operational scoring changes or frontend changes. **Await approval before Phase 10.**
