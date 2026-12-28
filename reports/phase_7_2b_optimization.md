# GridGuard AI | Phase 7.2B intensive optimization

**Decision.** Keep the Phase 7.2A research comparator. Equal probability averaging produced pooled nested AP **0.29147** against **0.29134** for the prior fixed LightGBM. The improvement of **0.00014** before rounding comes with six fewer proxy positives at 100 inspections and two more at 500. Neither simple average supports a substantial improvement. Do not promote a model from this experiment. The next proposed experiment is a [controlled test of daily sequences](phase_7_2b_sequence_feasibility.md).

## Nested results

All counts refer to retrospective proxy labels. The fixed 7.2A row is a reference chosen in the prior benchmark on these same development folds. AP, ROC-AUC and inspection budgets are pooled over one prediction per consumer. The F1, recall, precision and error counts use thresholds learned separately in each outer training partition.

| Method | AP | ROC-AUC | P@100 | P@500 | F1 | Precision | Recall | FPR | FP / FN |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fixed 7.2A LightGBM | 0.29134 | 0.7322 | 75% | 52.8% | 0.3314 | 33.3% | 33.0% | 6.29% | 1,232 / 1,250 |
| HGB | 0.28533 | 0.7288 | 64% | 53.2% | 0.3235 | 29.4% | 36.0% | 8.23% | 1,612 / 1,194 |
| Tuned LightGBM | 0.27829 | 0.7275 | 70% | 49.6% | 0.3369 | 32.1% | 35.5% | 7.17% | 1,403 / 1,203 |
| Tuned XGBoost | 0.28583 | 0.7334 | 69% | 51.2% | 0.3343 | 32.2% | 34.7% | 6.97% | 1,364 / 1,217 |
| Tuned CatBoost | 0.28608 | 0.7359 | 70% | 51.8% | 0.3289 | 30.7% | 35.4% | 7.60% | 1,488 / 1,205 |
| Probability average | **0.29147** | 0.7377 | 69% | 53.2% | 0.3352 | 31.2% | 36.1% | 7.57% | 1,483 / 1,191 |
| Rank average | 0.29071 | 0.7383 | 71% | 52.6% | 0.3359 | 31.5% | 35.9% | 7.43% | 1,454 / 1,195 |
| Family chosen by inner AP | 0.28574 | 0.7343 | 67% | 52.4% | 0.3326 | 31.5% | 35.2% | 7.30% | 1,429 / 1,208 |

### Uncertainty about the gain

| Method | Pooled AP 95% interval | Paired AP change vs HGB, 95% interval | Paired AP change vs fixed 7.2A, 95% interval |
|---|---|---|---|
| Tuned LightGBM | 0.25656 to 0.29844 | −0.01502 to +0.00016 | −0.01957 to −0.00644 |
| Tuned XGBoost | 0.26296 to 0.30685 | −0.00626 to +0.00735 | −0.01149 to +0.00105 |
| Tuned CatBoost | 0.26272 to 0.30816 | −0.00666 to +0.00804 | −0.01210 to +0.00109 |
| Probability average | 0.26871 to 0.31282 | +0.00099 to +0.01038 | **−0.00488 to +0.00564** |
| Rank average | 0.26796 to 0.31189 | +0.00099 to +0.00972 | −0.00595 to +0.00448 |
| Family chosen by inner AP | 0.26333 to 0.30768 | −0.00544 to +0.00733 | −0.01188 to +0.00042 |

Both averages improved on HGB in the conditional component bootstrap. Neither separated clearly from the stronger Phase 7.2A comparator. For the probability average versus that comparator, the paired 95% intervals for the precision changes were −11.0 to +1.5 percentage points at 100 and −2.1 to +3.4 at 500. The estimates condition on the fitted models, and comparing several methods on this cohort adds selection uncertainty.

### Fold stability and inspection costs

