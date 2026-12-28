# Phase 7.1 — Controlled ML performance foundation

SGCC is a retrospective ranking study against undated consumer proxy flags. CEEW is a day-ahead forecasting study against complete measured daily energy. The two tracks use separate inputs, predictions, and metrics.

## Protocol

The SGCC runner quarantines the union of the legacy seed-42 and Phase 6 research holdout IDs. Exact histories inherit quarantine. Detected near-history links also inherit quarantine through connected components. A near match differs at up to three of the 365 slots, with missingness compared explicitly. The candidate index uses four disjoint positional blocks. Buckets over 128 unique histories are skipped to bound work. The audit reports skipped buckets and compares OOF results after removing the detected multi-history components. This sensitivity check cannot detect arbitrary offsets, scale changes, meter replacements, or all near matches in the skipped buckets. Mixed-label histories are counted and retain their original proxy flags.

The first fold of a seeded four-way stratified component split supplies the development confirmation set. Three seeded component folds within the remaining development pool supply out-of-fold predictions. The runner writes and hashes the manifest before replay or candidate fitting. The historical replay uses original Phase 6.2 HGB settings, training consumers, and validation consumers. It verifies validation score parity and threshold parity. Historical holdout and external performance are existing references.

All ten candidates use the same HGB settings and folds. Balanced weights are derived separately from each fit cohort. The full representation has 27 fields. Missingness-only uses five explicit coverage or gap fields. The full representation without explicit missingness has 22 fields. Consumption-only also removes the constant horizon, zero and negative counts that accumulate with coverage, and the absolute high-reading count. The scale-normalized variant computes that same consumption view after dividing each raw series by its mean absolute observed load. Genuine zeros and gaps retain their original meaning. Consumption-only summaries can still encode missingness indirectly through valid adjacency and observation patterns.

Pooled inner OOF AP selects one candidate. Configuration order breaks AP ties. For each model, a threshold maximizing pooled OOF F1 is chosen on the Phase 6.2 grid from 0.10 to 0.90 by 0.01, with the lowest cutoff breaking ties. Ranking uses descending score and ascending consumer ID. Metrics by fold use the pooled threshold, so their threshold-based values summarize inner selection data. The isolated confirmation comparison fits only the frozen winner and full weighted baseline on all inner rows and applies the saved decisions. The 300 paired percentile bootstrap draws resample history components and hold scores and thresholds fixed. Intervals describe evaluation uncertainty conditional on the fits and omit search and refitting variability.

CEEW uses the saved Phase 6.4B chronological and meter-grouped train and validation partitions separately by district. Ridge uses the existing six causal features, a training-fitted scaler, and alpha 10. Persistence uses the exact previous day. Persistence fallback uses the previous day, then the prior week at the same weekday, then the prior 14-day median with five complete days required. Ridge fallback uses Ridge when all six features are available and otherwise uses the same fallback chain. Scoring is against complete conflict-free daily energy. Coverage is measured against complete validation targets. Common-target errors compare the same days. Signed error is prediction minus observation. Grouped forecasts can use earlier readings of the unseen meter as context. No electrical event labels enter fitting or evaluation.

Run from the repository root with a new run ID.

```powershell
python -B -m src.detection.research_phase_7_1 --run-id phase-7-1-reproduction
```

The runner uses existing dependencies, limits model threads to one, and checks a 25-minute elapsed budget between stages. It checksums its inputs before and after the run. Private manifests and consumer-level scores live under the ignored `artifacts/ml-research/` directory.

## SGCC exposure audit

The two historical holdouts shared 908 consumers. Quarantine removed 11,778 designated holdout consumers, 1,602 additional consumers linked by exact history, and 230 additional consumers linked by detected near history. Another 159 rows were ineligible. The near-match pass found 399 distinct linked history pairs in 93 multi-history components. Six oversized buckets covering 6,140 bucket memberships were skipped. Seven exact groups and eight components contained both proxy labels. The frozen three inner folds contain 7,147 / 7,136 / 7,162 consumers, with 604 / 609 / 652 positives. Confirmation contains 7,158 consumers and 616 positives. [Exposure artifact](../artifacts/ml-research/phase-7-1-foundation/sgcc_exposure.json)

## SGCC inner comparison

