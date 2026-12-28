# Phase 7.3B — Robust deep temporal learning

21 December 2026 · Development research only · Approval pending

**Keep the [Phase 7.3A](phase_7_3a_time_series_classification.md) matched hybrid frozen.** The CNN with summaries blended with MiniROCKET ranked clean histories best. The gap-trained CNN blended with MiniROCKET ranked damaged histories best. Neither result establishes performance on independent data. The labels are retrospective proxies and the simulated outages cannot establish field reliability.

## Pilot and compute decision

The [CPU runner](../src/detection/research_phase_7_3b.py) used the existing isolated Python 3.13 research environment with PyTorch 2.9.1+cpu, four intra-op threads, one inter-op thread and batches of approximately 128. A 128-row warmup preceded a 1,024-row training pass from fold 0. The measured pass took 0.461 seconds (2,224 histories/s), with 772 MiB peak process working set. The feasibility floor was 60 histories/s. Local CPU throughput supported the experiment, so no data left the machine and no GPU notebook was needed.

**Preliminary screening only.** The two configurations trained on fold 0 (4,274 consumers) with fold 1 (4,195 consumers) as the single grouped validation split. Both used the same initialization, absolute-scale signal and unweighted loss. Their best clean validation epochs were 10 and 14. The clean run stopped after epoch 14. The augmented run reached the 15-epoch cap. The matching MiniROCKET model trained on fold 0 had AP 0.45617 on fold 1.

| Screening arm | Clean AP | 7 days removed | 30 days | 60 days | 90 days |
|---|---:|---:|---:|---:|---:|
| Clean CNN | 0.42952 | 0.34164 | 0.22552 | 0.19907 | 0.15353 |
| Gap-augmented CNN | 0.44899 | 0.41388 | 0.39859 | 0.37515 | 0.34793 |

Both cleared the recorded AP floor of 0.24. That floor is permissive. The reasons to continue were that both reached over 94% of the matching comparator AP and the augmented model improved validation AP at every deletion length. Fold 1 also supplied the stopping signal. These numbers are screening evidence only. The full comparisons below condition on this initial screen and prior development work.

## Architecture and protocol

- **Frozen inputs.** The [data reader](../src/detection/research_phase_7_3b_data.py) checks the Phase 7.3A input and result hashes, exact roster, chronology, audit groups, model hashes, inner and outer indices, predictions and decisions. All histories end October 31, 2016. The matched cohort contains 12,659 consumers and 936 proxy positives. The broader final-year cohort contains 21,164 and 1,855. The 281 additional linked consumers identified in Phase 7.3A stayed excluded. No confirmation, historical holdout or external rows entered the experiment.
- **Inputs.** Absolute values use signed log1p. The normalized control divides each history by its own mean absolute observed load before that transform, with a fallback of one. This is a deterministic per-input operation. All cross-consumer moments, including the scaling of arcsinh-transformed summaries, come from the training indices only. A genuine zero has an explicit measured-zero channel and support one. Missing has support zero. Shuffling permutes observed values only with the Phase 7.3A seed 731. The mask control encodes the observation calendar as a binary time series with all calendar positions known. It sees no consumption or summaries.
- **Network.** Three parallel stride-three convolutions with widths 3, 7 and 28 produce eight channels each. Each response sums supported inputs and multiplies by nominal kernel width divided by valid tap count. No support gives zero. The widest branch defines available positions after concatenation. Masked local pooling precedes a residual width-three convolution with the same support correction. Batch normalization and SiLU activations accompany the convolutions. Eight masked temporal means and supported global maxima are combined with a 16-unit linear projection of missing dates. The summary variant also receives all 27 final-year statistics. The classifier has a 48-unit hidden layer and dropout 0.30 and 0.25.
- **Optimization.** AdamW uses learning rate 0.002, weight decay 0.01, gradient norm clipping at 2 and seed 733. The weighted-loss diagnostic multiplies the positive binary cross-entropy term by training negatives divided by positives. Its logits are adjusted by subtracting the log weight before scoring. All other fits use unweighted binary cross-entropy. The augmentation arm deletes one contiguous block with probability 0.55 per training example per epoch. Lengths 7, 30, 60 and 90 are equiprobable, with uniform start over the input. No augmented model consumes undamaged statistical summaries.
- **Grouped evaluation.** Within each outer training pool the two other folds alternate training and validation roles. Each direction selects the first maximum of validation AP, stopping after four non-improving epochs or 15 epochs. The outer refit trains from scratch for the rounded-up average of those two best epochs. Each arm uses the lowest F1-maximizing cutoff among distinct pooled inner validation scores. The [trainer](../src/detection/research_phase_7_3b_train.py) combines the CNN and frozen MiniROCKET probabilities equally, matching the original single-fold models for inner scores and the two-fold refits for outer scores. No weights, calibration, stopping rules or cutoffs are learned from outer performance. The initial screen determined which designs to study and both advanced. There is no independent confirmation and the best observed arm is a descriptive comparison.
- **Stress and uncertainty.** [Evaluation](../src/detection/research_phase_7_3b_evaluate.py) uses the same held-out positions across models, reproducing the Phase 7.3A seed 7308 and checking the archived 90-day scores. Recent gaps fall in the last 365 days. An additional 90-day block tests the earlier 670 days. Missing readings stay missing, all consumers remain eligible and final-year summaries are recomputed when affected. The models and clean decisions stay locked. Three hundred paired percentile draws resample the retained history components, keeping scores and decisions fixed. Intervals omit training randomness, refitting and selection uncertainty. Stable score ties follow consumer ID. Matched recall counts use known labels to choose a ranking prefix and do not define a deployable cutoff.


