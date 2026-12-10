# Phase 6.1 ML research foundation

## Scope and reproduction

Phase 6.1 evaluates the existing statistical detector and Isolation Forest offline. The original seed-42 cohort, production models, feature caches, benchmark JSON, rankings and dashboard routes remain in place. The research run has its own output directory under `artifacts/ml-research/`, which Git ignores because it contains consumer identifiers and labels.

```powershell
python -B -m src.detection.research_phase_6_1 --run-id phase-6-1-results --primary-cutoff 2016-10-31 --external-cutoff 2015-12-31 --days 365 --min-valid-days 30 --min-coverage 0.50
```

Use a unique run ID for a reproduction. The runner writes its configuration before extracting features or scoring. The cutoff dates were chosen from the documented endpoints of the two source datasets before examining research performance. The fixed windows are 2015-11-02 through 2016-10-31 for Dataset A and 2015-01-01 through 2015-12-31 for Dataset B, inclusive. All feature inputs come from those windows. The data provides no ingestion timestamps, so the cutoff applies to the date stamped on a reading.

## Data and design

- **Calendar and coverage.** The feature cache uses a complete daily calendar. Dates absent from the source header and values missing, malformed or nonfinite at an available date occupy missing slots. Zeros and negative values remain observations. Calendar days and valid days are separate. Eligibility requires a binary label, a usable ID, at least 30 valid days and at least 50% coverage. At 365 days the effective minimum is 183 valid days. Exclusion reasons are mutually exclusive and use invalid ID, invalid label, insufficient valid days and below minimum coverage in that order.
- **Grouping.** The fingerprint hashes a chronological missingness mask and canonical little-endian float64 values, with zero signs normalized and missing slots represented separately from measured zeros. Consumer IDs and labels are omitted from the hash. The primary split uses 20 seed-42 stratified group folds allocated 14 train, 3 validation and 3 holdout. It checks disjoint history groups and consumer IDs. Conflicting binary labels are audited on retained raw IDs, including rows later excluded for coverage. Eligible conflicting rows stay grouped and keep their original labels. Dataset B is scored separately. Cross-source hash comparisons describe equality of input vectors at relative positions in the two windows and cannot establish common identities.
- **Schema.** Both legacy production feature CSVs have 26 inputs and omit `total_days`. The current extractor returns 27, including `total_days`. The production pipeline loads any existing CSV at its expected path, so the historical artifact cannot establish when or why the column was added. The research schema `calendar-profile-v1` pins all 27 names and their order. Its manifest records the dataset and extractor SHA-256 hashes, window and eligibility parameters, software versions and cache checksum. Incompatible or incomplete caches fail explicitly. No production cache is migrated.
- **Window dependence.** Valid, zero, missing, negative and high-outlier counts accumulate with exposure. Maximum zero and missing streaks also depend on window length and padding. The fixed horizon harmonizes exposure and makes `total_days` constant. Valid days and missing days still reflect coverage, and their ratios are redundant with the counts in a fixed window. The extractor's half-period change, normalized slope and month-of-year variability also depend on which dates are included. Existing formulas are preserved, including the high-reading count's numerical cutoff of 1,000 in source scale. Physical units remain undocumented.
- **Fit and selection.** The weighted statistical baseline uses its existing weights and training quantiles. Isolation Forest uses 100 trees, automatic sample size, contamination 0.085 and seed 42. Its median imputer, robust scaler and score bounds are fitted on training only. Each threshold maximizes validation F1 over 0.10 to 0.90 in 0.01 increments, with the lowest cutoff winning ties. Settings and thresholds are frozen before scoring holdout and external consumers. The model code retains its existing score clipping and rounding.
- **Metrics.** The budgets are 50, 100 and 250 consumers per evaluation cohort, with descending score and consumer ID as the tie-breaker. Recall@K is the fraction of the cohort's proxy positives included in the top K. Average precision and trapezoidal PR-AUC are computed separately. Percentile intervals use 500 resamples of history groups with replacement within each evaluation cohort, holding fitted models and thresholds fixed. Both models use the same draws for paired intervals. Bootstrap groups carry all their consumers and are weighted by draw count. The intervals quantify evaluation sample uncertainty conditional on this fit, with no correction for multiple metrics. Holdout AP difference is the primary comparison.

## Phase 5.1 checkpoint proposal

The pre-existing tree contained 20 unstaged tracked modifications and 76 visible untracked paths. The inventory covered source and static assets, documentation, tests, dependency declarations and lockfiles, the raw and derived datasets, saved models, generated reports and screenshots, local configuration, and development caches. The new ignore exception reveals two previously hidden frontend source files, `frontend/src/lib/api.ts` and `frontend/src/lib/navigation.ts`. `frontend/AGENTS.md` is the Next.js-generated project instruction file intended for source control. A pattern scan of checkpoint candidate paths found no matches for common private-key, AWS access-key, GitHub token or OpenAI key forms. This is a limited credential check.

