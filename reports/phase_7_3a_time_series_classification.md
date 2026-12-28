# GridGuard AI | Phase 7.3A time-series classification

**Decision as of December 20, 2026.** Retain the Phase 7.2A LightGBM as the research comparator. The strongest result came from longer histories. On 12,659 matched consumers, MiniROCKET values and masks plus the original 27 summaries in the fixed LightGBM reached **0.51911 average precision (AP)** at 1,035 days, compared with **0.39191** at 730 days, **0.32108** at 365 days and **0.27358** for the comparator. At 500 inspections the longest hybrid found 326 proxy positives, compared with 203 for the comparator. These results justify a controlled masked CNN study, subject to approval.

On the broader one-year cohort, hybrid AP increased from 0.29221 to 0.35783, but a model using only the temporal mask and summaries reached 0.35713. At the same learned cutoffs a simulated 90-day loss of readings increased full-hybrid false positives from 1,649 to 10,341. The improvement on unchanged histories is substantial and sensitive to data collection. Keep production scoring unchanged.

The original development comparator scored AP 0.29134 on 21,445 consumers. Re-evaluating its archived scores on the 21,164 retained consumers gives 0.29235 and on the 12,659 matched consumers gives 0.28529. The comparisons below refit its exact configuration on the same training rows as each challenger. This separates population changes from changes in training data and temporal inputs.

## One-year results on identical consumers

These are nested out-of-fold (OOF) predictions for 21,164 consumers, including 1,855 proxy positives. P@K is the fraction of proxy positives among K inspections. “27” denotes the original statistical summaries. “Joint” denotes the absolute-scale consumption and observation-mask transforms. “Mask + 27” includes consumption summaries. Only the mask-only ridge has no consumption information at all.

| Model and inputs | AP | ROC-AUC | F1 | Precision | Recall | P@50 | P@100 | P@500 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Phase 7.2A LightGBM, 27 | 0.29221 | 0.7321 | 0.3297 | 32.8% | 33.1% | 78% | 77% | 52.0% |
| Ridge, 27 | 0.23206 | 0.6948 | 0.2750 | 22.1% | 36.3% | 68% | 59% | 44.0% |
| Ridge, mask | 0.19072 | 0.6380 | 0.2529 | 23.5% | 27.4% | 56% | 50% | 38.8% |
| Ridge, absolute values | 0.27611 | 0.7392 | 0.3175 | 29.9% | 33.9% | 70% | 64% | 48.8% |
| Ridge, normalized values | 0.20090 | 0.6804 | 0.2577 | 23.8% | 28.0% | 46% | 46% | 37.2% |
| Ridge, normalized values + mask | 0.25062 | 0.7078 | 0.2974 | 27.1% | 32.9% | 70% | 62% | 47.8% |
| Ridge, joint | 0.30784 | 0.7547 | 0.3536 | 32.5% | 38.7% | 72% | 68% | 53.0% |
| Ridge, mask + 27 | 0.26404 | 0.7127 | 0.3053 | 28.8% | 32.5% | 62% | 62% | 51.6% |
| Ridge, normalized values + mask + 27 | 0.29644 | 0.7361 | 0.3348 | 33.4% | 33.6% | 78% | 68% | 54.6% |
| Ridge, joint + 27 | 0.30923 | 0.7525 | 0.3484 | 33.9% | 35.8% | 70% | 67% | 53.6% |
| LightGBM, shuffled joint + 27 | 0.32143 | 0.7424 | 0.3445 | 29.2% | 42.0% | 94% | 81% | 58.0% |
| LightGBM, mask + 27 | 0.35713 | **0.7681** | **0.3739** | **36.0%** | 38.9% | **96%** | 86% | 62.4% |
| LightGBM, joint + 27 | **0.35783** | 0.7649 | 0.3542 | 31.4% | 40.6% | 92% | **89%** | **65.0%** |

**Consumption order matters in the ridge comparison.** Across seeds 731, 732 and 733, shuffled joint AP was 0.27843 / 0.27903 / 0.28239 and P@500 was 49.6% / 50.6% / 49.4%. Keeping the original summaries raised shuffled AP to 0.28180 / 0.28215 / 0.28488 and P@500 to 50.6% / 51.0% / 51.0%. The ordered joint ridge beat every corresponding shuffle on every fold, including with summaries. Discarding absolute load reduced joint AP by 0.05722. The 27 summaries restore much of that loss.

**The full hybrid and mask hybrid answer different questions.** Shuffling values while retaining the same feature count reduced the full tree's AP by 0.03640. Removing the consumption transform altogether reduced it by only 0.00070. The shuffled columns can compete with useful inputs for tree splits. The order control alone would overstate the evidence for a benefit from adding a consumption channel to the mask hybrid.

### What does the observation calendar contribute?

After seeing the strong mask + 27 result I ran two additional nested controls, leaving the original 27 summaries intact. An independent nonzero circular shift per consumer (seed 734) preserves the mask's circular run structure while changing its calendar alignment and the linear boundary. A random permutation (seed 735) preserves the number of observations and disrupts their spacing. Both transform the masks in fitting and evaluation. These exploratory comparisons use a single realization per control.

