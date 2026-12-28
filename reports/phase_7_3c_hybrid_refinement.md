# Phase 7.3C — Targeted hybrid refinement

21 December 2026 · Development research only · Approval pending

**Keep both [Phase 7.3B](phase_7_3b_robust_temporal.md) comparators frozen.** No variant demonstrated a clear AP improvement over the clean comparator on intact 1,035-day histories or the robustness comparator under large recent gaps. The best clean F1 came from an alternative decision policy on the existing clean blend. Its small gain was uncertain and came with 118 additional false positives.

## Matched cohort results

These are pooled held-out predictions from the nested grouped evaluation. Every row includes all 12,659 consumers. “Hybrid” means the new CNN trained with gaps and recomputed summaries. “Weighted” doubles the positive loss. Blends include MiniROCKET.

### Clean performance

| Model and decision policy | AP | ROC-AUC | F1 | Precision | Recall | P@100 | P@500 | FP at 20% / 35% / 50% recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Frozen clean blend | **0.58117** | **0.89689** | 0.55049 | 55.96% | 54.17% | 90% | **73.2%** | 25 / 98 / 299 |
| Frozen robustness blend | 0.56734 | 0.89589 | 0.53207 | 47.90% | 59.83% | 92% | 70.8% | 28 / 113 / 355 |
| Clean summary CNN | 0.49344 | 0.87004 | 0.49344 | 50.56% | 48.18% | 82% | 65.4% | 57 / 176 / 469 |
| Hybrid CNN | 0.50082 | 0.86509 | 0.47451 | 42.82% | 53.21% | 92% | 64.6% | 51 / 182 / 517 |
| Weighted hybrid CNN | 0.52198 | 0.87608 | 0.48656 | 43.54% | 55.13% | 93% | 65.4% | 38 / 180 / 477 |
| Hybrid blend | 0.57289 | 0.89097 | 0.53531 | 49.77% | 57.91% | 93% | 71.8% | 28 / 111 / 304 |
| Weighted hybrid blend | 0.57776 | 0.89566 | 0.53519 | 46.10% | 63.78% | 93% | 72.0% | 28 / 110 / 316 |
| Calibrated clean blend | 0.58080 | 0.89669 | **0.55638** | 52.00% | 59.83% | 93% | 72.4% | 38 / 110 / 307 |
| Calibrated hybrid blend | 0.57280 | 0.89102 | 0.53296 | 47.38% | 60.90% | 93% | 72.2% | 27 / 106 / 302 |
| Calibrated weighted blend | 0.57919 | 0.89520 | 0.54494 | 48.50% | 62.18% | **94%** | 72.4% | 27 / 108 / 312 |
| Learned fusion | 0.57163 | 0.89120 | 0.54122 | 49.56% | 59.62% | 92% | 72.2% | 28 / 116 / 313 |

All new clean ensembles reached both inspection-budget targets. No model achieved AP 0.60, ROC-AUC 0.90 or F1 0.65. The calibrated weighted blend found four additional positives in the top 100 and four fewer in the top 500 than the clean comparator.

### Paired differences and fold stability

Differences use unrounded estimates. Brackets give paired 95% intervals. The reference is the frozen clean blend.

| Model | Fold 0 / 1 / 2 AP | Pooled AP difference | F1 difference |
|---|---|---|---|
| Frozen clean blend | .55793 / .57953 / .60818 | Reference | Reference |
| Hybrid blend | .54210 / .56973 / .63001 | −.00827 [−.02212, +.00502] | −.01518 [−.03420, +.00481] |
| Weighted hybrid blend | .55527 / .57025 / .61195 | −.00341 [−.01490, +.00971] | −.01530 [−.03296, +.00385] |
| Calibrated weighted blend | .55527 / .57025 / .61195 | −.00198 [−.01302, +.01148] | −.00554 [−.02400, +.01311] |
| Learned fusion | .54564 / .56602 / .62932 | −.00954 [−.02313, +.00576] | −.00927 [−.02897, +.01215] |

