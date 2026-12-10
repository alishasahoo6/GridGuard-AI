# Phase 6.5A | Explainable predictions and electrical evidence

All explanations use validation records and frozen Phase 6.2 or 6.4C models. SGCC and CEEW evidence files have separate schemas and identifiers. No model or threshold was fitted. The records support human review. Event causes, occupancy, theft and outages have no independent adjudication here.

## SGCC

On 7,045 validation consumers, the frozen classifier had AP 0.2463. Independently permuting each input five times (seed 42) gave the largest mean absolute-point losses in AP for consumption standard deviation (0.0690), longest missing streak (0.0528), missing-reading count (0.0236) and relative daily change (0.0227). Permutation breaks dependencies between correlated summaries. Its magnitude measures sensitivity to shuffling and can misstate the importance of any one feature.

The table uses the consumer nearest the median score within each outcome at the frozen 0.65 threshold. TP, FP, TN and FN refer to the undated proxy flag. Contributions are signed differences in model score relative to one actual median-score validation profile (0.3622). Features move from the reference to the case in schema order and reverse order. Averaging the two paths allocates interactions in an order-dependent way. Intermediate profiles can be physically inconsistent. These values explain score differences without establishing a cause or a calibrated probability.

| Proxy outcome | Consumers | Example score | Largest absolute contribution (signed) |
|---|---:|---:|---|
| TP | 179 | 0.7916 | Longest missing streak +0.2057 |
| FP | 493 | 0.7444 | Consumption standard deviation +0.3038 |
| TN | 6,026 | 0.3340 | Longest missing streak +0.1782 |
| FN | 347 | 0.4509 | Consumption standard deviation +0.1674 |

Other contributions offset the largest increase for the TN. A missing streak warrants checking collection history before interpreting consumption patterns.

## CEEW

Each Ridge contribution in kWh equals the frozen coefficient times the input standardized with training statistics. The intercept plus all six contributions reproduces the forecast after the original zero floor. This identity was checked against every saved validation forecast. Previous-day usage had the largest mean absolute contribution on each track. Signed residuals use observed minus forecast, retaining the Phase 6.4C choice of persistence for Bareilly chronological and Ridge elsewhere.

| Track | Mean absolute previous-day contribution (kWh) | IF alerts / common days | Frequency largest absolute historical deviation among alerts |
|---|---:|---:|---:|
| Bareilly chronological | 3.525 | 163 / 1,627 | 81 |
| Bareilly household-grouped | 2.769 | 32 / 319 | 13 |
| Mathura chronological | 0.500 | 15 / 141 | 7 |
| Mathura household-grouped | 0.675 | 4 / 38 | 1 |

The four signed deviations use the meter's prior 14 calendar days, at least five valid historical days and the original channel-specific scale floors. Their relative magnitudes describe the input to Isolation Forest. They do not assign a fraction of its score to a channel. Daily means include measured zero slots, which can substantially lower average voltage and frequency.





## Reproduction and evidence files

Run from the repository root with the existing research environment.

~~~powershell
python -B -m src.detection.research_phase_6_5a
python -B -m unittest tests.test_research_phase_6_5a
~~~

The isolated output directory is artifacts/ml-research/phase-6-5a-evidence. sgcc_permutation.csv retains five repeats per feature. sgcc_cases.json retains the reference and observed profiles and all signed contributions. ceew_ridge_coefficients.csv contains all four coefficient sets. ceew_alert_context.json summarizes deviations at the frozen budgets. ceew_cases.json contains the top forest and residual case for each track, local contributions, observations, history, limitations, alternatives and verification steps. ceew_telemetry_gaps.json separately records incomplete validation days with an unavailable anomaly score. Every investigation has unconfirmed status.

Three focused tests cover interaction allocation, unchanged features and standardized linear contributions. Runtime checks verify saved SGCC scores, local score reconstruction, Ridge forecasts and the selected residuals. The household-grouped Mathura review budget contains only four cases. These selected examples cannot estimate anomaly accuracy or prospective detection performance.

Individual case identifiers, dates and measurements are retained in the local research artifacts.