| Mask | Mask-only ridge AP | Mask + 27 tree AP | Change from original tree [paired 95% interval] | Tree P@500 |
|---|---:|---:|---:|---:|
| Original | 0.19072 | 0.35713 | Reference | 62.4% |
| Rotated | 0.16600 | 0.31215 | −0.04498 [−0.05726, −0.03272] | 56.8% |
| Permuted | 0.11764 | 0.25994 | −0.09719 [−0.11181, −0.08308] | 47.2% |

Calendar alignment and within-mask structure both appear useful. Perturbing the mask can also make it inconsistent with the retained summaries. The differences do not identify a cause or a calendar-independent effect of load.

For 16,904 held-out rows an exact mask was present in the corresponding training folds. In that slice (1,196 positives), full hybrid AP was 0.27214 versus 0.21018 for the comparator. Among the other 4,260 rows (659 positives), AP was 0.52923 versus 0.45296. Compare methods **within** these slices because prevalence differs substantially. A sensitivity bootstrap linking the audit groups through shared exact calendars gave a full-hybrid AP gain interval of +0.04663 to +0.10335 and a joint ridge gain interval of −0.00474 to +0.02915. Only the tree result remained clearly separated from the comparator under that clustering.

[Calendar controls](../src/detection/research_phase_7_3a_calendar.py) · [Support slices](../artifacts/ml-research/phase-7-3a-sequences/calendar_controls/comparison.csv) · [Sensitivity intervals](../artifacts/ml-research/phase-7-3a-sequences/calendar_controls/intervals.csv)

### Fold stability and cost at fixed recall

With the same 1,855 positives, the three recall targets require 371, 650 and 928 true positives. The entries in the final column are false positives at these targets.

| Method | AP fold 0 | AP fold 1 | AP fold 2 | FP at 20% / 35% / 50% |
|---|---:|---:|---:|---:|
| Fixed 7.2A | 0.29041 | 0.27791 | 0.31581 | 421 / 1,404 / 3,451 |
| Ridge, mask | 0.19194 | 0.19406 | 0.18255 | 901 / 2,800 / 5,875 |
| Ridge, absolute values | 0.27154 | 0.26058 | 0.30688 | 535 / 1,537 / 3,145 |
| Ridge, normalized values + mask | 0.24606 | 0.25105 | 0.25982 | 874 / 1,856 / 3,798 |
| Ridge, joint | 0.30337 | 0.30547 | 0.32906 | 414 / 1,207 / 2,773 |
| Ridge, joint + 27 | 0.30435 | 0.29241 | 0.33214 | 380 / 1,210 / 2,817 |
| LightGBM, shuffled joint + 27 | 0.31395 | 0.30997 | 0.34371 | 374 / 1,297 / 3,022 |
| LightGBM, mask + 27 | 0.34904 | 0.34883 | 0.37772 | 252 / 1,008 / 2,521 |
| LightGBM, joint + 27 | 0.33686 | 0.34907 | 0.39249 | 234 / 1,059 / 2,674 |

The full hybrid's AP change relative to the mask hybrid was −0.01218, +0.00024 and +0.01477 by fold, within rounding. The two agreed on a large advantage over the comparator. Their ranking relative to each other depends on the fold, the metric and the inspection budget.

| Paired contrast | AP change | 95% interval | P@500 change and 95% interval, percentage points |
|---|---:|---:|---:|
| Joint ridge − fixed 7.2A | +0.01563 | +0.00039 to +0.02939 | +1.0 [−3.0, +5.2] |
| Mask + 27 tree − fixed 7.2A | +0.06493 | +0.05202 to +0.07867 | +10.4 [+6.7, +15.4] |
| Joint + 27 tree − fixed 7.2A | +0.06562 | +0.05156 to +0.08036 | +13.0 [+8.8, +17.4] |
| Joint + 27 tree − shuffled counterpart | +0.03640 | +0.02613 to +0.04690 | +7.0 [+3.3, +10.3] |
| Joint + 27 tree − mask + 27 tree | +0.00070 | −0.01061 to +0.01184 | +2.6 [−1.6, +6.1] |

### Shared misses and false alarms

[Phase 7.2B](phase_7_2b_optimization.md) defined 1,107 shared misses using the nested HGB, LightGBM, XGBoost and CatBoost F1 flags. Of those, 1,097 remain in the paired cohort. The fixed 7.2A refit is a separate comparator and can recover some of these cases itself. A recovered positive here means a proxy-positive consumer flagged by the new decision.

| Decision | Prior misses flagged, nested F1 | FP at nested F1 | Prior misses in top 500 | Prior misses in top 1,870 | Prior misses at 35% recall |
|---|---:|---:|---:|---:|---:|
| Fixed 7.2A | 13 | 1,256 | 0 | 14 | 21 |
| Joint ridge | 148 | 1,488 | 15 | 125 | 124 |
| Joint + 27 ridge | 122 | 1,293 | 12 | 117 | 117 |
| Mask + 27 tree | 117 | 1,281 | 23 | 95 | 81 |
| Joint + 27 tree | 153 | 1,649 | 14 | 118 | 101 |
| Shuffled joint + 27 tree | 159 | 1,893 | 12 | 93 | 99 |