All four alternatives trailed the clean comparator on two of three folds. Doubling the positive loss improved standalone CNN AP by .02116 [.00696, .03609]. After equal fusion the gain fell to .00486 [−.00405, .01558] with an F1 change of −.00012 [−.01536, .01539]. At 35% recall the unweighted and weighted blends produced 13 and 12 additional false positives against the clean comparator. Both intervals include zero.

### Thresholds and calibration

| Blend | F1 at raw 0.5 | F1 at inner optimum | F1 with calibration and estimated cutoff | Clean Brier before → after | 90-day Brier before → after |
|---|---:|---:|---:|---|---|
| Clean | .39187 | .55049 | .55638 | .04573 → .04510 | .08280 → .09374 |
| Hybrid | .36303 | .53531 | .53296 | .04668 → .04568 | .05658 → .06774 |
| Weighted hybrid | .37174 | .53519 | .54494 | .04631 → .04525 | .05599 → .06773 |

The largest F1 improvement over 0.5 came from the training-only threshold procedure already used in Phase 7.3B. On the clean blend the alternate calibrated rule increased true positives from 507 to 560 and false positives from 399 to 517. F1 rose by .00589 [−.00518, .01857]. The Brier change was −.00062 [−.00094, −.00026]. Calibration with just the mapped threshold changed zero decisions.

For the weighted hybrid blend the alternate rule gained .00976 F1 [.00259, .01582] over its own raw rule. It still trailed the frozen clean comparator. Its Brier score deteriorated under 90-day gaps by .01174 [.01094, .01253] relative to the uncalibrated weighted blend. Clean-only calibration transferred poorly to missing data. Learned fusion gave the MiniROCKET logit coefficients .494, .619 and .468 for scopes 01, 02 and 12, with respective CNN coefficients .475, .356 and .522. This additional flexibility yielded no clean advantage.

## Robustness on matched consumers

The main columns show AP under identical deletions. The final column lists false positives at 35% recall in the order robustness comparator, hybrid blend, weighted hybrid blend.

| Removed days | Frozen clean | Frozen robustness | Hybrid | Weighted | Learned fusion | Matched FP |
|---|---:|---:|---:|---:|---:|---:|
| None | .58117 | .56734 | .57289 | .57776 | .57163 | 113 / 111 / 110 |
| Recent 7 | .50448 | .52682 | .52228 | .52831 | .51936 | 158 / 149 / 140 |
| Recent 30 | .39105 | .49266 | .48050 | .48728 | .48122 | 201 / 217 / 197 |
| Recent 60 | .33491 | .47808 | .45511 | .46949 | .45597 | 198 / 247 / 203 |
| Recent 90 | .33722 | .47141 | .45127 | .46210 | .45423 | 206 / 241 / 232 |
| Earlier 90 | .35699 | .45303 | .45765 | .44479 | .45608 | 234 / 242 / 280 |

Training with updated summaries improved the hybrid blend over the clean summary blend by .11405 AP [.09387, .13538] after 90 recent days were removed. Against the frozen robustness comparator the same hybrid lost .02014 AP [−.03702, −.00405]. The weighted blend lost .00931 [−.02364, .00342] and trailed that comparator on all three folds. Its small lead at seven days was uncertain at +.00150 [−.00951, .01136]. The unweighted hybrid's lead for the earlier gap was also uncertain at +.00462 [−.00906, .01928].

### Alert volume at 90 recent days

