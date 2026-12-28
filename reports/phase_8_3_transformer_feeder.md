# Phase 8.3 • Transformer and feeder intelligence

**28 December 2026. All 11 scenarios use simulated equipment on a radial feeder.** The phase-imbalance case reached only 65% of total nameplate kVA while one winding reached 110% of rated current. Increasing feeder resistance raised technical losses to 7.59% of input in the peak interval, with zero unexplained energy. The distinction matters when deciding whether to review equipment loading, conductor parameters or the meter records.

No local field dataset establishes both the electrical parameters and the metering boundary needed here. The study makes no finding about an actual distribution transformer or consumer. A residual outside the stated uncertainty range calls for engineering review. It cannot identify theft, a fault or intent.

## Audit of the existing network modules

| Existing component | Audit finding | Phase 8.3 treatment |
|---|---|---|
| [Synthetic topology and reconciliation](../src/energy_accounting/reconciliation.py) | The three demonstration transformers have ratings of 250, 315 and 160 kVA. The generator selects daily records from the operational store or a random fallback. It constructs infeed by multiplying totals by 1.038, 1.225 or 1.05 and drops some meters for the third example. Default screens use 85% meter coverage, 10% discrepancy and 5% residual | Keep the demonstration and its callers intact. Generate independent simulated interval records without a database lookup or actual consumer identifiers |
| [Loss and aggregation helpers](../src/energy_accounting/loss_calculator.py) and [schemas](../src/energy_accounting/schemas.py) | Daily aggregation truncates timestamps, keeps the last duplicate and can report partial sums. The resistance model estimates current from mean kW, voltage and PF, then caps loss at input. The schema calls resistance a loop value while the single-phase implementation doubles it | Use explicit RMS currents and per-path AC resistances. Retain separate transformer and feeder losses. Compare complete windows and preserve signed differences |
| [Accounting API](../src/api/routers/accounting.py) and [virtual streams](../src/simulator/stream_generator.py) | The topology route applies an empirical 3.5% loss factor. Virtual meter payloads represent daily energy with a feeder label. They lack synchronized phase measurements | Preserve existing behavior. The new API serves an offline snapshot only |
| [Phase 8.1 calculations](phase_8_1_electrical_foundation.md) and [Phase 8.2 events](phase_8_2_electrical_diagnostics.md) | The verified CEEW files have household interval energy and reported averages. They lack verified synchronized RMS readings, phase assignment, transformer nameplates, a feeder inlet and a mapped consumer roster. SGCC cannot supply that mapping | Reuse the RMS power, line current, I²R, elapsed energy and mapped balance functions. No CEEW or SGCC readings enter these scenarios |

## Calculation contract

The modeled boundary runs from a gross-import inlet through one transformer, its secondary terminals and a common radial conductor run to a load bus with a declared set of consumer meters. All powers are interval means. RMS magnitudes and operating resistances apply to the same interval. Positive energy flows downstream. Multiple laterals, storage, reverse power and parallel supplies require a separately verified model. The simulation uses sinusoidal steady states, equal phase winding resistances, a stiff regulated secondary, a neutral return, and no leakage reactance or harmonic model.

### Loading, losses and efficiency

