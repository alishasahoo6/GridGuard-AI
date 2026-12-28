# Phase 7.2A — Performance-driven ML research

**Result.** The best development-fold ranker was `lgb_full_leaves` (AP **0.2913**, ROC-AUC **0.7322**, F1 **0.3364**, P@100 **75%**, P@500 **52.8%**). Compared with the frozen unweighted HGB reference, AP changed by **+0.0060**, P@100 by **+11.0 percentage points**, and P@500 by **-0.4 points**. These are retrospective proxy-label development estimates, conditional on the searched configurations.

## Protocol and compute

Phase 7.1's exact manifest and Phase 6.1's 27-field feature cache were validated against recorded SHA-256 values. Only 21,445 consumers in the three inner history-component folds (7,147 / 7,136 / 7,162; 604 / 609 / 652 positives) entered fits and predictions. Exact histories and detected near-history components cannot cross folds or link to excluded rows. Phase 7.1's near-match audit skipped six oversized buckets, so residual undetected near matches are possible. Previously exposed development confirmation, both historical holdouts, external SGCC and CEEW data received no new predictions. CEEW remains a separate forecasting task.

The three feature representations are full (27), consumption-only (18) and full without five explicit missingness features (22). The cache preserves distinct missingness and observed-zero statistics, with no new filling or transformation. The two reduced representations still encode observation quality indirectly. All settings were fixed in the runner before benchmarking. Three HGB references and five joint configurations for each boosting family and view give 48 configurations and 144 fold fits. Weighted configurations use fold-training class frequencies to balance sample weights. No early stopping on validation fold labels, target encoding, IDs, group identifiers or labels enter feature matrices. Pooled AP selects the winner and family winners. Ties break in configuration order; score ties use ascending consumer ID. F1 cutoffs maximize pooled OOF F1 on Phase 7.1's grid of 0.10 to 0.90 in steps of 0.01. F1 and all searched metrics describe development, and reuse of those folds can overstate future performance.

Python 3.13, XGBoost 3.1.2, LightGBM 4.6.0, CatBoost 1.2.8, scikit-learn 1.7.2. The isolated environment used 2 threads, one fitting process, 6 physical / 12 logical cores, 15.34 GiB RAM and 3.05 GiB initially available at resumed run start. The first HGB attempts failed with Windows sandbox thread-pool permission errors. The approved resumed run reused completed XGBoost checkpoints and successfully replayed HGB. The resumed run (including diagnostics) took 1375.7 seconds; sum of recorded fold fit-and-prediction times across both attempts was 1152.6 seconds. Baseline maximum absolute score deviation was 1.11e-16. Individual fold score and model files checkpoint completed fits, and the configuration and input hashes guard resumption.

Completed 48 / 48 configurations. Final runner failures: none. The initial HGB failures were recovered. No GPU or cloud resources were needed for this tabular benchmark.

The recorded CatBoost full-feature Lossguide fold times were 17.82, 319.09 and 16.52 seconds. The middle fold's wall time was an outlier with an unverified cause. Its mean timing in the comparison table therefore needs care when estimating future fit speed.

## Leading models and targets

| Candidate (family AP winner) | ROC-AUC | AP | F1 | Precision | Recall | P@100 | P@500 | FP / FN |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| hgb_full_reference | 0.7288 | 0.2853 | 0.3301 | 30.4% | 36.1% | 64.0% | 53.2% | 1539 / 1192 |
| xgb_full_shallow | 0.7346 | 0.2862 | 0.3362 | 30.8% | 37.1% | 67.0% | 53.0% | 1555 / 1174 |
| lgb_full_leaves | 0.7322 | 0.2913 | 0.3364 | 33.5% | 33.7% | 75.0% | 52.8% | 1246 / 1236 |
| cat_full_leaves | 0.7348 | 0.2899 | 0.3333 | 31.4% | 35.5% | 70.0% | 54.2% | 1450 / 1202 |