| Model | F1 | Recall | P@100 | P@500 | True positives | False positives | FP at 35% recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| Frozen clean blend | .26517 | 70.51% | 71% | 49.0% | 660 | 3,382 | 509 |
| Frozen robustness blend | .34227 | 74.36% | 85% | 63.2% | 696 | 2,435 | 206 |
| Hybrid blend | .35601 | 69.34% | 86% | 59.4% | 649 | 2,061 | 241 |
| Weighted hybrid blend | .32650 | 74.04% | 86% | 61.2% | 693 | 2,616 | 232 |
| Learned fusion | .36967 | 71.37% | 83% | 59.2% | 668 | 2,010 | 238 |
| Weighted hybrid CNN alone | .40473 | 52.99% | 84% | 56.0% | 496 | 1,019 | 316 |

At the locked cutoffs the unweighted hybrid gained .01374 F1 [.00454, .02283] over the robustness comparator, cutting 374 false positives at a cost of 47 fewer true positives. Learned fusion gained .02741 F1 [.01704, .03677] but lost .01719 AP [−.03411, −.00170]. At 35% recall both models produced more false positives than the robustness comparator. The standalone weighted CNN's high stressed F1 came with substantially lower recall. The precision-at-500 target did not hold under the 90-day gap.

### Subgroup errors

Each entry shows the false-positive rate at locked decisions followed by the rate at 35% overall recall. Subgroups are fixed on original histories.

| Scenario and blend | High load | Long missing streak | Low coverage | Long zero streak |
|---|---:|---:|---:|---:|
| Clean, frozen clean | 14.52 / 4.91% | 5.12 / 1.51% | 15.22 / 8.70% | 2.89 / 0.47% |
| Clean, frozen robustness | 22.60 / 6.65% | 7.55 / 1.84% | 17.39 / 2.17% | 4.43 / 0.47% |
| Clean, hybrid | 19.53 / 5.22% | 4.86 / 0.99% | 6.52 / 2.17% | 4.90 / 0.41% |
| Clean, weighted | 25.36 / 6.54% | 7.42 / 1.51% | 8.70 / 2.17% | 4.66 / 0.24% |
| Recent 90, frozen robustness | 52.76 / 9.51% | 21.47 / 1.51% | 17.39 / 2.17% | 16.82 / 0.83% |
| Recent 90, hybrid | 50.51 / 9.51% | 13.66 / 0.85% | 6.52 / 2.17% | 15.76 / 1.06% |
| Recent 90, weighted | 55.73 / 9.10% | 20.75 / 1.25% | 8.70 / 2.17% | 17.24 / 0.89% |

On clean high-load histories, weighting caught three additional positives at a cost of 57 extra false positives. Under 90-day gaps the hybrid blend cut false positives among consumers with original long gaps from 327 to 208 against the robustness comparator, while false negatives rose from 52 to 69. The original low-coverage group contains only 46 negatives, so one extra error changes that rate by 2.17 percentage points. Counts and subgroup recall are in the saved table.

## Separate abstention analysis

The following results use the unweighted hybrid blend, with no additional fitting or threshold changes. “Lost TP” counts deferred positives the model would have caught. “Missed” counts all positives left without an alert if deferred cases receive no follow-up. Conditional F1 is for the accepted subset only.

| Observation floor and gap | Coverage | Deferred | Deferred positives | Lost TP | FP avoided | Missed | Effective recall | Conditional F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 75%, clean | 99.54% | 58 | 12 | 8 | 3 | 402 | 57.05% | .53347 |
| 75%, recent 7 | 99.40% | 76 | 14 | 9 | 5 | 382 | 59.19% | .46633 |
| 75%, recent 30 | 96.72% | 415 | 71 | 45 | 37 | 382 | 59.19% | .42534 |
| 75%, recent 60 | 86.93% | 1,654 | 174 | 114 | 185 | 412 | 55.98% | .37110 |
| 75%, recent 90 | 51.62% | 6,124 | 524 | 359 | 810 | 646 | 30.98% | .29698 |
| 85%, clean | 87.76% | 1,550 | 167 | 98 | 74 | 492 | 47.44% | .52669 |
| 85%, recent 7 | 87.45% | 1,589 | 172 | 104 | 91 | 477 | 49.04% | .45066 |
| 85%, recent 30 | 83.86% | 2,043 | 201 | 128 | 155 | 465 | 50.32% | .41425 |
| 85%, recent 60 | 0% | 12,659 | 936 | 638 | 1,723 | 936 | 0% | Undefined |
| 85%, recent 90 | 0% | 12,659 | 936 | 649 | 2,061 | 936 | 0% | Undefined |

