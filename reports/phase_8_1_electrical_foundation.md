# Phase 8.1 · Electrical intelligence foundation

28 December 2026 · Phase 7.10 accepted · Offline calculations and data audit

**CEEW supports three-minute mean active power and voltage and frequency screening.** The files do not establish synchronized RMS measurements, reactive direction, equipment ratings or an upstream electrical boundary. No field power factor, reactive power, transformer loading, conductor loss or feeder residual can be reported from this pilot. The [new package](../src/electrical/) calculates these quantities when a caller has the required evidence.

## Feasibility matrix

Measured means a channel reported by the source, with no independent claim about meter calibration. Derived quantities need the listed assumptions. Simulated values describe the virtual system only. Unavailable quantities remain absent.

| Source | Measured or supplied | Derived with current inputs | Simulated | Unavailable or conditional |
|---|---|---|---|---|
| SGCC A, `data.csv` | Daily consumption values, unit unverified. FLAG is an undated proxy | Calendar coverage, missingness, zero counts and relative profiles | None in raw data | Physical kWh and kW until units and interval semantics are verified. No V, A, Hz, phase, PF, Q, S or network mapping |
| External B, `Electricity_Theft_Data.csv` | Separate daily values, unit unverified. CHK_STATE is a separate proxy | As for A, with negative readings flagged | None in raw data | Same physical limitations. Negative readings have no established export convention |
| CEEW Bareilly 2019 and Mathura 2021 pilots | Interval kWh, average V, average A and Hz, with source clock and district meter key | Mean kW, observed energy, coverage, voltage and frequency deviations, quality screens | None | RMS basis, phase configuration, Q, S, PF, nameplates, conductor resistance, topology and confirmed faults |
| CEEW published daily totals | Publisher aggregation in kWh | Reconciliation of matching meter-days. A 24-hour mean requires established complete coverage | None | Intraday shape, peak demand and completeness from the daily value alone |
| Transformer accounting | Selected downstream daily values may come from SQLite | Illustrative differences under the demonstration's assumed units | Feeder membership, ratings, input totals, drops, electrical parameters and fallback readings | No verified transformer meter, real topology, load curve, PF, conductor model or field residual |
| Virtual IoT | No field inputs | Simulated daily kWh divided by 24 h when valid | Consumer, date, feeder, kWh, quality events and outages in communications | Real V, A, Hz, RMS, PF, Q, S, thermal loading and interruption evidence |
| Future verified network | Caller supplies co-timed RMS, phase basis, rating and mapped energy windows | Calculation functions below, conditional on evidence | Separate demonstration source | No such complete network dataset was found |

The [daily adapters](../src/data/adapters.py) preserve a unit-agnostic value. The [compatibility assessment](../src/data/compatibility.py) records the unresolved units. Neither the operational display of kWh nor the [Phase 7.5 profile features](../src/detection/research_phase_7_5_features.py) establish electrical units. The latter describe seasonality, changes and consumption patterns. The foundation has no SGCC-to-CEEW join, identifier matching or calibration transfer.

## Local audit

The [read-only audit](../src/electrical/audit.py) read the two raw matrices without their outcome columns. Missing cells exclude dates absent from the header. B's one row without an ID was excluded.

| Matrix | Rows retained | Date columns | Missing cells | Observed zeros | Negatives |
|---|---:|---:|---:|---:|---:|
| A, 2014-01-01 to 2016-10-31 | 42,372 | 1,034 | 11,233,528 | 5,788,603 | 0 |
| B, 2015 | 9,956 | 365 | 493,666 | 550,500 | 1,442 |

A omits 2016-09-18 entirely. The local read-only SQLite check found 52,328 label rows but consumption samples for only 1,000 IDs per source, with 1,034,000 A rows and 365,000 B rows. The consumption table is a sample.

### CEEW interval checks