| Aspirational metric | Target | AP winner | Best observed across candidates |
|---|---:|---:|---:|
| roc_auc | 0.9000 | 0.7322 | 0.7357 (cat_full_shallow) |
| average_precision | 0.6000 | 0.2913 | 0.2913 (lgb_full_leaves) |
| f1 | 0.6500 | 0.3364 | 0.3378 (lgb_full_shallow) |
| precision_at_100 | 0.8500 | 0.7500 | 0.7700 (xgb_full_leaves) |
| precision_at_500 | 0.7000 | 0.5280 | 0.5420 (cat_full_leaves) |

The aspirational values remain out of reach in this benchmark. LightGBM improves top-100 yield by 11 proxy positives (75 versus 64) while the broader 500-inspection yield decreases by two. XGBoost's leaf-wise trial reached 77 positives at 100 but had AP 0.2832 and P@500 51.2%. CatBoost's best AP configuration produced 271 positives at 500, five more than HGB, with AP 0.2899. These observed budget maxima are exploratory because all 48 configurations share the selection folds.

The selected OOF thresholds are 0.17 for HGB and XGBoost, 0.20 for LightGBM, and 0.16 for CatBoost.

## Full comparison

| Configuration | Pooled ROC-AUC | AP | F1 | P@50 | P@100 | P@500 | Fold AP 0 / 1 / 2 | Mean fit + prediction seconds |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| lgb_full_leaves | 0.7322 | 0.2913 | 0.3364 | 78.0% | 75.0% | 52.8% | 0.2863 / 0.2788 / 0.3165 | 2.87 |
| lgb_full_shallow | 0.7319 | 0.2911 | 0.3378 | 74.0% | 72.0% | 52.2% | 0.2860 / 0.2817 / 0.3137 | 1.06 |
| cat_full_leaves | 0.7348 | 0.2899 | 0.3333 | 76.0% | 70.0% | 54.2% | 0.2782 / 0.2760 / 0.3207 | 117.81 |
| xgb_full_shallow | 0.7346 | 0.2862 | 0.3362 | 76.0% | 67.0% | 53.0% | 0.2854 / 0.2708 / 0.3096 | 0.80 |
| hgb_full_reference | 0.7288 | 0.2853 | 0.3301 | 68.0% | 64.0% | 53.2% | 0.2797 / 0.2736 / 0.3089 | 0.48 |
| cat_full_medium | 0.7324 | 0.2849 | 0.3258 | 76.0% | 67.0% | 52.6% | 0.2870 / 0.2613 / 0.3137 | 11.37 |
| cat_full_shallow | 0.7357 | 0.2846 | 0.3339 | 70.0% | 66.0% | 51.6% | 0.2814 / 0.2649 / 0.3136 | 4.51 |
| xgb_full_leaves | 0.7229 | 0.2832 | 0.3236 | 78.0% | 77.0% | 51.2% | 0.2831 / 0.2681 / 0.3035 | 6.23 |
| cat_full_deep | 0.7288 | 0.2806 | 0.3262 | 72.0% | 71.0% | 52.8% | 0.2791 / 0.2577 / 0.3110 | 33.16 |
| xgb_full_medium | 0.7232 | 0.2787 | 0.3258 | 78.0% | 71.0% | 50.8% | 0.2735 / 0.2642 / 0.3035 | 2.18 |
| lgb_full_medium | 0.7189 | 0.2746 | 0.3192 | 80.0% | 71.0% | 50.2% | 0.2708 / 0.2569 / 0.2999 | 2.12 |
| lgb_full_weighted | 0.7174 | 0.2730 | 0.3196 | 72.0% | 71.0% | 50.2% | 0.2701 / 0.2546 / 0.2979 | 1.92 |
| xgb_full_deep | 0.7176 | 0.2721 | 0.3218 | 78.0% | 72.0% | 51.2% | 0.2680 / 0.2554 / 0.2964 | 3.62 |
| lgb_full_deep | 0.7157 | 0.2706 | 0.3150 | 78.0% | 74.0% | 49.4% | 0.2693 / 0.2518 / 0.2938 | 4.45 |
| cat_full_weighted | 0.7248 | 0.2705 | 0.3224 | 68.0% | 68.0% | 48.2% | 0.2721 / 0.2510 / 0.2985 | 10.59 |
| xgb_full_weighted | 0.7178 | 0.2682 | 0.3171 | 72.0% | 67.0% | 49.0% | 0.2625 / 0.2522 / 0.2949 | 2.32 |
| lgb_consumption_leaves | 0.7113 | 0.2516 | 0.3075 | 64.0% | 55.0% | 47.6% | 0.2443 / 0.2413 / 0.2793 | 2.48 |
| lgb_without_missing_leaves | 0.7107 | 0.2504 | 0.3103 | 58.0% | 57.0% | 47.8% | 0.2414 / 0.2392 / 0.2788 | 2.35 |
| cat_without_missing_leaves | 0.7147 | 0.2500 | 0.3062 | 62.0% | 55.0% | 47.6% | 0.2362 / 0.2385 / 0.2822 | 14.54 |
| cat_consumption_shallow | 0.7167 | 0.2499 | 0.3036 | 56.0% | 55.0% | 48.6% | 0.2448 / 0.2343 / 0.2796 | 4.19 |
| cat_consumption_leaves | 0.7118 | 0.2497 | 0.3083 | 58.0% | 55.0% | 48.0% | 0.2377 / 0.2403 / 0.2785 | 13.42 |
| cat_without_missing_shallow | 0.7167 | 0.2494 | 0.2993 | 58.0% | 59.0% | 46.8% | 0.2422 / 0.2316 / 0.2830 | 3.93 |
| xgb_without_missing_shallow | 0.7128 | 0.2470 | 0.3046 | 56.0% | 57.0% | 47.8% | 0.2405 / 0.2320 / 0.2769 | 0.75 |
| cat_without_missing_deep | 0.7110 | 0.2465 | 0.3055 | 58.0% | 56.0% | 46.0% | 0.2346 / 0.2388 / 0.2718 | 26.31 |
| xgb_consumption_shallow | 0.7135 | 0.2464 | 0.3010 | 54.0% | 55.0% | 47.6% | 0.2406 / 0.2309 / 0.2788 | 0.64 |
| lgb_without_missing_shallow | 0.7102 | 0.2464 | 0.3038 | 58.0% | 56.0% | 47.2% | 0.2376 / 0.2376 / 0.2720 | 0.79 |
| cat_consumption_medium | 0.7094 | 0.2450 | 0.3056 | 52.0% | 53.0% | 46.6% | 0.2325 / 0.2332 / 0.2768 | 9.95 |
| lgb_consumption_shallow | 0.7096 | 0.2447 | 0.3054 | 62.0% | 56.0% | 47.0% | 0.2333 / 0.2371 / 0.2737 | 0.80 |
| hgb_consumption_reference | 0.7121 | 0.2444 | 0.3001 | 58.0% | 57.0% | 46.4% | 0.2327 / 0.2333 / 0.2767 | 0.43 |
| hgb_without_missing_reference | 0.7096 | 0.2444 | 0.3019 | 56.0% | 56.0% | 46.4% | 0.2322 / 0.2334 / 0.2750 | 0.46 |
| cat_without_missing_medium | 0.7114 | 0.2443 | 0.3017 | 54.0% | 50.0% | 45.4% | 0.2318 / 0.2302 / 0.2799 | 10.30 |
| xgb_consumption_leaves | 0.7037 | 0.2441 | 0.3012 | 50.0% | 54.0% | 46.2% | 0.2362 / 0.2339 / 0.2691 | 5.66 |
| xgb_without_missing_leaves | 0.7032 | 0.2440 | 0.3022 | 62.0% | 56.0% | 46.6% | 0.2340 / 0.2335 / 0.2707 | 5.94 |
| cat_consumption_deep | 0.7059 | 0.2418 | 0.3028 | 56.0% | 54.0% | 46.6% | 0.2321 / 0.2307 / 0.2724 | 27.38 |
| xgb_consumption_weighted | 0.6976 | 0.2392 | 0.2917 | 62.0% | 60.0% | 46.2% | 0.2254 / 0.2316 / 0.2676 | 1.89 |
| lgb_without_missing_medium | 0.6979 | 0.2388 | 0.2921 | 60.0% | 58.0% | 44.4% | 0.2251 / 0.2266 / 0.2706 | 1.73 |
| lgb_consumption_medium | 0.6973 | 0.2384 | 0.2948 | 60.0% | 52.0% | 46.4% | 0.2254 / 0.2242 / 0.2736 | 1.90 |
| xgb_consumption_medium | 0.7020 | 0.2370 | 0.2973 | 50.0% | 53.0% | 46.4% | 0.2246 / 0.2278 / 0.2656 | 2.00 |
| cat_consumption_weighted | 0.7036 | 0.2364 | 0.3020 | 54.0% | 52.0% | 43.4% | 0.2335 / 0.2206 / 0.2677 | 9.18 |
| xgb_without_missing_weighted | 0.6981 | 0.2360 | 0.2936 | 54.0% | 61.0% | 44.0% | 0.2315 / 0.2240 / 0.2593 | 1.91 |
| lgb_consumption_weighted | 0.6943 | 0.2359 | 0.2942 | 60.0% | 58.0% | 45.2% | 0.2271 / 0.2218 / 0.2671 | 1.73 |
| lgb_without_missing_weighted | 0.6975 | 0.2358 | 0.2897 | 62.0% | 56.0% | 44.8% | 0.2230 / 0.2257 / 0.2642 | 1.73 |
| xgb_without_missing_medium | 0.7028 | 0.2357 | 0.2946 | 54.0% | 58.0% | 44.4% | 0.2257 / 0.2237 / 0.2641 | 1.93 |
| lgb_consumption_deep | 0.6915 | 0.2344 | 0.2922 | 60.0% | 58.0% | 43.8% | 0.2183 / 0.2292 / 0.2626 | 3.94 |
| cat_without_missing_weighted | 0.7020 | 0.2341 | 0.3036 | 50.0% | 55.0% | 42.8% | 0.2323 / 0.2227 / 0.2569 | 9.56 |
| xgb_consumption_deep | 0.6958 | 0.2337 | 0.2970 | 58.0% | 53.0% | 43.6% | 0.2192 / 0.2269 / 0.2605 | 3.29 |
| lgb_without_missing_deep | 0.6920 | 0.2337 | 0.2929 | 66.0% | 58.0% | 43.8% | 0.2185 / 0.2251 / 0.2638 | 4.15 |
| xgb_without_missing_deep | 0.6953 | 0.2333 | 0.2898 | 62.0% | 56.0% | 45.4% | 0.2189 / 0.2234 / 0.2635 | 3.48 |