At the 75% floor the 95% coverage interval fell from [99.41%, 99.65%] on clean data to [50.74%, 52.56%] with a 90-day gap. Among accepted cases recall was 70.39% at 90 days. Counting all 936 positives brings effective recall to 30.98%. The stricter rule requires at least 311 days, impossible after 60 missing days. Neither gate supports automatic suppression. Deferred cases would need a funded review or data-recovery process.

## Broader 365-day cohort

This secondary study adds 8,505 consumers and 919 proxy positives. Each model uses the same 21,164 rows. “Clean summary blend” here uses a newly trained 365-day CNN, since the frozen clean summary model is specific to the matched horizon. The frozen gap CNN and gap blend are from the earlier 365-day experiment.

| Model | Clean AP | ROC-AUC | F1 | Precision | Recall | P@100 | P@500 | FP at 35% recall | AP with 7 / 30 / 60 / 90 days removed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Frozen gap CNN | .30624 | .74593 | .31596 | 31.66% | 31.54% | 76% | 53.6% | 1,339 | .29366 / .28807 / .28480 / .27747 |
| Clean summary CNN | .30896 | .75297 | .34000 | 29.90% | 39.41% | 76% | 53.2% | 1,224 | .27161 / .22901 / .21483 / .19268 |
| Hybrid CNN | .31378 | .75011 | .33570 | 32.84% | 34.34% | 76% | 55.4% | 1,275 | .29985 / .28984 / .28209 / .27257 |
| Frozen gap blend | .35843 | .77119 | .36687 | 35.18% | 38.33% | 85% | 62.4% | 1,021 | .29498 / .27949 / .26718 / .25588 |
| Clean summary blend | .35945 | .77589 | .36904 | 31.87% | 43.83% | 86% | 62.6% | 1,025 | .28964 / .24962 / .23711 / .21895 |
| Hybrid blend | .36340 | .77475 | .37170 | 36.03% | 38.38% | 87% | 62.8% | 986 | .29525 / .27901 / .26440 / .25254 |
| Learned fusion | .36609 | .77477 | .36646 | 32.47% | 42.05% | 88% | 63.4% | 1,000 | .29376 / .27665 / .26595 / .25477 |

Against the clean summary blend, learned fusion gained .00664 AP [.00069, .01245] with F1 changing by −.00259 [−.01323, .00680]. The hybrid blend gained .00396 AP [−.00234, .00998] on clean data and .03359 [.02297, .04325] under a 90-day deletion. Against the frozen gap blend its corresponding changes were +.00497 [.00164, .00872] and −.00334 [−.01038, .00227]. The standalone gap CNN still led the 90-day ranking, with 1,605 false positives at 35% recall versus 1,923 for the hybrid blend.

The hybrid blend's locked high-load false-positive rate rose from 42.95% to 88.92% under 90-day gaps. With the 75% observation floor, coverage fell from 98.28% to 34.55%. The gate deferred 61 positives on clean histories and 1,364 after a 90-day gap, including 857 otherwise caught. Without follow-up, 1,569 of 1,855 positives would be missed under that stress.

## Decision

Retain both original matched blends and their policies. The measured gains do not justify more training or a promotion. Avoid suppressing cases solely on observation coverage. A useful next step, subject to approval, is to audit inspection capacity and proxy-label quality using existing development predictions, especially high-load errors and cases deferred during outages. Any follow-up policy should count deferred cases against actual review capacity. Keep independent datasets sealed.

