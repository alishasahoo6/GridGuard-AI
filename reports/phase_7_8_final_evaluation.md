# GridGuard AI · Phase 7.8 final frozen evaluation

26 December 2026 · [Phase 7.7 accepted](phase_7_7_validation_protocol.md) · Authorized retrospective run complete · Integration pending approval

**Neither history track passed the frozen research criteria. Keep both blends as offline comparators.** On the primary 1,035-day confirmation panel, the clean blend ranked 75 proxy positives in the first 100 places, compared with 64 for MiniROCKET. It reduced high-load false alarms but missed five more high-load positives. The robust blend ranked damaged histories better, yet its locked cutoff generated 810 false positives after a simulated 90-day gap, more than four times the intact count of 199.

[Filterable workbook with all nine tables](../artifacts/ml-research/phase-7-8-evaluation/GridGuard_Phase_7_8.xlsx) · [Complete frozen results](../artifacts/ml-research/phase-7-7-final/results.json) · [Verification record](../artifacts/ml-research/phase-7-8-evaluation/verification.json)

## What was evaluated

The [accepted runner](../src/detection/research_phase_7_7.py) executed once with external evaluation explicitly included. It verified 67 pinned inputs, replayed 4,608 development decisions with zero disagreements and a maximum score error of 1.49 × 10⁻⁸, then saved all five [sealed panels](../artifacts/ml-research/phase-7-7-final/sealed_predictions.json) before reading the allowlisted outcomes. The [freeze](../config/phase_7_7_frozen.json), thresholds and protocol ID matched before and after scoring. No refit, calibration, routing change or threshold search.

The reference is the MiniROCKET and LightGBM hybrid. Each blend averages its probability equally with one saved CNN. Clean uses the summary CNN at 1,035 days and the plain CNN at 365 days. Robust uses the gap-trained CNN at both lengths. Identity calibration, actual calendar dates, zero versus missing states, the 27 terminal-year summaries and the three training-fold policies were preserved. Linked consumers retained the same deterministic refit assignment across arms, widths and scenarios. The eligible long cohort also appears in the short cohort. Do not pool them or attribute every difference to history length.

### Separation and coverage

| Panel | Original | Eligible by history | Removed by links | Scored | Original coverage | Components | Proxy positives |
|---|---:|---:|---:|---:|---:|---:|---:|
| Confirmation 365 | 7,158 | 7,158 | 122 | 7,036 | 98.30% | 7,030 | 610 (8.67%) |
| Confirmation 1,035 | 7,158 | 4,295 | 73 | 4,222 | 58.98% | 4,221 | 307 (7.27%) |
| Historical 365 | 11,778 | 11,744 | 580 | 11,164 | 94.79% | 11,120 | 1,016 (9.10%) |
| Historical 1,035 | 11,778 | 7,051 | 316 | 6,735 | 57.18% | 6,713 | 500 (7.42%) |
| External 365 | 9,957 | 9,513 | 0 | 9,513 | 95.54% | 8,778 | 1,199 (12.60%) |

Every retained consumer received all planned scores. The historical union counts 908 shared holdout IDs once. B supplies only 2015. Its invalid ID and 443 coverage failures remain excluded. SGCC histories end on 31 October 2016. B overlaps SGCC in calendar time and ends earlier. It cannot test forward deployment.

The [blind audit](../artifacts/ml-research/phase-7-7-final/preflight.json) reproduced every locked roster hash. It preserved the 281 earlier exclusions and checked against all 21,445 original inner IDs. No exact final-year match to development occurred in the eligible SGCC candidate pools. Uncapped matching within three differing positions and connected-component propagation linked 120 confirmation and 572 historical candidates to development. The table removes the union of these links and cross-panel components. At each width the surviving panels are disjoint. The relative and calendar-aligned checks found no eligible B link to A. Common missingness alone did not define a match. Undetected meter replacements, shifted or transformed histories and conservative exclusions remain possible.

**Exposure.** Phase 7.1 previously scored confirmation. The legacy and Phase 6 holdouts and B have also been evaluated. Several earlier train and validation partitions overlap later test rosters. This evaluation isolates the frozen Phase 7.3 fits under the specified linkage rules. None of the five panels constitutes a new independent theft test.

