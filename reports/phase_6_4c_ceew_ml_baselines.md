# Phase 6.4C — Indian smart-meter ML baselines

## Protocol

This offline benchmark uses the checksummed Phase 6.4B CEEW outputs for Bareilly 2019 and Mathura 2021. The preprocessor inputs and outputs were preserved. No SGCC models, labels or readings entered the experiment.

- **Splits.** Each district ran two independent tracks. The chronological track uses early training, middle validation and late test blocks, with meter IDs allowed to recur. The meter-grouped track adds disjoint meter groups across those blocks, using meter as a household proxy. Each input manifest matched the daily feature keys one-to-one, partition dates were ordered, and grouped meters were disjoint. Prior readings of a held-out meter are available as prediction context. They do not enter fitted transformations or model training. This is unseen-meter evaluation with observed history. Replacement mappings and any hidden links across meter IDs remain unverified.
- **Forecasting.** Predict complete, conflict-free daily energy at the start of the target day on the source's offset-naive calendar. Compare calendar-day persistence and the exact same weekday one week earlier with Ridge and Histogram Gradient Boosting. The two models use 1- and 7-day lags, prior 14-day energy median and IQR with at least five values, and cyclical weekday. The Ridge scaler fits on training data only. Both models use fixed settings and nonnegative outputs. All reported forecast errors use the same common targets. Standalone lag availability is recorded separately. Seasonal MASE uses a 7-day absolute-error scale computed from eligible training pairs for each meter. The grouped track has no training scale for its test meters, so MASE is undefined there.
- **Anomaly scoring.** Score after the meter-day ends. Compare the maximum absolute robust deviation across energy, mean voltage, mean current and mean frequency with Isolation Forest on the same four signed deviations, and an absolute forecast residual normalized by prior median energy. Each deviation uses the previous 14 days, at least five observed values, and IQR-based scaling with prespecified channel floors to avoid division by near-zero. Missing readings and quality flags are excluded from model inputs. The electrical scorers require complete energy and electrical channels. Forecast residual coverage also depends on eligible energy lags. A telemetry-gap case is recorded separately.
- **Freeze before test.** Each district and track selected its residual forecaster by the lowest validation MAE. Each fixed review budget is the ceiling of 10% of the validation days scored by all three methods. Final rankings use the common test cases and the frozen number of review slots, with ties resolved by meter and date. This is a retrospective batch shortlist. It does not imply that a live alert can see later days. High and low examples are rank extremes from each method, selected without adjudication.
- **Electrical context.** Case files include zero-energy intervals with positive supply voltage, candidate all-zero interruptions, prior missing telemetry and signed energy changes. Sustained low voltage means consecutive observed three-minute slots with positive voltage below the 207 V study screening level. A gap breaks the run. The runner scans the existing local files and retains only selected case rows for interval context. These signals support observations and review questions. They do not establish outage cause, occupancy, equipment condition, or theft.

## Day-ahead test forecasts

Each model cell shows **MAE / RMSE / seasonal MASE**. MAE and RMSE are in kWh. Common target coverage uses all complete target days as its denominator.

| District and track | Common targets / complete targets | Meters scored | Persistence | Previous week | Ridge | Histogram Gradient Boosting |
|---|---:|---:|---|---|---|---|
| Bareilly chronological | 1,553 / 1,828 (85.0%) | 46 | 1.046 / 2.071 / 0.377 | 1.396 / 2.769 / 0.498 | **1.030 / 1.985** / 0.400 | 1.059 / 2.009 / 0.439 |
| Bareilly meter-grouped | 316 / 361 (87.5%) | 9 | 1.521 / 2.809 / — | 2.046 / 3.579 / — | **1.441 / 2.611** / — | 1.581 / 2.786 / — |
| Mathura chronological | 149 / 253 (58.9%) | 29 | 0.612 / 0.877 / 1.046 | 0.744 / 1.010 / 1.317 | **0.545 / 0.749 / 0.936** | 0.631 / 0.923 / 1.046 |
| Mathura meter-grouped | 34 / 50 (68.0%) | 6 | 0.641 / 0.800 / — | 0.619 / 0.844 / — | **0.565 / 0.695** / — | 0.740 / 1.021 / — |

Ridge had the lowest pooled MAE and RMSE in every comparison. Bareilly chronological persistence led on seasonal MASE and narrowly on average meter-level MAE (**0.915 kWh** versus **0.918 kWh** for Ridge). Ridge's equally weighted meter-level MAE was **1.295**, **0.624**, and **0.390 kWh** in the other three tracks respectively. Seasonal MASE was defined for 1,380 Bareilly chronological targets and 148 Mathura chronological targets. Per-meter CSVs include error, coverage and zero-prediction households. Standalone persistence reached 1,671 / 335 complete targets in Bareilly and 197 / 40 in Mathura, illustrating the coverage cost of requiring both lags and a rolling baseline.

## Anomaly review

Overlap reports shared alerts between fixed-size lists. Common coverage uses all meter-days assigned to the relevant test partition, including missing days. The residual reference was selected on validation. It remains persistence in Bareilly chronological even though Ridge led the corresponding test MAE.

| District and track | Electrical / residual score count | Common test coverage | Frozen budget per method | Robust ∩ IF | Robust ∩ residual | IF ∩ residual |
|---|---:|---:|---:|---:|---:|---:|
| Bareilly chronological (persistence residual) | 1,805 / 1,553 | 1,553 / 2,111 (73.6%) | 163 | 137 | 46 | 49 |
| Bareilly meter-grouped (Ridge residual) | 360 / 316 | 316 / 394 (80.2%) | 32 | 25 | 6 | 9 |
| Mathura chronological (Ridge residual) | 231 / 149 | 149 / 329 (45.3%) | 15 | 11 | 5 | 5 |
| Mathura meter-grouped (Ridge residual) | 48 / 34 | 34 / 66 (51.5%) | 4 | 4 | 1 | 1 |

Robust and Isolation Forest generally agreed more with each other than with residual ranking. The two electrical methods share the same inputs. Agreement is not independent corroboration. Representative examples from the saved cases illustrate what the shortlists contain:







The older and later district datasets cover different seasons and years. The grouped Mathura cohort has only 34 common test cases across six meters, with a four-case review budget. Complete-case filtering underrepresents problematic telemetry. These metrics support descriptive forecasting and review-budget planning. There is no independently verified anomaly or theft accuracy. For the next study, retain persistence and Ridge, use supply-quality context with score ranks, and conduct blinded review at the fixed budget with independently documented events before choosing a triage method.

The run took **385.2 seconds**. All **five focused tests passed**. A separate check rehashed the Phase 6.4B inputs and reproduced MAE and RMSE from saved predictions. A Windows physical-core lookup warning fell back to the logical-core count. Fits used explicit single-thread limits.

## Reproduction

```powershell
python -B -m src.detection.research_phase_6_4c --run-id phase-6-4c-reproduction-01
python -B -m unittest tests.test_research_phase_6_4c -v
```

Use a new run ID. The [isolated run directory](../artifacts/ml-research/phase-6-4c-baselines/) contains input and runner hashes, audited split copies, eligibility manifests, frozen decisions, three serialized models per district and track, per-day validation and test predictions and scores, per-meter performance, and representative cases. Models and validation settings were written before test scoring.

Individual case identifiers, dates and measurements are retained in the local research artifacts.
