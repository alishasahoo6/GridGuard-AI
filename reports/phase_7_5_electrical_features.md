# Phase 7.5 — Electrical features for persistent screening errors

25 December 2026 · Retrospective SGCC development experiment · [Phase 7.4 accepted](phase_7_4_error_intelligence.md)

**Keep both [Phase 7.3B](phase_7_3b_robust_temporal.md) comparators and their cutoffs frozen.** The electrical features improved standalone LightGBM substantially on long histories. Their strongest contribution to the temporal models was better ranking under large gaps. On intact histories the clean fusion preserved inspection precision in this sample, but its AP gain was uncertain and it raised false alarms among high-load consumers.

All outcomes below measure agreement with undated proxy flags. No inspection outcomes, customer classes, equipment details or meter events are available. No model was promoted.

## Intact histories

All rows cover the same 12,659 consumers, including 936 positives, over 1,035 days. The frozen clean blend gives equal weight to the summary CNN and MiniROCKET. The robustness blend uses the gap-trained CNN without summaries. Each fixed fusion gives 80% weight to the corresponding frozen blend and 20% to a tree. The learned fusion uses both CNNs, MiniROCKET and one tree. Controls use the original 27-field tree, allowing a comparison at the same fusion settings.

| Model | AP | ROC-AUC | F1 | P@100 | P@500 | TP / FP at locked cutoff | FP at 20% / 35% / 50% recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| Frozen clean | .58117 | .89689 | .55049 | 90% | 73.2% | 507 / 399 | 25 / 98 / 299 |
| Frozen robustness | .56734 | .89589 | .53207 | 92% | 70.8% | 560 / 609 | 28 / 113 / 355 |
| Original LightGBM | .27358 | .73310 | .31704 | 66% | 40.6% | 334 / 837 | 263 / 812 / 1,807 |
| Electrical LightGBM | .36411 | .79755 | .38703 | 77% | 50.8% | 382 / 656 | 124 / 485 / 1,091 |
| Clean control | .57581 | .89037 | .55657 | 92% | 72.8% | 519 / 410 | 31 / 102 / 291 |
| **Clean fusion** | **.58453** | .89586 | .55658 | 91% | **73.6%** | 514 / 397 | 27 / 103 / 285 |
| Robustness control | .55832 | .88869 | .53434 | 91% | 70.0% | 568 / 622 | 27 / 127 / 361 |
| Robustness fusion | .56511 | .89333 | .52597 | 93% | 70.4% | 567 / 653 | 30 / 123 / 335 |
| Learned control | .58418 | **.90045** | **.55739** | 93% | 71.8% | 556 / 503 | 27 / 110 / 304 |
| Learned fusion | .58279 | .89938 | .54361 | 93% | 70.4% | 536 / 500 | 27 / 117 / 323 |

The clean fusion found 91 and 368 positives in 100 and 500 visits. Its paired precision changes were +1.0 [−3.0, +5.0] and +0.4 [−2.0, +1.8] percentage points. Both intervals allow losses. No electrical challenger reached AP .60, ROC-AUC .90 or F1 .65. Only the learned control reached .90 ROC-AUC. Its 500-visit yield fell by seven and it added 104 false positives at its own cutoff versus frozen clean.

### What changed with the new features

Differences use unrounded scores. Brackets are paired 95% intervals. The first two comparisons isolate adding the new feature set at fixed model settings. The temporal benchmarks already contain stronger predictors than the original tree.

| Comparison | AP difference | F1 difference |
|---|---:|---:|
| Electrical tree − original tree | +.09053 [.06786, .11243] | +.06999 [.04706, .09384] |
| Clean fusion − clean control | +.00873 [.00380, .01318] | +.00001 [−.01031, .00957] |
| Clean fusion − frozen clean | +.00337 [−.00229, .00899] | +.00609 [−.00565, .01755] |
| Robustness fusion − frozen robustness | −.00224 [−.00695, .00305] | −.00609 [−.01441, .00362] |
| Learned fusion − frozen clean | +.00162 [−.01049, .01213] | −.00688 [−.02568, .01269] |
| Learned fusion − learned control | −.00140 [−.00580, .00238] | −.01378 [−.02478, −.00394] |