| Method | AP fold 0 | AP fold 1 | AP fold 2 | Mean AP | P@100 per fold (%) | FPs at 20% / 35% / 50% recall |
|---|---:|---:|---:|---:|---|---|
| Fixed 7.2A LightGBM | 0.28635 | 0.27881 | 0.31653 | 0.29390 | 58 / 58 / 67 | 434 / 1,389 / 3,462 |
| HGB | 0.27971 | 0.27357 | 0.30892 | 0.28740 | 56 / 57 / 64 | 458 / 1,461 / 3,437 |
| Tuned LightGBM | 0.28553 | 0.26968 | 0.32355 | 0.29292 | 62 / 53 / 65 | 484 / 1,465 / 3,583 |
| Tuned XGBoost | 0.28586 | 0.27755 | 0.30787 | 0.29043 | 57 / 58 / 64 | 493 / 1,425 / 3,308 |
| Tuned CatBoost | 0.28539 | 0.26669 | 0.31786 | 0.28998 | 59 / 56 / 61 | 426 / 1,406 / 3,331 |
| Probability average | 0.28707 | 0.27643 | 0.32032 | 0.29461 | 58 / 58 / 64 | 440 / 1,353 / 3,331 |
| Rank average | 0.28627 | 0.27424 | 0.31978 | 0.29343 | 57 / 57 / 62 | 443 / 1,305 / 3,337 |
| Family chosen by inner AP | 0.28586 | 0.26669 | 0.32355 | 0.29203 | 57 / 56 / 65 | 455 / 1,470 / 3,249 |

Inner selection chose XGBoost, CatBoost and LightGBM for folds 0, 1 and 2 respectively. The probability average beat the fixed comparator in folds 0 and 2 and fell behind in fold 1. At matched 35% recall (653 proxy positives), rank averaging required 1,958 inspections versus 2,042 for the comparator, saving 84 false positives. The advantage disappears at 20% recall. These matched-recall counts describe ranked prefixes using the known labels. They are unsuitable as prospective cutoffs.

**Score-scale sensitivity.** The LightGBM studies chose positive weights 1.75, 1 and 1. The respective outer score medians were 0.0957, 0.0583 and 0.0566, and the first fold supplied 66 of the pooled top 100. A post hoc diagnostic divided each model's score odds by its training weight, giving p / [p + w(1 − p)]. This fixed transformation preserves ordering inside each fold. It moved the LightGBM split of the top 100 to 35 / 31 / 34 and its pooled AP to 0.29119. XGBoost moved to 0.28556, CatBoost to 0.28609 and the average of the transformed scores to 0.29106. This illustrates a pooling effect. It does not establish calibration or a substantial gain. No diagnostic determined the reported winners.

### Subgroup false-positive rates

High load means mean consumption at or above the outer training 90th percentile. The three cutoffs were 17.7165, 17.7141 and 17.7289 in source units. Long gaps and long observed-zero runs span at least 30 consecutive days. Low coverage is below 75%. Columns overlap. Each percentage uses only proxy negatives in its subgroup.

| Method | High load | Other load | Long gap | Short gap | Low coverage | Higher coverage | Long zero | Short zero | Only zeros observed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Negative count | 1,612 | 17,968 | 8,012 | 11,568 | 304 | 19,276 | 3,116 | 16,464 | 325 |
| Fixed 7.2A LightGBM | 38.83% | 3.37% | 9.04% | 4.39% | 18.42% | 6.10% | 3.82% | 6.76% | 0% |
| HGB | 53.41% | 4.18% | 11.97% | 5.64% | 27.63% | 7.93% | 5.52% | 8.75% | 0.31% |
| Tuned LightGBM | 48.57% | 3.45% | 10.56% | 4.82% | 26.32% | 6.86% | 4.94% | 7.59% | 0% |
| Tuned XGBoost | 47.08% | 3.37% | 10.30% | 4.66% | 25.99% | 6.67% | 4.24% | 7.48% | 0% |
| Tuned CatBoost | 53.16% | 3.51% | 11.58% | 4.84% | 25.66% | 7.31% | 4.69% | 8.15% | 0% |
| Probability average | 50.50% | 3.72% | 11.23% | 5.04% | 27.30% | 7.26% | 4.94% | 8.07% | 0% |
| Rank average | 50.50% | 3.56% | 11.08% | 4.89% | 25.00% | 7.15% | 4.78% | 7.93% | 0% |
| Family chosen by inner AP | 50.37% | 3.43% | 10.76% | 4.90% | 25.66% | 7.01% | 4.49% | 7.83% | 0% |

At the inner F1 cutoffs, the probability average recovered 59 more positives than the comparator and added 251 false positives. High-load consumers accounted for 188 of those extra false positives (814 versus 626), while their true positives rose from 361 to 404. Every method missed all 11 positives among 336 histories with only zeros observed. Low false-positive rates in that group coexist with zero recall. The proxy labels cannot distinguish behavioral signal from collection or labeling effects.

### Prediction agreement and complementary errors