The full and mask hybrids recovered 67 of the same prior misses at their own cutoffs. The full hybrid recovered 86 others and the mask hybrid 50 others. At their learned decisions the full hybrid gained 233 positives and lost 93 relative to matched LightGBM, at a cost of 393 additional false positives. At the comparator's fixed 1,870 inspections it gained 182 and lost 123, a net gain of 59. More recoveries at a looser threshold can be misleading.

At matched 35% recall, the full hybrid saved 345 false positives (95% interval about 175 to 534) and the mask hybrid saved 396 (247 to 544). High-load FPR was 44.77% / 34.19% / 30.92% and long-gap FPR was 10.09% / 8.09% / 7.22% for the comparator, full hybrid and mask hybrid respectively. High load uses the outer training 90th percentile of mean consumption. Long gaps span at least 30 days. At learned F1 cutoffs the corresponding high-load rates were 40.93% / 44.77% / 37.41% and long-gap rates were 9.09% / 12.29% / 9.08%. The fixed-recall improvement does not guarantee a lower false-alarm rate at the learned cutoff.

For separate accounting, the 281 newly linked development consumers were scored once by the model for their original held-out fold after every linked component had been removed from fitting. None of the 19 one-year arms flagged any of the 10 excluded shared misses. These diagnostic predictions do not enter the paired metrics. Across the original 1,107 misses the full hybrid flagged 153 (13.8%) and the mask hybrid 117 (10.6%). On the retained 206 all-observed-zero histories both hybrids missed all seven positives and flagged six negatives. [Private diagnostic](../artifacts/ml-research/phase-7-3a-sequences/miss_accounting.csv)

The [Phase 7.2B research target](phase_7_2b_sequence_feasibility.md) called for at least 0.01 AP improvement, positive changes on two or more folds, no loss at 500 and no higher high-load or long-gap FPR at matched recall. The one-year full hybrid cleared these checks at 35% recall. Its extra value over mask + 27 remains unresolved. P@100 improved by 12 points [4, 23] and F1 by 0.02449 [0.00979, 0.03975] versus the matched comparator.

## History length on the same 12,659 consumers

All rows below use the 936 positives with enough coverage in every block. Each model was retrained on the corresponding restricted training folds. The fixed 7.2A and hybrid trees always receive the original final-year summaries. Only the temporal transform sees earlier days. The reference deliberately stays fixed, so the experiment does not compare against newly engineered multi-year statistical summaries.

| Inputs and classifier | AP | ROC-AUC | F1 | Precision | Recall | P@50 | P@100 | P@500 | FP at 20% / 35% / 50% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fixed 7.2A | 0.27358 | 0.7331 | 0.3170 | 28.5% | 35.7% | 72% | 66% | 40.6% | 263 / 812 / 1,807 |
| 365 joint ridge | 0.28499 | 0.7542 | 0.3287 | 33.2% | 32.6% | 72% | 66% | 41.4% | 254 / 718 / 1,583 |
| 365 in a padded 1,035-day window, joint ridge | 0.28656 | 0.7560 | 0.3306 | 31.6% | 34.6% | 66% | 65% | 42.4% | 243 / 672 / 1,641 |
| 730 joint ridge | 0.33813 | 0.7915 | 0.3919 | 40.1% | 38.4% | 70% | 63% | 51.8% | 154 / 412 / 1,096 |
| 1,035 joint ridge | 0.40616 | 0.8458 | 0.4515 | 44.3% | 46.0% | 66% | 67% | 55.6% | 105 / 291 / 676 |
| 1,035 joint + 27 ridge | 0.41402 | 0.8443 | 0.4443 | 46.4% | 42.6% | 70% | 70% | 57.8% | 102 / 282 / 662 |
| 365 joint + 27 tree | 0.32108 | 0.7601 | 0.3476 | 29.4% | 42.5% | 88% | 73% | 46.2% | 173 / 640 / 1,511 |
| 730 joint + 27 tree | 0.39191 | 0.8022 | 0.3982 | 34.8% | 46.6% | 84% | 83% | 56.4% | 97 / 327 / 1,078 |
| 1,035 joint + 27 tree | **0.51911** | **0.8704** | **0.5156** | **48.9%** | **54.6%** | **90%** | **90%** | **65.2%** | **43 / 176 / 392** |

| Input length | Values ridge AP | Mask ridge AP | Shuffled joint ridge AP | Joint + 27 ridge AP | Full tree AP by fold | Tree AP change over preceding tree [95% interval] |
|---|---:|---:|---:|---:|---|---|
| 365 | 0.24802 | 0.16907 | 0.27182 | 0.28649 | 0.30127 / 0.31643 / 0.35475 | Baseline window |
| 730 | 0.30127 | 0.19510 | 0.27418 | 0.34352 | 0.37244 / 0.36384 / 0.44794 | +0.07082 [+0.04624, +0.09425] |
| 1,035 | 0.34944 | 0.26643 | 0.31858 | 0.41402 | 0.50451 / 0.50032 / 0.55534 | +0.12721 [+0.10326, +0.15031] |

