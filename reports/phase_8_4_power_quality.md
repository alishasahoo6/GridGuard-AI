# Phase 8.4 • Power quality and physical consistency

**28–29 December 2026.** The field analysis reconciled **49,445** three-minute voltage and frequency events across 81 CEEW meters. The eight synthetic scenarios exercise additional quantities that the field files cannot support. In the synthetic distortion case the displacement power factor was 0.980 and the true power factor was 0.872. The difference matters when considering reactive compensation.

## Field evidence and availability

The [field evaluator](../src/electrical/quality_field.py) verified the four original [CEEW v2.0 files](https://doi.org/10.7910/DVN/GOCHJH) against publisher metadata and the hashes in the accepted [Phase 8.2 snapshot](phase_8_2_electrical_diagnostics.md). It used the same reconciliation gates, source adapters, timestamp grid and meter boundaries. Event counts, affected meters, duration totals and severity distributions had to agree before publication.

| Quantity | Available evidence | Decision |
|---|---|---|
| Timestamp, district meter key | Offset-naive three-minute labels | Retain source clock, using the label as interval start. No verified timezone |
| Voltage, current and frequency | Reported average V, average A and Hz | Evaluate V and Hz deviations. Count zero and usable readings for each channel. No assumption that averages are synchronized RMS magnitudes |
| Energy and active power | Reconciled interval kWh | Apply the [Phase 8.1 conversion](../src/electrical/physics.py) to observed coverage. Three-minute mean kW = 20 × kWh |
| Apparent and reactive power, true and displacement PF | No co-timed RMS pair, fundamental phasors, measured Q or validated phase topology | Unavailable. No power triangle, reactive loading or PF correction inferred |
| Voltage and current imbalance | No simultaneous three-phase measurements at one point | Unavailable. Independent households cannot stand in for phases |
| Harmonic spectra and THD | No waveform samples | Unavailable. The three-minute series is never passed to the waveform analysis |
| Calibrated errors | No documented per-channel error bounds | Unavailable. Reporting increments do not establish instrument accuracy |

The field snapshot exposes a reason for each unsupported result. No SGCC records, simulated network quantities, inferred ratings or invented phase assignments enter the field evidence.

| Observation | Bareilly 2019 | Mathura 2021 |
|---|---:|---:|
| Meters | 46 | 35 |
| Recorded slots with usable numeric channels | 2,919,315 | 550,560 |
| Absent slots inside meter histories | 462,765 | 254,400 |
| Zero V / zero Hz | 186,495 / 186,498 | 66,595 / 66,595 |
| Zero A / zero kWh | 429,855 / 475,664 | 79,572 / 114,476 |
| All four channels zero | 184,728 | 66,550 |
| Positive kWh at zero A | 38,040 | 215 |
| Observed kWh | 43,295.062 | 3,772.419 |
| Mean kW per observed meter slot | 0.29661 | 0.13704 |

The mean uses observed energy divided by observed meter-hours. It is not an estimate of coincident feeder demand. Missing slots break runs and add no energy. Recorded zeros remain observations. All-zero rows remain interruption candidates subject to corroboration. The prior [zero-current investigation](phase_8_2_electrical_diagnostics.md) still applies.

## Deviation magnitude, severity and duration

Positive voltage values use 207–253 V around 230 V, the ±10% comparison in [CEEW §4.2](https://www.ceew.in/sites/default/files/ceew-study-on-what-can-smart-meters-tell-us-report.pdf#page=41). Positive frequency values use the existing 45–55 Hz broad plausibility screen around 50 Hz. Both bands include their endpoints. These are retrospective engineering screens. They cannot establish regulatory compliance or resolve waveform-scale sags, swells or transients.

The [accepted event engine](../src/electrical/diagnostics.py) groups consecutive matching slots by meter and direction. A run is high priority at 60 minutes, elevated at 15 minutes or from the third same-kind start in the trailing 24 hours, and ordinary review otherwise. Priority indicates review workload. The new export separately gives the extreme reading, signed departure from nominal, departure percentage, peak excess beyond the limit and the sum of excess × observed minutes (V·min or Hz·min). This last measure captures magnitude and persistence together, with no conversion into energy. The export also identifies events overlapping channel-quality flags.

| District and direction | Events | Meters | Review / elevated / high | Median / P95 / max minutes | Share of positive readings | Extreme |
|---|---:|---:|---:|---:|---:|---:|
| Bareilly low V | 5,117 | 46 | 949 / 3,756 / 412 | 6 / 84 / 531 | 1.277% | 0.07 V |
| Bareilly high V | 34,182 | 46 | 1,039 / 25,456 / 7,687 | 12 / 465 / 4,035 | 33.194% | 623.71 V |
| Bareilly low Hz | 836 | 8 | 158 / 678 / 0 | 3 / 6 / 36 | 0.036% | 2.76 Hz |
| Bareilly high Hz | 52 | 26 | 52 / 0 / 0 | 3 / 3 / 3 | 0.002% | 143.82 Hz |
| Mathura low V | 279 | 29 | 134 / 134 / 11 | 3 / 51 / 243 | 0.242% | 0.93 V |
| Mathura high V | 8,967 | 35 | 214 / 6,078 / 2,675 | 18 / 525 / 4,395 | 60.134% | 654.73 V |
| Mathura low Hz | 4 | 4 | 4 / 0 / 0 | 3 / 3 / 3 | 0.001% | 27.70 Hz |
| Mathura high Hz | 8 | 6 | 8 / 0 / 0 | 3 / 3 / 3 | 0.002% | 74.76 Hz |

The share denominator is all usable positive slots of that channel in that district. Duration is measured coverage, with no extrapolation across gaps. For example, 236 of the 836 Bareilly low-frequency events also carry channel-quality flags. Verify sensor range, scaling, weak-voltage frequency estimation, clock alignment and independent recorder data before interpreting the extremes. The source data alone cannot confirm a grid event.

## Physical consistency, uncertainty and correction

The [quality engine](../src/electrical/power_quality.py) reuses Phase 8.1 power consistency, power factor and deviation functions. Apply scalar identities only to measurements from one point, interval, direction convention and compatible power definition.

- For positive apparent power S, signed true PF is P / S. Absolute active kW cannot exceed kVA. PF at zero S is undefined. At a single phase or balanced sinusoidal load the displacement PF equals true PF, and S = hypot(P, Q) in compatible kilo-units. Positive Q denotes absorption. A distorted total has no enforced P–Q–S triangle. Fundamental Q₁ remains a separate signed quantity. See the [Electrical Installation Guide on PF under distortion](https://www.electrical-installation.org/enwiki/Harmonic_distortion_indicators_-_Power_factor).
- The reactive share is 100 × abs(Q₁) / S₁. The optional 100 × abs(Q₁) / rated kVA compares fundamental reactive magnitude to the supplied rating. This ratio alone cannot establish thermal loading. [Phase 8.3](phase_8_3_transformer_feeder.md) supplies the actual current and kVA rating checks.
- [Phase 8.3 magnitude imbalance](../src/energy_accounting/transformer.py) is 100 × maximum absolute deviation from the phase mean / mean. Require three synchronized RMS phase-to-neutral voltages or three line currents. Missing phases and zero means give no index. A measured zero phase among positive phases remains usable. Phase-angle or negative-sequence imbalance requires additional evidence.
- For an explicitly sinusoidal, lagging import with P > 0 and known Q ≥ 0, ideal capacitive kvar = max(0, Q − P × tan(acos(target displacement PF))). This assumes constant active power and unchanged voltage and frequency. The [compensation formula](https://www.electrical-installation.org/enwiki/Theoretical_principles_to_improve_power_factor) gives a reactive requirement only. Leading, exporting, distorted, incomplete or contradictory inputs withhold the recommendation. Assess the network, load variation and [harmonic resonance risk](https://www.electrical-installation.org/enwiki/Effects_of_harmonics_-_Resonance) before any equipment decision.

**Measurement uncertainty.** Supply nonnegative absolute half-widths in kW, kvar, kVA or dimensionless PF using `PowerErrors`. A missing bound leaves its comparison unavailable. Exact zero is an explicit bound. Keep nominal flags separate from interval comparisons.

1. Form closed measurement intervals and restrict S to nonnegative values. Check whether the PF interval intersects [−1, 1] and whether P, and sinusoidal Q when applicable, can fit within ±S.
2. For the sinusoidal triangle, calculate the smallest and largest possible magnitudes of P and Q, then compare their hypotenuse range with the measured S interval. For P = S × PF, compare P with the range of the four endpoint products using physically feasible PF values.
3. Calculate the possible signed PF from the four P/S corners only if the lower S bound is positive. Intersect with [−1, 1]. An interval touching the limit is compatible. Checks are necessary conditions evaluated separately, without a claim of joint feasibility or statistical confidence.
4. `band_check` separates the nominal voltage or frequency status from a bounded interval that can straddle a threshold. Unspecified channel accuracy cannot establish a definite bounded excursion.

Nominal PF below 0.90 in magnitude and reactive share above 50% are configurable local review choices. The demonstration correction target is 0.95. The phase policy inherits 2% voltage and 15% current deviation limits. These examples are independent of utility tariffs, equipment protection and compliance rules.

## Waveform assumptions and synthetic evidence

The [waveform engine](../src/electrical/waveform.py) requires finite, uniformly spaced, gap-free, anti-aliased samples and a known fundamental. The caller verifies sampling and common voltage/current timing. An integer number of cycles is required for the rectangular FFT. The highest selected harmonic must be strictly below Nyquist. The engine cannot detect aliasing that has already occurred upstream. See the [coherent sampling reference](https://www.analog.com/en/resources/technical-articles/coherent-sampling-vs-window-sampling.html) and [harmonic measurement guidance](https://www.electrical-installation.org/enwiki/Harmonic_measurement_in_electrical_networks).

Each simulation uses 1,280 synchronized samples at 6,400 samples/s over ten 50 Hz cycles. Harmonic terms are cosine RMS magnitudes and phase angles in radians. FFT bins are normalized by sample count, then positive-frequency magnitudes are multiplied by √2 except at Nyquist. DC and Nyquist retain their single-bin scaling.

- Total RMS uses all bins. Active kW uses the mean instantaneous V × A divided by 1,000. Apparent kVA uses total RMS V × total RMS A divided by 1,000. These totals include any DC, interharmonic and harmonic contributions.
- Fundamental P₁ and Q₁ use V₁ × I₁ × cos(φ₁) and V₁ × I₁ × sin(φ₁), respectively, divided by 1,000. The angle is voltage phase minus current phase. Displacement PF uses the fundamental alone.
- THD in percent is 100 × root-sum-square of RMS harmonic magnitudes from order 2 through 40 divided by fundamental RMS. DC and other bins are excluded. Missing or numerically negligible fundamentals (at most 10⁻¹² of total RMS) give no THD or angle. The implementation reports other-bin RMS separately. It does not perform standards-grade harmonic grouping or THD plus noise measurement.
- Voltage THD above 5% and current THD above 10% use [general diagnostic guidance](https://www.electrical-installation.org/enwiki/Usefulness_of_the_various_indicators_of_Harmonic_distortion). No grid-code finding follows. Waveform correction also requires explicit confirmation of sinusoidal operation. A declaration contradicted by nonfundamental RMS above 10⁻¹⁰ of total RMS is rejected. This tight numerical tolerance is for ideal fixtures.

| Synthetic case | Validated outcome |
|---|---|
| Poor PF | 230 V, 10 A, lagging PF 0.700. P = 1.610 kW, Q = 1.643 kvar and S = 2.300 kVA. Ideal correction to 0.95 requires 1.113 kvar |
| Leading PF | Q = −1.380 kvar, PF 0.800. No capacitive correction estimate |
| Harmonic distortion | Voltage THD 10%, current THD 50%, displacement PF 0.980 and true PF 0.872. Compensation withheld |
| Shared fifth harmonic | The fifth harmonic contributes 0.0736 kW. Total P = 2.1896 kW versus 2.1160 kW fundamental |
| Reactive loading | 64 kW, 48 kvar, 80 kVA, simulated 100 kVA rating. Reactive share 60%, reactive magnitude 48% of rating, ideal correction 26.964 kvar |
| Phase imbalance | 215 / 230 / 245 V and 12 / 10 / 8 A give 6.522% voltage and 20% current imbalance |
| Inconsistent measurements | 11 kW, 9 kvar, 10 kVA and PF 1.05. Four checks remain outside the stated bounds. PF derivation and correction withheld |
| Within uncertainty | 10.02 kW against 10 kVA raises nominal flags. The ±0.05 kW and ±0.05 kVA intervals permit overlap. No correction issued |

## Reproduction and read-only access

From the repository root, run the [field evaluator](../src/electrical/quality_field.py) and [synthetic study](../src/simulator/power_quality_study.py) independently. Field reproduction needs the local Phase 6.4B input and reconciliation files plus the accepted Phase 8.2 snapshot. Simulation requires none of those private data. Both use existing dependencies.

```powershell
python -B -m src.electrical.quality_field
python -B -m src.simulator.power_quality_study
python -B -m unittest tests.test_electrical_power_quality tests.test_electrical_power_quality_api
```

Keep the [local diagnostic directory](../artifacts/electrical-diagnostics/phase-8-4/) private. [field.json](../artifacts/electrical-diagnostics/phase-8-4/field.json) contains district and meter summaries, availability reasons and thresholds. [deviation_events.csv.gz](../artifacts/electrical-diagnostics/phase-8-4/deviation_events.csv.gz) contains every timestamped event with the accepted aliases. [simulations.json](../artifacts/electrical-diagnostics/phase-8-4/simulations.json) holds scenarios and analytic checks. The four waveform fixtures are available as [synthetic_waveforms.csv](../artifacts/electrical-diagnostics/phase-8-4/synthetic_waveforms.csv). Each JSON file has a SHA-256 sidecar and records the checksum of its associated export.

The [GET-only API](../src/api/routers/power_quality.py) uses [local research authentication](phase_7_9_research_api.md#using-the-local-api) and private, no-store responses. Reader failures return HTTP 503 without generating data or falling back to a different source.

| GET under `/api/v1/electrical/power-quality` | Response |
|---|---|
| `/field/bareilly` or `/field/mathura` | Measured evidence, availability limits, meter totals and district deviation summaries |
| `/field/bareilly/events?kind=overvoltage&limit=25` | Field events. Choose either district, filter by kind, severity or meter alias, and pass next_offset as offset. Up to 100 rows per page |
| `/simulations` | Synthetic case names, kinds and review policy |
| `/simulations/harmonic_distortion` | Replace the last segment with a case name to inspect synthetic inputs, results and validation |

**Verification.** All 28 new tests and 149 existing checks passed. The [calculation tests](../tests/test_electrical_power_quality.py) cover sign conventions, error bounds, waveform coherence, missing fundamentals, DC and interharmonics. The [API and artifact tests](../tests/test_electrical_power_quality_api.py) cover separation, access, checksums, scenario reproducibility and event totals. A separate comparison checked every exported event against Phase 8.2 and recomputed the extreme, signed departure and integrated excess from the original rows. All four routes were exercised through the application test client with both pilots and all eight simulations. The previous CEEW and feeder overviews remained available. No changes to accepted electrical implementations, frozen research artifacts, operational scoring or frontend behavior.