## Study design

### Population and boundaries

The [training and data checks](../src/detection/research_phase_7_3c.py) reload the Phase 7.3A development allowlist and verify its audit files, extractor, membership and MiniROCKET fits. The Phase 7.3B verification record, relevant model directories, frozen scores and consumer order are fingerprinted. All histories end on October 31, 2016. The matched cohort has 12,659 consumers and 936 positive proxy labels. The broader final-year cohort has 21,164 consumers and 1,855 positives. The cohorts overlap, so their results should be interpreted separately.

The same three Phase 7.1 history-component folds and the Phase 7.3A quarantine remain in force, including exclusion of 281 linked consumers. Cross-fold audit-group overlap fails the run. Confirmation, historical holdouts and external datasets stayed excluded. These are development results on retrospective proxy labels. Prior experiments informed the design. An independent assessment is still needed before deployment.

### Training and feature alignment

- The clean baseline is the frozen 1,035-day CNN with 27 statistics averaged with MiniROCKET. The robustness baseline averages the frozen gap-trained CNN without statistics with MiniROCKET. On the 365-day cohort the summary CNN required a new clean fit. The accepted 365-day augmented blend was reused. Each horizon uses its own MiniROCKET scores.
- The CNN keeps the Phase 7.3B architecture with 24 channels, parallel 3-, 7- and 28-day kernels, support normalization, masked pooling, a residual layer, a calendar projection and dropout. Observed zeros retain support and a separate zero indicator. Models receive signed log1p readings and an observation mask. Summary models add arcsinh-transformed final-year fields with standardized values clipped at ±6. All learned scaling uses only the clean fitting partition.
- The gap-trained summary CNN draws a deletion with probability 0.55 per training consumer and epoch. Lengths 7, 30, 60 and 90 days are equally likely with uniform start over the entire history. The seed combines 73401, input length, training fold and epoch. The two loss arms share the same masks, initialization, shuffles and dropout seed. The augmentation distribution matches Phase 7.3B, with a new deterministic random stream. Comparing the new arm to the older augmented blend therefore also includes random draw differences.
- Gaps are applied before computing features. Whenever the deletion touches the last 365 days, the original extractor recomputes all 27 fields from that damaged year, including cases where only the end of the gap overlaps it. Earlier gaps reuse mathematically identical final-year fields. Only row-local data are cached by training fold and epoch. The model receives the same damaged history in both branches. Clean inner validation and outer evaluation never use training masks.
- The primary comparison uses ordinary binary cross-entropy. A single 1,035-day sensitivity arm doubles the positive term and subtracts log(2) from the logit at prediction. The 365-day study limits new fits to clean and augmented unweighted summary CNNs. AdamW, learning rate 0.002, weight decay 0.01, gradient clipping at 2, seed 733 and batch size near 128 follow the accepted run.

### Selection, fusion and decisions

Within each outer training pool, the two remaining folds exchange training and validation roles. A fit retains the first maximum clean validation AP, stopping after four epochs without improvement or 15 total. Outer refits restart from the same seed and use the rounded-up mean of the two retained epoch counts. Single-fold MiniROCKET scores and directional CNN scores are aligned on each inner validation row. Each outer row gets scores only from its two-fold refits. Validation is reused for stopping and fitting decisions within the outer training pool. All reported performance uses the held-out outer rows.

The [decision code](../src/detection/research_phase_7_3c_predict.py) compares three strategies.

