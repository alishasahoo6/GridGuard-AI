# Data provenance, methodology and final results

[Source audit](../reports/phase_7_6_dataset_enrichment.md) · [Development study](../reports/phase_7_3b_robust_temporal.md) · [Frozen protocol](../reports/phase_7_7_validation_protocol.md) · [Final evaluation](../reports/phase_7_8_final_evaluation.md)

**Neither SGCC confirmation track passed.** This page transcribes saved results checked against the authenticated archive. No training, prediction replay or change to thresholds was needed.

## Sources and publication

| Source | Contents and transformations | What can be concluded |
|---|---|---|
| [SGCC benchmark described by Zheng et al.](https://github.com/henryRDlab/ElectricityTheftDetection) | Local `data.csv`, 42,372 consumer histories, 3,615 positive flags. Sort 1,034 daily columns into the 1,035 calendar positions from 2014-01-01 to 2016-10-31. Leave 2016-09-18 missing | `FLAG` is an undated consumer proxy. Units and event dates are unverified. Public availability does not establish redistribution rights for this copy |
| External B | Local `Electricity_Theft_Data.csv`, 365 days in 2015. Quarantine the index row, leaving 9,956 records, 1,394 proxy positives and 1,442 negative readings. Preserve signed values | `CHK_STATE` has uncertain equivalence to `FLAG`. Provenance, independence, units and redistribution rights remain unresolved |
| [CEEW Harvard Dataverse v2.0](https://doi.org/10.7910/DVN/GOCHJH) | Shalu Agrawal, Sunil Mani, Karthik Ganesan and Abhishek Jain. Original Bareilly 2019 and Mathura 2021 interval CSVs plus both daily series. [File IDs and sizes](../reports/phase_6_4b_ceew_preprocessing.md) | Observed kWh, average V, average A and Hz. Offset-naive timestamps. `Asia/Kolkata` is plausible but unconfirmed. No independently verified theft, interruption or fault outcomes |
| Generated evidence | Daily profiles, virtual AC intervals, feeder and waveform fixtures, diagnostic panels, host DC samples | Truth is defined only where a scenario supplies labels. No field identity joins or accuracy transfer |

[DataCite metadata](https://api.datacite.org/dois/10.7910/DVN/GOCHJH) identifies the CEEW release as v2.0 with [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Retain attribution and provenance. This repository keeps the downloads and all consumer and meter derivatives local, including review histories, forecasts, case ledgers, identifier-bearing plots and checkpoints. Keep SGCC and B private pending rights clearance. No new code licence has been selected. [GitHub licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository) explains the distinction.

## Three separate analytical tasks

1. **Operational screening.** Daily profiles describe level, spread, streaks, shifts and data quality. The statistical detector and Isolation Forest supply historical anomaly scores. Cause rules and priority logic help select review steps. The original benchmark and the later research rosters have different features, eligibility and splits. The [Phase 6 baseline study](../reports/phase_6_1_ml_research.md) documents that distinction. The streaming simulator uses causal buffers and its own alerts.
2. **Retrospective ranking.** SGCC research asks how well a frozen ranking retrieves proxy flags. Neither these scores nor the external transfer exercise modify the live diagnostic worker, rankings or reviews.
3. **Forecasting and electrical screening.** CEEW models predict energy on covered days. A large residual can prompt review. The electrical rules inspect measurement evidence separately. Neither task yields a theft label.

## Frozen SGCC design

- Use calendar position, distinguish missing from observed zero, and keep preprocessing and thresholds within training folds. The development pool contained 21,445 consumers. Removing entire connected components of near-linked histories excluded 281, leaving 21,164 in the one-year analysis. The 12,659 longer histories meet the additional coverage rules. Keep the original folds and quarantine.
- The reference uses MiniROCKET temporal features plus 27 final-year summaries in LightGBM. The clean blend averages the reference and a masked CNN, with late summary inputs for 1,035 days and the plain CNN for 365. The robust blend averages the reference and a gap-trained CNN. Each component has weight 0.5. No automatic switching between models was adopted.
- Development uses grouped out-of-fold predictions. The [lock](../config/phase_7_7_frozen.json) fixes 18 fitted artifacts and fold-specific policies. A component hash assigns a saved fold pair consistently across scenarios. Before final outcome access, the [approved study](../reports/phase_7_8_final_evaluation.md) sealed five prediction panels. It excluded development links and components shared across candidate panels.
- Confirmation had prior exposure in Phase 7.1. The historical union counts 908 shared holdout IDs once. External B ends earlier than SGCC and covers overlapping dates. None is an independent prospective trial. The long panel is nested in the short one. Never sum the two.

**Reading the tables.** AP is average precision over the ranking. ROC-AUC summarizes positive versus negative ordering. F1 combines precision and recall at the frozen cutoffs. P@K counts proxy positives among the top K divided by K. A false positive means disagreement with a proxy-negative record. These metrics do not measure adjudicated theft.

## Development results

Intact histories, grouped out-of-fold estimates from [Phase 7.3B](../reports/phase_7_3b_robust_temporal.md). These folds supported model selection.

| Days | N / positive | Model | AP | ROC-AUC | F1 | P@100 | P@500 |
|---:|---:|---|---:|---:|---:|---:|---:|
| 365 | 21,164 / 1,855 | Reference | .35783 | .76492 | .35416 | 89% | 65.0% |
| 365 | 21,164 / 1,855 | Clean | .36236 | .77604 | .37668 | 82% | 63.4% |
| 365 | 21,164 / 1,855 | Robust | .35843 | .77119 | .36687 | 85% | 62.4% |
| 1,035 | 12,659 / 936 | Reference | .51911 | .87036 | .51564 | 90% | 65.2% |
| 1,035 | 12,659 / 936 | Clean | .58117 | .89689 | .55049 | 90% | 73.2% |
| 1,035 | 12,659 / 936 | Robust | .56734 | .89589 | .53207 | 92% | 70.8% |

## Confirmation results

Intact histories from the accepted, closed [Phase 7.8 evaluation](../reports/phase_7_8_final_evaluation.md#intact-histories). Only confirmation was eligible to pass the research criteria.

| Days | N / positive | Model | AP | ROC-AUC | F1 | P@100 | P@500 | FP / FN |
|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 365 | 7,036 / 610 | Reference | .32148 | .75873 | .34585 | 63% | 38.0% | 557 / 366 |
| 365 | 7,036 / 610 | Clean | .31203 | .75709 | .36111 | 55% | 40.2% | 511 / 363 |
| 365 | 7,036 / 610 | Robust | .31686 | .75822 | .34789 | 58% | 40.0% | 449 / 387 |
| 1,035 | 4,222 / 307 | Reference | .44817 | .86660 | .46789 | 64% | 36.0% | 194 / 154 |
| 1,035 | 4,222 / 307 | Clean | .50007 | .88365 | .48252 | 75% | 38.4% | 127 / 169 |
| 1,035 | 4,222 / 307 | Robust | .50448 | .88168 | .49180 | 69% | 38.8% | 199 / 142 |

The clean-minus-reference AP difference was −.00945 at 365 days (95% interval −.02253 to +.00452) and +.05190 at 1,035 days (+.02042 to +.08471). The 300 paired component bootstrap draws condition on the chosen fits and cohort. They omit training and selection uncertainty.

| Gate | Why it failed |
|---|---|
| 365 days, 4 of 16 checks failed | Clean AP gain was uncertain, P@100 fell, high-load false positive rate rose and recent-gap false positives exceeded twice the intact count |
| 1,035 days, 6 of 20 checks failed | Clean AP, ROC-AUC, F1 and P@500 missed their floors. High-load recall fell 5.88 points and recent-gap false positives exceeded the limit |

For 500 inspections, the long clean ranking retrieved 192 flags. Even ideal ordering could retrieve only 307 of the required 350. The 61.4% ceiling leaves the original 70% criterion failed. Under a simulated recent 90-day deletion, robust AP fell from .31686 to .2243 on short confirmation and .50448 to .3879 on long confirmation. At fixed cutoffs false positives climbed from 449 to 2,085 and 199 to 810. Better ranking on damaged inputs than the reference still left a much larger review queue.

### Descriptive panels

| Intact panel | N / positive | Reference AP | Clean AP | Robust AP |
|---|---:|---:|---:|---:|
| Historical SGCC 365 | 11,164 / 1,016 | .36446 | .35217 | .35018 |
| Historical SGCC 1,035 | 6,735 / 500 | .51131 | .58340 | .56148 |
| External B 365 | 9,513 / 1,199 | .47102 | .46094 | .48624 |

These comparisons expose sensitivity to cohort and prior use. A future validation needs dated adjudications linked to service points, verified negatives, documented sampling, pre-decision histories and a later independent cohort. Define inspection costs, feasible budgets and approval criteria before acquiring outcomes.

## CEEW observations and forecasting

The 81 pilot meters yielded 3,469,875 observed slots. Keep 717,165 absent slots distinct from 251,278 observed all-zero candidates. A full local day has 480 three-minute intervals. All 7,226 complete meter-days agreed with daily totals within 0.001 kWh. Incomplete days retain observed partial sums. Never substitute a full-day estimate for an observed target.

[Day-ahead test forecasts](../reports/phase_6_4c_ceew_ml_baselines.md#day-ahead-test-forecasts) compare models on common eligible targets. Chronological splits test later days and meter-grouped splits test unseen households. Ridge led pooled mean absolute error on these comparisons.

| Pilot | Split | Common / complete targets | Scored meters | Ridge MAE (kWh) | Persistence MAE (kWh) |
|---|---|---:|---:|---:|---:|
| Bareilly 2019 | Chronological | 1,553 / 1,828 | 46 | 1.030 | 1.046 |
| Bareilly 2019 | Meter-grouped | 316 / 361 | 9 | 1.441 | 1.521 |
| Mathura 2021 | Chronological | 149 / 253 | 29 | .545 | .612 |
| Mathura 2021 | Meter-grouped | 34 / 50 | 6 | .565 | .641 |

The small Mathura grouped sample limits generalization. The [field replay](../reports/phase_9_3_diagnostic_validation.md) reconciled 121,977 event records with 118,668 case windows. All 724 gap cases remained unresolved. There is no field fault-accuracy estimate. Use [the read-only checks](setup.md#regression-checks) to validate the saved evidence without reopening evaluation.