The [transformer module](../src/energy_accounting/transformer.py) accepts one terminal voltage and line current, one explicitly balanced three-phase line-to-line pair, or three phase-to-neutral pairs. Rated secondary voltage is the terminal voltage for one phase and line-to-line voltage for three. These conventions follow [Schneider Electric's transformer current calculation](https://www.se.com/us/en/faqs/FA338225/).

| Quantity | Calculation and limits |
|---|---|
| Apparent power S in kVA | Single phase uses V × I / 1,000. Balanced three phase uses √3 × V_LL × I / 1,000. Unequal phases use the arithmetic sum of V_LN,i × I_i / 1,000 as a loading measure |
| Rated line current in A | 1,000 × rated kVA divided by terminal V for one phase or by √3 × rated V_LL for three. Use nameplate voltage even when measured voltage changes |
| Loading and rating check | 100 × S / rated kVA and 100 × max(I_i) / rated line current. Exceeding either rating flags an interval. Equality is permitted. A balanced pair supplies one representative current and cannot measure imbalance |
| Copper loss in kW | Rated total winding I²R loss × mean across phases of (I_i / rated line current)². The rated value includes equivalent primary and secondary winding resistance at a specified temperature. The balanced formula uses a single current ratio |
| Core loss in kW | Use the supplied no-load loss when energized at approximately rated voltage and frequency. Verified de-energization gives zero. Unknown excitation or absent required loss data leaves the estimate unavailable |
| Feeder loss in kW | Sum I_i² × R_i / 1,000 over individually specified AC paths. Count a complete loop once or each wire separately. The network model expects one phase path and return, or three phase paths and their common neutral |
| Transformer efficiency | 100 × P_secondary / (P_secondary + P_copper + P_core). The feeder lies outside the transformer. For a period, use the corresponding energy sums. Idle energized efficiency is zero and zero input gives an undefined ratio |
| Phase imbalance | For three measured RMS currents or three measured LN voltages, use 100 × maximum absolute deviation from the mean / mean. A zero mean, absent phase or balanced aggregate gives no index. One explicitly measured zero among positive phases is valid evidence |

The [US Department of Energy transformer guide](https://www.energy.gov/sites/default/files/2019/10/f68/Transformers%20Buyer%27s%20GuideFinal10-16-17.pdf#page=5) describes the no-load and current-dependent loss components. Treating core loss as constant and winding loss as quadratic is an approximation. Obtain separate reference-temperature copper data before applying it to a field unit. A test report's total load loss can include stray components. Temperature correction, magnetizing current, aging and allowable emergency overload time are outside this calculation.

The magnitude index follows the [maximum-deviation current convention](https://productinfo.se.com/tesys_tera_master/tesys-tera-motor-management-system-user-guide/EN/TeSys-Tera-User%20Guide-DOCA0257EN-02.xml/%24/CurrentPhaseImbalance-4D761C2B). The voltage index uses the same descriptive statistic. Neither reconstructs phase angles or negative-sequence ratios. Neutral RMS current must be provided separately for an unbalanced network.

### Synchronized accounting and uncertainty

The [feeder module](../src/energy_accounting/feeder.py) uses the inlet's half-open time window. Start and exclusive end must match exactly, with aware timestamps normalized to UTC. Naive clocks require a documented common time basis. Mixed awareness cannot match. Never substitute a nearby time, estimate duration from the next packet, or use a calendar-date join.

- A verified field caller must supply `Source.METERED_NETWORK`, an identified transformer, documented parameters, the feeder map, a unique inlet and the complete expected consumer roster. The caller is responsible for verifying the mapping. Simulations use `Source.TRANSFORMER_DEMO`. The module rejects mixed sources, duplicate or unmapped meters and negative gross imports.
- A missing or partly covered meter withholds the complete downstream sum and residual. A clock mismatch withholds the comparison. Observed zeros retain their full coverage. Missing consumer telemetry need not invalidate a separately synchronized transformer observation. A misaligned secondary interval cannot supply transformer metrics for the inlet window.
- With unknown losses the gross discrepancy is still useful. With unknown uncertainty the signed residual remains available, but its significance is undetermined. Missing data and unknown parameters never become assumed zeros.

For a duration of h hours, calculate technical energy L = h × (core kW + copper kW + feeder kW). The measured difference D is inlet kWh minus the sum of downstream kWh. The unexplained residual R = D − L remains signed. Relative percentages are undefined at zero inlet energy. The implementation suppresses only derived cancellation noise within 16 floating-point spacings of the largest energy operand, preserving the original meter values.

For nonnegative absolute error bounds in kWh, the triangle inequality gives a conservative total B = inlet bound + sum of downstream bounds + technical model bound. The review interval is [R − B, R + B]. It requires no independence assumption or assigned confidence level. Zero on either boundary is inside. A strictly positive lower endpoint indicates unexplained excess input. A strictly negative upper endpoint indicates that metered energy plus modeled losses exceed the inlet beyond the supplied allowance. A sign flag in the underlying balance records direction even if the review interval includes zero.

The caller may supply the loss bound directly in kWh or as a fraction of the calculated loss. The snapshots use **0.5% of each reported reading plus 0.001 kWh per meter per interval**, and **10% of the modeled technical loss**. These are simulation choices. For real use, supply traceable limits covering meter calibration, instrument transformers, integration, synchronization, conductor temperature and model error. Bounds are added over time even when errors may persist systematically. If the assumptions fail, the range can understate uncertainty.

### Event policy

The [event engine](../src/energy_accounting/feeder_events.py) groups contiguous intervals independently by condition and feeder. It adds elapsed duration and splits on gaps or unavailable evidence for that condition. It rejects overlapping or unordered intervals and configuration changes. The following defaults are local demonstration choices for review, with no relay, regulatory or utility approval implied.

| Screen | Default | Rationale |
|---|---|---|
| Sustained overload | Above 100% kVA or peak phase current for at least 30 minutes | Compare with the supplied rating. The persistence rule retains two adjacent 15-minute intervals. The instantaneous result remains visible |
| High technical loss | Modeled technical kWh above 6% of inlet for at least 30 minutes, at 20% or greater kVA loading | Demonstrate resistance sensitivity. The load floor prevents energized idle consumption from triggering a high-ratio event |
| Positive or negative residual | A consistent sign outside the error interval for at least 30 minutes | Record signed energy and the summed bound across the actual run |
| Phase imbalance | Current deviation above 15% or voltage deviation above 2% | Review measured phase differences immediately. These illustrative limits are independent of the reference instrument's settings |
| Data quality | Incomplete telemetry, mismatched time, unavailable loss or uncertainty inputs | Group on occurrence and record the missing evidence. A communications issue does not establish supply loss |

Adjust persistence, technical loss, minimum loading and imbalance in `EventPolicy`. The scalar loading check accepts `loading_limit_pct`. The network study uses the 100% nameplate comparison. An event provides evidence and an engineering check. It never activates protection or modifies customer scoring.

## Simulation design and results

The [generator](../src/simulator/distribution.py) has no randomness or external input. It uses 12 consecutive 15-minute intervals starting at 00:00 UTC on 1 January 2026, an arbitrary simulation clock. The per-unit base current profile is 0.30, 0.34, 0.38, 0.40, 0.60, 0.65, 0.70, 0.65, 0.40, 0.38, 0.34, 0.30. The middle four slots cover 01:00–02:00 UTC. The line resistance variant applies for the entire run.

| Illustrative parameter | Single phase | Three phase |
|---|---:|---:|
| Rating and nominal secondary voltage | 25 kVA, 230 V terminal | 100 kVA, 400 V LL, wye |
| Rated secondary current | 108.70 A | 144.34 A |
| Rated copper / energized core loss | 0.38 / 0.08 kW | 1.40 / 0.30 kW |
| Resistance per phase or neutral path | 0.020 Ω | 0.025 Ω, raised to 0.135 Ω in the resistance scenario |
| Consumer meters | One | Three, one per phase |

The simulator imposes RMS current phasors lagging the sending voltages at PF 0.95. The three voltage angles are 0°, −120° and +120°. Neutral current magnitude is the magnitude of the complex phase-current sum. Receiving phase voltage subtracts the phase conductor drop and common neutral displacement. Consumer power uses the real part of receiving voltage times conjugate current. Inlet power adds the simulated winding and core losses to sending power. Extra unmetered current flows through the same physical conductors. Meter error, timestamp shifts and packet removal change the observations only.

The [validation runner](../src/simulator/distribution_study.py) checks modeled feeder I²R against sending minus receiving power, and winding loss against an equivalent winding resistance. It also compares the signed residual with known omitted energy minus metering error. The analyzer receives the meter and electrical observations plus its error policy. The simulation truth is kept separately for validation. These self-consistency checks cannot validate actual equipment performance.

### Three-hour results

Residual bounds below cover the entire three-hour run. Event evidence covers only the qualifying contiguous portion. Values are rounded for display. A dash means a complete comparison was unavailable.

| Scenario | Peak kVA loading | Peak phase loading | Transformer efficiency | Feeder kWh lost | Residual ± bound, kWh | Result |
|---|---:|---:|---:|---:|---:|---|
| Normal | 70% | 70% | 98.59% | 1.061 | 0 ± 1.635 | Within bounds |
| Overload | 115% | 115% | 98.27% | 2.465 | 0 ± 2.376 | Sustained overload |
| Single phase | 110% | 110% | 98.39% | 0.421 | 0 ± 0.477 | One 15-minute exceedance |
| Technical losses | 70% | 70% | 98.59% | 5.727 | 0 ± 2.078 | High technical loss |
| Unmetered consumption | 82% | 82% | 98.54% | 1.327 | +11.256 ± 1.743 | Positive residual |
| Meter reads 12% high | 70% | 70% | 98.59% | 1.061 | −2.444 ± 1.647 | Negative residual |
| Meter reads 0.4% high | 70% | 70% | 98.59% | 1.061 | −0.081 ± 1.635 | Within bounds |
| Missing telemetry | 70% | 70% | 98.59% | 1.061 | — | 8 of 12 windows usable |
| Five-minute clock shift | 70% | 70% | 98.59% | 1.061 | — | 8 of 12 windows usable |
| Phase imbalance | 65% | 110% | 98.48% | 1.456 | 0 ± 1.687 | Current imbalance and sustained overload |
| Energized idle hour | 40% | 40% | 98.17% | 0.398 | 0 ± 0.892 | Core power persists during idle |

The 132 intervals produced eight events, all covering the middle hour. These checks help interpret the outputs.

- In normal operation, 131.05025 kWh entered the transformer. Core and winding losses were 0.90000 and 0.95025 kWh. The secondary delivered 129.20000 kWh. The feeder dissipated 1.06055 kWh and the meters accounted for 128.13945 kWh. Higher line resistance changes the delivered energy with the same sending current. Raising the technical-loss screen to 8% removes the high-loss event.
- The unequal phase currents were 110%, 45% and 40% of rating. They generated 69.23% current imbalance and 97.63 A neutral current. Check winding loading, phase allocation and the neutral path. The single-phase excursion becomes a sustained event only when the persistence setting is shortened to 15 minutes.
- Adding an unmetered load equal to 12% of rated current on each phase gave a one-hour residual of +11.256 ± 0.898 kWh. A 12% gain error on one downstream meter produced −2.444 ± 0.802 kWh over the same duration. Check roster completeness, meter ratios, clocks and loss inputs before attributing a discrepancy to any cause.
- Each data-quality intervention affected one consumer for four slots. The analyzer withheld the full-period balance while retaining the independently valid transformer observations. During the idle hour, measured downstream zero stays zero, transformer efficiency is zero and core loss is 0.30 kW.

## Reproduce and inspect

Run from the project root with the existing environment. The offline command writes only the [Phase 8.3 directory](../artifacts/electrical-diagnostics/phase-8-3/). It does not access the operational database, frozen models, private CEEW readings or internet.

```powershell
python -B -m src.simulator.distribution_study
python -B -m unittest tests.test_transformer_feeder tests.test_distribution_study
```

[study.json](../artifacts/electrical-diagnostics/phase-8-3/study.json) contains parameters, network maps, reported values, simulation truth, interval calculations, event evidence, summary totals and validation results. [validation.json](../artifacts/electrical-diagnostics/phase-8-3/validation.json) records the study SHA-256 and per-scenario checks. Two consecutive builds in the same environment produced identical study bytes. The maximum absolute energy conservation difference was below 3.56 × 10⁻¹⁵ kWh. The comparison tolerance was 10⁻¹⁰ kWh.

The [read-only API](../src/api/routers/feeder_diagnostics.py) uses [existing local access controls](phase_7_9_research_api.md#using-the-local-api). It requires direct loopback and a bearer token matching `GRIDGUARD_RESEARCH_TOKEN`. Requests read the validated snapshot without regenerating it. Missing or inconsistent artifacts yield HTTP 503. Each successful response includes the simulation label and private, no-store cache instructions.

| GET route | Contents |
|---|---|
| `/api/v1/electrical/feeders/overview` | Scenario names, network parameters, summary totals, coverage, event policy and validation |
| `/api/v1/electrical/feeders/scenarios/phase_imbalance` | Replace the final segment with any scenario name from the overview to inspect observations, calculations and separate simulation truth |
| `/api/v1/electrical/feeders/events?scenario=overload` | Filter events by scenario or omit the query for all events. Each includes the simulated source, time window, duration, evidence and suggested check |

The [calculation tests](../tests/test_transformer_feeder.py) and [simulation and API tests](../tests/test_distribution_study.py) cover rating boundaries, missing parameters, duration, sign, clock alignment, phase and return currents, error propagation, data separation and access control. **30 focused tests and 119 existing checks passed.** The existing checks cover electrical diagnostics, accounting, simulation, CEEW preprocessing, research API contracts, application setup and selected operational endpoints. A separate read-only check compared all scenario responses with the snapshot, verified that the file hashes stayed unchanged and exercised the accepted CEEW overview.

The pre-existing accounting, simulator and electrical calculation files were preserved. The accepted Phase 8.2 snapshot and the Phase 7.7 and 7.8 frozen checksums matched. No new dependencies, ML training, scoring changes or frontend changes.