## Full nested results on 12,659 consumers

There were 936 proxy positives. “Blend” denotes equal probability averaging with the frozen 1,035-day MiniROCKET hybrid. “Summaries” denotes late fusion of the original 27 fields into the unaugmented CNN. All ablations change one setting of the clean CNN, except the mask-only control, which uses just the binary calendar. The final column gives false positives at 20%, 35% and 50% recall.

| Arm | AP | ROC-AUC | F1 | Precision | Recall | P@100 | P@500 | Matched FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Frozen MiniROCKET | 0.51911 | 0.87036 | 0.51564 | 48.9% | 54.6% | 90% | 65.2% | 43 / 176 / 392 |
| Clean CNN | 0.47660 | 0.86488 | 0.46350 | 41.4% | 52.6% | 82% | 61.4% | 73 / 226 / 579 |
| Augmented CNN | 0.50556 | 0.87571 | 0.49010 | 43.1% | 56.8% | 90% | 64.4% | 54 / 195 / 513 |
| CNN + summaries | 0.49344 | 0.87004 | 0.49344 | 50.6% | 48.2% | 82% | 65.4% | 57 / 176 / 469 |
| Normalized CNN | 0.43002 | 0.83473 | 0.44896 | 38.3% | 54.3% | 82% | 58.0% | 82 / 287 / 654 |
| Weighted loss CNN | 0.46201 | 0.86644 | 0.47610 | 44.2% | 51.6% | 80% | 61.0% | 82 / 230 / 516 |
| Shuffled CNN | 0.43668 | 0.84497 | 0.42326 | 35.3% | 52.9% | 83% | 55.0% | 84 / 311 / 779 |
| Mask-only CNN | 0.24805 | 0.73191 | 0.26374 | 19.2% | 42.3% | 63% | 37.2% | 326 / 1,253 / 2,280 |
| Clean blend | 0.56659 | 0.89686 | 0.52214 | 45.9% | 60.5% | 90% | 71.0% | 39 / 125 / 321 |
| Augmented blend | 0.56734 | 0.89589 | 0.53207 | 47.9% | 59.8% | **92%** | 70.8% | 28 / 113 / 355 |
| Summary blend | **0.58117** | **0.89689** | **0.55049** | 56.0% | 54.2% | 90% | **73.2%** | 25 / 98 / 299 |

None of the standalone networks surpassed MiniROCKET on clean AP. The summary blend added 40 proxy positives to the first 500 inspections and kept 90 in the first 100. At its learned cutoff it produced 399 false positives versus 535 for MiniROCKET and 507 true positives versus 511. The augmented blend traded precision for recall at its own threshold (609 false positives). At the same 35% recall, both blends improved on the comparator.

The P@500 target of 70% was met by all three blends. The strongest observed clean AP, ROC-AUC and F1 fell short of 0.60, 0.90 and 0.65. No cutoff was changed to pursue these targets. Absolute-scale input retained signal lost by per-history normalization. Shuffling preserved missing dates and the distribution of readings but reduced clean CNN AP by 0.03992. The calendar alone was informative at a prevalence of 7.39%.


### Stability and uncertainty on the matched cohort

| Model | Fold 0 AP | Fold 1 AP | Fold 2 AP | Pooled AP change vs frozen comparator [paired 95% interval] |
|---|---:|---:|---:|---:|
| MiniROCKET | 0.50451 | 0.50032 | 0.55534 | Reference |
| Clean CNN | 0.45231 | 0.51726 | 0.48809 | −0.04252 [−0.07548, −0.00956] |
| Augmented CNN | 0.47976 | 0.53693 | 0.51587 | −0.01356 [−0.03989, +0.01135] |
| Augmented blend | 0.54077 | 0.56494 | 0.60563 | +0.04823 [+0.03270, +0.06207] |
| Summary blend | 0.55793 | 0.57953 | 0.60818 | +0.06205 [+0.04143, +0.08188] |