Clean fusion AP was .56065 / .57462 / .62196 across folds 0 / 1 / 2, versus .55793 / .57953 / .60818 frozen. Most of the pooled increase came from fold 2. ROC-AUC changed by −.00104 [−.00501, .00285]. At 35% recall the difference was +5 false positives [−14, +19.5]. The learned fusion assigned the electrical tree logit coefficients .017, .078 and .153 in training pools 01, 02 and 12.

## Did the persistent errors change?

The exact [Phase 7.4 five-system panel](phase_7_4_error_intelligence.md) missed 246 proxy positives, **121** of them with abrupt changes. It flagged 105 proxy negatives, including **72** high-load consumers. The diagnostics below use intact histories and locked decisions. “Cleared” means a previously flagged proxy negative received no alert. It implies no change in inspection status.

High load means final-year mean consumption at or above the outer training pool’s 90th percentile. The abrupt marker scans the final year weekly for a doubling or halving between adjacent 28-day means with at least 21 observations each. The absolute change must also reach the larger of one reading unit and half the annual mean. Both markers remain fixed on original histories. The new continuous step features use a separate definition below.

| Model | Recovered / 246 | Abrupt recovered / 121 | Cleared / 72 | All high-load TP / FP | Abrupt FN / 526 positives |
|---|---:|---:|---:|---:|---:|
| Frozen clean | 0 | 0 | 0 | 222 / 142 | 228 |
| Frozen robustness | 0 | 0 | 0 | 246 / 221 | 204 |
| Original tree | 0 | 0 | 0 | 206 / 388 | 319 |
| Electrical tree | 17 | 12 | 18 | 220 / 254 | 316 |
| Clean fusion | 1 | 0 | 2 | 229 / 157 | 224 |
| Robustness fusion | 2 | 0 | 0 | 248 / 251 | 199 |
| Learned fusion | 2 | 1 | 1 | 240 / 204 | 221 |

**Standalone tree.** Recovery was 6.9% [3.9%, 9.6%] and clearance 25.0% [15.8%, 35.7%]. Against the original tree, high-load false positives fell by 134 with 14 more true positives. Against frozen clean, the electrical tree gained 75 positives and lost 200. Its 17 persistent recoveries therefore came with 125 fewer total hits. At 500 visits it recovered only two of the 246.

**Clean fusion.** It gained 24 positives and lost 17 versus frozen clean. It added 43 false positives and removed 45. Among high-load consumers it added 23 and removed eight, raising the false-positive rate from 14.52% to 16.05% across 978 proxy negatives, a paired increase of 1.53 [0.21, 2.67] percentage points. High-load recall rose from 77.35% to 79.79% among 287 positives. Among the 526 abrupt positives the fusion caught 14 previously missed cases and lost ten previous hits. None of the 121 persistent abrupt misses was recovered.

**Equal inspection budgets and recall.** At 500 visits neither frozen clean nor clean fusion found any of the 246. Of the 72 high-load false alarms, 37 and 47 respectively appeared in the two lists. Across all high-load negatives the counts rose from 59 to 70, even as total false positives fell from 134 to 132. At exactly 328 hits (35% recall rounded up), the high-load FP counts were 48 and 59. At 507 hits they were 144 and 162, with 397 and 394 total FP. These are pooled ranking prefixes. The locked fold cutoffs can give different counts at the same total recall.

The panel includes both frozen comparators and the original tree. Their zero recoveries are true by construction. The [case list](../artifacts/ml-research/phase-7-5-electrical/diagnostic_cases.csv) was joined **after** prediction lock. Conditioning on previous errors limits interpretation of the diagnostic intervals.