The longest joint ridge beat its padded control by 0.11960 AP [0.09386, 0.14431] and its shuffled control by 0.08758 [0.06341, 0.10961]. Earlier observations contribute beyond the effect of a larger transform window. Their predictive content includes collection history. The 1,035-day mask-only ridge nearly reached the fixed tree's AP.

Against the matched 365-day hybrid, the 1,035-day hybrid gained **0.19803 AP** [0.16661, 0.22694] and 95 positives at 500 inspections. Against the matched fixed comparator, it gained **0.24554 AP** [0.21359, 0.27696] and 123 positives at 500 inspections, a P@500 change of 24.6 points [20.0, 29.5]. It saved 636 false positives at matched 35% recall [490, 828]. High-load and long-gap FPR at this recall fell from 39.57% and 12.08% to 8.08% and 2.23%.

**Previously missed positives.** Only 580 of the original 1,107 shared misses belong to the matched cohort. The comparator and 365-, 730- and 1,035-day hybrids recovered 35, 100, 140 and 218 respectively at nested cutoffs, including 7, 27, 61 and 107 in their respective top 500. The longest hybrid recovered 200 prior misses beyond the comparator's own recoveries at learned cutoffs. Overall it gained 240 positives and lost 63, with 302 fewer false alarms. Its 218 recoveries cannot be added to the primary count or extrapolated to people with insufficient history.

**Nested selection.** As a secondary policy I used pooled inner AP to choose among the reference, values ridge, joint ridge, joint + 27 ridge and joint + 27 tree at the eligible lengths. The primary choice also included normalized joint ridge and the mask + 27 tree. This policy was added after seeing the first inner comparison. It selected the full hybrid for fold 0 and the mask hybrid for folds 1 and 2 on the broad cohort (AP 0.35384, P@500 61.8%). The common-cohort procedure selected the 1,035-day hybrid in all three folds, with inner AP 0.44825 / 0.46924 / 0.44756. Later calendar diagnostics did not enter this selection. [Fold decisions](../artifacts/ml-research/phase-7-3a-sequences/nested_selection.csv)

### Does ordered consumption add to the reporting calendar?

I added matched LightGBM controls after seeing how competitive the one-year mask + 27 tree was. They use the same consumers, training splits, fixed settings and 27 summaries as the corresponding full hybrid. Each shuffle preserves the mask and permutes observed values with seed 731. These exploratory controls isolate the added value of temporal consumption on top of existing summaries and temporal mask features.

| Days | Full AP | Mask + 27 AP | Shuffled joint + 27 AP | Full minus mask AP [95% interval] | Full minus shuffled AP [95% interval] |
|---|---:|---:|---:|---:|---:|
| 365 | 0.32108 | 0.34401 | 0.29201 | −0.02293 [−0.04066, −0.00682] | +0.02908 [+0.01227, +0.04449] |
| 730 | 0.39191 | 0.39185 | 0.36915 | +0.00005 [−0.02336, +0.02420] | +0.02275 [+0.00037, +0.04449] |
| 1,035 | 0.51911 | 0.47860 | 0.45552 | +0.04051 [+0.01424, +0.06997] | +0.06360 [+0.04084, +0.08702] |

Only the longest window gave a clear AP advantage over **both** alternatives. It beat the mask + 27 tree on all three folds, whose mask-control APs were 0.44814 / 0.47626 / 0.52066. At 1,035 days the full tree found 326 positives in the top 500, the mask tree 313, and the shuffle control 306. The mask tree still found two more positives in the top 50 and recovered 197 of the 580 shared misses at its own thresholds. Mask information remains important even at the longest horizon. Deltas throughout the report are calculated before rounding.

Exact calendar overlap is another source of dependence. The primary 365-day calendar sensitivity combined 4,725 masks into 4,720 unions with the audited history links. The largest contained 6,501 consumers. On the matched 1,035-day window there were 8,804 calendars, 8,801 unions and a largest union of 708. Resampling those long-window unions gave a 95% interval of +0.01441 to +0.06593 for adding consumption to the mask hybrid and +0.03835 to +0.08852 versus the shuffled hybrid. These checks address shared exact masks only. They cannot rule out collection or label artifacts.

[Matched controls](../artifacts/ml-research/phase-7-3a-sequences/calendar_controls/matched_comparison.csv) · [Paired control intervals](../artifacts/ml-research/phase-7-3a-sequences/calendar_controls/matched_intervals.csv) · [Long calendar sensitivity](../artifacts/ml-research/phase-7-3a-sequences/review/calendar_intervals.csv)

## Artificial contiguous gaps