## Intact histories

AP is average precision. P@K is the fraction of proxy positives among K highest ranked consumers. Precision, recall, F1 and false counts use the original fold-specific cutoffs. A false positive here means disagreement with a proxy-negative flag. No theft investigation is implied.

| Panel | Model | AP | ROC-AUC | F1 | Precision | Recall | P@100 | P@500 | FP / FN |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Confirmation 365 | MiniROCKET | .32148 | .75873 | .34585 | 30.46% | 40.00% | 63% | 38.0% | 557 / 366 |
| | Clean | .31203 | .75709 | .36111 | 32.59% | 40.49% | 55% | 40.2% | 511 / 363 |
| | Robust | .31686 | .75822 | .34789 | 33.18% | 36.56% | 58% | 40.0% | 449 / 387 |
| Confirmation 1,035 | MiniROCKET | .44817 | .86660 | .46789 | 44.09% | 49.84% | 64% | 36.0% | 194 / 154 |
| | Clean | .50007 | .88365 | .48252 | 52.08% | 44.95% | 75% | 38.4% | 127 / 169 |
| | Robust | .50448 | .88168 | .49180 | 45.33% | 53.75% | 69% | 38.8% | 199 / 142 |
| Historical 365 | MiniROCKET | .36446 | .77226 | .38315 | 34.29% | 43.41% | 75% | 50.2% | 845 / 575 |
| | Clean | .35217 | .77207 | .37732 | 34.99% | 40.94% | 74% | 50.0% | 773 / 600 |
| | Robust | .35018 | .77449 | .36984 | 35.68% | 38.39% | 75% | 49.4% | 703 / 626 |
| Historical 1,035 | MiniROCKET | .51131 | .88027 | .50913 | 48.98% | 53.00% | 80% | 51.4% | 276 / 235 |
| | Clean | .58340 | .90020 | .55010 | 56.28% | 53.80% | 91% | 55.4% | 209 / 231 |
| | Robust | .56148 | .89869 | .52747 | 48.65% | 57.60% | 88% | 53.8% | 304 / 212 |
| External 365 | MiniROCKET | .47102 | .81901 | .37041 | 23.95% | 81.65% | 74% | 62.2% | 3,108 / 220 |
| | Clean | .46094 | .80923 | .45723 | 35.37% | 64.64% | 77% | 61.2% | 1,416 / 424 |
| | Robust | .48624 | .82032 | .44477 | 34.14% | 63.80% | 83% | 63.6% | 1,476 / 434 |

### Uncertainty and inspection budgets

All 300 paired history-component bootstrap draws were valid in every panel. Intervals are percentile 95% bounds conditional on the saved fits, selected models and cohort. They omit training and selection uncertainty. The [2,508 interval rows](../artifacts/ml-research/phase-7-8-evaluation/intervals.csv) include absolute metrics, paired reference differences, robust minus clean and stress minus intact. Ties use ascending consumer ID for budgets and grouped scores for AP and ROC-AUC.

| Confirmation contrast | AP difference [95%] | P@100 difference in points [95%] | P@500 difference in points [95%] |
|---|---:|---:|---:|
| 365 clean vs reference | −.00945 [−.02253, .00452] | −8 [−13.53, 1.00] | +2.2 [−.6, 4.2] |
| 1,035 clean vs reference | +.05190 [.02042, .08471] | +11 [3, 20] | +2.4 [−.2, 5.31] |
| 365 robust vs reference, recent 90 | +.04730 [.03406, .06243] | +16 [8, 27] | +4.6 [2.2, 7.2] |
| 1,035 robust vs reference, recent 90 | +.10060 [.06293, .13358] | +19 [8, 27] | +4.0 [1.70, 7.0] |

On intact long confirmation the clean blend found **40 / 75 / 192** proxy positives at 50 / 100 / 500 places, versus **36 / 64 / 180** for the reference and **41 / 69 / 194** for robust. Clean AP was .50007 [.4414, .5576] and robust AP .50448 [.4504, .5627]. The paired robust-minus-clean interval [−.01521, .02580] includes zero. At locked cutoffs the clean blend made 82 fewer calls than the reference and found 15 fewer positives. At matched 35% recall it required 66 false positives versus 76 for the reference and 61 for robust.