## Feature-group ablations

Every omission keeps all 27 original inputs and uses the same tree settings. Positive AP differences favor retaining the group. The last two columns are secondary comparisons using the same 20% tree weight in each fixed blend. The clean fusion column uses intact histories. The robustness fusion column uses recent 90-day deletions. The tree values use intact matched histories.

| Omitted group | Tree AP | Tree F1 | Tree FP at 35% | Full tree minus omitted AP [95% interval] | Clean fusion ΔAP | Robustness fusion ΔAP |
|---|---:|---:|---:|---:|---:|---:|
| All seven | .27358 | .31704 | 812 | +.09053 [.06786, .11243] | +.00873 | +.02221 |
| Seasonal | .34642 | .37224 | 552 | +.01769 [.00758, .02838] | +.00135 | +.00189 |
| Sustained low load | .35123 | .37518 | 514 | +.01288 [.00461, .02018] | +.00186 | +.00332 |
| Change and recovery | .35749 | .39318 | 465 | +.00661 [−.00130, .01449] | +.00075 | +.00234 |
| Weekly consistency | .35954 | .38610 | 433 | +.00457 [−.00294, .01259] | −.00031 | +.00210 |
| Completed cycles | .36044 | .38539 | 441 | +.00367 [−.00206, .00846] | −.00012 | +.00132 |
| Robust deviations | .35060 | .37427 | 495 | +.01351 [.00623, .02021] | +.00207 | +.00303 |
| Peers | .35966 | .38445 | 471 | +.00445 [−.00203, .01058] | +.00065 | +.00158 |

Seasonal, sustained and robust features provided the clearest tree AP gains. With peers the tree recovered 17 persistent misses versus ten without them, but total FP rose from 602 to 656 and high-load FP from 253 to 254. Removing the change group improved tree F1 while lowering AP. Thus a group can help ordering and hurt the selected decision.

Under recent 90-day gaps, retaining weekly features increased robustness fusion AP by .00210 [.00012, .00391] and high-load FPR by 4.60 [3.46, 5.99] percentage points. Retaining robust deviations improved AP by .00303 [.00064, .00518] and reduced high-load FPR by 4.19 [2.97, 5.68] points. Each omission has its own inner cutoff. Effects include refitting, feature subsampling and interactions. They do not add up to the combined change. No omission was used to redesign the challenger.

## Gap robustness

The same histories were scored after removing a contiguous calendar block at the archived position for each consumer. Recent gaps fall within the final year and the earlier gap falls within the preceding 670 days. The 90-day recent test removed 87.98 observed readings per matched consumer on average. All damaged histories stayed in the comparison.

| Gap | Electrical tree AP | Frozen clean AP | Clean fusion AP | Frozen robustness AP | Robustness fusion AP | Robustness fusion minus frozen robustness AP [95% interval] | FP at 35%, frozen → fusion |
|---|---:|---:|---:|---:|---:|---:|---:|
| None | .36411 | .58117 | .58453 | .56734 | .56511 | −.00224 [−.00695, .00305] | 113 → 123 |
| Recent 7 | .33024 | .50448 | .51805 | .52682 | .52601 | −.00081 [−.00625, .00487] | 158 → 148 |
| Recent 30 | .34001 | .39105 | .42498 | .49266 | .50188 | +.00922 [.00409, .01599] | 201 → 188 |
| Recent 60 | .33616 | .33491 | .37954 | .47808 | .49080 | +.01272 [.00660, .01928] | 198 → 196 |
| Recent 90 | .32695 | .33722 | .37611 | .47141 | .48464 | +.01322 [.00695, .01960] | 206 → 196 |
| Earlier 90 | .36165 | .35699 | .40325 | .45303 | .47171 | +.01869 [.01226, .02546] | 234 → 216 |

The robustness fusion beat the frozen robustness comparator on AP in all three folds for each 30-, 60- and 90-day test. Fold 2 again accounted for much of the recent 90-day gain. Compared with the same fusion using the original tree, AP rose from .46243 to .48464, a gain of .02221 [.01515, .02908].