Each outer test consumer received an independently positioned contiguous deletion, using seed 7308 and the same underlying start fraction across arms and lengths. Longer blocks contain the shorter deletion. Already-missing days remain missing, so the 7-, 30- and 90-day blocks erased an average of 6.44, 27.86 and 86.03 readings. The runner retained every row, including 2, 19 and 197 cases respectively falling below half coverage. All 27 summaries were recomputed after reproducing the original summaries. No model, threshold, bias or population scaling was updated. This is a single paired stress scenario per length.

| Deleted days | Fixed AP | Values ridge AP | Joint ridge AP | Mask + 27 tree AP | Joint + 27 tree AP | Full tree P@500 | Full tree FP at nested cutoff | Full tree FP at 35% recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| None | 0.29221 | 0.27611 | 0.30784 | 0.35713 | 0.35783 | 65.0% | 1,649 | 1,059 |
| 7 | 0.22872 | 0.27166 | 0.26146 | 0.19025 | 0.24644 | 43.0% | 4,244 | 1,939 |
| 30 | 0.24392 | 0.25965 | 0.20357 | 0.19167 | 0.22632 | 40.0% | 5,634 | 2,114 |
| 90 | 0.23849 | 0.23661 | 0.11912 | 0.16781 | 0.19732 | 35.4% | 10,341 | 2,578 |

The one-year hybrid's paired AP difference versus the equally damaged comparator was +0.01771 [0.00182, 0.03307] after seven days, −0.01760 [−0.03273, −0.00331] after 30, and −0.04118 [−0.05630, −0.02684] after 90. The 90-day deletion raised its alert count from 2,403 to 11,751. Precision fell from 31.4% to 12.0% while recall rose to 76.0%. Values-only ridge was less affected. The sensitivity of both mask-based models supports a direct test of reliance on reporting patterns. [Perturbation code](../src/detection/research_phase_7_3a_gaps.py) · [Observation counts](../artifacts/ml-research/phase-7-3a-sequences/gap_support.csv)

### Are longer histories robust?

I repeated the 90-day stress on the 12,659 matched consumers. The recent block is identical for all window lengths and comes from the latest year. The older block falls within the earliest 670 days, leaving the statistical summaries unchanged. They removed 87.98 and 85.76 observed readings on average. The older-block test applies only to the longest model.

| Matched model | Unchanged AP | Recent gap AP | P@500 after recent gap | FP at 35% recall after recent gap | FP at learned cutoff after recent gap |
|---|---:|---:|---:|---:|---:|
| Fixed 7.2A | 0.27358 | 0.20052 | 32.4% | 1,338 | 2,515 |
| 365 joint + 27 tree | 0.32108 | 0.16564 | 27.4% | 1,545 | 4,802 |
| 730 joint + 27 tree | 0.39191 | 0.26307 | 43.0% | 710 | 3,109 |
| 1,035 joint + 27 tree | 0.51911 | 0.33471 | 48.2% | 489 | 3,423 |
| 1,035 mask + 27 tree | 0.47860 | 0.20950 | 31.2% | 1,157 | 5,484 |

The 1,035-day hybrid retained the best ranking, but its AP fell by 0.18441 [0.15946, 0.21034] with the recent gap. Its 535 clean false positives rose to 3,423 at the learned cutoffs. With the older gap it reached AP 0.33084, a loss of 0.18828 [0.15968, 0.21198], P@500 of 49.2% and 2,157 false positives. Historical context carries useful signal and the model is sensitive to disruptions throughout it. These scenarios do not estimate the incidence or effect of real outages.

[Matched stress procedure](../src/detection/research_phase_7_3a_history_gaps.py) · [Scores and metrics](../artifacts/ml-research/phase-7-3a-sequences/history_gaps/comparison.csv) · [Paired changes](../artifacts/ml-research/phase-7-3a-sequences/review/paired_gap_changes.csv)

## Cohorts and leakage controls

The [input runner](../src/detection/research_phase_7_3a_data.py) reuses the hash-pinned Phase 7.1 development roster, the Phase 7.2A reference and the 27 original profile columns. It checks the first field of each raw record against the roster before copying a row. It discards the raw label field during parsing. All 21,445 trailing histories matched their original float64 fingerprints, valid-day counts and measured-zero counts. There are 911,027 observed zeros and 645,801 missing slots in these final years. September 18, 2016 is missing for everyone. All windows end on October 31, 2016. Confirmation, both historical holdouts, their previously quarantined links, and external data stayed excluded.

**Additional quarantine.** Phase 7.1 skipped oversized candidate buckets. This pass compressed exact duplicate histories, indexed four interleaved disjoint blocks without a size cap, and verified candidates by counting unequal slots, with missing a separate state. Any pair differing at up to three positions must share a block. Across the original 365-day development histories there were 21,399 distinct series, 21 repeated groups and no cross-fold exact groups. Of 3,695 distinct near pairs, 2,462 crossed folds and implicated 238 consumers. The count refers to distinct series pairs, so one consumer can participate in many pairs.