Both highlighted blends beat the reference in every fold. The summary blend improved P@500 by 8.0 percentage points [3.8, 10.9], saving 78 false positives at matched 35% recall [30, 111]. The corresponding augmented-blend gain was 5.6 points [2.0, 7.8] and it saved 63 false positives [17, 92]. Reported differences use unrounded estimates.

## Sensitivity to withheld calendar blocks

| Gap location and days | MiniROCKET AP | Clean CNN AP | Augmented CNN AP | Summary blend AP | Augmented blend AP | Augmented blend P@100 / P@500 | FP at 35% recall, reference / augmented blend |
|---|---:|---:|---:|---:|---:|---:|---:|
| Clean | 0.51911 | 0.47660 | 0.50556 | 0.58117 | 0.56734 | 92% / 70.8% | 176 / 113 |
| Recent 7 | 0.44140 | 0.38670 | 0.47630 | 0.50448 | 0.52682 | 92% / 67.0% | 292 / 158 |
| Recent 30 | 0.38292 | 0.27731 | 0.45879 | 0.39105 | 0.49266 | 88% / 63.4% | 393 / 201 |
| Recent 60 | 0.36457 | 0.22474 | 0.44321 | 0.33491 | 0.47808 | 84% / 62.8% | 396 / 198 |
| Recent 90 | 0.33471 | 0.22021 | 0.43257 | 0.33722 | 0.47141 | 85% / 63.2% | 489 / 206 |
| Earlier 90 | 0.33084 | 0.30474 | 0.41899 | 0.35699 | 0.45303 | 85% / 60.2% | 519 / 234 |

Training with gaps improved standalone CNN AP by 0.02896 [0.00844, 0.05132] on clean inputs and 0.21236 [0.18699, 0.24766] under the recent 90-day deletion. The augmented blend's clean AP trailed the summary blend by 0.01383, but it led every tested deletion. At 90 recent days it beat equally damaged MiniROCKET by 0.13671 AP [0.11595, 0.15943] and 15.0 P@500 points [11.0, 18.4]. The summary blend's AP gain under that stress was just 0.00251 [−0.01667, +0.02183].

**Fixed-cutoff risk remains.** Recent 90-day deletions raised false positives from 609 to 2,435 for the augmented blend and from 535 to 3,423 for MiniROCKET. Both reached 74.4% recall on the damaged data. The augmented standalone CNN produced fewer false positives (1,414) at 62.6% recall. The augmented blend's advantage at matched recall does not remove the need to manage changes in alert volume.

### Subgroup false-positive rates

The high-load cutoff is the 90th percentile of mean consumption in the outer training rows. A long gap is at least 30 consecutive missing days. Groups are defined on the original final year and held fixed across perturbations. Denominators are proxy negatives in each overlapping slice.

| Input and method | High load, F1 policy | Long gap, F1 policy | High load, 35% recall | Long gap, 35% recall |
|---|---:|---:|---:|---:|
| Clean MiniROCKET | 20.65% | 5.71% | 8.08% | 2.23% |
| Clean summary blend | 14.52% | 5.12% | 4.91% | 1.51% |
| Clean augmented blend | 22.60% | 7.55% | 6.65% | 1.84% |
| Recent 90 MiniROCKET | 66.77% | 26.92% | 15.44% | 2.96% |
| Recent 90 summary blend | 56.44% | 19.83% | 16.16% | 1.71% |
| Recent 90 augmented blend | 52.76% | 21.47% | 9.51% | 1.51% |

At the clean learned cutoffs the augmented blend raised both subgroup rates. Among consumers below 75% original coverage, clean FPR increased from 8.70% for the reference to 17.39% for the augmented blend. The [subgroup table](../artifacts/ml-research/phase-7-3b-masked/subgroups.csv) includes denominators through confusion counts, recall, zero streaks, all-zero histories and complementary groups.


## Broader 365-day evaluation

The larger cohort adds 8,505 consumers and 919 proxy positives. The comparator here is the frozen 365-day hybrid on those same 21,164 rows. Differences from the matched table reflect both cohort and history length.

| Model | Clean AP | ROC-AUC | F1 | Precision | Recall | P@100 | P@500 | FP at 35% recall | AP with 7 / 30 / 60 / 90 days removed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| MiniROCKET | .35783 | .76492 | .35416 | 31.4% | 40.6% | 89% | 65.0% | 1059 | .24644 / .22632 / .21490 / .19732 |
| Clean CNN | .29720 | .74466 | .31820 | 28.3% | 36.3% | 68% | 54.2% | 1322 | .24834 / .19447 / .16708 / .13683 |
| Clean blend | .36236 | .77604 | .37668 | 34.5% | 41.5% | 82% | 63.4% | 954 | .28336 / .23671 / .21174 / .18401 |
| Augmented CNN | .30624 | .74593 | .31596 | 31.7% | 31.5% | 76% | 53.6% | 1339 | .29366 / .28807 / .28480 / .27747 |
| Augmented blend | .35843 | .77119 | .36687 | 35.2% | 38.3% | 85% | 62.4% | 1021 | .29498 / .27949 / .26718 / .25588 |