- Propose a dedicated Phase 5.1 source checkpoint using the existing tracked app, source, tests, requirements and docs changes plus the new application source, tests, frontend assets, project config and lockfile, and status handoff. Include the two formerly hidden TypeScript files and the reviewed ignore protections. Treat the tracked Phase 8 report edit as an explicit documentation candidate. The local `.streamlit/config.toml` candidate contains the server headless and browser usage-statistics settings.
- Keep `.env`, Streamlit credentials and secrets, raw and derived consumer data, trained model files, generated evaluation artifacts, screenshots, PDFs, databases, logs, `node_modules`, virtual environments, `.next`, TypeScript build info, bytecode and scratch output out of the checkpoint. The Git index remains untouched. Existing whitespace findings in the dirty worktree belong to the pre-existing Phase 5.1 changes.
- After approval, stage only the reviewed paths and verify the staged names, sizes and diff. Keep the three Phase 6.1 research modules, regression test and report for a separate checkpoint. The Phase 6.1 report exception in `.gitignore` belongs with that separate checkpoint. No checkpoint has been committed.

## Phase 6.1 files

| File | Change |
|---|---|
| `.gitignore` | Protect credentials and local experiment output, recover frontend library source, and allow this report |
| `src/detection/research_data.py` | Fixed calendar, coverage and label audit, versioned cache and grouped split |
| `src/detection/research_evaluation.py` | Metric definitions and paired group bootstrap |
| `src/detection/research_phase_6_1.py` | Standalone runner, manifests, existing-model fit and output isolation |
| `tests/test_research_phase_6_1.py` | Group separation, cutoff enforcement, cache invalidation and train-only preprocessing tests |
| `reports/phase_6_1_ml_research.md` | Methodology, results, verification and checkpoint proposal |

## Interpretation limits

`FLAG` and `CHK_STATE` are undated consumer-level proxy labels. The study supports retrospective ranking against those labels. It cannot establish prospective performance, early detection, incident timing, confirmed theft or physical units. The same source datasets and previous holdout and external aggregates were already inspected, and the new holdout can contain old holdout consumers. The new run is a controlled comparison over previously exposed sources. Calendar, coverage, grouping and feature-schema changes prevent attributing any difference from the historical results to model quality. Dataset B has different measurement and label policies and a different observation period. Its outcome remains descriptive transfer evidence.

## Verification

- `python -B -m unittest discover tests -v` ran **162 tests in 18.005 seconds**, all passing. The initial sandboxed run failed on Windows temporary-file and worker-pipe permissions. The unrestricted rerun passed.
- `node node_modules/typescript/bin/tsc --noEmit --incremental false` passed in the existing frontend, without emitting build information.
- `npm.cmd run build` passed on an isolated copy. The build compiled in **28.7 seconds**, completed its TypeScript stage in **9.1 seconds**, and generated all **seven** app routes plus framework support routes. A hash comparison matched all 31 copied source, public asset and configuration files to the frontend. The first isolated build attempt could not resolve dependencies through a junction. With a real copy, compilation passed, and the unrestricted retry resolved Windows worker-spawn permissions. The live frontend build output was outside the isolated build directory.
- The first experiment attempt stopped before validation or holdout scoring because Windows blocked the Isolation Forest worker pipe. The completed run uses the same prespecified settings under an approved execution outside that restriction. The incomplete run has no evaluation results.

## Results

### Coverage and history groups

| Audit | Dataset A | Dataset B |
|---|---:|---:|
| Raw rows | 42,372 | 9,957 |
| Eligible consumers | 42,140 (99.45%) | 9,513 (95.54%) |
| Excluded, including missing IDs | 232 | 444 |
| Missing consumer ID | 0 | 1 |
| Fewer than 30 valid days | 57 | 14 |
| At least 30 valid days but below 50% coverage | 175 | 429 |
| Date columns in window | 364 | 365 |
| Median valid days | 356 | 334 |
| Distinct histories among retained IDs | 40,290 | 9,310 |
| Rows beyond the first per identical history | 2,082 | 646 |
| Identical-history groups with both labels | 7 | 5 |
| Consumers in those conflicting groups | 1,652 | 563 |
| Eligible history groups with both labels | 5 | 5 |

Dataset A is missing the September 18, 2016 date column. It occupies a missing slot for all consumers. Dataset B has every expected date column, although individual records have missing values. There were zero invalid labels among rows with valid IDs. The largest eligible identical-history groups contain 784 consumers in A (20 positives) and 471 in B (12 positives). Every observed day in those two histories is zero. They illustrate why consumer-level resampling would overstate the amount of independent information.

| Partition | Consumers | History groups | Proxy positives | Proxy prevalence |
|---|---:|---:|---:|---:|
| A train | 28,765 | 27,620 | 2,426 | 8.43% |
| A validation | 7,045 | 6,243 | 526 | 7.47% |
| A holdout | 6,330 | 6,242 | 583 | 9.21% |
| B external | 9,513 | 8,908 | 1,199 | 12.60% |