| Input before further quarantine | Unique histories | Cross-fold exact groups | Cross-fold near pairs | Rows implicated |
|---|---:|---:|---:|---:|
| 365 raw or signed log | 21,399 | 0 | 2,462 | 238 |
| 365 shape | 21,399 | 0 | 2,458 | 234 |
| 365 shuffled values, seeds 731 / 732 / 733 | 21,401 each | 0 | 2,563 / 2,559 / 2,555 | 233 / 236 / 233 |
| 730 raw or signed log | 14,549 | 0 | 75 | 47 |
| 1,035 raw or signed log | 12,817 | 0 | 4 | 7 |
| 365 observation mask | 4,754 | 632 | 30,973 | 19,411 |
| 730 observation mask | 6,423 | 649 | 22,680 | 11,118 |
| 1,035 observation mask | 8,914 | 496 | 14,055 | 6,811 |

All value-history links, including the long-window shuffle controls, were merged transitively with the original components. A union touching multiple folds was removed in full from all fits and paired comparisons. No consumer moved folds. This removed 281 consumers in 225 original components, including 10 positives. Of the 281, 130 had only observed zeros. The retained primary cohort has 21,154 resampling groups. The audit covers position-wise agreement on development inputs. Shifted histories, untested scale changes and previously undetected links to excluded datasets remain possible.

Mask agreement is reported separately. Many different consumers have the same reporting calendar. Using mask similarity alone to identify a consumer would conflate unrelated loads. Mask-only performance therefore includes repeated calendar patterns and cannot establish behavior. [Complete history checks](../artifacts/ml-research/phase-7-3a-sequences/audit.json) · [Exact pooled-feature collisions by split](../artifacts/ml-research/phase-7-3a-sequences/feature_collisions.csv)

### Coverage and cohort change

The original coverage threshold is 50%. For a longer window I required that fraction separately in the final 365 days, the preceding 365, and, when applicable, the earliest 305. That means at least 183, 183 and 153 observed slots respectively. This prevents near-empty early histories from passing on the strength of later observations. The whole-window column is the less restrictive count before the additional quarantine.

| Days | First date | Median observed in added block | Empty added block | Whole window ≥50% | Each block ≥50% | After quarantine | Positives |
|---|---|---:|---:|---:|---:|---:|---:|
| 365 | 2015-11-02 | 356 | 0 | 21,445 | 21,445 | 21,164 | 1,855 |
| 730 | 2014-11-02 | 357 | 5,660 | 15,483 | 14,564 | 14,369 | 1,074 |
| 1,035 | 2014-01-01 | 281 | 4,813 | 15,846 | 12,818 | 12,659 | 936 |

The primary folds contain 7,057 / 7,054 / 7,053 rows and 603 / 608 / 644 positives. The intersection used for **every** history-length fit and comparison contains 4,274 / 4,195 / 4,190 rows and 310 / 303 / 323 positives. The 8,505 additional consumers left out of this intersection include 919 positives (10.81%), compared with 7.39% prevalence in the intersection. Changes between these populations cannot be attributed to longer histories. The padding control has a 1,035-day calendar with the oldest 670 slots set missing, retaining exactly the final year.

## Methods and interpretation