1. **Equal blend.** Average the CNN and MiniROCKET probabilities. Choose the lowest F1-maximizing distinct threshold on pooled inner predictions. Standalone CNNs use the same rule on their own scores. Archived blended cutoffs must reproduce the frozen decisions.
2. **Calibration and threshold sensitivity.** Fit a regularized sigmoid to the logit of the equal blend using only clean inner predictions and labels (logistic regression with C = 1). A monotone map and its corresponding mapped cutoff must preserve every decision. A separate rule estimates F1 for each top-k inner prefix using twice the sum of its calibrated probabilities divided by k plus the total inner probability. Half of the largest estimated F1 becomes the calibrated cutoff. This is a plug-in approximation. Differences in F1 come from changing the decision rule. Fold-specific calibration can also change pooled ranks across folds.
3. **Learned fusion.** Fit a single regularized logistic regression on the two inner logits of the unweighted augmented summary CNN and MiniROCKET. Use the same estimated F1 rule on fitted inner probabilities. This two-input model is evaluated on held-out outer rows. Coefficients and cutoffs remain fixed for every corruption level.

Fixed 0.5 decisions provide a diagnostic alongside the training-derived policies. Calibration tables report Brier score, log loss and expected calibration error in ten equal-width probability bins. No policy was tuned to meet the requested targets. No outer labels or damaged evaluation rows entered a fitted decision rule.

### Stress, uncertainty and abstention

The [evaluation](../src/detection/research_phase_7_3c_evaluate.py) uses the same calendar deletions as Phase 7.3B, with seed 7308. It verifies starts and actual readings lost for every row, reuses matched frozen predictions, and recomputes the affected statistics for new models. Recent gaps fall within the last 365 days. An extra 90-day test uses the earlier 670 days of the long window. Artificial gaps can overlap existing missing readings. Eligibility, model parameters and thresholds stay fixed.

All headline scores include every eligible consumer. P@100 and P@500 use stable ranking with consumer ID order for ties. Matched-recall false positives use the smallest ranked prefix reaching the specified recall. This label-dependent diagnostic does not provide an operational threshold. Subgroups use the original year, with high load defined by each outer training 90th percentile. Long missing and zero streaks mean at least 30 days. Low coverage means less than 75% observed. Slices may overlap.

The paired 95% percentile intervals use 300 shared resamples of history components. They hold predictions and decisions fixed, omit fitting and selection uncertainty and are unadjusted for multiple exploratory contrasts. Positive differences favor the candidate for AP, ROC-AUC, F1 and precision. Negative differences favor it for errors, Brier score and false-positive counts.

Abstention uses only the number of observed final-year readings available at scoring time, with observed zeros counted as present. The fixed 75% and 85% rules require at least 274 and 311 observed days. They are evaluated separately, with no threshold adjustment. Deferred positives include positives the model already missed. Lost true positives count only deferred positives previously flagged. Without follow-up, total missed positives equal accepted false negatives plus all deferred positives. Effective recall retains the entire cohort's positive denominator. Metrics with an empty accepted denominator are undefined.

## Compute and verification

The run used four intra-op threads and one inter-op thread per PyTorch process. Matched scoring overlapped the one-year training stage. The [training record](../artifacts/ml-research/phase-7-3c-hybrid/training.json) covers 490 epochs, 24 inner fits and 12 outer refits. Recorded epoch time was 1,791.76 seconds (29 minutes 52 seconds), including 548.30 seconds of input preparation and a host delay during one 111-second epoch. Setup, model export, stress scoring and review are additional. Peak training process working set was 1,035 MiB. The unweighted and weighted matched arms took 435 and 353 seconds of epoch time. The one-year clean and augmented arms took 267 and 736 seconds. No search extension was run.

| CNN | Epochs across fits | Outer refit epochs on 01 / 02 / 12 |
|---|---:|---|
| Matched hybrid | 131 | 15 / 13 / 14 |
| Matched weighted | 131 | 12 / 15 / 15 |
| One-year clean summary | 98 | 12 / 12 / 4 |
| One-year hybrid | 130 | 15 / 15 / 11 |

All 21 focused tests passed. The review replayed 36 checkpoints, checked training-only scales and stopping epochs, reproduced frozen predictions and decisions, and verified 556 pooled and fold metric records and 278 abstention records. Among the cached training fold and epoch plans, 38,537 matched and 174,465 one-year rows required updated statistics. Direct slicing and recomputation matched all 720 sampled rows. Cached rows can be reused across fits, so these are counts of planned variants.

