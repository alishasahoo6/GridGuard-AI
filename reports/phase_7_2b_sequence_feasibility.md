# GridGuard AI | Sequence learning feasibility

**Recommendation for approval** — Test a 365-day MiniROCKET transform with a regularized linear classifier on the same three development folds. Measure the added value of chronological consumption against the 27 summaries, a mask-only control and a shuffled-consumption control. Use a small masked 1D CNN as the first neural challenger if the order signal survives. No sequence models or transforms were fitted in Phase 7.2B.

## What could a sequence recover?

The [current extractor](../src/features/consumer_profiles.py) retains levels, dispersion, trend, change frequencies, half-window ratio, month-to-month variation and extreme streak lengths. It discards the dates of most changes, the order in which runs occur, spacing between local peaks, and the timing of drops relative to gaps and recoveries.

A [reproducible test](../tests/test_research_phase_7_2b.py) constructs two synthetic years with a level of one, four peaks of four in January and one common missing day. Peaks on January 4, 11, 18 and 25 produce three peak pairs seven days apart. Moving them to January 7, 10, 19 and 22 produces zero such pairs. All 27 extracted values, including slope and monthly variability, match exactly. A sequence can distinguish these histories. Whether those distinctions predict the proxy label is open.

The [development audit](../src/detection/research_phase_7_2b_audit.py) found 21,399 unique history fingerprints and 21,381 unique feature vectors among 21,445 consumers. Only 11 vectors cover multiple distinct histories, comprising 39 consumers and one proxy positive. One five-row feature group has conflicting labels, compared with zero conflicting exact histories. A deterministic binary decision based on the 27 features must therefore miss at least one label in that group. This count is a lower bound on classification errors and says little about achievable AP. Most potential benefit would have to come from learning transferable patterns across different consumers. The [earlier feature study](phase_6_3_feature_engineering.md) found no AP gain from adding seven hand-crafted dynamics descriptors on its own split.

## Candidate designs

These designs are proposals for this cohort. The cited papers give the architectural background. Runtime and accuracy here remain unmeasured.

| Candidate | What to test | Main limitation or safeguard |
|---|---|---|
| Masked 1D CNN | Two small blocks with widths 7 and 15. Mask and renormalize valid contributions, propagate support and pool over supported positions. Test localized drops or rebound after gaps. Adapt the [partial convolution idea](https://arxiv.org/abs/1804.07723) to daily inputs. | Preserve actual zeros and handle empty receptive fields explicitly. A separate mask branch can exploit data collection patterns. Compare to mask-only. |
| Multiscale CNN | Parallel 3, 7 and 28-day filters followed by a small bottleneck and masked pooling. Compare abrupt changes with weekly and monthly patterns. See [InceptionTime](https://arxiv.org/abs/1909.04939). | More branches increase variance. Match the parameter budget to the single-scale CNN and cap depth. |
| Temporal convolutional network | Residual causal convolutions with two width-3 layers at each dilation 1, 2, 4, 8, 16, 32 and 64 yield a theoretical 509-day receptive field. Test long suppression and delayed recovery. See [Bai et al.](https://arxiv.org/abs/1803.01271). | Track padding separately from missing dates. Full-window consumer labels cannot validate an onset detector. |
| GRU | One layer with 32 hidden units, an observed flag and time since last observation. Compare masked state updates with elapsed-time inputs. See [Cho et al.](https://arxiv.org/abs/1406.1078). | Sequential computation and long gaps complicate interpretation. Benchmark latency and inspect sensitivity to recent readings. |
| [MiniROCKET](https://arxiv.org/abs/2012.08791) | Fit convolution thresholds on training histories and classify pooled activation proportions with L2-regularized logistic regression. Start with 2,016 output features total. | Suitable for a CPU pilot. Pooled activations can lose absolute timing, and a missing placeholder can create spurious edges. Include the mask and run order controls. |

## Windows and memory

The local calendar audit (`dataset_inspection_report.md`, private) documents 1,034 daily columns from 2014-01-01 through 2016-10-31, spanning 1,035 calendar slots. September 18, 2016 is absent. The [frozen 365-day window](phase_6_1_ml_research.md) begins 2015-11-02. Among development profiles the median number of valid days is 356, with range 184–364. The 90th percentile of maximum missing streak is 60 days. Keep calendar slots intact. Missing dates, observed zeros and negative readings have distinct meanings.

| Window ending 2016-10-31 | First date | Three float32 channels for 21,445 rows | Use |
|---|---|---:|---|
| 365 days | 2015-11-02 | 89.6 MiB | Matched primary test |
| 730 days | 2014-11-02 | 179.2 MiB | Additional annual cycle where coverage permits |
| 1,035 days | 2014-01-01 | 254.0 MiB | Maximum documented span, higher sensitivity to meter rollout |

These are array sizes only. A 2,016-column float32 transform adds about 165 MiB before temporary copies, optimizer state or activations. Stream batches and release each fold before refitting. Profile memory and time on the first training split. Use one fit at a time. No new raw data was read for this assessment. Earlier per-consumer coverage is unknown.

For any approved extension, obtain only the authorized development histories. Match the last 365 dates to the existing fingerprints, then audit exact and near links for the extended histories across the frozen folds. If new links cross folds, quarantine affected components from every arm of the paired extension and document attrition. Keep the original folds and report the 365-day baseline again on the identical rows. Check earlier coverage separately and compare the added window with masked padding. Never infer eligibility from access to other cohorts.

## Proposed experiment

1. **Freeze the comparison.** Reuse the 21,445 development IDs, component assignments, cutoff and proxy labels. Fix the Phase 7.2A full-feature LightGBM as the tree comparator. Include a regularized linear classifier on the 27 features so adding temporal features can be compared under the same classifier.
2. **Build inputs.** Start with signed log-transformed consumption, an observation indicator and a measured-zero indicator. Preserve magnitude with training-only centering and scaling over observed values. Set missing numeric positions to zero after scaling. Never interpolate through gaps. Compare a shape-only variant using each history's observed scale, with a defined fallback for constant histories.
3. **Ablate order.** Compare sequence alone and sequence plus the 27 summaries with mask alone and summaries plus mask. For the order control, shuffle observed values within each history using fixed independent permutations, recompute the zero indicator and keep dates of missingness fixed. Retain the original 27 summaries in both hybrid arms. Repeat with three declared seeds and report every run.
4. **Nest every learned step.** Hold one frozen fold out and use the other two in both training and validation directions. Fit scaling, transform biases, feature standardization and classifier inside each training split. Select regularization by pooled inner AP, set the F1 cutoff on inner out-of-fold scores and refit on the outer training pool. Use the outer fold once. For neural follow-up select epochs inside the training pool as well.
5. **Decide before expanding.** A proposed research target is at least +0.01 pooled AP against the fixed tree, positive AP change on at least two folds, no loss at 500 inspections and no increase in high-load or long-gap FPR at matched recall. Report paired component intervals and Precision@100 even when targets are missed. Require a consistent advantage over the shuffled and mask-only controls to attribute gains to consumption timing. Otherwise investigate collection artifacts or label quality before adding neural capacity.

This would remain retrospective development research. Independent review and time-stamped outcomes are needed to assess prospective utility. The study does not establish theft, event dates or causal explanations.