Complete per-fold ROC-AUC, AP, F1, confusion counts, inspection precision and recall at each budget and cutoff are in results.json. Configuration parameters, including training weights, are in config.json and selection.json. The table records low-performing configurations alongside leaders.

### Best settings

| Candidate | Feature view | Weight | Hyperparameters |
|---|---|---|---|
| hgb_full_reference | full | 1.0 | `{"max_iter": 100, "max_depth": 4, "learning_rate": 0.1, "l2_regularization": 1.0, "early_stopping": false, "class_weight": null, "random_state": 42}` |
| xgb_full_shallow | full | 1.0 | `{"n_estimators": 350, "max_depth": 3, "learning_rate": 0.05, "min_child_weight": 5, "reg_lambda": 5}` |
| lgb_full_leaves | full | 1.0 | `{"n_estimators": 800, "max_depth": -1, "num_leaves": 15, "learning_rate": 0.025, "min_child_samples": 60, "reg_lambda": 10, "reg_alpha": 1, "subsample": 0.75, "subsample_freq": 1, "colsample_bytree": 0.75}` |
| cat_full_leaves | full | 1.0 | `{"iterations": 800, "depth": 6, "grow_policy": "Lossguide", "max_leaves": 31, "min_data_in_leaf": 30, "learning_rate": 0.025, "l2_leaf_reg": 10, "random_strength": 2, "bootstrap_type": "Bernoulli", "subsample": 0.75, "rsm": 0.8}` |