## Reproduction and files

Use the [Phase 7.3B isolated CPU environment](../requirements-research-7-3b.txt) with the matching private 7.3A and 7.3B snapshots, including the archived inner scores. No external transfer or data regeneration is needed. The [configuration](../artifacts/ml-research/phase-7-3c-hybrid/config.json) pins the training code and frozen inputs. Completed fits resume at model boundaries, with cached training examples verified by digest. An interrupted fit restarts from its seed. To reproduce from scratch use a separate workspace containing the accepted inputs and an empty Phase 7.3C output directory.

```powershell
$py = './scratch/phase72-env/Scripts/python.exe'
$env:OMP_NUM_THREADS='4'
$env:OPENBLAS_NUM_THREADS='4'
$env:MKL_NUM_THREADS='4'
$env:NUMBA_NUM_THREADS='4'
$env:NUMEXPR_NUM_THREADS='4'
$env:NUMBA_CACHE_DIR=(Join-Path $PWD 'scratch/phase73c-numba')
& $py -B -m unittest tests.test_research_phase_7_3b tests.test_research_phase_7_3c -v
if ($LASTEXITCODE -ne 0) { throw "Focused tests failed" }
foreach ($suffix in '','_predict','_evaluate','_review') {
    & $py -B -u -m ("src.detection.research_phase_7_3c" + $suffix)
    if ($LASTEXITCODE -ne 0) { throw "Failed stage $suffix" }
}
```

The ignored [run directory](../artifacts/ml-research/phase-7-3c-hybrid/) holds the private artifacts.

- [Matched models and scores](../artifacts/ml-research/phase-7-3c-hybrid/common/) and [one-year models and scores](../artifacts/ml-research/phase-7-3c-hybrid/year/). Under each arm, 0to1 means fit on fold 0 and validate on 1. Directory 01 holds a refit on 0 and 1 for testing on 2. Each predictions directory contains order.csv, a policy manifest with coefficients and cutoffs, and scores and flags for each scenario. Frozen weights remain in [Phase 7.3B](../artifacts/ml-research/phase-7-3b-masked/).
- In the tables, `stats` means the clean summary CNN, `augmented` the frozen gap CNN without summaries, `hybrid` the unweighted augmented summary CNN and `cost` its doubled positive-loss variant. The `blend_` and `platt_` prefixes denote equal fusion and calibrated equal fusion. `stack` is learned two-input fusion. The model named `rocket` is the accepted MiniROCKET hybrid.
- [Full results](../artifacts/ml-research/phase-7-3c-hybrid/comparison.csv), [fold metrics](../artifacts/ml-research/phase-7-3c-hybrid/folds.csv), [paired intervals](../artifacts/ml-research/phase-7-3c-hybrid/intervals.csv), [threshold diagnostics](../artifacts/ml-research/phase-7-3c-hybrid/thresholds.csv) and [subgroup errors](../artifacts/ml-research/phase-7-3c-hybrid/subgroups.csv).
- [Observation counts](../artifacts/ml-research/phase-7-3c-hybrid/support.csv), [quality gates](../artifacts/ml-research/phase-7-3c-hybrid/abstention.csv), [coverage and lost-alert intervals](../artifacts/ml-research/phase-7-3c-hybrid/quality_intervals.csv), [learning curves](../artifacts/ml-research/phase-7-3c-hybrid/learning_curves.png) and [gap response](../artifacts/ml-research/phase-7-3c-hybrid/gap_response.png).
- [Focused tests](../tests/test_research_phase_7_3c.py), [verification script](../src/detection/research_phase_7_3c_review.py) and [verification record](../artifacts/ml-research/phase-7-3c-hybrid/verification.json).