| Pair | Pearson | Spearman | Shared top 100 / 500 | Shared FP / FN | Positives unique to left / right |
|---|---:|---:|---:|---:|---:|
| HGB / LightGBM | 0.926 | 0.907 | 63 / 360 | 1,243 / 1,148 | 55 / 46 |
| HGB / XGBoost | 0.938 | 0.898 | 73 / 389 | 1,188 / 1,148 | 69 / 46 |
| HGB / CatBoost | 0.942 | 0.911 | 72 / 392 | 1,217 / 1,135 | 70 / 59 |
| LightGBM / XGBoost | 0.890 | 0.808 | 62 / 332 | 1,156 / 1,166 | 51 / 37 |
| LightGBM / CatBoost | 0.945 | 0.912 | 78 / 384 | 1,178 / 1,149 | 56 / 54 |
| XGBoost / CatBoost | 0.941 | 0.900 | 69 / 398 | 1,179 / 1,152 | 53 / 65 |

Correlations use pooled outer scores. Shared errors and unique positives use each model's own nested F1 decisions. All four models missed 1,107 of 1,865 positives together and flagged 1,011 of the same negatives. Only 66 positives were flagged by exactly one family. The probability average and the prior LightGBM shared 80 of their top 100. Among the 20 each ranked uniquely, the average found 11 positives and the comparator found 17. At 500 they shared 406 places, and the unique positives were 40 and 38 respectively. This explains why a slightly stronger broad ranking did little for the smaller inspection budget.

## Full-development selection and refits

These estimates describe the search on all three development folds. Selection uses the same OOF predictions shown here. Use the nested results above for estimating performance after tuning. The separate full-development selection chose LightGBM as the strongest single family, with an AP increase of 0.00499 over the fixed comparator. The average of the four families added only 0.000075 beyond tuned LightGBM on this comparison.

| Selection candidate | AP | ROC-AUC | P@100 | P@500 | F1 | Precision | Recall | FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Fixed 7.2A LightGBM | 0.29134 | 0.7322 | 75% | 52.8% | 0.3370 | 33.5% | 33.9% | 6.40% |
| HGB | 0.28533 | 0.7288 | 64% | 53.2% | 0.3306 | 33.3% | 32.9% | 6.28% |
| Tuned LightGBM | 0.29633 | 0.7373 | 74% | 53.0% | 0.3460 | 34.2% | 35.0% | 6.42% |
| Tuned XGBoost | 0.29407 | 0.7347 | 75% | 52.4% | 0.3425 | 32.1% | 36.7% | 7.41% |
| Tuned CatBoost | 0.29192 | 0.7368 | 71% | 53.8% | 0.3348 | 34.4% | 32.6% | 5.92% |
| Probability average | 0.29640 | 0.7374 | 70% | 53.8% | 0.3446 | 33.0% | 36.1% | 6.99% |
| Rank average | 0.29541 | 0.7375 | 70% | 53.0% | 0.3445 | 34.1% | 34.8% | 6.40% |

### Winning trials

Each cell gives the zero-based Optuna trial number, inner selection AP and positive weight. Inner AP is computed on the two non-test folds for each outer study. The complete parameter dictionaries and thresholds are in [best_configurations.json](../artifacts/ml-research/phase-7-2b-nested/best_configurations.json).

| Family | Fold 0 excluded | Fold 1 excluded | Fold 2 excluded | Full development |
|---|---|---|---|---|
| LightGBM | 66 / 0.27062 / 1.75 | 64 / 0.27874 / 1 | 94 / 0.26654 / 1 | 84 / 0.29633 / 1.25 |
| XGBoost | 64 / 0.27596 / 1 | 47 / 0.28630 / 1.25 | 52 / 0.26617 / 1.75 | 68 / 0.29407 / 1 |
| CatBoost | 23 / 0.27428 / 1.75 | 28 / 0.29010 / 1.25 | 21 / 0.26268 / 1.75 | 21 / 0.29192 / 1 |

- **LightGBM** used 713 trees, rate 0.02126, depth 8, 12 leaves, minimum 27 samples, L1 3.473, L2 2.327, row fraction 0.824 and feature fraction 0.834. The best unweighted trial had AP 0.29570, just 0.00063 lower. The search changed multiple parameters, so this difference does not isolate weighting.
- **XGBoost** used 726 trees, rate 0.01650, depth 5, minimum child weight 6.219, gamma 0.558, L1 1.114, L2 0.689, row fraction 0.913 and feature fraction 0.812.
- **CatBoost** used 418 Lossguide iterations, rate 0.02446, depth 6, 15 leaves, minimum leaf support 15, L2 8.544, random strength 0.210, Bernoulli row fraction 0.793 and feature fraction 0.814.

The three full-development studies tried 43, 25 and 14 unweighted settings respectively. None of the three families selected a weight above 1.75 in any study. The tuning gain on development did not translate into a consistent improvement on held-aside outer folds.

## Protocol