### Feature representation and weighting

| Family | Best full AP | Best consumption-only AP | Best without explicit missingness AP |
|---|---:|---:|---:|
| hgb | 0.2853 | 0.2444 | 0.2444 |
| xgb | 0.2862 | 0.2464 | 0.2470 |
| lgb | 0.2913 | 0.2516 | 0.2504 |
| cat | 0.2899 | 0.2499 | 0.2500 |

Matched medium-configuration weighting contrasts (weighted AP minus unweighted AP).

| Family | Full | Consumption | Without explicit missingness |
|---|---:|---:|---:|
| xgb | -0.0105 | +0.0023 | +0.0002 |
| lgb | -0.0016 | -0.0026 | -0.0030 |
| cat | -0.0143 | -0.0086 | -0.0103 |

The full representation won within every family. The best consumption-only AP dropped by about 0.040–0.041 in each family compared with its best full model. Balanced weighting hurt full-feature AP across the three matched medium comparisons. Increasing tree complexity also failed to improve on the full shallow XGBoost, LightGBM and CatBoost configurations when comparing their deep variants. The slower, regularized leaf-limited settings recovered some ranking quality, particularly for LightGBM and CatBoost.

## Conditional uncertainty

300 paired percentile bootstrap draws resample exact/detected-near history components and keep trained models, predictions and OOF-selected thresholds fixed. The intervals omit model-search and retraining variability. Fold AP is shown in the full comparison. The fixed-budget bootstrap can repeat a consumer according to its sampled component multiplicity.