The primary allocation was **68.26% / 16.72% / 15.02%**. Consumer-ID and history-group overlap across the three primary partitions were both zero. The eligible external cohort shared zero literal IDs and zero window-history vectors with eligible primary consumers. The historical seed-42 split is recorded separately as **29,660 / 6,356 / 6,356**, with exact holdout ID agreement with production rankings. **908** consumers occur in both the historical and research holdouts.

### Discrimination and decisions

Validation selected **0.10** for statistical scoring (validation F1 **0.1432**) and **0.58** for Isolation Forest (validation F1 **0.1795**). Both cutoffs were applied unchanged to A holdout and B external. Confusion counts are ordered TN / FP / FN / TP.

| Cohort | Detector | ROC-AUC | AP | Trapezoidal PR-AUC | Precision | Recall | F1 | FPR | Confusion counts |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| A holdout | Statistical | 0.5076 | 0.0871 | 0.0866 | 0.0999 | 0.6535 | 0.1734 | 0.5970 | 2,316 / 3,431 / 202 / 381 |
| A holdout | Isolation Forest | 0.6093 | 0.1735 | 0.1896 | 0.2252 | 0.1904 | 0.2063 | 0.0665 | 5,365 / 382 / 472 / 111 |
| B external | Statistical | 0.5741 | 0.1332 | 0.1328 | 0.1610 | 0.6080 | 0.2545 | 0.4571 | 4,514 / 3,800 / 470 / 729 |
| B external | Isolation Forest | 0.6917 | 0.2753 | 0.3036 | 0.3213 | 0.3503 | 0.3352 | 0.1067 | 7,427 / 887 / 779 / 420 |

| Cohort | Detector | Precision@50 | Recall@50 | Precision@100 | Recall@100 | Precision@250 | Recall@250 |
|---|---|---:|---:|---:|---:|---:|---:|
| A holdout | Statistical | 0.1000 | 0.0086 | 0.0600 | 0.0103 | 0.0320 | 0.0137 |
| A holdout | Isolation Forest | 0.5400 | 0.0463 | 0.4700 | 0.0806 | 0.3000 | 0.1286 |
| B external | Statistical | 0.0200 | 0.0008 | 0.0400 | 0.0033 | 0.0880 | 0.0183 |
| B external | Isolation Forest | 0.4200 | 0.0175 | 0.4500 | 0.0375 | 0.4760 | 0.0992 |

| Cohort | Statistical AP 95% CI | Isolation Forest AP 95% CI | Paired AP difference 95% CI |
|---|---|---|---|
| A holdout | [0.0797, 0.0963] | [0.1489, 0.2031] | **[+0.0637, +0.1117]** |
| B external | [0.1074, 0.1593] | [0.2436, 0.3074] | [+0.1202, +0.1643] |

The prespecified AP comparison supports higher Isolation Forest ranking performance against the statistical baseline on the research holdout. At its frozen threshold, the forest has higher precision and lower recall than the baseline. Its top 100 includes 47 of the 583 holdout proxy positives. Each cohort completed all 500 bootstrap draws. The full individual and paired 95% intervals for all reported metrics are in [results.json](../artifacts/ml-research/phase-6-1-results/results.json). I independently reproduced the validation threshold choices and both detectors' ROC-AUC, AP, trapezoidal PR-AUC, F1 and confusion counts from the saved scores.

### Run record and artifacts

The completed run began **2026-12-10 14:37:03 UTC** and ended **15:58:25 UTC**. The runner recorded **120.5 s** for extraction and historical split reconstruction, **4,709.8 s** for grouped splitting, fitting and validation threshold selection, and **52.0 s** for scoring and bootstrapping, for **4,882.4 s** total elapsed time. The environment used Python 3.13.9, scikit-learn 1.7.2, pandas 2.3.3, NumPy 2.3.5 and joblib 1.5.2.

- [Frozen configuration](../artifacts/ml-research/phase-6-1-results/config.json) and [validation thresholds](../artifacts/ml-research/phase-6-1-results/frozen_thresholds.json).
- Primary and external feature caches with hash-checked sidecars. [Primary provenance](../artifacts/ml-research/phase-6-1-results/primary_features.json) · [External provenance](../artifacts/ml-research/phase-6-1-results/external_features.json)
- Consumer manifests with eligibility, label, history hash and split, plus the reconstructed historical split. [Primary split](../artifacts/ml-research/phase-6-1-results/primary_split.csv) · [External manifest](../artifacts/ml-research/phase-6-1-results/external_manifest.csv) · [Historical split](../artifacts/ml-research/phase-6-1-results/historical_seed42_split.csv)
- Both model scores and labels for every eligible consumer across all three primary partitions and the external cohort. Excluded consumers with usable IDs are enumerated in the manifests. [Primary scores](../artifacts/ml-research/phase-6-1-results/primary_scores.csv) · [External scores](../artifacts/ml-research/phase-6-1-results/external_scores.csv)
- Research-only serialized detectors are stored alongside the metrics. [Statistical](../artifacts/ml-research/phase-6-1-results/statistical.joblib) · [Isolation Forest](../artifacts/ml-research/phase-6-1-results/isolation_forest.joblib)