Neither clean AP difference for the blends clearly excluded zero. The clean blend gained .00453 [−.00480, .01123] and the augmented blend gained .00060 [−.00707, .00718]. Both lost precision in the first 100 and 500. Under a 90-day deletion the standalone augmented CNN gained .08016 [.06559, .09490] over damaged MiniROCKET and reduced matched 35% recall false positives from 2,578 to 1,605. Its learned cutoff yielded 31.9% recall versus MiniROCKET's 76.0%.

## Decision and checks

Stop here pending approval. The clean summary blend and the augmented blend offer complementary evidence. Next test a single augmented 1,035-day CNN with summaries recomputed from each damaged example before scaling, keeping the same equal blend. Compare both clean and gap performance against these two arms and the frozen comparator. Track high-load false positives and fixed-cutoff alert volume before considering promotion.

The pilot fits consumed about 69 seconds. Across 81 fits including 27 outer models, 1,050 epochs took 47.5 minutes of recorded training time. Setup, scoring and verification were additional. Nine focused tests passed. The [verification record](../artifacts/ml-research/phase-7-3b-masked/verification.json) covers 364 pooled and fold results checked against saved predictions.

## Reproduction and outputs

Use matching local Phase 7.3A files. The study loads the pinned development calendar, membership, profiles and fitted artifacts. No raw dataset regeneration or prior-stage writes are needed. All consumer-level data and models remain in the ignored [run directory](../artifacts/ml-research/phase-7-3b-masked/). The scripts default to this run ID. Reuse it to resume an unchanged run. For a fresh run set DEFAULT_RUN in a separate research checkout before starting and retain the original files.

```powershell
$py = './scratch/phase72-env/Scripts/python.exe'
python -m pip --python $py install -r requirements-research-7-3b.txt
$env:OMP_NUM_THREADS='4'
$env:OPENBLAS_NUM_THREADS='4'
$env:MKL_NUM_THREADS='4'
$env:NUMBA_NUM_THREADS='4'
$env:NUMEXPR_NUM_THREADS='4'
$env:NUMBA_CACHE_DIR=(Join-Path $PWD 'scratch/phase73b-numba')
& $py -B -m unittest tests.test_research_phase_7_3b -v
foreach ($suffix in '','_train','_evaluate','_review') {
    & $py -B -u -m ("src.detection.research_phase_7_3b" + $suffix)
    if ($LASTEXITCODE -ne 0) { throw "Failed stage $suffix" }
}
```

- [Environment](../requirements-research-7-3b.txt), [benchmark](../artifacts/ml-research/phase-7-3b-masked/benchmark.json), [screen](../artifacts/ml-research/phase-7-3b-masked/screen.json), [protocol](../artifacts/ml-research/phase-7-3b-masked/config.json), [arms](../artifacts/ml-research/phase-7-3b-masked/plan.json).
- [Common cohort](../artifacts/ml-research/phase-7-3b-masked/common/) and [one-year cohort](../artifacts/ml-research/phase-7-3b-masked/year/) contain model state dictionaries, scale parameters and learning curves. A directory such as 0to1 denotes fitting on fold 0 and validating on 1. Directory 01 denotes a refit on 0 and 1 with held-out predictions on 2. The policy file records epochs and cutoffs. Completed models resume at fit boundaries. An interrupted fit restarts from the same seed.
- Each cohort's predictions directory has order.csv and an NPZ per scenario. The clean model key always denotes the CNN trained without augmentation. The scenario identifies which readings were removed at inference. Files include flags, scores and, for stress tests, the gap offset and actual removed readings.
- [Pooled comparisons](../artifacts/ml-research/phase-7-3b-masked/comparison.csv), [folds](../artifacts/ml-research/phase-7-3b-masked/folds.csv), [component intervals](../artifacts/ml-research/phase-7-3b-masked/intervals.csv), [subgroups](../artifacts/ml-research/phase-7-3b-masked/subgroups.csv), [learning curves](../artifacts/ml-research/phase-7-3b-masked/learning_curves.png), [gap response](../artifacts/ml-research/phase-7-3b-masked/gap_response.png).
- [Focused tests](../tests/test_research_phase_7_3b.py) and [independent metric checks](../src/detection/research_phase_7_3b_review.py). The tests cover mask support, zero handling, even kernel alignment, training-only scaling, shuffle invariants, ensemble row isolation and reproducible augmentation.