| Candidate | AP 95% CI | AP delta 95% CI | F1 delta 95% CI | P@100 delta 95% CI | P@500 delta 95% CI |
|---|---|---|---|---|---|
| hgb_full_reference | [+0.2653, +0.3073] | [+0.0000, +0.0000] | [+0.0000, +0.0000] | [+0.0000, +0.0000] | [+0.0000, +0.0000] |
| xgb_full_shallow | [+0.2662, +0.3087] | [-0.0050, +0.0067] | [-0.0016, +0.0141] | [-0.0600, +0.1000] | [-0.0390, +0.0180] |
| lgb_full_leaves | [+0.2698, +0.3156] | [-0.0012, +0.0132] | [-0.0045, +0.0169] | [+0.0100, +0.1752] | [-0.0370, +0.0220] |
| cat_full_leaves | [+0.2696, +0.3131] | [-0.0037, +0.0121] | [-0.0088, +0.0121] | [-0.0353, +0.1100] | [-0.0250, +0.0400] |

Every AP-difference interval spans zero. LightGBM's top-100 delta interval is positive (+1.0 to +17.52 percentage points), conditional on the selected fits. Its F1 and P@500 intervals span zero. The current evidence supports exploring the smaller inspection budget, with independent evaluation needed to estimate the gain after configuration selection.

Detected-near-component sensitivity (exclude components containing multiple distinct histories from OOF evaluation, with models fixed).

| Candidate | Filtered AP | Filtered ROC-AUC |
|---|---:|---:|
| hgb_full_reference | 0.2853 | 0.7283 |
| xgb_full_shallow | 0.2862 | 0.7341 |
| lgb_full_leaves | 0.2914 | 0.7318 |
| cat_full_leaves | 0.2899 | 0.7342 |

## Inspection-budget and matched-recall comparison

At fixed budget each consumer is counted once. Recall is the fraction of the 1,865 proxy positives inspected. At matched recall, the ranked prefix stops at the first consumer reaching the required proxy-positive count, with deterministic ties. These are retrospective attainable ranking points; operational thresholds would require new calibration.

| Candidate | TP / FP / FN @100 | TP / FP / FN @500 | Recall @100 | Recall @500 |
|---|---|---|---:|---:|
| hgb_full_reference | 64 / 36 / 1801 | 266 / 234 / 1599 | 3.4% | 14.3% |
| xgb_full_shallow | 67 / 33 / 1798 | 265 / 235 / 1600 | 3.6% | 14.2% |
| lgb_full_leaves | 75 / 25 / 1790 | 264 / 236 / 1601 | 4.0% | 14.2% |
| cat_full_leaves | 70 / 30 / 1795 | 271 / 229 / 1594 | 3.8% | 14.5% |