**Cohort.** Only the frozen Phase 7.1 inner-development roster was eligible. There are 21,445 consumers, 1,865 proxy positives (8.70%) and 21,382 detected history components. Fold sizes are 7,147 / 7,136 / 7,162 and positives are 604 / 609 / 652. The loader hashes the Phase 7.1 inner predictions and Phase 7.2A development predictions and configuration, checks roster equality, checks component and exact-history separation, and verifies the allowlisted feature extract. It scans keys and record boundaries in the shared profile cache, materializing only development records. It does not load the mixed split manifest, confirmation, historical holdouts, external datasets or raw readings. The original near-match search skipped six oversized buckets. Undetected links remain possible.

**Nested evaluation.** Each outer fold is held aside while the other two frozen folds exchange training and validation roles. Each trial maximizes pooled inner out-of-fold (OOF) average precision (AP). The selected parameters are refitted on both training folds before scoring the excluded fold. The fixed HGB reference uses 100 iterations, depth 4, learning rate 0.1, L2 of 1, no weighting and no early stopping. All models receive the same 27 per-consumer summaries, without a fitted global transform. No identifier, group, label or fold enters the features. There is no validation-based early stopping. Every family is evaluated separately. A further rule chooses the family with the highest inner AP in each outer training partition. The order HGB, LightGBM, XGBoost, CatBoost breaks ties.

**Selection estimates.** A fourth, independent study per family uses all three development folds to choose parameters for the saved research refit. Its OOF results reuse the selection data and are optimistic. These winners never enter outer-fold decisions. The [accepted benchmark](phase_7_2a_ml_benchmark.md) informed the feature view and warm starts. Even nested estimates are conditional on that prior exploration of these consumers. No result measures prospective detection or verified theft.

**Operating points.** Choose each F1 threshold on the corresponding inner OOF scores, taking the lowest maximizing distinct score. Compute pooled confusion metrics from the resulting outer decisions. The prior fixed LightGBM comparator uses the same Phase 7.2A OOF scores and fresh fold-specific cutoffs from its inner warm start. Threshold metrics therefore differ from the older report's pooled threshold grid. For inspection budgets rank all outer predictions together and break ties by ascending consumer ID. The separate fold budgets inspect 100 or 500 per fold. Macro AP averages the three fold APs equally. Ranking by pooled AP can penalize inconsistent score scales across folds. Paired 95% percentile intervals resample complete history components 300 times with seed 7202, keeping fits and cutoffs fixed. They omit refitting and selection uncertainty.

**Ensembles.** Each family contributes one quarter. The probability average uses raw positive-class outputs, which may be uncalibrated under weighting. For the rank average each model's reference distribution consists only of its inner OOF scores. A new score gets the fraction strictly below it plus half the tied fraction. Average those four percentiles. This supports ranking a consumer without fitting anything to other outer scores. No weights were learned.

### Staged search

| Parameter | Prespecified search |
|---|---|
| Shared | 120–900 rounds and 0.012–0.14 learning rate, both log scale. Row fraction 0.62–1, column fraction 0.60–1, L2 0.3–80 log scale. Positive multiplier 1, 1.25, 1.75, 2.5 or 4. |
| LightGBM | 100 trials per study. 5–40 leaves, 15–180 minimum samples, both log scale. Depth unrestricted or 3, 4, 5, 6, 8. L1 0–5 and row sampling every round. |
| XGBoost | 75 trials per study. Histogram trees, depth 2–7, minimum child weight 1–40 log scale, gamma 0–3 and L1 0–5. |
| CatBoost | Target 30 trials per study. Bernoulli sampling, depth 3–7, random strength 0.05–4 log scale. Symmetric or Lossguide growth, with 6–32 leaves and 10–120 minimum leaf support for Lossguide. |

Each search starts from two fixed unweighted candidates including the corresponding Phase 7.2A AP winner. The three outer searches use the same starting alternatives in the same order and import no past objective values. The all-development study starts with the previous winner. The Optuna TPE sampler uses eight startup trials including the starts. Its seed is 7202 plus 10,000 times the zero-based family index, plus 1,000 times the scope index (folds 0, 1, 2, then development), plus the number of completed trials in that study. Estimator seed is 42. One process trains serially using at most two training threads, with one for HGB.

### Compute and verification

The isolated run completed **820 successful trials** across 12 SQLite studies, with 1,845 trial validation fits, nine HGB validation fits and 16 selected refits (1,870 fits total). Training took 9,679.85 seconds on the cumulative optimization clock, including 1,725.96 seconds from a copied, interrupted checkpoint with 117 completed trials. An unfinished LightGBM fold 1 trial had no persisted parameters. Its failed SQLite row was retained and replaced, giving 100 completed trials there. Reproductions without that interruption can have different trial numbers after the failed row.