| Recent 90 days | ROC-AUC | F1 | P@100 | P@500 | TP / FP | FP at 20% / 35% / 50% |
|---|---:|---:|---:|---:|---:|---:|
| Frozen robustness | .85440 | .34227 | 85% | 63.2% | 696 / 2,435 | 53 / 206 / 536 |
| Robustness fusion | .85781 | .34122 | 87% | 63.2% | 707 / 2,501 | 62 / 196 / 530 |
| Clean fusion | .79952 | .28626 | 75% | 51.6% | 676 / 3,111 | 106 / 412 / 994 |
| Learned fusion | .81706 | .33275 | 83% | 58.2% | 662 / 2,381 | 77 / 267 / 690 |

Under this stress the robustness fusion added 11 TP and 66 FP at locked decisions. Its F1 change was −.00105 [−.00591, .00452]. High-load FPR rose from 52.76% to 56.95%. The 35% recall saving of ten FP had a paired interval from 41.5 fewer to 18.5 more. Both rankings yielded 316 positives in 500 visits. Ranking robustness improved, while high alert volume and weak inspection precision under gaps remain unresolved.

## Separate one-year cohort

These 21,164 consumers include 1,855 positives. They overlap the long-history cohort, so the two evaluations cannot be pooled. The Phase 7.3B one-year clean CNN has no summary branch. The one-year tree uses only 365 days and omits both year-over-year features.

| Model | AP | ROC-AUC | F1 | P@100 | P@500 | FP at 20% / 35% / 50% | AP after recent 90 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original tree | .29221 | .73206 | .32966 | 77% | 52.0% | 421 / 1,404 / 3,451 | .23849 |
| Electrical tree | .29446 | .74268 | .33200 | 69% | 54.8% | 430 / 1,343 / 3,253 | .24674 |
| Frozen clean | .36236 | .77604 | .37668 | 82% | 63.4% | 262 / 954 / 2,362 | .18401 |
| Frozen robustness | .35843 | .77119 | .36687 | 85% | 62.4% | 284 / 1,021 / 2,539 | .25588 |
| Clean fusion | .36594 | .77881 | .38095 | 84% | 62.4% | 270 / 913 / 2,278 | .20897 |
| Robustness fusion | .35963 | .77292 | .37380 | 85% | 62.8% | 269 / 943 / 2,504 | .26803 |
| Learned fusion | .36617 | .77821 | .37914 | 85% | 64.2% | 261 / 940 / 2,363 | .21847 |

The tree AP gain of .00225 [−.00800, .01215] was uncertain. Each individual group’s AP interval also crossed zero. The learned fusion gained .00381 [−.00036, .00834] AP over frozen clean. The robustness fusion gained .01215 [.00845, .01612] AP over frozen robustness after 90 days of deletions, but only .00152 [−.00161, .00442] over its original-tree control. Its 5,956 false positives still warrant caution. All one-year diagnostic counts in the private tables refer to the one-year panel. The 246 and 72 counts above use only the matched cohort.

## Feature definitions and electrical rationale

The [extractor](../src/detection/research_phase_7_5_features.py) adds 18 fields in seven groups to the unchanged [27 final-year summaries](../src/features/consumer_profiles.py). It uses only daily recorded energy and the observation calendar ending 31 October 2016. The features describe whole histories available at that date. A detected change has no known relation in time to the proxy label.

**Support conventions.** Finite zero is observed energy. Missing is NaN and contributes neither energy nor support. The matched final year retained 507,398 measured zeros and 160,949 missing slots. A week is a seven-day block anchored at the end of the calendar. Weekly metrics use the last 147 or 52 complete blocks and their means require five observations. Other metrics use the full daily calendar. An unsupported week breaks consecutive runs, changes and recovery tracking. Let S be the consumer’s 75th percentile of supported weekly means. Run and step features require positive S. Unsupported ratios and unavailable comparisons stay NaN for LightGBM. No consumer was discarded.