| Candidate | Target recall | Inspections | FP | Precision |
|---|---:|---:|---:|---:|
| hgb_full_reference | 20.0% | 831 | 458 | 44.9% |
| hgb_full_reference | 35.0% | 2114 | 1461 | 30.9% |
| hgb_full_reference | 50.0% | 4370 | 3437 | 21.4% |
| hgb_full_reference | 36.1% | 2212 | 1539 | 30.4% |
| xgb_full_shallow | 20.0% | 846 | 473 | 44.1% |
| xgb_full_shallow | 35.0% | 2034 | 1381 | 32.1% |
| xgb_full_shallow | 50.0% | 4267 | 3334 | 21.9% |
| xgb_full_shallow | 36.1% | 2138 | 1465 | 31.5% |
| lgb_full_leaves | 20.0% | 807 | 434 | 46.2% |
| lgb_full_leaves | 35.0% | 2042 | 1389 | 32.0% |
| lgb_full_leaves | 50.0% | 4395 | 3462 | 21.2% |
| lgb_full_leaves | 36.1% | 2181 | 1508 | 30.9% |
| cat_full_leaves | 20.0% | 807 | 434 | 46.2% |
| cat_full_leaves | 35.0% | 2058 | 1405 | 31.7% |
| cat_full_leaves | 50.0% | 4231 | 3298 | 22.1% |
| cat_full_leaves | 36.1% | 2163 | 1490 | 31.1% |