The host had six physical cores, 12 logical CPUs and 15.34 GiB of RAM. The lowest recorded available RAM was 2.25 GiB. Median full-development fit plus prediction time per validation fold was 2.18 seconds for LightGBM, 2.43 for XGBoost and 8.80 for CatBoost. Single recorded fit intervals of 1,489.88 seconds for LightGBM and 3,001.98 seconds for CatBoost were outliers. The optimization clock includes these delays. Their cause was not established. Evaluation ran separately after optimization and included an additional wall-clock gap of approximately an hour.

- The read-only SQLite integrity check passed. Replaying TPE with the completed objectives reproduced every suggestion in all 12 studies. Recomputing each trial's pooled and per-fold AP from its checkpoints reproduced the study histories and selected parameters.
- The evaluator checked hashes and reloaded all 16 bundles. Outer predictions reproduced within 1e−12. The four Phase 7.2A family references replayed with zero maximum absolute deviation on the development roster.
- A separate check inverted each outer fold's labels in memory during evaluation. The inner choices, thresholds, subgroup limits and corresponding outer predictions stayed identical. This tests the evaluation path. Training partition disjointness is checked separately.
- Early verification found one XGBoost selection probability at its threshold that changed decision after a float32 CSV export. Promoting the exported probabilities to float64 and saving explicit flags fixed it. The final export round-tripped exactly with pandas float_precision="round_trip". Independent recomputation reproduced all 40 metric sets, including inspection budgets, decision flags, confusion counts and subgroup reconciliations. No model was refitted for this fix.
- All 16 Phase 7.2B focused tests and 11 earlier Phase 7.1 and 7.2A tests passed. The Windows sandbox denied access to temporary test folders, so the Phase 7.2B suite used the approved isolated interpreter outside that sandbox.

## Reproduction and local outputs

The isolated Python 3.13.9 environment already contained Optuna 4.6.0 when the interrupted search was resumed. All pinned versions matched and pip's dependency check passed. The commands below use a fresh run ID for reproduction. Reuse that ID to resume with an unchanged protocol. The budget counts earlier recorded runtime on resume. The runner checks time, available memory (900 MiB minimum) and disk (512 MiB minimum) between fits, with a two-minute reserve for trials and one minute for refits. It saves each completed validation fold atomically.

```powershell
python -m venv --without-pip scratch/phase72b-repro
$python = './scratch/phase72b-repro/Scripts/python.exe'
python -m pip --python $python install -r requirements-research-7-2b.txt
python -m pip --python $python check
$env:OMP_NUM_THREADS = '2'
$env:MKL_NUM_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '2'
$env:NUMEXPR_NUM_THREADS = '2'
$run = 'phase-7-2b-reproduction'
& $python -B -m src.detection.research_phase_7_2b --run-id $run --seconds 14200
& $python -B -m src.detection.research_phase_7_2b_evaluation --run-id $run
& $python -B -m unittest tests.test_research_phase_7_1 tests.test_research_phase_7_2a tests.test_research_phase_7_2b -v
```

Use the frozen local inputs and [pinned research dependencies](../requirements-research-7-2b.txt). The [search](../src/detection/research_phase_7_2b.py), [checkpoint audit](../src/detection/research_phase_7_2b_audit.py), [evaluation](../src/detection/research_phase_7_2b_evaluation.py) and [focused tests](../tests/test_research_phase_7_2b.py) are independent of production scoring.

The [private run directory](../artifacts/ml-research/phase-7-2b-nested/) contains the original protocol, resource counter, [SQLite studies](../artifacts/ml-research/phase-7-2b-nested/studies.sqlite3), [trial summary](../artifacts/ml-research/phase-7-2b-nested/study_summary.csv), [winning configurations and cutoffs](../artifacts/ml-research/phase-7-2b-nested/best_configurations.json), [comparison](../artifacts/ml-research/phase-7-2b-nested/comparison.csv), [subgroups](../artifacts/ml-research/phase-7-2b-nested/subgroups.csv) and [full results](../artifacts/ml-research/phase-7-2b-nested/results.json). Each tuned family and scope has a history.json with proposals, model parameters, fold AP, pooled objective and timings. The corresponding trial files preserve validation scores. Each scope stores a model bundle, inner and outer score arrays, indices and a completion record. Keep predictions.csv, model files and all row-level checkpoints private. The earlier interrupted phase-7-2b-optuna directory remains intact.