| Group and field | Definition | Electrical interpretation |
|---|---|---|
| Seasonal · `month_trough` | Monthly means require 20 observations. For each interior month take the positive part of 1 − mean / smaller neighboring mean, then take the maximum. | An isolated dip below both adjacent months distinguishes a temporary interruption from a smooth seasonal transition. |
| Seasonal · `annual_shift` | For each of the last 12 calendar months, compare its mean with the average of prior supported means for that same month. Median of (current − prior) / max(current, prior), at least six valid pairs. | A signed change against the consumer’s own seasonal load helps distinguish a change in usage from a normal annual peak. |
| Seasonal · `annual_shape` | Pearson correlation of those month levels across at least six supported pairs with variation. | Heating, cooling or repeated activity schedules may preserve seasonal shape even when scale changes. |
| Sustained · `low_weeks` | Longest consecutive spell at or below 0.5 S lasting at least two weeks. Zero if at least two successive weeks are supported but no spell qualifies. | Separates prolonged low energy use from short fluctuations. Duration is measured in weekly blocks. |
| Sustained · `low_depth` | Mean of 1 − week / S in that spell, using the first longest spell on ties. Missing without a qualifying spell. | Distinguishes partial reductions from near-total loss of recorded load. |
| Change · `step_down` and `step_up` | Scan adjacent four-week blocks one week at a time. For their means A then B, take the largest negative magnitude and positive part of (B − A) / max(A, B, 0.25 S). Both blocks require every week supported. | Sustained reductions and increases can indicate disconnection, restoration or a change in electrical demand. The denominator limits amplification near zero. |
| Change · `step_age` | Weeks from the boundary of the largest absolute step to the end, using the earliest tie. Require magnitude ≥ .25. | Gives context for distinguishing a recent regime change from an older shift. |
| Change · `step_persistence` | For that step, fraction of the next four weeks **after** block B still on the new side of the midpoint of A and B, including equality. All four required. | A sustained new load level is different from a short excursion. |
| Change · `recovery_rate` | For the strongest drop ≥ .25, inverse weeks after B to the first week regaining 80% of A − B above B. Zero after eight supported weeks without a return. Missing for censoring or a gap before resolution. | A quick rebound may accompany temporary shutdown. The unit is inverse weeks. |
| Weekly · `weekday_repeat` | On at least 28 jointly observed triples (t, t−1, t−7), let D1 and D7 be medians of the absolute changes at each lag. Use D1 / (D1 + D7). | A large value indicates that the same weekday repeats more closely than adjacent days. |
| Weekly · `weekend_contrast` | Median of (weekend mean − workweek mean) / their sum over weeks with both weekend days and at least four Monday–Friday readings. | Captures calendar schedules without assuming a consumer type or actual operating hours. |
| Cycles · `completed_cycles` | Count two weeks ≥ 0.8 S, followed by two ≤ 0.5 S and two ≥ 0.8 S. Each pair is consecutive. Intermediate supported weeks are allowed. A return can arm the next cycle. Require a six-week supported span. | Repeated curtailment and restoration differ from an isolated sustained drop. |
| Robust · `positive_floor` | 10th percentile / median on at least 28 strictly positive days. Measured zeros remain in the other features and original counts. | Compares low active load with a typical active day independently of absolute scale. |
| Robust · `jump_to_noise` | For at least 100 observed adjacent-day absolute changes, use their 99th percentile divided by that percentile + their median + 0.1 S. | Large steps relative to normal variation can distinguish unusual jumps from high routine demand. |
| Robust · `jitter_shift` | For adjacent days divide the absolute change by the sum of the readings. Take the median ratio in the last third minus that in the first third. Exclude zero denominators. Require eight supported weeks in each outer third of the weekly series. | A change in day-to-day variability can survive a change of absolute load scale. |
| Peers · `peer_alignment` | Correlation of a consumer’s normalized weekly curve with its training peer curve on ≥ 12 paired weeks with variation. | Shared calendar-driven demand may explain high seasonal peaks. |
| Peers · `peer_shortfall` | Maximum four-consecutive-week average of peer minus own normalized load. Requires supported comparisons throughout. | Measures the strongest relative deficit during the same calendar weeks. A negative value means all supported four-week averages exceeded peers. |