On short confirmation the corresponding inspection counts were **34 / 55 / 201** for clean, **36 / 63 / 190** for the reference and **35 / 58 / 200** for robust. Their false positives at matched 35% recall were 338, 373 and 344. These prefixes use known outcomes for analysis only. See [all 243 inspection budgets](../artifacts/ml-research/phase-7-8-evaluation/budgets.csv) and [all 81 metric rows](../artifacts/ml-research/phase-7-8-evaluation/metrics.csv), including confusion matrices and matched 20%, 35% and 50% recall.

## Matched historical baselines

The previous studies did not share a single test partition. We restricted every comparison to IDs present in both the new panel and the **original test set** of the archived baseline. The [comparison script](../src/detection/research_phase_7_8_baselines.py) checked the old labels against the new lookup, retained the original scores and cutoffs, and resampled the matching groups together. No historical in-sample scores enter these comparisons.

| Matched set | N | Archived baseline | Old AP | MiniROCKET AP | Clean AP | Robust AP | Clean AP gain vs old [95%] |
|---|---:|---|---:|---:|---:|---:|---:|
| Confirmation 365 | 7,036 | 7.1 unweighted HGB | .25067 | .32148 | .31203 | .31686 | +.06136 [.04088, .08742] |
| Confirmation 1,035 | 4,222 | 7.1 unweighted HGB | .23167 | .44817 | .50007 | .50448 | +.26839 [.22282, .31589] |
| Phase 6 holdout 365 | 6,150 | 6.2 HGB | .29529 | .39440 | .37840 | .37910 | +.08311 [.05357, .10583] |
| Phase 6 holdout 1,035 | 3,700 | 6.2 HGB | .28332 | .51836 | .58725 | .56864 | +.30392 [.24907, .35471] |
| Legacy holdout 365 | 5,896 | Legacy Isolation Forest | .14753 | .33362 | .32501 | .32175 | +.17748 [.14553, .21317] |
| Legacy holdout 1,035 | 3,568 | Legacy Isolation Forest | .10942 | .48508 | .55495 | .52787 | +.44553 [.39381, .49731] |
| External 365 | 9,513 | 6.2 HGB | .42804 | .47102 | .46094 | .48624 | +.03290 [.01619, .05156] |

HGB denotes histogram gradient boosting. The archived HGB scores used their original 365-day inputs even on the long-history intersection. Legacy Isolation Forest used its earlier profile schema. These are paired consumer comparisons with different training pools and representations. They cannot isolate a causal architecture effect. The two historical subsets overlap by 882 short and 533 long consumers. Never sum them.

Both blends outperform the older HGB references on AP. On historical 365-day SGCC both still trail matched MiniROCKET, with clean AP difference −.0123 [−.0221, −.0026] and robust −.0143 [−.0240, −.0048]. The external robust blend improves over MiniROCKET by .0152 [.0056, .0251]. That result is descriptive. The [42 matched rows](../artifacts/ml-research/phase-7-8-evaluation/matched.csv) and [1,155 paired and absolute intervals](../artifacts/ml-research/phase-7-8-evaluation/matched_intervals.csv) also cover weighted HGB, statistical scoring, Isolation Forest, logistic regression and random forest.

## Missing-data stress and subgroup errors

Each deletion starts from the intact calendar. All consumers stay in the same model, subgroup and cutoff. The [stress table](../artifacts/ml-research/phase-7-8-evaluation/robustness.csv) records actual removed readings, unchanged consumers, changes in AP, alert burden and errors.