| Feature view | Weighted AP / F1 | Unweighted AP / F1 | Unweighted AP, folds 0 / 1 / 2 |
|---|---:|---:|---:|
| Full 27 features | 0.2688 / 0.3248 | **0.2853 / 0.3301** | 0.2797 / 0.2736 / 0.3089 |
| Consumption only | 0.2375 / 0.2969 | 0.2444 / 0.3001 | 0.2327 / 0.2333 / 0.2767 |
| Missingness only | 0.1522 / 0.2199 | 0.1571 / 0.2200 | 0.1616 / 0.1545 / 0.1504 |
| Scale-normalized consumption | 0.1706 / 0.2380 | 0.1749 / 0.2411 | 0.1621 / 0.1736 / 0.1978 |
| Full without explicit missingness | 0.2395 / 0.2978 | 0.2444 / 0.3019 | 0.2322 / 0.2334 / 0.2750 |

The full unweighted configuration won on pooled AP. Removing explicit missingness cost 0.0409 AP at the same weighting setting. Normalizing the consumption-only histories cost 0.0695 AP compared with the unweighted consumption-only model. Missingness alone ranked above the pooled 8.70% positive prevalence. These are predictive dependencies on this benchmark. The data cannot establish whether the dependencies arise from actual behavior, collection patterns, or the proxy-label process. [Frozen model and thresholds](../artifacts/ml-research/phase-7-1-foundation/sgcc_frozen_decisions.json)

### Historical replay and development confirmation

The historical HGB validation replay reproduced AP 0.2463 and the 0.65 threshold with maximum absolute score difference 1.11 × 10⁻¹⁶. The existing Phase 6.2 research holdout AP was 0.2942 and its F1 was 0.3472. Those holdout scores were not regenerated. Phase 7.1 performance comparisons use its own full weighted replay on the quarantined cohort.

| Cohort and model | Threshold | ROC-AUC | AP | Precision | Recall | F1 | FP / FN |
|---|---:|---:|---:|---:|---:|---:|---:|
| Historical Phase 6.2 validation replay | 0.65 | 0.7553 | 0.2463 | 0.2664 | 0.3403 | 0.2988 | 493 / 347 |
| Phase 7.1 inner full weighted | 0.65 | 0.7225 | 0.2688 | 0.3012 | 0.3523 | 0.3248 | 1,524 / 1,208 |
| Phase 7.1 inner full unweighted | 0.17 | 0.7288 | 0.2853 | 0.3042 | 0.3609 | 0.3301 | 1,539 / 1,192 |
| Confirmation full weighted | 0.65 | 0.7148 | 0.2411 | 0.2741 | 0.3506 | 0.3077 | 572 / 400 |
| Confirmation full unweighted | 0.17 | 0.7180 | 0.2491 | 0.2725 | 0.3442 | 0.3042 | 566 / 404 |

| Cohort and model | P@50 / 100 / 500 | R@50 / 100 / 500 |
|---|---:|---:|
| Historical Phase 6.2 validation replay | 50.0% / 49.0% / 29.8% | 4.75% / 9.32% / 28.33% |
| Phase 7.1 inner full weighted | 70.0% / 60.0% / 51.2% | 1.88% / 3.22% / 13.73% |
| Phase 7.1 inner full unweighted | 68.0% / 64.0% / 53.2% | 1.82% / 3.43% / 14.26% |
| Confirmation full weighted | 48.0% / 44.0% / 31.6% | 3.90% / 7.14% / 25.65% |
| Confirmation full unweighted | 56.0% / 47.0% / 32.8% | 4.55% / 7.63% / 26.62% |

The inner AP difference was +0.0166 with paired 95% CI [+0.0091, +0.0230]. Removing rows in detected multi-history components from the OOF evaluation left AP at 0.2688 weighted and 0.2853 unweighted. The confirmation AP difference was +0.0079 with paired 95% CI [−0.0023, +0.0169]. Its P@100 gain of 3 points had CI [−4, +11] points. Confirmation F1 fell by 0.0035 and false positives fell by six, with paired intervals spanning zero for both outcomes. The confirmation set comes from previously studied SGCC data. It was isolated from Phase 7.1 fitting and selection.

| Confirmation slice | Consumers / positives | Weighted FPR / recall | Unweighted FPR / recall |
|---|---:|---:|---:|
| Missing streak under 30 days | 4,195 / 305 | 5.73% / 22.95% | 5.81% / 23.28% |
| Missing streak at least 30 days | 2,963 / 311 | 13.16% / 46.95% | 12.82% / 45.34% |
| Mean consumption below inner P90 | 6,455 / 461 | 4.35% / 20.17% | 4.70% / 20.17% |
| Mean consumption at or above inner P90 | 703 / 155 | 56.75% / 79.35% | 51.82% / 76.77% |
| Zero streak under 30 days | 6,061 / 538 | 9.43% / 36.99% | 9.23% / 35.87% |
| Zero streak at least 30 days | 1,097 / 78 | 5.00% / 21.79% | 5.50% / 24.36% |
| All observed readings zero | 135 / 6 | 0.00% / 0.00% | 0.00% / 0.00% |