**Peer calculation.** Each of the six training pools per cohort supplies its own decile edges for final-year mean consumption and its median consumption CV within each band. A customer’s mean and CV determine membership in one of up to 20 strata. Normalize each weekly mean W as W / (W + final-year mean), requiring positive final-year mean. Average supported normalized values by stratum and calendar week with at least 30 contributors. Training rows exclude their entire audit component from the curve in their stratum. The training pool sets the band boundaries. Held-out rows never contribute. Under deletions, recompute the query’s mean, CV, membership and curve while keeping the clean training reference fixed.

**Redundancy check.** An initial training-fold inspection found a first-to-last level shift strongly correlated with annual shift (absolute Spearman .877) and unstable near zero. It was replaced with `jump_to_noise` before the model comparison. The largest absolute training correlations involving a new input across the six pools were .776 for upward versus downward steps on long histories and .819 for jump intensity versus existing CV on one-year histories. These are related, distinct measures. The standalone and fused omissions quantify how much signal remained after the other inputs were present.

## Study design and checks

- **Boundaries.** The [runner](../src/detection/research_phase_7_5.py) uses the pinned Phase 7.3A calendar, original development feature cache and membership through the Phase 7.3B reader. It verifies the identity, labels, order, hashes and training indices of both cohorts. All 281 linked rows in quarantine stayed excluded. No confirmation data, historical holdouts, external SGCC data, CEEW data or synthetic training samples entered. No rows were relabeled, downweighted or selectively removed.
- **Nested fitting.** The three original grouped outer folds each hold out one fold. Within the other two, train on one fold and predict the other in both directions. A single-fold tree can serve both outer pools that use that training fold because all tree settings are fixed. Fit each outer model on the two training folds. No audit group crosses a fold. The 96 new fits cover eight variants, six training scopes and two cohorts. The unchanged original-tree fits and scores come from Phase 7.3A.
- **Model.** The fixed unweighted Phase 7.2A LightGBM configuration has 800 rounds, learning rate .025, 15 leaves, minimum leaf size 60, L1 penalty 1, L2 penalty 10, 75% row and column sampling and seed 42. This matches the archived control. No parameter search, CNN training, MiniROCKET refit or production change.
- **Fusion and cutoffs.** Weights of .40 for MiniROCKET, .40 for one CNN and .20 for the tree leave the temporal pair dominant. The separate learned fusion fits logistic regression with C = 1 on the logits of four aligned inner predictions, clipped to [10⁻⁹, 1 − 10⁻⁹] before the logit. Use the lowest cutoff maximizing F1 on pooled inner scores for each model. The learned combiner and its cutoff see the same inner pool. Its assessment uses only the untouched outer fold. Reused inner CNN paths retain the original validation-based epoch selection. Archived cutoffs, clean scores and gap decisions replayed exactly for both frozen blends.
- **Stress and inference.** Gap positions use Phase 7.3A seed 7308. Recompute all affected features with no imputation or updated references. Clean cutoffs apply unchanged. AP is average precision, and P@K counts proxy positives among K ranked consumers. Score ties at fixed budgets follow stable consumer ID order. Matched recall uses the shortest ranked prefix reaching the rounded-up target with known labels. It is a retrospective comparison only.
- **Uncertainty.** The [evaluator](../src/detection/research_phase_7_5_evaluate.py) uses the same 300 paired percentile bootstrap draws per cohort across scenarios and models (seed 733). Resample 12,656 matched or 21,154 one-year audit components with replacement and repeat all rows of a component together. Recompute each metric on fixed predictions and flags. Intervals exclude retraining, model selection and uncertainty about proxy validity. Repeated development use, the initial unlabeled feature inspection and multiple unadjusted contrasts make these exploratory findings.
- **Timing and verification.** On four CPU threads the recorded phases took 794.8 seconds for features, fits and predictions, 108.3 for evaluation, 84.1 for the [secondary fusion ablations](../src/detection/research_phase_7_5_ablation.py) and 41.4 for [replay](../src/detection/research_phase_7_5_review.py). Total 17 minutes 9 seconds, excluding imports, preflight and tests. Artifact reuse kept computation within budget. Peak recorded training working set was 641 MiB. The [verification record](../artifacts/ml-research/phase-7-5-electrical/verification.json) covers 748 pooled and fold metric rows, 12 peer banks and 9,504 tree scores on 1,056 sampled consumer-scenarios reconstructed from the original calendar. All [18 focused tests](../tests/test_research_phase_7_5.py) and 48 earlier Phase 7.3A–7.4 tests passed. Two earlier temporary-directory tests required a rerun with Windows write access.