| Confirmation | Deleted block | Mean readings lost | MiniROCKET AP | Clean AP | Robust AP | Robust FP |
|---|---|---:|---:|---:|---:|---:|
| 365 | None | 0 | .3215 | .3120 | .3169 | 449 |
| | Recent 7 | 6.4 | .2193 | .2398 | .2585 | 988 |
| | Recent 30 | 27.8 | .2058 | .2036 | .2470 | 1,194 |
| | Recent 60 | 56.6 | .1969 | .1807 | .2352 | 1,552 |
| | Recent 90 | 86.1 | .1770 | .1655 | .2243 | 2,085 |
| 1,035 | None | 0 | .4482 | .5001 | .5045 | 199 |
| | Recent 7 | 6.8 | .3924 | .4174 | .4582 | 325 |
| | Recent 30 | 29.1 | .3372 | .3346 | .4372 | 462 |
| | Recent 60 | 58.5 | .3134 | .2983 | .4165 | 663 |
| | Recent 90 | 88.1 | .2873 | .2608 | .3879 | 810 |
| | Earlier 90 | 86.0 | .3090 | .3251 | .3717 | 593 |

Under recent 90-day loss the robust blend beat the clean blend by .05880 AP [.03925, .08026] at 365 days and .12713 [.09298, .16270] at 1,035 days. It needed 642 versus 955 reference false positives at matched 35% recall on short confirmation, and 147 versus 228 on long confirmation. At frozen thresholds its own FP burden increased **4.64× and 4.07×** respectively. Historical FP counts similarly rose from 703 to 3,352 and from 304 to 1,293. External FP rose from 1,476 to 3,126. Better ranking during missingness does not guarantee a manageable queue.

| Original slice | Proxy + / − | MiniROCKET FP / FN | Clean FP / FN | Robust FP / FN | Robust FP / FN after recent 90 |
|---|---:|---:|---:|---:|---:|
| 365 high load | 155 / 543 | 232 / 35 | 248 / 26 | 229 / 39 | 503 / 2 |
| 365 missing streak ≥30 | 309 / 2,610 | 313 / 158 | 295 / 162 | 256 / 173 | 1,003 / 100 |
| 365 coverage <75% | 18 / 93 | 25 / 5 | 32 / 6 | 20 / 5 | 23 / 5 |
| 365 zero run ≥30 | 72 / 903 | 54 / 55 | 49 / 54 | 47 / 57 | 175 / 38 |
| 1,035 high load | 85 / 321 | 69 / 22 | 48 / 27 | 76 / 14 | 181 / 4 |
| 1,035 missing streak ≥30 | 56 / 519 | 33 / 15 | 25 / 28 | 40 / 11 | 106 / 5 |
| 1,035 coverage <75% | 3 / 15 | 2 / 0 | 5 / 0 | 2 / 0 | 3 / 0 |
| 1,035 zero run ≥30 | 31 / 544 | 21 / 19 | 15 / 22 | 22 / 20 | 80 / 8 |

The high-load group uses the P90 of mean consumption in the assigned training folds. Under recent 90-day deletion, robust flagged 503 of 543 proxy negatives in the short high-load slice. Among short histories with only observed zeros, all three intact models missed the three positives. Counts in the corresponding long slice include only one positive. These overlapping slices and their complements are reported with rates and denominators in the [729 subgroup rows](../artifacts/ml-research/phase-7-8-evaluation/subgroups.csv).

## Acceptance against the signed-off protocol

Only confirmation can meet the research criteria. Every comparison used unrounded values. The [36 checks](../artifacts/ml-research/phase-7-8-evaluation/acceptance.csv) retain the numerical limits, observed values and decisions.

