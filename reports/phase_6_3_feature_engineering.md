# Phase 6.3 — Electrical consumption feature engineering

## Existing inputs and experiment design

The 27 Phase 6.1 profile inputs cover load level and distribution, global dispersion and daily change magnitudes, directional change frequencies, missing and zero counts and streaks, whole-window trend, half-period drop, month-level variability, history coverage, and high and negative reading counts. The half-period ratio can dilute a shorter drop followed by recovery. Global dispersion pools stable and volatile periods. Monthly variability captures coarse seasonal variation, while weekday structure is on a different timescale. Direction frequencies omit the order of changes. The streaming code already has causal rolling and drop indicators. This experiment uses separate fixed-calendar consumer summaries for the offline model.

The Phase 6.2 Histogram Gradient Boosting model and its validation predictions were frozen as the reference. The runner reused the exact 27 inputs and grouped manifests, with the primary cutoff **2016-10-31**, 365 calendar days, 30 minimum valid days, and 50% minimum coverage. It computed new descriptors for the **28,765 train** and **7,045 validation** consumers only, checked each raw history fingerprint against the manifest, and reused the same Histogram Gradient Boosting settings (100 iterations, depth 4, learning rate 0.1, L2 penalty 1, balanced class weights, early stopping disabled, seed 42). Any fitted state and class weights come from train. Histogram Gradient Boosting handles undefined features as missing. The holdout and external cohorts were excluded from feature extraction and scoring.

Each group was tested both as the only addition to the 27 base inputs and by removing it from the full expanded set. The base-only replay checks the saved reference. AP and Precision@500 use validation scores, with ties resolved by consumer ID for the inspection budget. F1 uses each variant's validation-selected threshold from the original 0.10–0.90 grid. F1 at the frozen Phase 6.2 threshold of **0.65** provides a fixed-threshold comparison. Both F1 columns are descriptive because threshold selection and evaluation share the same validation data.

## Seven descriptors in `consumption-dynamics-v1`

All formulas operate within the fixed calendar. Missing dates and invalid readings remain missing, and observed zero stays numeric. Pair and transition calculations require adjacent observed calendar dates. Per-history scaling by the largest absolute reading preserves the ratios while improving numerical stability.

| Group | Feature | Formula and consumption relevance |
|---|---|---|
| Drop and recovery | Sustained drop days | Longest contiguous run below 50% of the positive median of the first 56 calendar days, after that reference period. The anchor requires 28 observed nonnegative readings. Missing and negative days interrupt the run. Measures persistence relative to the consumer's early load. |
| Drop and recovery | Recovery fraction | Among drop runs lasting at least 7 days with a full 14-day follow-up containing at least 10 usable days, fraction followed by 3 consecutive readings at or above 80% of the anchor. Undefined when no qualified run exists. Measures whether suppression persists or load returns. |
| Drop and recovery | Largest level step | Maximum absolute difference of adjacent 14-day means divided by the sum of their absolute values. Each window requires 10 observed days. Two zero means give zero. Captures abrupt load shifts in either direction. |
| Local dynamics | Median rolling CV | Median across 28-day windows of population standard deviation divided by mean absolute load. At least 21 observed days per window. Fully zero windows have zero variability. Measures typical local instability rather than dispersion across the entire year. |
| Local dynamics | Direction transition entropy | Conditional entropy of the next direction given the previous direction, divided by `log(3)`. Direction is down, flat, or up. At least 30 consecutive observed triples are required. Captures the predictability of direction changes after accounting for their frequency. |
| Periodicity | Weekday variance fraction | Between-weekday sum of squares divided by total observed sum of squares. Requires 4 observations per weekday and returns zero for constant load. Measures alignment with the weekly calendar. |
| Periodicity | Lag-1 autocorrelation | Pearson correlation of paired readings on adjacent calendar dates. Requires 30 observed pairs and nonzero variance on both sides. Measures short-term persistence or alternation. |

The cutoffs and formulas were fixed before fitting. These descriptors apply to daily consumption values with undocumented units. They capture load behavior that may also arise from occupancy, schedule changes, telemetry issues or seasonal demand.

## Validation results

The base-only replay matched the saved Phase 6.2 validation scores within **1e-12**. None of the seven expanded variants increased AP. The full set changed AP by **−0.0023** and left Precision@500 at **29.8%**. The local-dynamics-only variant had the highest Precision@500 (**30.8%**, 154 proxy positives versus 149 in the reference), alongside lower AP. This budget result is exploratory and was measured on the same validation data used to compare variants.

| Added feature groups | Validation AP | F1 | Selected threshold | F1 at 0.65 | Precision@500 |
|---|---:|---:|---:|---:|---:|
| Frozen Phase 6.2 reference / base replay | 0.2463 | 0.2988 | 0.65 | 0.2988 | 29.8% |
| All three groups | 0.2439 | 0.2960 | 0.68 | 0.2933 | 29.8% |
| Drop and recovery only | 0.2363 | 0.2980 | 0.67 | 0.2953 | 29.2% |
| All except drop and recovery | 0.2441 | 0.2953 | 0.70 | 0.2929 | 30.2% |
| Local dynamics only | 0.2435 | 0.2992 | 0.63 | 0.2989 | 30.8% |
| All except local dynamics | 0.2368 | 0.3004 | 0.67 | 0.2957 | 30.4% |
| Periodicity only | 0.2380 | 0.2885 | 0.64 | 0.2869 | 28.8% |
| All except periodicity | 0.2387 | 0.2989 | 0.66 | 0.2959 | 30.2% |

In the training-only redundancy audit, the largest level step had the strongest overlap with an existing feature (absolute Spearman **0.893** with global consumption CV). The strongest correlation between two new features was **0.641**, between sustained-drop days and largest level step. The positive early anchor was unavailable for **50.9%** of training consumers. Recovery fraction was undefined for **84.9%**, including consumers without a qualifying drop episode. Those coverage and redundancy findings limit the case for retaining the drop and recovery group.

Retain the frozen 27-input reference for further research. If a 500-inspection capacity is confirmed, the local-dynamics group is the strongest candidate for a prespecified budget comparison on an untouched, independently adjudicated cohort. Validation AP and F1 do not establish prospective theft detection because the labels are undated consumer-level proxies, and the shared validation cohort has already supported model and threshold selection.

The experiment took **85.4 seconds**, and all **five focused regression tests passed**. An independent check reproduced AP, F1 and Precision@500 from the saved scores, matched the input and feature cache hashes, and confirmed that every engineered row belonged to train or validation. Consumers sharing a history fingerprint had identical engineered features, including their missingness patterns.

## Reproduction

The [isolated run directory](../artifacts/ml-research/phase-6-3-consumption/) contains the new cache and its checksum sidecar, exact model and window configuration, input fingerprints, training-only redundancy audit, validation scores, and each ablation model. Use an unused run ID to reproduce from the existing raw file and frozen artifacts.

```powershell
python -B -m src.detection.research_phase_6_3 --run-id phase-6-3-reproduction-01
```