## Reproduction and outputs

Use the existing [isolated Phase 7.3B environment](../requirements-research-7-3b.txt) with matching private inputs through Phase 7.4. For an independent run, use a separate research workspace with an empty Phase 7.5 output directory. The training module writes new Phase 7.5 files at its fixed path. The later stages can replay the completed predictions without training.

```powershell
$py = './scratch/phase72-env/Scripts/python.exe'
$env:OMP_NUM_THREADS='4'
$env:OPENBLAS_NUM_THREADS='4'
$env:MKL_NUM_THREADS='4'
$env:NUMEXPR_NUM_THREADS='4'
$env:NUMBA_NUM_THREADS='4'
$env:NUMBA_CACHE_DIR=(Join-Path $PWD 'scratch/phase75-numba')
foreach ($suffix in '', '_evaluate', '_review', '_ablation') {
    & $py -B -u -m ("src.detection.research_phase_7_5" + $suffix)
    if ($LASTEXITCODE -ne 0) { throw "Failed stage $suffix" }
}
& $py -B -m unittest tests.test_research_phase_7_5 -v
```

The ignored [run directory](../artifacts/ml-research/phase-7-5-electrical/) contains the [protocol](../artifacts/ml-research/phase-7-5-electrical/config.json), [prediction checksums](../artifacts/ml-research/phase-7-5-electrical/predictions.json), [results manifest](../artifacts/ml-research/phase-7-5-electrical/results.json), and per-cohort feature schemas, support, peer references, outer models, inner scores, cutoffs and scenario predictions. Consumer-level files stay local.

- [Pooled comparisons and tree ablations](../artifacts/ml-research/phase-7-5-electrical/comparison.csv) · [fold metrics](../artifacts/ml-research/phase-7-5-electrical/folds.csv) · [paired intervals](../artifacts/ml-research/phase-7-5-electrical/intervals.csv) · [fixed fusion ablations](../artifacts/ml-research/phase-7-5-electrical/ablation/effects.csv)
- [Error transitions](../artifacts/ml-research/phase-7-5-electrical/transitions.csv) · [subgroup counts](../artifacts/ml-research/phase-7-5-electrical/subgroups.csv) · [gap support](../artifacts/ml-research/phase-7-5-electrical/support.csv) · [matched feature support](../artifacts/ml-research/phase-7-5-electrical/common/support.csv) · [one-year feature support](../artifacts/ml-research/phase-7-5-electrical/year/support.csv)

**Decision pending approval.** Retain the robustness fusion as a research result for large gaps. The clean fusion’s two extra hits at 500 did not resolve the main error patterns. The next useful evidence would be dated, independently reviewed outcomes for high-load and change cases and a representative sample of unflagged consumers. Keep both frozen references and all current exclusions.