The larger false-positive rates among high-load and long-gap consumers persist under both weight settings. Both missed all six proxy positives in the all-observed-zero slice. Complete per-candidate fold metrics, slice counts and errors, and paired intervals are available in the isolated results. The run completed in 267.4 seconds. The four focused tests passed. Independent artifact checks verified input and split hashes, split disjointness, prediction membership, inner AP selection, confirmation AP and confusion counts, and CEEW coverage counts, MAE and RMSE. [Phase 7.1 results](../artifacts/ml-research/phase-7-1-foundation/results.json)

## CEEW validation forecasting

Errors are in kWh. Each row shows errors on that method’s available complete targets. Predictions on shared targets and per-track common metrics are in the artifacts.

| District and track | Method | Scored / complete | MAE | RMSE | Macro-meter MAE | Signed error |
|---|---|---:|---:|---:|---:|---:|
| Bareilly chronological | Ridge | 1,627 / 1,931 | 0.9644 | 1.4780 | 0.9144 | +0.2613 |
| Bareilly chronological | Persistence | 1,798 / 1,931 | 0.9408 | 1.5541 | 0.8960 | +0.0728 |
| Bareilly chronological | Persistence fallback | 1,931 / 1,931 | 0.9522 | 1.5736 | 0.9254 | +0.0487 |
| Bareilly chronological | Ridge fallback | 1,931 / 1,931 | 0.9615 | 1.4893 | 0.9356 | +0.2114 |
| Bareilly meter-grouped | Ridge | 319 / 379 | 0.8698 | 1.1554 | 0.8548 | +0.3014 |
| Bareilly meter-grouped | Persistence | 355 / 379 | 0.8732 | 1.2125 | 0.8601 | +0.1005 |
| Bareilly meter-grouped | Persistence fallback | 379 / 379 | 0.9068 | 1.2626 | 0.8982 | +0.0934 |
| Bareilly meter-grouped | Ridge fallback | 379 / 379 | 0.8921 | 1.1983 | 0.8842 | +0.2617 |
| Mathura chronological | Ridge | 141 / 217 | 0.5573 | 0.8080 | 0.5391 | −0.0701 |
| Mathura chronological | Persistence | 165 / 217 | 0.6004 | 0.9036 | 0.5967 | +0.0258 |
| Mathura chronological | Persistence fallback | 209 / 217 | 0.5971 | 0.9122 | 0.6290 | +0.0264 |
| Mathura chronological | Ridge fallback | 209 / 217 | 0.5646 | 0.8349 | 0.6084 | −0.0238 |
| Mathura meter-grouped | Ridge | 38 / 50 | 0.5736 | 0.6982 | 0.5219 | −0.2725 |
| Mathura meter-grouped | Persistence | 41 / 50 | 0.6969 | 0.8766 | 0.6577 | −0.0080 |
| Mathura meter-grouped | Persistence fallback | 49 / 50 | 0.6213 | 0.8094 | 0.6250 | −0.0086 |
| Mathura meter-grouped | Ridge fallback | 49 / 50 | 0.5589 | 0.7018 | 0.5782 | −0.1373 |

Both fallback policies have identical coverage. On that shared expanded set, Ridge fallback has lower MAE and RMSE in three tracks. Bareilly chronological persistence fallback has the lower MAE and macro-meter MAE, while Ridge fallback has lower RMSE. On the strict common subset, persistence leads Bareilly chronological MAE by 0.0110 kWh and Ridge leads the other three tracks. Mathura meter-grouped has just six validation meters. Test-period predictions and unverified electrical events were excluded from the comparison. [CEEW metrics](../artifacts/ml-research/phase-7-1-foundation/ceew_results.json)

## Proposed Phase 7.2

1. **SGCC ranking.** Use the Phase 7.1 unweighted full-feature model as the next ranking reference. Subject to approval, compare one regularized XGBoost and one LightGBM configuration under the same component folds and AP implementation. Predeclare the minimum AP and Precision@100 gains and a maximum acceptable FPR in high-missingness and high-load slices. Keep the historical and Phase 7.1 confirmation results frozen.
2. **SGCC false alarms and representation.** Compare a gap-aware evidence-quality policy at fixed inspection budgets and a small masked 1D CNN. Include values-only, mask-only, and joint inputs, controlled missing-block perturbations, and coverage/Recall@K on the omitted or deferred cases. A new independently labeled cohort is the appropriate gate for prospective evaluation.
3. **CEEW coverage.** Replay the two fixed fallback chains over multiple rolling development cutoffs and report errors on the fallback-only subset and by days since the previous usable reading. Continue to separate district and unseen-meter results. A blinded review with verified events is a separate study.
