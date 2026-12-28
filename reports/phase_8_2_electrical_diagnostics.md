# Phase 8.2 • Electrical anomaly diagnostics

**Engineering review, 28 December 2026.** Two Bareilly meters account for **36,718 of 38,255** positive-energy readings with zero reported current across the two pilots (95.98%). Start by checking their current-channel settings and register histories. Shifting the current series by one or two slots in either direction increases the district mismatch counts. These observations support a targeted measurement review. They do not establish an outage, defective meter, theft or grid disturbance.

## Evidence and coverage

The [offline evaluation](../src/electrical/evaluate.py) verifies all four original [CEEW v2.0 pilot CSVs](https://doi.org/10.7910/DVN/GOCHJH) against the release catalog and Phase 6.4B hashes. It requires the earlier interval-to-daily reconciliation gate and checks canonical row and expected slot counts. [Phase 8.1](phase_8_1_electrical_foundation.md) verified agreement on all 7,226 complete days. That check supports interval kWh arithmetic. It cannot certify a meter's accuracy or channel synchronization.

| Pilot | Meters | Recorded slots | Absent slots | Coverage | Four-zero slots | Positive kWh at 0 A |
|---|---:|---:|---:|---:|---:|---:|
| Bareilly 2019 | 46 | 2,919,315 | 462,765 | 86.32% | 184,728 | 38,040 |
| Mathura 2021 | 35 | 550,560 | 254,400 | 68.40% | 66,550 | 215 |

Only gaps between the first and last recorded slot of each meter are evaluated. For each meter the first label is at midnight and the last at 23:57. Absent dates can reflect collection or release gaps. No missing row is filled with zero. All present rows have usable numeric channels. This leaves 717,165 absent slots and 251,278 observed all-zero slots in distinct categories. Exposure differs across years and meters, so raw counts cannot rank district reliability.

The [engine](../src/electrical/diagnostics.py) accepts an ordered stream of [CEEW assessments](../src/electrical/telemetry.py) for one reconciled meter. It rejects mixed sources, mixed points, reversed, duplicate and off-grid records. It never reads SGCC, training labels, simulated transformers or IoT readings. All examples in the saved evaluation come from the pilots. Fixture readings and a hypothetical rating appear only in tests.

## Interpreting events

Timestamps use the source clock without an inferred timezone. The calculation treats the label as the start of a three-minute slot. Grouping is per district, meter and kind. A maximal run of adjacent matches spans `[start, end_exclusive)`, including across midnight. Its duration is three minutes times the number of slots. Gaps and unusable required inputs break a run. Unrelated valid channels retain their own evidence. A reported run can end at a gap or the record boundary, so its duration is observed coverage. Exact physical transition times remain unknown.

| Review screen | Default and basis | Sensitivity or limit |
|---|---|---|
| Voltage | Positive reported average V below 207 or above 253. [CEEW §4.2](https://www.ceew.in/sites/default/files/ceew-study-on-what-can-smart-meters-tell-us-report.pdf#page=41) compares ±10% and ±6% of 230 V | Exact ±6% gives 216.2–243.8 V |
| Frequency | Positive Hz outside 45–55. This is the project's [broad plausibility check](phase_6_4b_ceew_preprocessing.md) | 49.900–50.050 Hz from the [2023 Indian Electricity Grid Code](https://cercind.gov.in/Regulations/180-GAZ.pdf#page=128) provides context only. These earlier household readings cannot establish compliance |
| Candidate interruption | Observed kWh, V, A and Hz all zero, starting with one slot | Retain runs of at least two slots for a persistence comparison |
| Candidate recovery | The immediately following slot has positive V and Hz. Zero demand is allowed | One three-minute information marker. A gap, end of record or unresolved row supplies no recovery evidence |
| Abnormal current | Positive mean A above the meter's full-history Q3 + 3 × IQR. Use complete rows with positive A, V and Hz to estimate the quartiles. Require 100 such rows and nonzero IQR | [NIST boxplot fences](https://www.itl.nist.gov/div898/handbook/prc/section1/prc16.htm) also give Q3 + 1.5 × IQR. Both describe retrospective load outliers. No predictive or thermal claim |
| Rating-based overcurrent | Require a documented, same-source, same-point rating explicitly applicable to three-minute mean A. Flag strictly above rating × loading percentage / 100, initially 100% | Unavailable throughout the pilot. An RMS nameplate, inferred circuit limit or simulated rating cannot substitute |
| Measurement quality | Check absent rows, missing or invalid fields, positive energy at 0 A, zero V with positive kWh, A or Hz, and positive V with zero Hz | These flags can overlap other events. Zero kWh at positive V is permitted |

Band endpoints are inclusive. The engine rounds calculated current cutoffs to 12 decimal places to avoid treating equality as an exceedance through floating-point error. At one Mathura meter, Q1 and Q3 were both 0.05 A over 7,445 positive samples, so no statistical threshold was assigned. The remaining 80 meters had usable current profiles. The recorded V and A are averages. Their product cannot verify true apparent power or power factor.

**Recurrence and severity.** Count starts of the same kind on the same meter over `(start − 24 h, start]`. Mark the third and subsequent qualifying starts as repeated. A long run has one start. Earlier occurrences stay unchanged. Repeated quality issues also count within their own kind. Recovery markers stay informational. Review priority is high from 60 minutes, elevated from 15 minutes or for a repeated event or rating exceedance, and ordinary review otherwise. These timing choices and the 100-sample minimum are configurable local review conventions. No protection setting, fault probability or operational score follows from them.

## Results by event type

Cells give the number of events, affected meters, repeated starts and duration in minutes (median / nearest-rank 95th percentile). Distinct kinds can cover the same timestamp. Adding their durations would double-count exposure.

| Kind | Bareilly events | Meters | Repeats | Minutes | Mathura events | Meters | Repeats | Minutes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Undervoltage | 5,117 | 46 | 4,009 | 6 / 84 | 279 | 29 | 117 | 3 / 51 |
| Overvoltage | 34,182 | 46 | 32,278 | 12 / 465 | 8,967 | 35 | 8,294 | 18 / 525 |
| Candidate interruption | 21,896 | 46 | 18,189 | 9 / 102 | 4,099 | 35 | 3,174 | 12 / 216 |
| Candidate recovery | 21,795 | 46 | 0 | 3 / 3 | 3,983 | 35 | 0 | 3 / 3 |
| Low frequency | 836 | 8 | 678 | 3 / 6 | 4 | 4 | 0 | 3 / 3 |
| High frequency | 52 | 26 | 0 | 3 / 3 | 8 | 6 | 0 | 3 / 3 |
| Abnormal current | 12,585 | 43 | 10,662 | 6 / 54 | 4,061 | 34 | 3,161 | 9 / 48 |
| Missing telemetry | 463 | 46 | 1 | 1,440 / 8,640 | 261 | 35 | 0 | 1,440 / 7,200 |
| Inconsistent supply channels | 771 | 44 | 227 | 3 / 21 | 45 | 21 | 0 | 3 / 3 |
| Positive kWh at 0 A | 2,467 | 46 | 1,781 | 6 / 222 | 106 | 27 | 9 | 3 / 18 |
| Invalid or missing channel on present row | 0 | 0 | 0 | — | 0 | 0 | 0 | — |

Across voltage, frequency, abnormal current and interruption screens, 65,816 starts in Bareilly and 14,746 in Mathura were recurrent. Every meter had at least one such recurrence. In particular, crossings of the voltage limits are frequent. High counts can reflect oscillation around a boundary.

Of **25,995 candidate interruptions**, 25,778 have immediate candidate recovery. In Bareilly, 28 are followed by a gap and 73 by unresolved readings. In Mathura, 106 are followed by a gap, eight reach record end and two have unresolved readings. None of these 217 cases establishes continued loss of supply. These data cannot support confirmed interruption indices.

Including information markers and quality events, Bareilly has 100,164 records (21,795 information, 7,042 review, 58,775 elevated and 12,552 high). Mathura has 21,813 (3,983 information, 1,451 review, 12,425 elevated and 3,954 high). The local summary includes the maximum duration, severity and repeated-meter counts for each kind. Rating-based overcurrent is explicitly unavailable in both districts.

### Sensitivity to thresholds

Each comparison holds the meter and observation grid fixed. The table shows **events / matching slots**. The tighter frequency band tests a different question from the broad plausibility screen.

| Screen | Bareilly default | Bareilly alternate | Mathura default | Mathura alternate |
|---|---:|---:|---:|---:|
| Low V, ±10% to ±6% | 5,117 / 34,894 | 8,463 / 76,961 | 279 / 1,173 | 654 / 3,684 |
| High V, ±10% to ±6% | 34,182 / 907,142 | 42,688 / 1,646,772 | 8,967 / 291,029 | 7,727 / 403,911 |
| Low Hz, 45 to 49.9 | 836 / 990 | 47,850 / 118,611 | 4 / 4 | 9,857 / 20,168 |
| High Hz, 55 to 50.05 | 52 / 52 | 238,683 / 529,898 | 8 / 8 | 43,176 / 86,413 |
| Current, 3 to 1.5 IQR above Q3 | 12,585 / 76,872 | 26,223 / 159,383 | 4,061 / 20,388 | 7,853 / 32,774 |
| Interruption, at least 3 to at least 6 min | 21,896 / 184,728 | 15,620 / 178,452 | 4,099 / 66,550 | 3,124 / 65,575 |

The tighter upper voltage threshold includes more Mathura slots but combines adjacent excursions into fewer runs. Its lower voltage screen reaches 32 meters instead of 29. Both tighter frequency screens reach all 81 meters. Requiring six minutes removes 6,276 and 975 one-slot candidates while retaining every affected meter. Without independent ground truth, sensitivity describes workload and coverage, with no estimate of accuracy.

## What explains positive kWh at zero A?

The [investigation](../src/electrical/investigation.py) keeps the recorded energy and accompanies it with a quality flag. This is 1.56% of positive-energy rows in Bareilly and 0.049% in Mathura.

| Diagnostic | Bareilly | Mathura |
|---|---:|---:|
| Runs / affected meters | 2,467 / 46 | 106 / 27 |
| Median / 95th percentile / maximum kWh per conflicting slot | 0.005 / 0.017 / 0.108 | 0.003 / 0.006 / 0.006 |
| Recorded kWh across these slots | 248.778 | 0.590 |
| Exactly 0.001 kWh | 4,036 (10.6%) | 89 (41.4%) |
| Positive V and Hz | 36,309 | 172 |
| Zero V / zero Hz | 1,731 / 1,729 | 43 / 43 |
| Positive V and Hz with the same reported kWh also seen at positive A on that meter | 36,283 | 172 |

**Concentration.** The two leading Bareilly meters contribute 26,489 and 10,229 rows. Those counts represent 75.6% and 50.7% of their own positive-energy observations. Their longest runs last 1,311 and 666 minutes. The third contributes 766 rows, with zero V on 762 of them. Its evidence points to a different reporting pattern. In Mathura one meter contributes 122 of 215 cases (56.7%) across 13 runs. Ranking reflects counts, and exposure varies by meter.

**Reporting precision.** For each channel, rescale finite reported values to millionths after checking that precision, then take the integer greatest common divisor. Both district grids give 0.001 kWh, 0.01 A, 0.01 V and 0.01 Hz. The file increments describe recorded precision only. The analog resolution, current deadband, rounding rule, sensor calibration and exact integration windows are unknown. One energy increment over three minutes corresponds to 20 W of interval mean active power. This conversion gives no RMS current estimate. The largest contributors in both pilots report positive values down to 0.01 A. Across 36,455 of 36,481 conflicts with positive V and Hz, that meter also recorded the same kWh value with positive A. A single deterministic cutoff on reported energy alone cannot explain those pairs. The load waveforms could still differ.

**Paired timing check.** Hold the positive-energy timestamp fixed, then count zero current at each offset. Each center requires five consecutive records for that meter with usable kWh and A. Edges and gaps remove 17 conflicting slots in Bareilly and none in Mathura. Every offset within a row has the same denominator.

| Pilot | Eligible positive kWh centers | −6 min | −3 min | Same slot | +3 min | +6 min |
|---|---:|---:|---:|---:|---:|---:|
| Bareilly | 2,442,067 | 70,273 | 55,442 | **38,023** | 56,865 | 71,208 |
| Bareilly excluding its two largest contributors | 2,386,901 | 33,346 | 18,655 | **1,322** | 19,876 | 34,166 |
| Mathura | 435,549 | 7,139 | 4,090 | **215** | 4,161 | 7,221 |

Among matched conflicts, current is zero throughout the five-slot window in **35,348** Bareilly cases (93.0%) and **96** Mathura cases (44.7%). Only 204 and 35 have positive current immediately on both sides. Respectively 905 and 29 border a four-zero slot. These categories overlap. The largest contributor alone drops from 26,479 to 26,470 mismatches at −3 minutes, a difference of nine. No uniform clock correction is justified. Within-slot timing and meter-specific offsets remain possible.

**Engineering follow-up.** First obtain current-channel suppression settings, firmware and scaling records for the two dominant meters. Compare unrounded current samples and register pulses over aligned start and end times. Inspect sensor wiring records and status codes for simultaneous zero V and Hz. For isolated one-increment cases, examine how the meter allocates pulses across interval boundaries. Match candidate interruptions against power-down and restart logs plus independent feeder or voltage records before attributing loss of supply. Keep missing intervals in a separate communications review.

## Representative cases and checks

The [local case file](../artifacts/electrical-diagnostics/phase-8-2/representative_cases.json) includes exact timestamps, aliases, duration, review level, observed quantities, quality counts, hypotheses and checks. It selects the event nearest the median duration and the longest for each observed kind and district. The first archive ID breaks ties, so the 40 selections can repeat an example. The following descriptions omit household keys and dates.

| Pilot and selection | Evidence | Interpretation and next check |
|---|---|---|
| Bareilly, median interruption | Three consecutive four-zero records over nine minutes, then positive V and Hz | Review power-down and restart logs. A recorder zero-fill sequence could look similar |
| Bareilly, longest positive-energy / zero-current run | 437 slots across midnight, 2.307 kWh recorded, three supply contradictions, high priority | Inspect current scaling and unrounded channel history. One shifted register update cannot explain almost 22 hours of consecutive conflicts |
| Bareilly, longest low-frequency run | 36 minutes at 30.56–44.45 Hz with 92.02–167.84 V, 28th start in 24 hours | Check a calibrated recorder and the meter's frequency estimator at low voltage before making a grid claim |
| Bareilly, median abnormal current | 5.34–5.98 A above a 4.26 A statistical cutoff for six minutes, fifth start in 24 hours | Elevated review for recurrence. Compare load schedules and sensor configuration. No rating is known |
| Mathura, median overvoltage | Six slots at 254.81–256.84 V | Compare against a synchronized feeder trace and check sensor scaling |
| Mathura, longest undervoltage | 243 minutes at 189.67–206.61 V | Compare upstream voltage with local demand and inspect voltage-drop records |
| Mathura, longest positive-energy / zero-current run | 39 consecutive slots, 0.128 kWh with 261.38–270.00 V and 49.93–50.11 Hz | Review the current channel separately from the positive voltage and frequency channels |
| Mathura, longest gap | 13,920 absent slots over 29 days, no measurements | Check release completeness and communications logs. Its high priority describes coverage risk only |

Voltage maxima of 623.71 V in Bareilly and 654.73 V in Mathura call for validation of scale, instrument range and export encoding. The detector preserves these reports. It cannot independently verify those voltages.

## Reproduction and API

Use the existing Python environment from the repository root. The first command needs the local Phase 6.4B input and preprocessing directories under `artifacts/ml-research/`. It rebuilds only the separate local diagnostic snapshot. The fixture tests can also run without the private pilot, in which case saved-archive checks skip.

```powershell
python -B -m src.electrical.evaluate
python -B -m unittest tests.test_electrical_diagnostics tests.test_electrical_diagnostics_api
python -B -m unittest discover -s tests -p "test_electrical_*.py"
```

For reuse, construct `MeterTrace.from_samples(assessments)` from one ordered stream of `ceew_interval` results and iterate `trace.events(Policy(...))`. Supply sourced `EngineeringLimits` through the policy. A verified compatible `MeanCurrentRating` can be passed explicitly as `rating=`. The engine has no default current rating. Keep archive generation offline since statistical current screens use full histories.

Under [the ignored local directory](../artifacts/electrical-diagnostics/phase-8-2/), [summary.json](../artifacts/electrical-diagnostics/phase-8-2/summary.json) holds input hashes, policy values, profiles, distributions, sensitivity, per-meter timing analysis, guidance and the event database digest. [events.sqlite3](../artifacts/electrical-diagnostics/phase-8-2/events.sqlite3) holds one record per event or recovery marker. Join by kind to the summary's guidance, as the API does. [manifest.json](../artifacts/electrical-diagnostics/phase-8-2/manifest.json) records summary and case hashes. These are integrity checks for local files, without an external trust anchor. Aliases are assigned by district and first appearance in the pinned CSV. Keep this directory local.

The [read-only router](../src/api/routers/electrical_diagnostics.py) uses the [existing local research access controls](phase_7_9_research_api.md#using-the-local-api). It requires a direct loopback connection and a bearer token matching `GRIDGUARD_RESEARCH_TOKEN`. Access defaults to disabled. Successful responses use private, no-store caching. The reader checks the snapshot and opens SQLite in read-only mode. Missing or inconsistent backing files yield HTTP 503. No request triggers generation, retraining or scoring.

| GET under `/api/v1/electrical/diagnostics` | Response |
|---|---|
| `/overview` | Both sources, policy, alternate thresholds, event counts, affected meters, severity breakdowns and guidance |
| `/events?district=bareilly&kind=candidate_interruption&limit=25` | Full review evidence. Use `bareilly` or `mathura`. Optional filters include `meter`, `kind`, `severity` and `repeated`. Pass `next_after` as `after` with unchanged filters, up to 100 rows per page in archive ID order |
| `/zero-current?district=mathura` | District totals, lag comparisons and ranked aliases. Add the returned `meter` alias to inspect one profile |

Evidence records give min/max and sample counts for reported V, A and Hz, observed kWh sums and contributing slots. Numeric cutoffs use the corresponding channel unit. Missing values stay null. Quality counts can overlap. A missing rating produces an unavailable screen even when the event list is empty.

**Verification.** The 22 new tests passed alongside 97 existing checks covering Phase 8.1, accounting, simulation, CEEW preprocessing, the research API, application setup and selected operational endpoints. An independent pandas reconstruction from the original files matched district, meter, kind, timestamps, duration and recurrence for all 121,977 records. SQLite integrity checks passed. The frozen Phase 7.7 and 7.8 hashes matched all 67 and 22 entries respectively. No new dependencies, model training, operational changes or frontend edits.