At HGB's pooled recall of 36.1%, LightGBM needs 2,181 inspections versus HGB's 2,212, saving 31 false positives. CatBoost and XGBoost save 49 and 74 false positives respectively at that recall. At 50% recall, CatBoost has the fewest false positives among these four rankers (3,298, versus HGB's 3,437), while the AP-winning LightGBM needs 25 more inspections than HGB. The preferred ranker therefore depends on inspection capacity and recall.

## Feature reliance and error patterns

Permutation importance measures the AP loss after independently shuffling one held-out-fold feature three times, averaged over the three folds. Correlated features can substitute for one another; shuffling can break physically meaningful feature combinations. The scores describe predictive reliance, not causation. Representation ablations above provide the complementary group-removal evidence.

| Candidate | Largest five mean permutation AP drops |
|---|---|
| hgb_full_reference | max_missing_streak (+0.0888), missing_reading_count (+0.0605), std_consumption (+0.0412), trend_slope (+0.0356), relative_daily_change (+0.0338) |
| xgb_full_shallow | max_missing_streak (+0.0801), missing_reading_count (+0.0595), std_consumption (+0.0402), trend_slope (+0.0315), relative_daily_change (+0.0302) |
| lgb_full_leaves | max_missing_streak (+0.0569), trend_slope (+0.0487), relative_daily_change (+0.0352), missing_reading_count (+0.0351), std_consumption (+0.0249) |
| cat_full_leaves | trend_slope (+0.0849), max_missing_streak (+0.0631), relative_daily_change (+0.0320), monthly_cv (+0.0200), half_period_drop_ratio (+0.0196) |

Error slices apply each candidate's pooled OOF threshold. High-load denotes the upper 10% of pooled inner mean consumption (descriptive boundary), gap and zero streaks use 30 days, and low coverage uses 75%. Counts and rates use proxy labels.

| Model | Slice | N / positives | FP / FN | FPR | Recall |
|---|---|---:|---:|---:|---:|
| hgb_full_reference | long_gap | 9004 / 992 | 921 / 576 | 11.5% | 41.9% |
| hgb_full_reference | short_gap | 12441 / 873 | 618 / 616 | 5.3% | 29.4% |
| hgb_full_reference | long_zero | 3335 / 219 | 160 / 158 | 5.1% | 27.9% |
| hgb_full_reference | short_zero | 18110 / 1646 | 1379 / 1034 | 8.4% | 37.2% |
| hgb_full_reference | all_observed_zero | 336 / 11 | 1 / 11 | 0.3% | 0.0% |
| hgb_full_reference | high_load | 2145 / 533 | 819 / 128 | 50.8% | 76.0% |
| hgb_full_reference | other_load | 19300 / 1332 | 720 / 1064 | 4.0% | 20.1% |
| hgb_full_reference | low_coverage | 365 / 61 | 82 / 22 | 27.0% | 63.9% |
| hgb_full_reference | high_coverage | 21080 / 1804 | 1457 / 1170 | 7.6% | 35.1% |
| lgb_full_leaves | long_gap | 9004 / 992 | 716 / 605 | 8.9% | 39.0% |
| lgb_full_leaves | short_gap | 12441 / 873 | 530 / 631 | 4.6% | 27.7% |
| lgb_full_leaves | long_zero | 3335 / 219 | 123 / 159 | 3.9% | 27.4% |
| lgb_full_leaves | short_zero | 18110 / 1646 | 1123 / 1077 | 6.8% | 34.6% |
| lgb_full_leaves | all_observed_zero | 336 / 11 | 0 / 11 | 0.0% | 0.0% |
| lgb_full_leaves | high_load | 2145 / 533 | 650 / 161 | 40.3% | 69.8% |
| lgb_full_leaves | other_load | 19300 / 1332 | 596 / 1075 | 3.3% | 19.3% |
| lgb_full_leaves | low_coverage | 365 / 61 | 63 / 22 | 20.7% | 63.9% |
| lgb_full_leaves | high_coverage | 21080 / 1804 | 1183 / 1214 | 6.1% | 32.7% |

| Model | Outcome | Mean-load median | Missing-streak median | Zero-streak median | Missing-ratio median |
|---|---|---:|---:|---:|---:|
| hgb_full_reference | TP | 23.4575 | 60.0000 | 0.0000 | 0.1671 |
| hgb_full_reference | FP | 18.8014 | 60.0000 | 0.0000 | 0.1671 |
| hgb_full_reference | TN | 5.4883 | 4.0000 | 0.0000 | 0.0192 |
| hgb_full_reference | FN | 7.2852 | 16.5000 | 0.0000 | 0.0672 |
| lgb_full_leaves | TP | 22.9752 | 60.0000 | 0.0000 | 0.1671 |
| lgb_full_leaves | FP | 18.4861 | 60.0000 | 0.0000 | 0.1671 |
| lgb_full_leaves | TN | 5.5686 | 4.0000 | 0.0000 | 0.0192 |
| lgb_full_leaves | FN | 7.5006 | 18.5000 | 0.0000 | 0.0794 |

Missingness remains a strong source of predictive information. Removing explicit missingness reduces AP and the maximum missing streak has the largest mean permutation AP drop in the LightGBM winner (0.0569). Trend slope is also important (0.0487). Whether this reliance reflects consumption behavior, collection conditions or proxy-label ascertainment remains unresolved.

At the selected thresholds, LightGBM reduces high-load FPR from 50.8% to 40.3% and long-gap FPR from 11.5% to 8.9%. Recall also decreases in those slices. Overall there are 293 fewer false positives and 44 additional false negatives. Both models miss all 11 all-observed-zero proxy positives. The LightGBM false positives have a median missing streak of 60 days and median consumption 18.49 in the source's undocumented units, compared with 4 days and 5.57 for true negatives. False negatives have lower median consumption (7.50) and shorter gaps (18.5 days) than true positives (22.98 and 60 days). These patterns identify persistent errors worth targeting with independently reviewed cases.

## Recommended Optuna search spaces (next phase, approval required)

Use the same inner history-component folds, rank by pooled AP, retain P@100 and P@500 as reported secondary objectives, and report matched recall, subgroup error and selection uncertainty. Limit searches in advance, persist each completed trial, and use nested group cross-validation within the existing development cohort if estimating tuning performance. No confirmation, historical holdout or external scores should inform search. A genuinely independent adjudicated cohort is needed for prospective evaluation.

Prioritize the full-feature LightGBM region around 7–31 leaves, learning rates 0.015–0.06, 40–100 minimum child samples and stronger regularization. Include shallow XGBoost and leaf-wise CatBoost as competing arms, with unweighted settings as starting points. The larger search spaces below permit controlled exploration outside those regions.

| Family | Search parameters |
|---|---|
| XGBoost | n_estimators 150–1,200; learning_rate log 0.01–0.15; max_depth 2–7; min_child_weight log 1–40; reg_lambda log 0.1–100; reg_alpha log 0.0001–10; subsample and colsample_bytree 0.65–1; gamma 0–3; optional lossguide max_leaves 8–63 |
| LightGBM | n_estimators 150–1,200; learning_rate log 0.01–0.15; max_depth 3–8; num_leaves 7–63 constrained by depth; min_child_samples 15–150; reg_lambda log 0.1–100; reg_alpha log 0.0001–10; subsample and colsample_bytree 0.65–1; subsample_freq 1 |
| CatBoost | iterations 200–1,200; learning_rate log 0.01–0.15; depth 3–8; l2_leaf_reg log 1–100; random_strength log 0.01–5; Bernoulli subsample 0.65–1; CPU rsm 0.65–1; symmetric trees or Lossguide max_leaves 8–63 with min_data_in_leaf 10–100 |
| All | Full, consumption-only, without explicit missingness as registered views; positive weight multiplier 1–5 (log), plus balanced as categorical reference; no resampling across groups |

Start with approximately 30 trials per family and persist a local SQLite Optuna study plus per-fold OOF predictions. The search is a proposed Phase 7.2B, not executed here. For much broader or sequence-based experiments, transfer only authorized local inputs and pinned source to a private GPU notebook, preserve manifest SHA-256 and the same folds, and record GPU model, package versions, seed and runtime. Run CPU/GPU parity checks on development before increasing trials. Given SGCC redistribution uncertainty keep consumer-level data private.

## Reproduction and artifacts

Run from the repository root. Create an isolated virtual environment, then use the pinned package list. The Anaconda host needed the base pip's --python option because its venv ensurepip bootstrap failed. The actual run used that option with the PyPI index.

```powershell
python -m venv --without-pip scratch/phase72-env
python -m pip --python scratch/phase72-env/Scripts/python.exe install -r requirements-research-7-2a.txt
$env:OMP_NUM_THREADS='2'
$env:OPENBLAS_NUM_THREADS='2'
$env:MKL_NUM_THREADS='2'
& ./scratch/phase72-env/Scripts/python.exe -B -m src.detection.research_phase_7_2a --run-id phase-7-2a-reproduction --threads 2 --seconds 7200
& ./scratch/phase72-env/Scripts/python.exe -B -m unittest tests.test_research_phase_7_2a -v
```

Results and checkpoints live in the private [run directory](../artifacts/ml-research/phase-7-2a-benchmark/). Use matching frozen local Phase 7.1 and Phase 6.1 artifacts. Resume the same run ID only with identical runner and configuration. The run saves one joblib model per completed fold and final all-inner models for the family AP winners and reference (with ordered feature names, training specification and development-selected thresholds). These final artifacts are research fits; all reported metrics come from OOF predictions. Files include:

- [results.json](../artifacts/ml-research/phase-7-2a-benchmark/results.json), [config.json](../artifacts/ml-research/phase-7-2a-benchmark/config.json), [selection.json](../artifacts/ml-research/phase-7-2a-benchmark/selection.json), [resources.json](../artifacts/ml-research/phase-7-2a-benchmark/resources.json).
- OOF predictions, compressed per-fold predictions and fits, permutation importance and outcome feature medians.
- Seven focused regression tests passed in the isolated environment. The combined Phase 7.1 and 7.2A focused suite passed eleven tests in the existing environment. Independent verification recomputed pooled and fold AP, ROC-AUC, F1, confusion counts and precision budgets from predictions, checked checkpoint parity and source hashes, verified AP selection and reloaded the selected final artifacts.

Production scoring, frontend, raw datasets and previous research outputs were preserved. Further training awaits approval.