The four original [CEEW v2.0](https://doi.org/10.7910/DVN/GOCHJH) CSVs matched the publisher catalog and the [Phase 6.4B](phase_6_4b_ceew_preprocessing.md) SHA-256 records. This scope covers two pilot years only. The audit checked the source header, district prefix, timestamp grid, duplicate slots, measurement validity, energy round trips and matching published daily totals. It emitted aggregate counts only.

| Measure | Bareilly | Mathura |
|---|---:|---:|
| Meters | 46 | 35 |
| Observed three-minute slots with usable interval energy | 2,919,315 | 550,560 |
| Missing slots within observed meter date spans | 462,765 | 254,400 |
| Observed zero kWh | 475,664 | 114,476 |
| Zero kWh and positive V | 290,932 | 47,926 |
| All four channels zero | 184,728 | 66,550 |
| Positive kWh and zero reported A | 38,040 | 215 |
| Inconsistent voltage and companion channels | 1,772 | 45 |
| Nonzero V below 207 / above 253 | 34,894 / 907,142 | 1,173 / 291,029 |
| Nonzero Hz below 45 / above 55 | 990 / 52 | 4 / 8 |
| Reintegrated complete days agreeing within 0.001 kWh | 6,079 / 6,079 | 1,147 / 1,147 |

**Interpretation.** Flags overlap. The 38,255 positive-energy slots with zero reported current warrant investigation of resolution, averaging windows, register timing and channel quality. Retain the recorded kWh and its flag. Do not infer a fault, theft, outages or true zero demand from these combinations. Four simultaneous zeros are an interruption candidate only. A missing timestamp supplies no evidence of voltage. A positive voltage with zero energy can be ordinary low usage. The counts are slots, not events or customers.

The [CEEW adapter](../src/electrical/telemetry.py) uses the recorded timestamp as an offset-naive slot start for accounting. The timezone and start/end labeling have not been independently confirmed. Only pass `energy_semantics_verified=True` for a reconciled source. The existing district gate requires at least 30 complete pairs and at least 95% agreement within 0.001 kWh. The audit rechecked all 7,226 complete days using 480 distinct slots each. This validates aggregation arithmetic without providing a separate calibration check. The phase 6.4B preprocessor resolves exact duplicates and excludes conflicting keys. The new integration function rejects duplicates and overlaps.

## Engineering conventions

The [scalar functions](../src/electrical/physics.py) use finite real numbers. Pass `None` for unknown inputs. Invalid units cannot be inferred from a number, so parameter names specify units. Negative RMS magnitudes, impossible power factors, nonpositive durations and unsupported circuits raise `ValueError`. The adapters classify unavailable, malformed and negative import readings separately. Valid zeros remain observed. Rounding belongs at display time.

| Calculation | Formula and input contract |
|---|---|
| Apparent power S in kVA | `k × V_rms × I_line,rms / 1000`. Use k = 1 for single-phase terminal voltage, √3 for balanced three-phase line-to-line voltage or 3 for balanced line-to-neutral voltage. No implicit balanced approximation for unbalanced equipment |
| RMS line current in A | `1000 × S / (k × V_rms)`. Zero V and zero S leave current indeterminate. Positive S at zero V is inconsistent |
| Active power P in kW | `S × signed true PF`, or verified interval `kWh × 3600 / seconds`. For CEEW a three-minute slot gives `20 × kWh`. This is an interval mean, with no instantaneous peak inference |
| True PF | `P / S` for S > 0. Positive P denotes import and negative P denotes export. Convert meter-specific PF conventions first. A PF sign for leading or lagging cannot be passed as a flow sign |
| Reactive power Q in kvar | `±√(S² − P²)` only for a sinusoidal power triangle. Explicit reactive absorption gives positive Q and supply gives negative Q. Unknown direction leaves nonzero Q unavailable. Distortion, unknown waveform or unbalanced aggregate conditions do not justify this inference |
| Energy integration | Sum `P_mean × seconds / 3600` over nonoverlapping intervals. Signed active energy is permitted in the generic integrator. Missing spans are uncovered. A point sample alone cannot establish an interval mean |
| Loading | `100 × I_rms / rated_A` and `100 × S / rated_kVA` separately on matching equipment sides and rating bases. No kW-to-kVA substitution. Keep values above 100% visible |
| Conductor loss | `n × I_rms² × R_ac / 1000` kW for n identical current paths. Integrate the loss power for each interval to kWh. Use the resistance at working conditions. One full loop counts once, two identical single-phase conductors count twice, and balanced phases count three times with no neutral current. Sum unlike conductors separately |
| Energy balance | For an import-only boundary, discrepancy = input − sum of mapped downstream energy. Residual = discrepancy − supplied technical loss. All terms use kWh in the same window. Percentages use positive input as denominator. A known zero loss and an unavailable loss have different effects |

See the [Electrical Installation Guide power relationships](https://www.electrical-installation.org/enwiki/Definition_of_reactive_power) and [true versus displacement PF](https://www.electrical-installation.org/enwiki/Harmonic_distortion_indicators_-_Power_factor). The product of separate time-averaged voltage and current columns is insufficient for S or PF. The [EIA energy definition](https://www.eia.gov/energyexplained/electricity/measuring-electricity.php) explains the power-time conversion. The [DOE motor systems guide](https://www.energy.gov/sites/default/files/2014/04/f15/amo_motors_guidebook_web.pdf#page=133) describes resistive distribution losses. Squaring an average current misses variation. Conductor heating alone excludes core, stray and other losses.

The [window functions](../src/electrical/energy.py) require a source, point, start and exclusive end. Use the same reference clock throughout. Offset-aware times are compared in UTC. For naive times the caller must establish a common, unambiguous calendar. Windows track observed kWh, covered seconds, coverage fraction and complete kWh. Empty windows have no observed total. A missing meter, missing upstream total or partial coverage prevents a complete balance. An unknown or partial loss prevents a residual. Zero input leaves percentages unavailable. Negative discrepancies, negative residuals and loss above input are flagged without clipping. Bidirectional sites need a separately verified import, export, generation and storage model.

Only `METERED_NETWORK` and `TRANSFORMER_DEMO` support balance calculations. The caller must verify the declared source, physical mapping, instrument scaling, boundary, coverage and loss basis. A matching identifier alone cannot establish those facts. Keep synthetic results labeled through `result.source.simulated`.

## Configurable engineering screens

[Band and EngineeringLimits](../src/electrical/limits.py) store nominal values, inclusive limits and sources. A deviation is the observed minus nominal value in V or Hz, with percent relative to nominal. A recorded zero gets its own status even when its arithmetic difference is −100%. Missing channels have no deviation. The following comparisons are for screening only.

| Profile | Reference and scope |
|---|---|
| Pilot voltage | 230 V with 207–253 V inclusive. The ±10% comparison in [CEEW section 4.2](https://www.ceew.in/sites/default/files/ceew-study-on-what-can-smart-meters-tell-us-report.pdf#page=41) matches the prior pilot screen. The report also evaluates a narrower band |
| Pilot frequency | 50 Hz with a broad 45–55 Hz nonzero plausibility band from [Phase 6.4B](../src/detection/research_phase_6_4b.py). This is a project quality rule |
| Optional grid reference | 50 Hz with 49.900–50.050 Hz from [CERC IEGC 2023, regulation 30(2), statement of reasons §24.3](https://www.cercind.gov.in/regulations/180-SOR.pdf#page=103). Grid operating context only. Do not use three-minute household readings to determine compliance or apply this rule retrospectively |
| Equipment loading | 100% means equality to a supplied nameplate rating. A review flag requires a strict exceedance. Site policy, equipment thermal curves, ambient conditions, derating and duration are needed to assess consequences |

`power_consistency` checks absolute P against S, the PF domain, nonzero denominators and agreement with supplied PF. The sinusoidal identity is opt-in. Relative tolerance 1e−12 is for arithmetic only. Instrument accuracy, clock alignment and resolution require separate review. A missing comparison cannot establish that a measurement passed.

### Reuse

```python
from dataclasses import replace
from src.electrical.limits import CEEW_SCREEN, GRID_FREQUENCY_REFERENCE
from src.electrical.physics import Circuit, apparent_power_kva, power_factor

grid_comparison = replace(CEEW_SCREEN, frequency_hz=GRID_FREQUENCY_REFERENCE)

def single_phase_pf(voltage_rms_v, current_rms_a, active_kw):
    kva = apparent_power_kva(voltage_rms_v, current_rms_a, circuit=Circuit.SINGLE_PHASE)
    return power_factor(active_kw, kva)
```

Supply co-timed RMS data to this example. For the actual pilot, use `ceew_interval` and inspect its `flags`, `power.active_kw`, `voltage` and `frequency`. The [audit](../src/electrical/audit.py) shows the exact CSV mapping. [Window tests](../tests/test_electrical_energy.py) demonstrate integration and balance with explicit inputs.

## Existing modules and limitations

- [Transformer generation](../src/energy_accounting/reconciliation.py) assigns three synthetic transformers rated 250, 315 and 160 kVA. It constructs infeed from downstream totals with multipliers 1.038, 1.225 and 1.05 and drops consumers in the third example. A database fallback generates artificial daily values. None of these scenarios measures a real transformer discrepancy.
- [Accounting API](../src/api/routers/accounting.py) uses a 3.5% demonstration loss factor on the topology route. The legacy [loss calculator](../src/energy_accounting/loss_calculator.py) infers current from window-average energy, assumed voltage and PF. [Its schema](../src/energy_accounting/schemas.py) describes loop resistance while the single-phase branch doubles it. The Streamlit example supplies 0.05 Ω, 400 V and PF 0.90. The new code avoids importing those assumptions. Existing behavior, including coverage heuristics and clipping, remains unchanged.
- [Virtual streams](../src/simulator/stream_generator.py) advance by one day. The simulator's 15-second reporting setting does not define the kWh interval. [Injected events](../src/simulator/anomaly_injector.py) distinguish zero use and missing packets. Reverse flow and malfunction can both carry a negative-reading tag, so the import adapter flags both and withholds kW. No point was linked to a field consumer.
- Abnormal readings are review signals. Confirming a cause requires independent evidence such as a meter event log, synchronized feeder measurements, commissioning records, mapped topology or an adjudicated inspection. The package has no scoring, dispatch, enforcement or training hook.

## Reproduction

From the repository root, use the existing Python environment. The first command requires the existing local raw files and reconciled pilot. No download or retraining is performed. The focused tests use independent fixtures.

```powershell
python -B -m src.electrical.audit
python -B -m unittest discover -s tests -p "test_electrical_*.py" -v
python -B -m unittest tests.test_energy_accounting tests.test_simulator tests.test_scenario_evaluator tests.test_research_phase_6_4b tests.test_research_api tests.test_api tests.test_research_evidence_api tests.test_review_history tests.test_alert_service tests.test_inspection_priority tests.test_model_evaluation tests.test_false_positive_analysis
```

All **34 focused tests** and **94 regression tests** passed. The [physics tests](../tests/test_electrical_physics.py) cover units, signs, RMS conventions and configurable thresholds. The [telemetry tests](../tests/test_electrical_telemetry.py) exercise channel quality, source separation and real simulator classes. The window tests cover coverage gaps, invalid timing, mapping and residuals. No changes to frozen research evidence, API routes, operational scoring or frontend implementation.
