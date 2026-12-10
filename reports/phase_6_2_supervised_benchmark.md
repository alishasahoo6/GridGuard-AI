# Phase 6.2 — Controlled supervised benchmark

This offline experiment compares three supervised detectors with the saved Phase 6.1 Isolation Forest on consumer-level proxy labels. The primary comparison is the validation-selected candidate's average precision (AP) against Isolation Forest on the primary holdout.

## Methodology

- Reused the 27-column `calendar-profile-v1` caches, 365-day windows, coverage rules, and exact Phase 6.1 manifests. The primary partitions contain 28,765 training, 7,045 validation, and 6,330 holdout consumers. The separate external cohort contains 9,513 consumers. The runner verifies cache checksums and matches consumer IDs, labels, groups, eligibility, and saved scores by ID. No history group crosses primary partitions. The eligible cohorts share zero IDs and zero history vectors.
- Fit one prespecified configuration per family. Logistic Regression used training-median imputation, standardization, and balanced class weights. Random Forest used training-median imputation, 100 trees, depth at most 10, 12 minimum samples per leaf, and balanced class weights per bootstrap sample. Histogram Gradient Boosting used native missing-value handling, balanced class weights, 100 iterations, depth at most 4, learning rate 0.1, L2 regularization 1.0, and disabled early stopping. All weights and transforms derive from training. Seed 42 and single-threaded execution kept the comparison bounded.
- Selected the candidate by highest validation AP and selected one threshold per supervised model by validation F1 over 0.10–0.90 in increments of 0.01. Ties in the threshold sweep favor the lowest cutoff. The existing Isolation Forest used its saved 0.58 threshold. The runner saved the selection and thresholds before scoring both evaluation cohorts. Results for the other supervised families are descriptive.
- Computed threshold metrics and score-ranked inspection budgets of 50, 100, and 500, breaking equal scores by consumer ID. Paired percentile 95% intervals use 500 resamples of whole history groups per cohort, with the same draw for every model. Intervals are conditional on this split and these fitted models. They do not account for training or selection variability.

To reproduce with the existing Phase 6.1 artifacts, run from the repository root with an unused run ID.

```powershell
python -B -m src.detection.research_phase_6_2 --run-id phase-6-2-reproduction-01
```

The [isolated run directory](../artifacts/ml-research/phase-6-2-supervised/) contains source fingerprints, frozen decisions, all validation and evaluation scores and labels, three serialized models, full bootstrap intervals, and measured timings. Phase 6.1 and production artifacts were read-only inputs.

## Results

**Histogram Gradient Boosting was selected on validation AP.** It reached **0.2942 holdout AP** versus **0.1735** for the cached Isolation Forest. The paired difference was **+0.1207** (95% CI **+0.0962 to +0.1433**). Random Forest had the highest external AP among the three supervised models. Candidate selection remains based on the primary validation cohort.

| Model | Validation AP | Frozen threshold | Training (s) | Validation / holdout / external inference (s) |
|---|---:|---:|---:|---|
| Isolation Forest | 0.1317 | 0.58 | Cached | Cached |
| Logistic Regression | 0.2111 | 0.58 | 0.56 | 0.018 / 0.015 / 0.010 |
| Random Forest | 0.2261 | 0.54 | 14.22 | 0.107 / 0.130 / 0.111 |
| Histogram Gradient Boosting | 0.2463 | 0.65 | 9.10 | 0.122 / 0.122 / 0.153 |

| Cohort | Model | ROC-AUC | AP | Precision | Recall | F1 | TN / FP / FN / TP | Paired AP difference 95% CI vs. Isolation Forest |
|---|---|---:|---:|---:|---:|---:|---|---|
| Holdout | Isolation Forest | 0.6093 | 0.1735 | 0.2252 | 0.1904 | 0.2063 | 5,365 / 382 / 472 / 111 | Reference |
| Holdout | Logistic Regression | 0.7050 | 0.2448 | 0.2424 | 0.3671 | 0.2920 | 5,078 / 669 / 369 / 214 | +0.0543 to +0.0912 |
| Holdout | Random Forest | 0.7307 | 0.2824 | 0.3101 | 0.3739 | 0.3390 | 5,262 / 485 / 365 / 218 | +0.0867 to +0.1305 |
| Holdout | Histogram Gradient Boosting | 0.7419 | 0.2942 | 0.3253 | 0.3722 | 0.3472 | 5,297 / 450 / 366 / 217 | +0.0962 to +0.1433 |
| External | Isolation Forest | 0.6917 | 0.2753 | 0.3213 | 0.3503 | 0.3352 | 7,427 / 887 / 779 / 420 | Reference |
| External | Logistic Regression | 0.7332 | 0.3300 | 0.3998 | 0.4078 | 0.4038 | 7,580 / 734 / 710 / 489 | +0.0318 to +0.0791 |
| External | Random Forest | 0.7894 | 0.4332 | 0.4778 | 0.3595 | 0.4103 | 7,843 / 471 / 768 / 431 | +0.1334 to +0.1851 |
| External | Histogram Gradient Boosting | 0.7838 | 0.4280 | 0.4655 | 0.3828 | 0.4201 | 7,787 / 527 / 740 / 459 | +0.1292 to +0.1777 |

| Cohort | Model | Precision / recall @50 | Precision / recall @100 | Precision / recall @500 |
|---|---|---|---|---|
| Holdout | Isolation Forest | 54% / 4.63% | 47% / 8.06% | 22.2% / 19.04% |
| Holdout | Logistic Regression | 54% / 4.63% | 42% / 7.20% | 30.0% / 25.73% |
| Holdout | Random Forest | 58% / 4.97% | 51% / 8.75% | 35.4% / 30.36% |
| Holdout | Histogram Gradient Boosting | 60% / 5.15% | 52% / 8.92% | 36.4% / 31.22% |
| External | Isolation Forest | 42% / 1.75% | 45% / 3.75% | 44.0% / 18.35% |
| External | Logistic Regression | 54% / 2.25% | 41% / 3.42% | 51.4% / 21.43% |
| External | Random Forest | 92% / 3.84% | 83% / 6.92% | 60.2% / 25.10% |
| External | Histogram Gradient Boosting | 86% / 3.59% | 84% / 7.01% | 57.0% / 23.77% |

The run took **80.8 seconds** and completed all 500 bootstrap draws per cohort. Full per-model and paired intervals are in [results.json](../artifacts/ml-research/phase-6-2-supervised/results.json). A separate check reproduced the validation choices, ROC-AUC, AP, confusion counts, and the Phase 6.1 baseline values from existing scores. The six cached input tables and other recorded Phase 6.1 inputs matched the hashes from run start.

All four focused tests passed. They cover label and group alignment, training-only preprocessing, validation-only selection, and paired group resampling. Joblib reported that Windows' physical-core lookup was unavailable and fell back to the logical-core count. The experiment used the explicit one-thread limits.

## Interpretation and Phase 6.3 recommendation

Both evaluation datasets were used in Phase 6.1, and the exact cohorts were reused here. `FLAG` and `CHK_STATE` are undated consumer-level proxy labels with unverified equivalence across datasets. These results measure retrospective ranking against the proxies. They cannot establish independent prospective generalization, early detection, or confirmed theft. Recall at a fixed budget refers to the share of proxy positives recovered in the evaluated cohort.

For Phase 6.3, freeze the validation-selected model and an inspection budget before collecting an untouched cohort with dated adjudications. Evaluate paired AP and precision at that budget against Isolation Forest, with history grouping and explicit eligibility. Keep the existing production model selection pending that evidence.