- **Daily input.** The absolute-scale arm preserves level using signed log1p. The normalized arm first expresses each reading as a ratio to that history's mean absolute observed load, using 1 for an empty or all-zero input. This is a deterministic within-input operation recomputed when the input changes. No distribution is estimated across validation or test rows. For both arms a training-only observed mean and standard deviation center and scale the signal. Missing becomes zero after scaling. A measured zero retains its transformed value. The mask is one for observed and zero for missing. The values-only arm can still encode gaps indirectly through the placeholder.
- **Temporal transform.** The [Numba implementation](../src/detection/research_phase_7_3a_rocket.py) follows [Dempster, Schmidt and Webb, Appendix B](https://arxiv.org/pdf/2012.08791). Each channel uses all 84 length-nine kernels with three +2 taps and six −1 taps, logarithmically spaced dilations, alternating padded and valid support, training-series quantile biases and proportions strictly above each bias. Each channel produces 1,008 features. The joint representation concatenates two univariate transforms. A hybrid appends the same final-year 27 summaries even for longer sequences. Stored uint16 counts divide by the exact kernel support and round-trip to the float32 features.
- **Controls.** Independent, reproducible permutations by consumer shuffle observed values, including measured zeros, while preserving missing dates. The original summaries remain intact. Three one-year ridge controls use seeds 731, 732 and 733. The hybrid tree and matched-history controls use seed 731. Their differences measure sensitivity to within-history order conditional on the fixed reporting calendar and any retained summaries.
- **Fitting.** The ridge classifier minimizes mean squared error on 0/1 targets plus λ times squared coefficient norm. It uses training-standardized features and an unpenalized intercept. Scores need not be probabilities. The six λ values are 0.001, 0.01, 0.1, 1, 10 and 100. The tree comparator and hybrids use the unweighted Phase 7.2A winner unchanged, including 800 trees, 15 leaves, learning rate 0.025, minimum 60 child samples, L1 of 1, L2 of 10, row and column fractions of 0.75 and seed 42. No boosting search ran.
- **Nesting.** For each held-out fold the other two alternate as training and validation. Each single-fold transform and fitted classifier can serve both directions in different outer studies, using only its corresponding validation scores. For each ridge arm pooled inner AP selects λ with grid order breaking ties. Every arm selects its lowest F1-maximizing distinct inner score. Each refit learns all transformations on the two training folds and scores its held-out fold once for clean evaluation. All comparisons use fixed representations, with no winner selected on outer labels for a performance claim.
- **Metrics.** AP is average precision. Pooled rankings sort by descending score then ascending consumer ID. Matched-recall FP counts use the shortest ranked prefix reaching the target number of known positives. They describe retrospective inspection cost. F1, precision and recall use the inner-selected decision in each fold. Five hundred paired percentile bootstrap draws resample retained history components with replacement and keep scores and decisions fixed. Intervals omit refitting, tuning, model comparison and repeated development exposure. Three folds provide limited evidence about stability. Proxy flags supply no verified event date, theft finding or prospective validation.

## Recommended next experiment, pending approval

**Prioritize a 1,035-day masked multiscale 1D CNN, with a 365-day coverage check.** The longest window produced the clearest extra signal from ordered consumption. Its gap response makes robustness at fixed cutoffs a central evaluation criterion. This phase trained no neural network.

1. **Keep two cohorts separate.** Use the identical long-history intersection for the primary architecture test. Repeat the one-year arm on all 21,164 retained consumers to measure what remains usable for consumers with shorter histories. Retain the Phase 7.2A comparator, the corresponding MiniROCKET hybrid and the mask + 27 tree.
2. **Separate consumption from collection patterns.** Use training-scaled signed log values and an observed-zero indicator. Apply a support mask inside parallel 3-, 7- and 28-day convolution branches. Rescale supported responses by nominal width divided by valid tap count. Set unsupported locations to zero and propagate their invalid status. Use a small residual stack with dilation and masked pooling by time block to retain changes across years. Compare consumption alone with an explicit mask branch and with late fusion of the 27 summaries. Include a mask-only branch, shuffled values, and a parameter-matched single-scale control.
3. **Train for gaps.** Compare clean training with contiguous training-only block deletion at several lengths. Update support, zero indicators and any summaries consistently. Use fresh test perturbation seeds, evaluate early and recent gaps separately, and keep clean thresholds frozen. The measured 1,035-day reference has AP 0.51911 clean and 0.33471 under the recent 90-day gap. Its false positives grow from 535 to 3,423. Seek comparable clean ranking with substantially smaller losses and fewer false alarms.
4. **Keep selection nested.** Choose the training epoch, regularization and cutoff inside each training pool. Report per-fold and per-seed results, component and calendar sensitivity intervals, P@100/500, prior-miss recovery, and high-load and long-gap FPR at matched recall. Keep confirmation and external data closed. Any operational decision would require independent, time-stamped outcomes and evidence that the association survives changes in the collection process.

## Runtime and validation

On the first training fold used for preflight (7,054 consumers from fold 1), two threads took 16.34 seconds to warm up the compiler. Fitting the value and mask transforms took 0.27 and 0.20 seconds, and transformation took 4.41 and 4.38 seconds. Each result occupied 27.1 MiB. Peak process working set was 412.3 MiB. At primary cohort size the two float32 outputs together require 162.8 MiB before working copies.

The full run capped parallelism at four threads on a 6-core, 12-logical-processor machine with 15.3 GiB RAM. Each batch held up to 512 histories. The main experiment used 102 channel checkpoints and 276 training-split and arm combinations. The 138 outer bundles replayed to zero maximum absolute score error. The highest recorded main fitting working set was 1,367 MiB. Timings include long host delays. A Windows file lock on the runtime log interrupted the third single-fold pass. Restarting verified and reused 56 completed arm checkpoints. A few seconds between log writes are outside the counter.

The [evaluation runner](../src/detection/research_phase_7_3a_evaluation.py) checked training and validation indices, replayed inner AP decisions and cutoffs, and recomputed held-out transforms on samples from every saved channel. No value-transform vector exactly matched one from a different fold on any checked split. Repeated mask vectors were common. The [independent score audit](../src/detection/research_phase_7_3a_verify.py) recomputed 72 pooled and 216 fold metric sets from exported scores. [Paired metric code](../src/detection/research_phase_7_3a_metrics.py) · [Focused tests](../tests/test_research_phase_7_3a.py)

The [supplemental score audit](../src/detection/research_phase_7_3a_review.py) verified the exported table hashes and recomputed another 146 control, slice and stress metric sets. The calendar controls added 30 outer bundles for **168 saved outer research models** in total. The run directory occupies about 3.85 GiB. The cumulative counter recorded 7,751 seconds (2 h 9 min 11 s), including long pauses and excluding the separate audit, preflight and final supplemental review. Minimum sampled free RAM was 2.55 GiB. All 19 new and 27 earlier focused Phase 7 tests passed across the test runs. The dependency check found no conflicts.

## Reproduction and local outputs

The completed run is [phase-7-3a-sequences](../artifacts/ml-research/phase-7-3a-sequences/). All consumer identifiers, readings, fitted models, checkpoints and scores stay in the ignored private research area. The [dependency file](../requirements-research-7-3a.txt) extends the isolated Python 3.13 Phase 7.2B environment with Numba 0.63.1 and llvmlite 0.46.0. No production dependencies changed. Use the same local SGCC source and the matching Phase 6.1, 7.1, 7.2A and 7.2B artifacts. The pinned inputs and source hashes intentionally reject mismatched runs.

From the repository root, use a fresh research environment and run ID. The actual run added only the two packages to `scratch/phase72-env`.

```powershell
python -m venv --without-pip scratch/phase73-repro
$py = './scratch/phase73-repro/Scripts/python.exe'
python -m pip --python $py install --index-url https://pypi.org/simple -r requirements-research-7-3a.txt
python -m pip --python $py check
$env:OMP_NUM_THREADS='4'
$env:OPENBLAS_NUM_THREADS='4'
$env:MKL_NUM_THREADS='4'
$env:NUMBA_NUM_THREADS='4'
$env:NUMEXPR_NUM_THREADS='4'
$env:NUMBA_CACHE_DIR=(Join-Path $PWD 'scratch/phase73-numba')
$id='phase-7-3a-reproduction'
foreach ($suffix in '_data','_rocket','_bank','','_gaps','_evaluation','_verify','_calendar','_history_gaps','_review') {
    & $py -B -u -m ("src.detection.research_phase_7_3a" + $suffix) --run-id $id
    if ($LASTEXITCODE -ne 0) { throw "Research stage failed $suffix" }
}
& $py -B -m unittest tests.test_research_phase_7_1 tests.test_research_phase_7_2a tests.test_research_phase_7_2b tests.test_research_phase_7_3a -v
```

Resume an interrupted stage by invoking its module again with the same ID and sources, then continue in order. Preserve the completed audit and benchmark. Checkpoint hashes and row indices are checked on reuse. The [transform bank](../src/detection/research_phase_7_3a_bank.py) and [runner](../src/detection/research_phase_7_3a.py) use one fit at a time. The cumulative 10,800-second computation guard checks elapsed time, available RAM and disk at work boundaries. The calendar audit and preflight benchmark are timed separately.

| Output | Contents |
|---|---|
| [Config](../artifacts/ml-research/phase-7-3a-sequences/config.json), [transform settings](../artifacts/ml-research/phase-7-3a-sequences/representations.json), [selection](../artifacts/ml-research/phase-7-3a-sequences/selection.csv) | Source fingerprints, versions, grids, channels, inner AP, chosen penalty and F1 cutoff per outer fit |
| [Models and predictions](../artifacts/ml-research/phase-7-3a-sequences/fits/), [transform bank](../artifacts/ml-research/phase-7-3a-sequences/bank/) | Scopes 0, 1 and 2 indicate the single training fold for an inner path. Scopes 12, 02 and 01 are the outer training folds. Bundles contain training transformations, ordered inputs, classifier and decision. |
| [Primary OOF](../artifacts/ml-research/phase-7-3a-sequences/year_predictions.csv), [common cohort OOF](../artifacts/ml-research/phase-7-3a-sequences/common_predictions.csv) | One row per paired consumer, original fold, labels, scores and flags. Gap columns include starting offset and observations removed. |
| [Comparison](../artifacts/ml-research/phase-7-3a-sequences/comparison.csv), [folds](../artifacts/ml-research/phase-7-3a-sequences/folds.csv), [intervals](../artifacts/ml-research/phase-7-3a-sequences/intervals.csv), [subgroups](../artifacts/ml-research/phase-7-3a-sequences/subgroups.csv) | All arms and perturbations, AP, ROC-AUC, budgets, confusion counts, matched recall, paired intervals and slice denominators |
| [Cohorts](../artifacts/ml-research/phase-7-3a-sequences/cohorts.csv), [recovery](../artifacts/ml-research/phase-7-3a-sequences/recovery.csv), [original misses](../artifacts/ml-research/phase-7-3a-sequences/miss_accounting.csv) | Archived comparator on each subset, recovered positives, losses and inspection costs, separate development-only exclusion diagnostic |
| [Calendar controls](../artifacts/ml-research/phase-7-3a-sequences/calendar_controls/), [matched window controls](../artifacts/ml-research/phase-7-3a-sequences/calendar_controls/matched_comparison.csv), [extended stress checks](../artifacts/ml-research/phase-7-3a-sequences/history_gaps/) | Additional locked comparisons with perturbed masks, shuffled readings and lost blocks in different parts of the history |
| [Benchmark](../artifacts/ml-research/phase-7-3a-sequences/benchmark.json), [runtime](../artifacts/ml-research/phase-7-3a-sequences/runtime.csv), [resources](../artifacts/ml-research/phase-7-3a-sequences/resources.json), [verification](../artifacts/ml-research/phase-7-3a-sequences/verification.json) | Timing, memory, metric replay and hashes |