| Criterion | 365 days | 1,035 days |
|---|---|---|
| Complete verification, ≥50 per class, ≥20 per high-load class, ≥285 draws | Pass · 610 / 6,426, high load 155 / 543, 300 draws | Pass · 307 / 3,915, high load 85 / 321, 300 draws |
| Retain ≥90% after history eligibility | Pass · 98.30% | Pass · 98.30% |
| Clean AP gain lower bound >0 | **Fail** · −.02253 | Pass · +.02042 |
| Clean F1 ≥ reference | Pass · .36111 ≥ .34585 | Pass · .48252 ≥ .46789 |
| Clean P@100 and P@500 ≥ reference | **Fail** · 55% <63%, 40.2% ≥38.0% | Pass · 75% ≥64%, 38.4% ≥36.0% |
| High-load clean FPR ≤ reference | **Fail** · 45.67% >42.73% | Pass · 14.95% ≤21.50% |
| High-load clean recall within five points or better | Pass · 83.23% ≥72.42% | **Fail** · 68.24% <69.12% |
| Recent-90 robust AP lower gains >0 vs reference and clean | Pass · .03406 and .03925 | Pass · .06293 and .09298 |
| Recent-90 robust P@500 ≥ damaged reference | Pass · 30.6% ≥26.0% | Pass · 31.4% ≥27.4% |
| Recent-90 robust FP ≤ twice own intact count | **Fail** · 2,085 >898 | **Fail** · 810 >398 |
| Clean AP ≥.60, ROC-AUC ≥.90, F1 ≥.65, P@500 ≥70% | Outside short-track criteria | **All four fail** · .50007, .88365, .48252, 38.4% |
| **Overall** | **Criteria unmet** | **Criteria unmet** |

**Feasibility finding.** The long panel has 307 proxy positives. Even a perfect ranking could put only 307 of them in 500 places, so the P@500 ceiling is 61.4%. The frozen 70% requirement demanded 350. This is a limitation of the criterion on this roster. It remains a failure exactly as specified. The separate AP, ROC-AUC, F1, subgroup recall and FP failures still preclude acceptance.

## Recommendation and boundaries

- **Clean blend.** Retain the long-history score for offline ranking research. It improved AP and the first 100 selections. The short model lost eight positives in the first 100 and increased high-load FPR. Neither qualifies for a deployed research queue.
- **Robust blend.** Retain both lengths as missing-data stress comparators. The recent-gap AP advantage reproduced, but the fixed policies failed the FP limit on both confirmation panels. Do not use either as an automatic fallback.
- **MiniROCKET.** Retain as the frozen matched reference, especially for short histories. Its own damaged-history FP counts reached 3,499 and 1,139 on confirmation. The protocol confers no standalone deployment approval.

Undated FLAG and CHK_STATE have uncertain equivalence. Neither distinguishes uninspected customers from cleared inspections or supplies event onset. Artificial deletions model lost telemetry. This study cannot establish confirmed theft, timeliness, intervention value or safe enforcement. Independent field evidence still requires service-linked pre-decision histories, dated adjudications, verified negatives and known inspection sampling. No integration or production scoring change was made.

## Runtime, artifacts and verification

- The four-thread CPU run took **604.22 seconds** including verification, scoring and bootstrap. Peak Windows working set was **1,117.46 MiB**. The model artifacts occupy 5,360,321 bytes. [Runtime log](../artifacts/ml-research/phase-7-8-evaluation/runtime.json)
- In the development replay, median warm inference for both blends and their shared reference took 114.53 ms per 128 short histories and 249.74 ms per 128 long histories. That is 0.89 and 1.95 ms per row at batch throughput. Summary extraction added 227.57 and 215.18 ms per batch. These are local batch measurements. Online tail latency and concurrent load remain unmeasured.
- The [verification and export script](../src/detection/research_phase_7_8.py) checked seals, membership, group assignment, training separation, cutoffs, gap starts, confusion counts, ranking metrics, budgets and criterion accounting. All 30 focused [7.7](../tests/test_research_phase_7_7.py) and [7.8](../tests/test_research_phase_7_8.py) tests passed. The [coverage table](../artifacts/ml-research/phase-7-8-evaluation/coverage.csv), [baseline source hashes](../artifacts/ml-research/phase-7-8-evaluation/baseline_sources.json) and [workbook builder](../src/detection/research_phase_7_8_workbook.py) accompany the results.
- The [original results directory](../artifacts/ml-research/phase-7-7-final/) contains the five private NPZ panels, preflight, seal and full results. The [comparison directory](../artifacts/ml-research/phase-7-8-evaluation/) holds 4,880 aggregate table rows and checksums. Both directories remain ignored by Git. Rebuild summaries from the sealed files only. Never repeat the one-shot evaluation to improve a result.

**Await approval before integration.** No training, retuning, routing changes, production changes, commit or push.
