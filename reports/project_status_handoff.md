# GridGuard AI — Project Status Handoff

## Phase 12 · Final software audit · 2 January 2027

**Phase 11.1 accepted at `e216824`. Phase 11 closed.** The local software prototype is complete for demonstration and research review. No release tag is authorized. Await explicit final approval before tagging. Production use, model promotion and physical hardware acceptance remain separate, unresolved decisions.

Start with the [completion report](phase_12_completion.md), [setup and shutdown guide](../docs/setup.md), [demonstration](../docs/demo.md), [architecture](../docs/architecture.md), [data and ML tables](../docs/evidence.md), [bench checklist](../docs/hardware.md) and [interview guide](../docs/interview.md). The [README](../README.md) includes three reviewed production-build captures. Keep full screenshot sets, browser profiles, packets, individual records, reports and SQLite files local. Earlier entries below are historical. Their proposal and approval language describes those checkpoints.

### Verification and operating limits

- The provisioned suites passed 468 application and 119 isolated research tests with no skips. A new data-free application environment passed 447 tests with 21 explicit skips. Three API checks now use synthetic temporary files. The raw-pair check verifies both frozen hashes when data are present.
- All ten frontend tests, strict lint, standalone TypeScript and production build passed. Chrome covered 11 routes in two themes at three sizes. Direct loopback checks exercised 33 protected GET contracts. The shared key does not secure legacy endpoints. Never expose this stack to a network.
- The four-meter AC exercise survived a stop and restart. An eight-meter, ten-second outage lost 55 of 128 scheduled readings at the default allowance. All 192 paired simulations agreed with offline rankings, including noisy errors and 96 missing or skewed abstentions. Readable history cannot prove a live broker.
- The [read-only verifier](../tools/verify_archives.py) checked 98 research pins, seven development tables, nine final tables, CEEW input hashes, earlier electrical archives, the diagnostic design lock and 97 files across three validation manifests. Git checkout rules preserve the original frozen bytes, including the last line ending of one research source. Never normalize pinned files, rerun the sealed evaluation or overwrite private results.
- Both ML confirmation tracks failed. The clean blend's AP was .31203 for 365 days and .50007 for 1,035 days. No independent prospective or field theft claim is supported. Keep CEEW, synthetic AC, mock and physical DC, operational screening and offline predictions separate.
- Three development-only npm patches cleared live audit findings. Pre-existing PyTorch, LightGBM and Pillow advisories remain in isolated research pins. The user authorized publishing the reviewed Phase 12 changes with those limitations recorded. Use only trusted inputs. Separate dependency remediation requires a new validated environment while retaining the original evidence.
- Both ESP32 images built. The host test used shared C++ and a TLS broker. No physical board was flashed. Validate wiring, reference accuracy, network and clock behavior, NVS continuity, outages and power loss on an isolated current-limited DC bench. Never connect this prototype to mains.

Examples matching local consumer identifiers were removed from the current documentation, report generator and tests. Historical commits still contain those examples. Keep dataset identifiers out of future examples.

Use the [current regression commands](../docs/setup.md#regression-checks) and [permanent Git workflow](../AGENTS.md). Routine publication of the reviewed files gives no permission to create a tag or distribute raw inputs, model files or diagnostic exports.

## Historical Phase 6 checkpoint and local provisioning

Phase 6.6 remains the operational application baseline. Phase 7.10 adds the [ML Research Lab](http://127.0.0.1:3000/research) to the eight dashboards. Follow the [local startup guide](phase_7_9_research_api.md#using-the-local-api) for the private archive, API key and loopback servers. The other dashboards can run without a research key. Provision authorized operational SGCC rankings and feature tables locally under data/processed (consumer_anomaly_rankings.csv, features_dataset_a.csv and features_dataset_b.csv).

Under artifacts/ml-research/phase-6-5a-evidence, provision sgcc_cases.json, ceew_cases.json and ceew_telemetry_gaps.json. Under phase-6-4c-baselines, provision the four validation prediction CSVs covering both districts and both chronological and household-grouped tracks. Use matching outputs from the documented runs. Missing inputs produce unavailable evidence. To regenerate evidence, follow the Phase 6.5A report and retain the Phase 6.1 SGCC feature/split outputs, Phase 6.2 frozen classifier and validation outputs, and the Phase 6.4B and 6.4C CEEW inputs and outputs.

FastAPI requires write access to database/ for local SQLite review history. Preserve the database independently of Git. SGCC redistribution terms remain unresolved. CEEW v2.0 is documented as CC0, while this repository keeps downloads and case-level derivatives local. Exact reproduction depends on access to matching local inputs and frozen artifacts.

## Phase 11.1 dashboard verification — 1 January 2027

[Phase 11.1 engineering report and reproduction steps](phase_11_1_dashboard_verification.md) · [Telemetry API contract](phase_11_telemetry_contract.md) · [Local browser evidence](../artifacts/ui-review/phase11.1/)

Phase 11 at `d87b4d8` introduced the Grid Command Center, simulated telemetry, theme switch and in-memory operator access. Phase 11.1 retains the semantic theme migration across all 11 routes. It fixes narrow-screen layout, session isolation, sparse measurements, diagnostic pagination and stale snapshots. The four-meter authenticated loopback pipeline ran with the existing journal and diagnostic worker. No model, electrical or operational scoring changes were made.

Authenticated Chrome verification passed 66 combinations across dark and light themes at 1440 × 960, 820 × 1180 and 390 × 844. Reports matched the API for quiet and insufficient-evidence windows. Key rejection, lock, reload, device switching, network loss and recovery, CEEW gaps, simulated zero versus missing load and the frozen confirmation metrics were checked. The health badge can lag network changes by a polling cycle. Browser emulation does not validate physical hardware.

ESLint had zero errors or warnings. All 10 frontend tests, standalone TypeScript and the production build passed. All 587 Python tests passed using the [documented split](phase_10_5_iot_validation.md#verification-and-handoff) of 468 application and 119 research tests. The application environment provides Paho. The research and diagnostic locks, 98 research pins and 97 files in three diagnostic manifests matched. Keep the original verification evidence, database files, credentials and screenshots out of Git. **Phase 11.1 accepted. Phase 11 closed.**

[Phase 7.8](phase_7_8_final_evaluation.md) remains accepted and the optimization cycle is closed. **Neither confirmation track passed.** Both frozen Phase 7.3B blends and the MiniROCKET reference remain for offline research only. Do not repeat the evaluation or retune the models.

## Permanent Git workflow

Follow [AGENTS.md](../AGENTS.md) after every completed phase. The standing authorization below supersedes earlier phase-specific Git holds. Keep approval gates for subsequent phases.

1. Run focused tests and relevant regressions with existing dependencies. Check affected frozen inputs without retraining or replacing archives. Resolve failures first.
2. Inspect the working tree, both diffs, untracked candidates and the live tip of `origin/main`. Review all outgoing commits and files for credentials, authorization keys, sensitive information, restricted datasets and oversized files. Preserve unrelated changes.
3. Update the engineering documentation and this handoff with results, reproduction steps, limitations and approval boundaries.
4. Stage only reviewed paths. Keep environment files, virtual environments, caches, raw data, private exports and generated archives local. Verify staged paths, `git diff --cached` and `git diff --cached --check`.
5. Make a descriptive phase-specific local commit. Inspect `git log -1`, `git show --stat HEAD` and `git status --short --branch`.
6. The user authorizes a routine fast-forward `git push origin main` from local `main` after successful verification. Stop and report a security concern or push conflict. Never force-push or rewrite history.
7. Compare `git rev-parse HEAD`, `git rev-parse origin/main` and `git ls-remote --heads origin refs/heads/main`. Report the hash, message, push and synchronization status, and any uncommitted files. State when the working tree is clean.

## Historical workspace review

**Purpose:** Give another AI assistant enough verified context about the project to assess its current state and suggest useful next prompts.

**Workspace review date:** 2026-12-09  
**Project version in settings:** `0.1.0-alpha`  
**Validation:** `python -m unittest discover tests -v` — 144 tests passed after installing the already-declared `reportlab` dependency.

> This review describes the working tree on 9 December 2026. See the latest phase entry for the current verification results.

## Phase 6.4C handoff — Indian smart-meter ML baselines

The isolated CEEW experiment used the local Phase 6.4B features and audited chronological and meter-grouped manifests. Ridge had the lowest pooled test MAE in all four comparisons: Bareilly **1.030 / 1.441 kWh** and Mathura **0.545 / 0.565 kWh** (chronological / grouped). Bareilly chronological persistence led on seasonal MASE. Grouped Mathura covered only 34 common test targets across six meters.

Robust deviation, Isolation Forest and forecast residual shortlists were compared using validation-frozen budgets of 163 / 32 for Bareilly and 15 / 4 for Mathura. Scores and case context support review of unusual meter-days. The data has no independently verified anomaly, outage or theft labels, and ranking agreement provides no estimate of detection accuracy. Preserve the forecast coverage and ambiguity in any future investigation panel. The SGCC pipeline, Phase 6.2 reference, and Phase 6.3 and 6.4B artifacts remain separate.

The 385-second run and five passing focused tests are documented with reproduction commands and local artifact links. The next research decision is whether to evaluate a fixed shortlist with independent utility evidence and blinded review. [Phase 6.4C report](phase_6_4c_ceew_ml_baselines.md)

## Phase 6.4A handoff — Indian smart-meter feasibility

The Phase 6.2 Histogram Gradient Boosting model remains the frozen research reference. Phase 6.3 results remain available in the [feature engineering report](phase_6_3_feature_engineering.md). Keep CEEW ingestion, diagnostics and outputs in a separate Indian telemetry research workspace, with no dependency on the SGCC supervised pipeline and no generated theft labels.

### Provenance and acquisition

CEEW's *High frequency smart meter data from two districts in India (Mathura and Bareilly)*, Harvard Dataverse v2.0, was released on 22 November 2021 under **CC0 1.0**. The official metadata lists eight unrestricted data files and a 4,436-byte README. The README is a file and field guide. It gives no timestamp offset, missing-value sentinel specification, or row-level interruption definition. Retain DOI, release version, file IDs, hashes and attribution in future outputs. The separate SGCC files still have unresolved redistribution terms. Keep their raw data and consumer-level derivatives out of public releases pending permission for the exact copies. [Dataverse release](https://doi.org/10.7910/DVN/GOCHJH) · [Official README](https://dataverse.harvard.edu/api/access/datafile/5425483) · [CEEW project report](https://www.ceew.in/publications/what-smart-meters-can-tell-us)

| Dataverse files | Bareilly | Mathura |
|---|---:|---:|
| 2019 intervals | 145.48 MB (TAB) | 175.49 MB (CSV) |
| 2020 intervals | 323.38 MB (CSV) | 182.63 MB (CSV) |
| 2021 intervals | 192.68 MB (CSV) | 27.26 MB (TAB) |
| Published daily aggregates | 1.01 MB (TAB) | 0.59 MB (TAB) |

The listed release totals **1,048,530,365 bytes** (1.05 GB decimal). Reserve **2–3 GB** for a later full working copy with partitioned outputs and temporary files. A first aggregate-only pilot would require about **1.60 MB** of input, and one interval file would require **27.26–323.38 MB** depending on the choice. Inspect actual start/end coverage per meter. A nominal year in a file name does not guarantee a complete year.

### Measurements and bounded sample findings

- Interval files expose `meter`, `x_Timestamp`, `t_kWh` (kWh), `z_Avg Voltage (Volt)` (V), `z_Avg Current (Amp)` (A), and `y_Freq (Hz)` (Hz). Daily files expose `meter`, `Date`, and `t_kWh`. Annexure 2 of the study describes more channels captured by the devices than the released interval schema contains. The released files have no direct active-power channel. Calculate interval-average kW as interval kWh divided by 0.05 hours only for a confirmed three-minute interval. Do not use voltage × current as active power.
- Two official 32 KiB byte-range interval previews yielded 661 Bareilly 2020 rows and 662 Mathura 2019 rows, one meter per file. Each prefix had a 180-second cadence with no duplicate keys, missing channel values or negative values. Respectively, 25 and 79 zero-energy rows had positive voltage, while 17 and 1 rows had all four numeric channels equal to zero. Voltage maxima were 258.36 and 272.98 V. These prefixes are convenience samples. CEEW reported roughly 15% data loss on average in its earlier study window and 3–33% by meter. Release-wide gaps, sentinels, duplicates and anomaly rates remain unverified.
- Sample timestamps had no offset. Preserve the source text and record `Asia/Kolkata` as a proposed assumption, pending confirmation. On one complete 480-interval day per district, summing interval energy matched the same meter/day in the published aggregates within floating-point rounding (Bareilly **4.990 kWh**, Mathura **5.252 kWh**). This supports interval energy and daily rollups for complete days. Timing at midnight and treatment of incomplete days still need broader reconciliation. [Study report, Sections 3.4 and 4 and Annexure 2](https://www.ceew.in/sites/default/files/ceew-study-on-what-can-smart-meters-tell-us-report.pdf)

### Proposed pipeline and diagnostic rules

1. Acquire only a size-approved pilot. Store raw reads and checksums under an isolated, ignored research path. Chunk-read files, retain provenance, and use `district + meter + timestamp` as the working key. Check identifier stability across releases and meter replacements, parse timestamps explicitly, and profile cadence, off-grid rows, conflicts, sentinels and abnormal readings. Collapse byte-equivalent observations only after preserving lineage and quarantine disagreements. Preserve separate per-channel validity flags, measured zeros, and missing slots.
2. Roll up local meter-days against the 480-slot calendar. Sum valid interval kWh and retain coverage counts, gap durations and conflict flags. Publish incomplete sums as observed partial energy. Start full-day comparisons with complete, conflict-free days. Reconcile across both districts, meter-years, incomplete days and midnight boundaries against the official aggregates. Keep sources and derivations identifiable.
3. Treat simultaneous zero voltage, current, frequency and energy in consecutive valid intervals as a **candidate interruption** until the publisher confirms zero encoding or independent logs corroborate it. Missing intervals remain **unknown supply**. Flag sustained low nonzero voltage using configurable limits and duration. CEEW's historical bands were 230 V ±6% and ±10%, which provide study baselines. Keep negative values, implausible combinations and extreme values for review. A missing interval or streak supports a telemetry-gap finding, while communications or hardware causation needs device diagnostics. Candidate interruptions and voltage deviations indicate conditions at the meter. Feeder cause or regulatory compliance needs corroborating evidence and applicable thresholds.
4. Flag unexplained reductions only on sufficiently covered, energized days against the meter's prior comparable baseline. Display outages, undervoltage, missing data, seasonal schedules, occupancy and meter changes as competing explanations. Telemetry supports the existence of a change. Occupancy, equipment failure, tampering, and theft require other evidence. The dataset provides no verified theft inspection labels.
5. In a future interactive investigation panel, align energy, voltage, current and frequency with coverage, baseline and diagnostic evidence. Show alternative explanations and their missing corroboration. Record human review, evidence, inspection dates and confirmed, ruled-out or inconclusive outcomes in a separate feedback record. Keep the original observations and proxy labels intact.

### Proposed Indian telemetry ML experiments

CEEW supports consumption forecasting, supply-quality analysis and unlabeled anomaly triage. Its many interval rows come from roughly 100 meters, so evidence across independent households is much smaller than the row count suggests. Partial meter-years and shared district events further limit generalization. The two daily aggregate files overlap the interval files and should be used for reconciliation or as an alternative resolution. They are not an independent evaluation cohort. [CEEW dataset](https://doi.org/10.7910/DVN/GOCHJH)

1. **Forecasting first.** After reconciling daily kWh and coverage, compare yesterday's value, the same weekday last week, and a trailing weekday median against a small pooled lag-and-calendar regression or boosted-tree model. Start with day-ahead daily kWh; add next-hour forecasting only if subdaily coverage supports it. Lagged electrical variables must be available at forecast issue time. Report MAE and seasonal MASE where its denominator is nonzero, household-level summaries, and coverage. For probabilistic forecasts, report pinball loss and empirical interval coverage. Stratify errors by district, supply availability and data completeness. Use causal forecast residuals as a separate anomaly ranking baseline. CEEW has been used in published forecasting research. [Forecasting precedent](https://doi.org/10.1145/3679240.3734632)
2. **Unsupervised anomaly triage.** Compare robust peer and within-household deviation scores and forecast residuals with an Isolation Forest fitted only on training windows. Score causal meter-day features for energy, voltage, current, frequency and coverage. Keep data-quality alerts separate from behavior rankings and run a sensitivity check with and without missingness features. Training data may contain atypical events. Calibrate alert volume on validation, freeze the review budget, and report alerts per meter-week, stability across folds, and review yield with a blinded sample of both high- and low-score cases. If event times are corroborated independently, report event-level precision, recall and detection delay by event type, using one-to-one matching. Use synthetic drops or gaps only as stress tests with known mechanisms. Avoid filling entire event spans based on a single detection, which can inflate scores. [Anomaly evaluation study](https://arxiv.org/abs/2109.05257)
3. **Autoencoder and self-supervision, conditional on baseline results.** Try a compact denoising autoencoder or temporal encoder on hourly patches before considering a deeper architecture. Fit normalization on training only. Give real missingness its own mask, apply synthetic masks only to observed training values, and compute masked reconstruction error only where the original value is known. Evaluate anomaly rankings against the simple baselines. For self-supervision, compare masked-patch or next-window pretraining against the same architecture trained from scratch on held-out forecasting and a low-data adaptation task. Use held-out loss or review yield to justify added complexity. Computationally this is feasible on a small pilot, but the small number of households and limited event evidence raise overfitting risk. [Masked time-series learning precedent](https://arxiv.org/abs/2211.14730)
4. **SGCC transfer as a separate compatibility experiment.** Reuse code and audit conventions first: causal windows, masks, split manifests, and evaluation. Do not apply the frozen SGCC Histogram Gradient Boosting classifier, its cutoff or its output semantics to CEEW. If a later experiment is warranted, compare CEEW-only pretraining or scratch training against source pretraining on deliberately aligned daily energy-only representations. Match windows, scaling, missingness and target budgets, keep CEEW evaluation households and periods out of pretraining and adaptation, and test on forecasting or independently adjudicated events. Treat negative transfer as a possible outcome. SGCC's unresolved redistribution rights, proxy labels and incompatible telemetry make supervised model transfer low priority.

**Split protocol.** For known-household forecasting, use forward-chaining with a final untouched future block and only past readings as context at each forecast origin. For unseen-household evaluation, reserve complete household groups, stratify by district where feasible, and score on a later overlapping coverage period. Group replacement meters by household when a documented mapping exists and report unresolved identity links. Freeze split manifests before making windows. Purge windows or events that straddle split boundaries where necessary to avoid overlapping targets and duplicate event evidence. Keep train-only feature scaling, imputation, feature selection and pretraining. Use validation for settings and thresholds, report both coverage and error, and resample whole households or temporal blocks for uncertainty. A district holdout can be a geographic-shift stress test if the periods overlap. It cannot establish national representativeness.

**Approval sequence.** Profile and reconcile a bounded pilot, publish split manifests and leakage checks, then run forecasting and anomaly baselines. Advance to compact representation learning only if it addresses a measured baseline shortfall. Use review labels to describe the reviewed phenomena. Theft accuracy and prospective theft detection remain unevaluable without dated, independently adjudicated utility outcomes and documented sampling of verified negatives.

Phase 6.4A used metadata, the README and bounded in-memory byte ranges only. No large files were downloaded. Pipeline, model training and frontend implementation await approval.

## Current handoff — Phase 6.1 accepted

**Status as of 2026-12-10.** The operational application includes the FastAPI service at `src/api/app.py`, the seven-route Next.js frontend, and the existing Streamlit entry point. The sections below retain the December 9 snapshot. The newer Phase 6.1 verification passed **162 Python tests**, a standalone frontend typecheck, and an isolated production build with all seven routes. The existing tracked streaming report revision records 10/10 scenario checks, including the communication blackout. That report was reviewed during checkpoint preparation without rerunning the scenario.

### Research benchmark

| Cohort and model | N | ROC-AUC | AP | Trapezoidal PR-AUC | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A holdout, statistical | 6,330 | 0.5076 | 0.0871 | 0.0866 | 0.0999 | 0.6535 | 0.1734 | 0.5970 |
| A holdout, Isolation Forest | 6,330 | 0.6093 | 0.1735 | 0.1896 | 0.2252 | 0.1904 | 0.2063 | 0.0665 |
| B external, statistical | 9,513 | 0.5741 | 0.1332 | 0.1328 | 0.1610 | 0.6080 | 0.2545 | 0.4571 |
| B external, Isolation Forest | 9,513 | 0.6917 | 0.2753 | 0.3036 | 0.3213 | 0.3503 | 0.3352 | 0.1067 |

Validation froze the statistical cutoff at **0.10** and the Isolation Forest cutoff at **0.58**. The paired history-group bootstrap 95% AP differences (Isolation Forest minus statistical) were **+0.0637 to +0.1117** on A and **+0.1202 to +0.1643** on B. Confusion matrices, precision and recall at 50, 100 and 250 reviews, all individual and paired intervals, and exclusions are documented in the [Phase 6.1 report](phase_6_1_ml_research.md) and the local `results.json`.

The fixed-window manifest retains **42,140** eligible A consumers (28,765 train, 7,045 validation and 6,330 holdout) and **9,513** eligible B consumers. No consumer ID or identical history crosses primary partitions. The historical seed-42 **29,660 / 6,356 / 6,356** split is saved separately. The research holdout includes **908** consumers from the historical holdout, and both source datasets had prior exposure. `FLAG` and `CHK_STATE` are undated proxy labels with unverified equivalence. The results describe retrospective screening, with no basis for claiming prospective or early detection. Different observation windows, cohort eligibility, and feature schemas also limit comparisons with historical production metrics.

### Reproduction and local artifacts

The recorded run is under `artifacts/ml-research/phase-6-1-results/`. Keep consumer-level files local. The run configuration and sources are identified by SHA-256, and the feature cache sidecars record dataset hashes and extraction parameters.

| Local files | Contents |
|---|---|
| `config.json`, `frozen_thresholds.json` | Settings, package versions, source hashes and validation choices |
| `primary_split.csv`, `external_manifest.csv`, `historical_seed42_split.csv` | Consumer assignments, history groups for the research cohort, and exclusions |
| `primary_features.csv/.json`, `external_features.csv/.json` | 27-field `calendar-profile-v1` caches, provenance and coverage audits |
| `primary_scores.csv`, `external_scores.csv`, `results.json` | Per-consumer scores and labels, full metrics and runtime |
| `statistical.joblib`, `isolation_forest.joblib` | Research model artifacts |

For a future authorized reproduction, use the two local raw CSVs and the existing Dataset A feature cache and rankings for the historical split reconstruction. The completed experiment used Python 3.13.9, scikit-learn 1.7.2, pandas 2.3.3, NumPy 2.3.5 and joblib 1.5.2. The following command uses a new output directory. Choose an unused run ID each time.

```powershell
python -B -m src.detection.research_phase_6_1 --run-id phase-6-1-reproduction-01 --primary-cutoff 2016-10-31 --external-cutoff 2015-12-31 --days 365 --min-valid-days 30 --min-coverage 0.50
```

The runner uses seed 42, 20 stratified history-group folds allocated 14/3/3, the existing statistical detector, 100 Isolation Forest trees with automatic sample size and contamination 0.085, a validation F1 sweep from 0.10 to 0.90 in increments of 0.01, and 500 paired history-group bootstrap draws per cohort. The recorded run took 4,882.4 seconds on its host.

The previously verified commands were `python -B -m unittest discover tests -v` from the root and `node node_modules/typescript/bin/tsc --noEmit --incremental false` from `frontend`. The production check used `npm.cmd run build` in an isolated frontend copy with existing dependencies.

**Checkpoint status.** Phase 5.1 and 6.1 were recorded in local commits 847441f and 18ff8c1.

## 1. Executive summary

GridGuard AI is a Python/Streamlit prototype for electricity distribution analytics. Its goal is to help utilities investigate possible non-technical energy losses while distinguishing them from meter faults, missing telemetry, vacancy, and other legitimate causes.

The project has progressed beyond its README roadmap: alongside data ingestion, feature engineering, anomaly scoring, and investigation reports, the workspace contains transformer energy reconciliation, a virtual smart-meter stream simulator, streaming assessment and alert routing, deterministic scenario evaluation, and a multi-destination dashboard.

The strongest project qualities are traceable data cleaning, consumer-level train/test separation, causal time-series features, forensic explanations, and safeguards against treating anomaly scores or unexplained energy residuals as proof of theft. The main limitations are modest benchmark model performance, proxy rather than event-level labels, no verified cause probabilities, limited streaming-scenario success, and no evidence yet of a production utility integration.

## 2. Problem and intended users

The application targets utility operations and revenue-protection teams investigating:

- Possible meter tampering or unmetered consumption.
- Meter malfunction, reverse-flow readings, or frozen registers.
- AMI communication failures and missing readings.
- Vacant premises, seasonal changes, and other legitimate consumption shifts.
- Transformer/feeder energy-balance discrepancies and downstream inspection priorities.

The intended workflow is to identify unusual patterns, show supporting telemetry facts and alternative explanations, route communications or hardware issues to the appropriate teams, and prioritize cases for human review. A model score is a screening signal, not proof of theft.

## 3. Data foundation

Two daily-consumption datasets are included and intentionally treated as separate cohorts:

| Dataset | Cohort | Candidate label | Relevant quality notes |
|---|---:|---|---|
| `data/raw/data.csv` | 42,372 consumers; 1,034 days from 2014-01-01 to 2016-10-31 | `FLAG`; 3,615 positive (8.53%) | 25.64% missing cells, 13.21% zero cells, no negative values; one calendar date absent |
| `data/raw/Electricity_Theft_Data.csv` | 9,956 retained consumers; 365 days in 2015 | `CHK_STATE`; 1,394 positive (14.00%) | 13.58% missing cells, 15.15% zero cells, 1,442 negative values; one malformed index row quarantined |

The compatibility assessment reports no overlapping consumer IDs and recommends using the first dataset as the development cohort and the second as an independent transfer benchmark, not pooling them blindly.

Important caveats:

- `FLAG` and `CHK_STATE` are candidate or historical audit labels, not verified per-day theft ground truth.
- Physical units are undocumented in the source datasets. The application and simulator use kWh in parts of their interfaces, but the raw dataset units cannot be confirmed from available metadata.
- Data are daily aggregates; the source datasets do not provide interval-level telemetry, voltage, or power factor.
- Missing, zero, and negative values are preserved as distinct data conditions; malformed records are logged to quarantine.

Supporting artifacts include `reports/dataset_inspection_report.md`, `reports/dataset_compatibility_report.md`, and `reports/data_quality_report.md`.

## 4. Implemented capabilities in the workspace

### Data and machine learning

- Dataset adapters, schema validation, chronological date handling, data-quality flags, and quarantine logging.
- Consumer-profile and causal time-series feature extraction, including rolling statistics, lags, baseline deviations, missing/zero streaks, and consumption shifts.
- Statistical anomaly detector and Isolation Forest with saved model artifacts under `models/`.
- Consumer-level stratified train/validation/test partitions, with preprocessing fit on training data.
- Candidate-label benchmark reports, anomaly rankings, and false-positive analysis.

### Classification and investigation workflow

- Rule-based cause assessment for possible tampering, meter malfunction, communication failure, legitimate abnormal use, seasonal variation, normal behavior, and cases requiring review.
- Inspection-priority tiers and data-quality safeguards.
- Investigation dossiers with JSON, CSV, Markdown, and PDF export paths.
- Explanations separate observed facts from hypotheses. Cause confidence remains unavailable because verified multi-class incident labels are missing.

### Energy accounting and simulation

- Transformer/downstream aggregation and reconciliation, including meter coverage, technical-loss estimates, residual discrepancies, warnings, and competing hypotheses.
- Technical-loss calculation supports an empirical loss factor or an equivalent-resistance estimate when parameters are provided; otherwise it reports the estimate as unavailable.
- A deterministic virtual stream generator, anomaly injector, causal rolling-window processor, and alert service.
- The stream processor handles per-consumer buffers, duplicate readings, out-of-order arrival, and the distinction between zero and missing readings.
- Deterministic scenario evaluation measures scores, alert routing, and detection delay.

### User interface

The Streamlit app is launched with `streamlit run app.py`. The current navigation module defines seven destinations across operations, analytics, and governance:

1. Consumer Investigation Dossier
2. Grid Energy Accounting
3. Virtual IoT Streaming Monitor
4. False-Positive & Dispatch Audit
5. Model Performance Benchmark
6. System Architecture & Data Health
7. Operational Export Archive

## 5. Reported evaluation results

### Batch model benchmark

The latest checked-in model report evaluates the Isolation Forest on a 6,356-consumer holdout from Dataset A:

- ROC-AUC: **0.5994**
- PR-AUC: **0.1394**
- F1: **0.1856**
- Recall: **52.03%**

The statistical baseline reports ROC-AUC **0.5049**, PR-AUC **0.0793**, and F1 **0.1441**. On the separate Dataset B transfer benchmark, without refitting, the Isolation Forest reports ROC-AUC **0.6625**, PR-AUC **0.2728**, and recall **69.87%**. These metrics are against candidate labels and should not be presented as confirmed theft-detection accuracy.

### False-positive / dispatch analysis

At the report's 0.50 score threshold, the holdout contains 658 false positives, a false-positive rate of **11.32%**, and precision of **13.99%**. The report attributes much of this group to prolonged zero readings, severe unlabelled drops, and missing telemetry. At a 0.60 threshold, it reports a lower false-positive rate (**5.33%**) and higher precision (**19.27%**), with lower recall (**13.65%**). Threshold selection is an operational trade-off, not a universal setting.

### Streaming evaluation

`reports/phase_8_streaming_scenario_evaluation.md` reports **9 of 10** deterministic scenarios passing. The listed failure is `COMMUNICATION_BLACKOUT`. The narrative later says communication blackouts were verified as telecom alerts, which conflicts with the scenario table's failure. Treat this behavior as unresolved until the scenario is rerun and the discrepancy in the generated report is explained.

The same report notes that a sustained 70% consumption drop can take several days to elevate and alert, and may still receive low inspection priority in a short streaming window. It recommends aligning baseline/history requirements and scoring with the streaming window.

## 6. Current validation and project-state notes

- Test command: `python -m unittest discover tests -v`
- Result in this workspace: **144 tests passed** in approximately 9.5 seconds after installing `reportlab`, which is already listed in `requirements.txt`.
- Before that environment repair, the only failure was the PDF-generation test because `reportlab` was missing from the active Python environment.
- The README still describes an older suite of 67 tests and says Phase 5 is staged next. Current code and reports show later streaming, energy-accounting, and navigation work, so the roadmap and test-count documentation are stale.
- `requirements.txt` lists FastAPI, Uvicorn, and MQTT support as future/backend dependencies, but this review did not find a dedicated API service implementation in the source layout.
- The test suite verifies behavior of the current code; it does not establish production readiness, utility deployment readiness, or model validity on verified theft events.

## 7. Main limitations and suggested priorities

1. **Resolve the communication-blackout scenario failure.** Reproduce the 10-scenario evaluation, inspect its alert categories and cause result, correct the behavior or the test expectation, and regenerate the report so its table and narrative agree.
2. **Improve and honestly characterize detection quality.** The Dataset A ROC-AUC and PR-AUC are modest. Establish a baseline, operating-point policy, confidence intervals, and cost-aware evaluation before claiming field utility.
3. **Align batch and streaming logic.** Explicitly define minimum history, baseline horizon, score thresholds, and priority behavior for short rolling windows; add tests for sustained drops and delayed detection.
4. **Update the roadmap and reports.** Reconcile README phases/test count with actual modules and current reports. Ensure generated metrics and statements have a reproducible command and date.
5. **Acquire stronger labels and metadata.** Seek verified field outcomes, event timestamps, dataset units, meter/transformer mappings, and electrical parameters. Until then, label outputs as hypotheses and simulated demonstrations as synthetic.
6. **Plan production boundaries.** Decide whether the next milestone is a real API/database/telemetry integration, an improved offline evaluation, or UI stabilization. Current in-memory simulation and synthetic feeder topologies are prototypes.
7. **Recheck validation in a clean environment.** Recreate dependencies from `requirements.txt` and rerun tests; document supported Python and dependency versions.

## 8. Useful project paths

- `README.md` — project overview, datasets, model results, and older roadmap.
- `app.py` — Streamlit application entry point.
- `src/data/` — ingestion, schemas, compatibility, inspection, and validation.
- `src/features/` — consumer profile and time-series features.
- `src/detection/` — detectors, pipeline, evaluation, and false-positive analysis.
- `src/classification/` — cause assessment and inspection prioritization.
- `src/explainability/` — investigation reports and feature explanations.
- `src/energy_accounting/` — downstream aggregation and energy reconciliation.
- `src/simulator/` — stream generator, processor, anomaly injection, and scenario evaluation.
- `src/services/` — alert service.
- `src/ui/` — navigation, UI components, and theme.
- `tests/` — automated tests across the above modules.
- `reports/` — data, model, false-positive, and streaming evaluation reports.

## 9. Prompt to give ChatGPT with this report

> You are reviewing GridGuard AI, a Python/Streamlit prototype for electricity anomaly investigation. Use the attached project-status handoff as context, but do not assume its claims are current or that candidate labels are verified theft ground truth. First identify the highest-impact unresolved technical and product risks. Then propose a prioritized next-step roadmap with 3-5 implementation-sized tasks. For each task, provide a precise coding prompt I can give to an AI coding assistant, acceptance criteria, files likely involved, and the smallest useful tests. Prioritize correctness and evidence over adding features. Explicitly address the failed communication-blackout scenario/report inconsistency, the modest batch-model results, short-window streaming detection behavior, stale roadmap documentation, and the lack of verified event labels/production integrations. Do not recommend unsupported claims of theft detection or modify unrelated files. If source code is available, inspect it before making implementation recommendations and distinguish confirmed facts from assumptions.

## Phase 6.5B interactive research evidence

The consumer dossier links to four primary SGCC validation examples and shows Phase 6.5A evidence on matching primary-dataset consumer IDs. The research classifier score and contributions use the saved reference profile and proxy labels. Operational ranking and export logic continue to use their existing sources.

The dedicated /ceew view selects district and split track, meter and evidence date. It plots eligible daily consumption and frozen Ridge forecasts from validation predictions. The residual reference in a case can differ from Ridge. Recorded electrical statistics, prior history, low-positive-voltage run length, energized zero-energy slots and candidate interruption slots are presented alongside limitations and verification steps. Incomplete-day examples have an unavailable score. The forest deviation fields describe its inputs. They are not additive model contributions.

FastAPI serves three read-only routes under /research-evidence. Deployment needs the private phase-6-5a-evidence JSON files and phase-6-4c-baselines validation prediction CSVs under artifacts/ml-research. Missing files yield HTTP 503. This integration supplies saved examples only. Phase 6.6 replaced the draft form with persistent review history. Deployment access controls remain open.

## Phase 6.6 local human verification

SGCC dossiers use dataset plus consumer ID. CEEW uses track, meter and evidence date. The read and append API is /reviews/{cohort}/{subject}/{mode}. Demonstration and inspection histories have independent revision sequences. The application appends the complete review snapshot and a server UTC timestamp to database/investigation_reviews.db. SQLite transactions serialize writers and a stale revision returns 409. Earlier revisions remain retrievable. Refresh history and reconcile a conflicting edit before saving.

Each submission records the reviewer name, notes, outcome, optional inspection date and evidence text or reference. The three verified or confirmed outcomes require an inspection date and supporting evidence. Inspection-mode confirmation additionally requires a reviewer attestation. Demonstration records cannot carry this attestation. The reviewer name is self-reported. The application cannot authenticate external documents or independently establish that an inspection occurred. Access control, evidence attachment storage and tamper-resistant archival are remaining deployment work. Restrict this local workflow to trusted operators. The separate review database is Git-ignored and has no ML ingestion path.

Headless Edge exercised dossier navigation, SGCC consumer selection, CEEW track, meter and available date controls, chart and evidence rendering, and the error state for a blocked evidence request. All eight dashboard routes rendered. A pending demonstration entry survived reload. It documents the browser test only. No inspection was performed. Verification passed with 186 Python tests, three frontend tests, standalone TypeScript checking and the Next.js production build. The regression suite exercised existing model-fit routines on test fixtures. Operational and frozen research models were preserved.

## Phase 7.1 controlled ML performance foundation

The offline runner quarantines both designated SGCC holdouts and detected history links, freezes three inner component folds and a development confirmation split, and reproduces the Phase 6.2 HGB validation reference. The full unweighted HGB led inner AP at 0.2853 versus 0.2688 for full weighted HGB. Confirmation AP was 0.2491 versus 0.2411, with a paired difference interval of −0.0023 to +0.0169. Confirmation F1 was 0.3042 versus 0.3077. High-load and long-gap false-positive rates remain elevated, and removal of explicit missingness or scale reduced inner AP. The experiment gives a ranking candidate for further research, with uncertainty about the size of the gain.

The separate CEEW validation study compared Ridge, persistence and two causal fallback chains. Both chains reached all complete Bareilly validation targets and 209/217 chronological and 49/50 meter-grouped Mathura targets. Ridge fallback led expanded-set MAE in three tracks. Persistence fallback led Bareilly chronological MAE. These are forecast and coverage results from measured daily energy.

The isolated run took 267.4 seconds and four focused tests passed. The report records the split policy, replay and verification, operating metrics, and proposed Phase 7.2 gate. Further training and dependency changes await approval. [Research report](phase_7_1_ml_foundation.md) · [Isolated run](../artifacts/ml-research/phase-7-1-foundation/)

## Phase 7.2A performance-driven ML benchmark

The research priority is SGCC model intelligence and development-fold ranking performance. Phase 7.2A completed all 48 prespecified configurations (144 fits) of unweighted HGB, XGBoost, LightGBM and CatBoost on the identical 21,445-consumer Phase 7.1 component development folds. The manifest and feature-cache hashes matched, and full unweighted HGB replayed to 1.11e-16 maximum absolute score difference. Previously exposed confirmation, historical holdouts, external SGCC and CEEW sets remain frozen. CEEW retains its separate day-ahead forecasting task.

The AP winner was full-feature LightGBM with 800 estimators, 15 leaves, learning rate 0.025, minimum 60 child samples, L2 10, L1 1 and 0.75 row/feature sampling, unweighted. Pooled AP 0.2913 versus HGB 0.2853, ROC-AUC 0.7322, F1 0.3364, Precision@100 75.0% versus 64.0%, Precision@500 52.8% versus 53.2%. Paired component-bootstrap AP delta 95% interval [-0.0012, +0.0132], P@100 delta [+0.0100, +0.1752], conditional on selected fits. At matched HGB recall, LightGBM saved 31 false positives. CatBoost's AP winner reached P@500 54.2% and XGBoost's leaf-limited trial reached P@100 77%, with selection-fold uncertainty. Aspirational targets remain unmet. Every family favored full features, and balanced full-feature weighting reduced matched medium configuration AP. High-load and gap-related false-positive patterns persist. Both the HGB and LightGBM reference comparisons missed all 11 all-observed-zero positives.

The resumed benchmark completed in 1,375.7 seconds including diagnostics, with two training threads and about 3 GiB available RAM. All seven new focused tests passed in the isolated environment and the combined Phase 7.1/7.2A suite passed eleven tests. Independent verification reproduced 48 pooled and 144 fold metric sets, checked checkpoint parity, input hashes, AP selection, and reloaded all four selected all-inner models. The new runner is src/detection/research_phase_7_2a.py, with exact environment requirements-research-7-2a.txt. The private run directory contains fold scores and models, selected all-inner model bundles, configuration, conditional uncertainty, permutation importance and error profiles.

The research report records every configuration and unsuccessful trial, matched recall and inspection budgets, subgroup error and proposed Optuna spaces. Recommend prioritizing regularized shallow/leaf-limited candidates under the frozen inner-fold protocol and retaining explicit missingness ablations. The prospective evaluation gate requires independent adjudicated cases. Production scoring, frontend and previous research artifacts were preserved. [Research report](phase_7_2a_ml_benchmark.md) · [Isolated run](../artifacts/ml-research/phase-7-2a-benchmark/)

## Phase 7.2B intensive ML optimization

The isolated Optuna 4.6.0 run completed 820 trials in 12 studies. Each of three outer component folds and a separate full-development search used 100 LightGBM, 75 XGBoost and 30 CatBoost trials. The same 21,445 development consumers and 27 features were used throughout. The three outer studies selected parameters, F1 cutoffs and percentile mappings using only their training folds. Previously exposed confirmation, historical holdouts and external datasets stayed excluded. The full-development AP winner among single models was LightGBM at 0.29633. Its pooled nested AP was 0.27829. Different positive weights across folds shifted the score scales.

The best nested AP was 0.29147 from averaging four raw model probabilities, compared with 0.29134 for the accepted LightGBM. The paired component-bootstrap 95% interval for the AP difference was −0.00488 to +0.00564. Precision@100 fell from 75% to 69% and Precision@500 rose from 52.8% to 53.2%. Rank averaging reached AP 0.29071 and saved 84 false positives at matched 35% recall. At the inner F1 cutoffs the probability average raised high-load FPR from 38.83% to 50.50%. Every method missed the 11 proxy positives with only observed zeros. No substantial improvement was established. Retain the existing comparator and production scoring.

The cumulative optimization time was 2 h 41 min including the copied interrupted checkpoint and recorded delays. One process used at most two training threads. All 820 sampler proposals replayed, all 16 models reloaded, and independent checks reproduced 40 metric sets. The 16 new and 11 prior focused tests passed. Keep all model and consumer-level artifacts local. [Results and reproduction](phase_7_2b_optimization.md) · [Private studies and artifacts](../artifacts/ml-research/phase-7-2b-nested/) · [Best configurations](../artifacts/ml-research/phase-7-2b-nested/best_configurations.json)

The next proposal is a 365-day MiniROCKET experiment comparing ordered consumption with mask-only and shuffled-value controls, plus the existing summaries. A smaller masked 1D CNN is the next candidate if the order controls support it. Longer windows need an authorized development-only coverage and history-link audit. No sequence training ran. Further training and any model promotion await approval. [Feasibility assessment](phase_7_2b_sequence_feasibility.md)

## Phase 7.3A time-series classification

Only the 21,445 hash-pinned Phase 7.1 development IDs were eligible. All final-year fingerprints matched. An uncapped check found additional near-history links across folds. Removing their complete connected components excluded 281 consumers and 10 positives from every fit and paired comparison. Keep the original assignments, the new quarantine and the private membership file. Confirmation, historical holdouts and external data remain excluded.

On 21,164 consumers, the fixed 7.2A LightGBM refit scored AP 0.29221. Joint MiniROCKET ridge reached 0.30784. Adding 2,016 temporal features to the original 27 inputs of the unchanged LightGBM reached 0.35783, up 0.06562 (paired 95% interval 0.05156 to 0.08036). P@100 rose from 77% to 89% and P@500 from 52.0% to 65.0%. The mask-plus-summary tree reached 0.35713. At matched 35% recall the full hybrid saved 345 false positives. At nested F1 thresholds it added 393. It recovered 153 of 1,097 retained shared misses. Separate inference on the 281 newly linked development consumers recovered none of the other 10. A 90-day artificial gap reduced its AP to 0.19732 and raised false positives to 10,341.

For all three lengths ending 2016-10-31, 12,659 consumers met 50% coverage separately in every added block after quarantine. Matched AP was 0.27358 for the comparator and 0.32108 / 0.39191 / 0.51911 for 365 / 730 / 1,035-day hybrids. All inner selections on this subset chose the longest hybrid. It reached ROC-AUC 0.87036, F1 0.51564, P@100 90%, P@500 65.2% and 176 false positives at 35% recall versus 812 for the comparator. It recovered 218 of 580 eligible shared misses. These are retrospective proxy-label results on a selected cohort.

On that intersection the full hybrid only clearly beat both temporal controls at 1,035 days. Its paired AP advantage was 0.04051 [0.01424, 0.06997] over mask + 27 and 0.06360 [0.04084, 0.08702] over shuffled values + mask + 27. A recent 90-day artificial gap cut AP to 0.33471 and increased false positives from 535 to 3,423 at its learned cutoffs. An earlier gap cut AP to 0.33084. Prioritize a 1,035-day masked multiscale CNN with valid-support normalization, explicit observed zeros, mask-only controls and training-only gap augmentation. Repeat the 365-day comparison on the broader cohort. Await approval before any further training, promotion or new evaluation cohort.

Use the [research report and reproduction commands](phase_7_3a_time_series_classification.md), [isolated dependencies](../requirements-research-7-3a.txt), [private results](../artifacts/ml-research/phase-7-3a-sequences/) and [focused tests](../tests/test_research_phase_7_3a.py). The run saved 168 outer model bundles. All 46 focused Phase 7 tests passed across the test runs. The cumulative counter recorded 2 h 9 min including host delays. No standalone boosting search ran. Production scoring, frontend, raw datasets and prior research artifacts were preserved.

## Phase 7.3B — 21 December 2026

CPU throughput reached 2,224 histories/s. Both 24-channel CNNs advanced from the single grouped screen. See the [report](phase_7_3b_robust_temporal.md) and [private checkpoints and predictions](../artifacts/ml-research/phase-7-3b-masked/). Use the isolated CPU environment. No GPU transfer is needed.

On 12,659 matched consumers the equal blend of CNN plus 27 summaries and frozen MiniROCKET improved nested AP from 0.5191 to 0.5812 and P@500 from 65.2% to 73.2%. The augmented blend led every gap test, with AP 0.4714 versus 0.3347 for MiniROCKET after 90 recent days were removed. Its fixed-cutoff false positives rose from 609 to 2,435. Keep confirmation, historical holdouts and external datasets sealed. Pending approval, test one augmented CNN with summaries recomputed after deletion and the same fixed blend. No production changes.

## Phase 7.3C — 21 December 2026

The [targeted study](phase_7_3c_hybrid_refinement.md) reused the frozen cohorts, cutoffs and grouped partitions. The unweighted and weighted augmented summary blends reached clean AP 0.5729 and 0.5778 versus 0.5812 for the clean comparator. Under a recent 90-day gap their AP was 0.4513 and 0.4621 versus 0.4714 for the robustness comparator. At 35% recall they incurred 241 and 232 false positives versus 206. Keep both comparators and their original decision policies.

An alternate calibrated threshold raised clean comparator F1 from 0.5505 to 0.5564. Its paired improvement interval included zero, with 53 more true positives and 118 more false positives. An observation floor of 75% deferred 524 of 936 positives under 90-day gaps, including 359 the unweighted blend had flagged. Avoid automatic suppression. A review-capacity and label-quality audit on existing development predictions would help assess the cost of missed cases before further modeling.

On 21,164 one-year consumers, learned fusion reached clean AP 0.3661 versus 0.3595 for the new clean summary blend. Its F1 change was uncertain. The frozen standalone gap CNN retained the strongest 90-day AP at 0.2775. Training took 29 minutes 52 seconds of recorded epochs. All 21 focused tests passed and all 36 new fits were replayed.

Use the [isolated CPU dependencies](../requirements-research-7-3b.txt), [private artifacts](../artifacts/ml-research/phase-7-3c-hybrid/) and [focused tests](../tests/test_research_phase_7_3c.py). Keep confirmation, historical holdouts and external datasets sealed. No production or frontend changes. Await approval.

## Phase 7.4 — 21 December 2026

The [error audit](phase_7_4_error_intelligence.md) used only existing development histories and predictions. The two 1,035-day comparators shared 315 false positives and 348 misses. Five systems shared 105 false positives and 246 misses. Of those misses, 224 persisted in the corresponding one-year panel. No audited exact or near pair had opposite proxy flags. Model disagreement is a review lead. Keep all original flags, cases and quarantine boundaries.

Abrupt changes account for 36.3% of the clean comparator’s F1 deficit after splitting overlaps. High-load consumers account for 72 of 105 unanimous false positives. At 500 inspections the clean ranking found 366 of 936 proxy positives. The next 500 added 171. Capacities are illustrative and dated inspection outcomes are unavailable. The report ranks seasonal change features first, then load-aware peer comparison, then linked electrical telemetry and dated inspection outcomes in a separate future cohort.

Use the [read-only analysis](../src/detection/research_phase_7_4.py), [eight focused tests](../tests/test_research_phase_7_4.py), [private tables and review lists](../artifacts/ml-research/phase-7-4-errors/) and [inspection chart](../artifacts/ml-research/phase-7-4-errors/inspection_tradeoffs.png). Keep consumer-level files local. No new dependencies or fitting. Confirmation, holdouts and external data remain sealed. No production changes or promotion. Await approval.

## Phase 7.5 — 25 December 2026

[Electrical feature engineering](phase_7_5_electrical_features.md) added 18 consumption features in seven groups to the 27 original fields, omitting two annual comparisons for the separate one-year cohort. All 12,659 matched and 21,164 one-year consumers retained their grouped folds, labels and eligibility. The 281 quarantined rows, confirmation, historical holdouts, external SGCC data and CEEW remained excluded. Peer references use only the training pool. Archived nested MiniROCKET, CNN and original tree scores were reused. No CNN training or dependency changes.

On intact long histories, LightGBM AP rose from .27358 to .36411. It recovered 17 of the 246 five-system misses, including 12 of 121 abrupt cases, and cleared 18 of 72 persistent high-load false alarms. It still missed 125 more positives overall than frozen clean. A fixed 40% MiniROCKET, 40% summary CNN and 20% electrical tree blend reached AP .58453, ROC-AUC .89586, F1 .55658 and precision of 91% / 73.6% at 100 / 500. Its AP gain over frozen clean was .00337 [−.00229, .00899]. It recovered one persistent miss, none with abrupt changes, and cleared two persistent high-load false alarms. Total high-load false positives rose by 15. At 35% recall total false positives rose from 98 to 103.

With 90 recent days removed, adding the electrical tree to the robustness blend raised AP from .47141 to .48464, paired gain .01322 [.00695, .01960]. P@500 held at 63.2%, while locked false positives increased by 66. One-year standalone AP improved by only .00225 [−.00800, .01215]. Keep both original equal-weight MiniROCKET blends frozen, using the summary CNN on clean histories and the gap-trained CNN without summaries for robustness comparisons. The proxy labels remain undated. No further tuning, promotion, commit or push was performed.

Recorded computation took 17 minutes 9 seconds. All [18 focused tests](../tests/test_research_phase_7_5.py) and 48 earlier research tests passed. The [verification record](../artifacts/ml-research/phase-7-5-electrical/verification.json) covers 748 metric rows, 12 peer references and 9,504 sampled scores. See the [feature definitions and reproduction steps](phase_7_5_electrical_features.md), [private results](../artifacts/ml-research/phase-7-5-electrical/) and [fusion ablations](../artifacts/ml-research/phase-7-5-electrical/ablation/effects.csv). Keep consumer-level files local and the operational application unchanged. Await approval.

## Phase 7.6 — 26 December 2026

The [dataset enrichment and feasibility audit](phase_7_6_dataset_enrichment.md) rechecked SGCC, the external daily file and CEEW. SGCC flags remain undated. The external file's provenance and independence remain unresolved. Of 84 CEEW district-meter series, 70 have at least 365 reported days, none has 365 consecutive reported dates and none spans 1,035 days. Keep each source separate. No proxy relabeling, holdout access for evaluation, training, scoring, new dataset acquisition or application changes.

**Priorities for measurement studies.** Rank Prayas eMARC first for Indian household load changes, Swiss EKZ installations second for high-load equipment and tariff context, and Prayas ESMI third for voltage interruptions versus unavailable telemetry. The Swiss file passed a header check. Harvard Dataverse returned HTTP 403 for the Prayas records. Verify access and clarify the CC0 and research-use wording before acquisition. LADPU is the reserve for long histories.

**Independent validation.** No verified public candidate supplies dated adjudications linked to meter histories and a documented inspection sample. The restricted EIIL and Tata Power catalogue is a lead for India. Eligibility, record linkage, dates and cleared visits remain unverified. No contact was made. Preserve both Phase 7.3B blends and the original cohorts, exclusions, folds and sealed holdouts. The 246 persistent misses and 72 high-load false alarms remain diagnostic subsets. No performance gain is claimed.

The proposed local CEEW coverage and partial-day analysis remains separate and has not been started.

## Phase 7.7 — 26 December 2026

The [protocol](phase_7_7_validation_protocol.md) records exposure, eligibility, per-fold thresholds, acceptance criteria, resource estimates and deployment limits. The [outcome-blind audit](../src/detection/research_phase_7_7_audit.py) found 120 eligible confirmation and 572 eligible historical consumers linked to the original inner pool. Excluding development links and components spanning both candidate pools leaves 7,036 / 4,222 confirmation and 11,164 / 6,735 historical consumers for 365 / 1,035 days. The long tracks are subsets. The historical union counts the 908 shared holdout IDs once. External B has 9,513 eligible one-year histories and requires separate authorization and provenance clearance.

The [freeze](../config/phase_7_7_frozen.json) covers the input manifests, 18 fitted artifacts, software versions, training-only P90 values and decision policies. A component hash routes each new case to one saved fold pair across all scenarios. The short clean blend uses the plain clean CNN and the long blend uses the summary CNN. Both robustness blends use the gap-trained CNN. No new calibration or fitting. The [runner](../src/detection/research_phase_7_7.py) defaults to a blind audit. All future prediction panels must be sealed before outcome access.

The development-only replay reproduced 4,608 decisions. Both history lengths and all 33 model-scenario combinations passed a synthetic inference check. All 112 Phase 7 unit tests passed, including 19 [readiness tests](../tests/test_research_phase_7_7.py). Budget 12–17 minutes for SGCC or 15–20 minutes with B. No excluded predictions or individual evaluation outcomes were inspected. No independent theft claim, promotion, production change, commit or push. **Obtain explicit approval of the protocol and scope before any final run.**

## Phase 7.8 — 26 December 2026

Approval covered confirmation and historical union at 365 and 1,035 days plus the 365-day external panel. All 67 pins, roster hashes, quarantine and routing checks passed. The [sealed results](../artifacts/ml-research/phase-7-7-final/results.json) cover 81 model and scenario combinations. Keep the private panels local. All 30 focused tests passed. Frozen evaluation took 604.22 seconds and peaked at 1,117 MiB.

Long confirmation clean AP rose from .44817 to .50007, paired gain .05190 [.02042, .08471]. P@100 rose from 64% to 75%. High-load recall fell 5.88 points. The long target of 70% at 500 was mathematically unreachable with only 307 proxy positives. All other criteria remain as written. Short clean AP was .31203 versus .32148 and P@100 fell from 63% to 55%. Both robust blends improved ranking during recent 90-day deletions, but locked false positives rose from 449 to 2,085 on short confirmation and from 199 to 810 on long confirmation.

Both tracks failed the [acceptance checks](../artifacts/ml-research/phase-7-8-evaluation/acceptance.csv). Earlier baselines were compared only on their original test intersections. Prior exposure and undated proxy labels prevent an independent theft-validation claim. See the [report](phase_7_8_final_evaluation.md), [comparison workbook](../artifacts/ml-research/phase-7-8-evaluation/GridGuard_Phase_7_8.xlsx) and [verification hashes](../artifacts/ml-research/phase-7-8-evaluation/verification.json). The subsequent approval covers read-only research integration.

## Phase 7.9 — 27 December 2026

The [API guide](phase_7_9_research_api.md) documents nine GET routes, [typed contracts](../src/api/research_schemas.py), local provisioning and verification. Start with `GET /api/v1/research/overview` and the `Frozen ML research` tag in `/docs`. Two development panels and five final panels cover both history lengths. External B has 365 days only. Never pool the nested SGCC tracks or confuse undated FLAG and CHK_STATE proxies with confirmed theft.

The [reader](../src/api/research_artifacts.py) verifies local checksums, uses saved scores and flags, and returns the original fold assignments, thresholds and model digests for an exact ID and track. Keep the private files and access logs local. Missing or inconsistent inputs return 503. Restore the matching files without rerunning evaluation. Keep the Phase 7.8 report and seal as delivered.

The long P@500 requirement remains failed and unchanged. Perfect ordering could find only 307 / 500 (61.4%), below the 350 / 500 (70%) required. Clean found 192 / 500 (38.4%). Other checks also failed. Neither blend is a deployment candidate or automatic fallback.

All 12 [research API tests](../tests/test_research_api.py), 41 application regressions and 30 Phase 7.7–7.8 tests passed. All nine final tables reconciled to 4,880 rows. A read-only check matched 342 scores and flags across 114 saved lookups. No training, new dependencies, threshold changes, operational scoring changes or frontend changes in Phase 7.9. No commit or push. **Await approval.**

## Phase 7.10 — 28 December 2026

The [ML Research Lab](../frontend/src/app/research/page.tsx) uses all nine [read-only endpoints](phase_7_9_research_api.md). Select 365 or 1,035 days and one cohort at a time. Development results are grouped out-of-fold estimates. Final results separate confirmation from the descriptive historical and external cohorts. External B has 365 days only. Previously exposed data and undated proxy labels preclude independent validation and confirmed theft claims.

The lab compares model metrics, error counts and available 95% intervals. Archived comparisons use intact final histories on matching test intersections. The other views show inspection yield, simulated gaps, subgroup errors, saved scores with fold and artifact provenance, and the original confirmation checks. Missing values display as unavailable. **Deployment remains blocked.** Four of 16 checks failed at 365 days and six of 20 at 1,035 days. The long P@500 requirement remains 70% despite a 61.4% ceiling.

All research routes require direct local access and a bearer key configured through `GRIDGUARD_RESEARCH_TOKEN` on the API process. The [lab client](../frontend/src/lib/research.ts) contacts loopback only and keeps the key in memory. The exact-ID request runs on submission. Changing the selection clears the result. Follow the [local startup instructions](phase_7_9_research_api.md#using-the-local-api) and keep request paths private.

The production build, standalone TypeScript check, focused ESLint, 13 research API tests, 41 application regressions and 30 synthetic protocol and evaluation tests passed. In headless Edge, all nine endpoints responded and all eight existing dashboards rendered. The browser check covered a saved lookup against three archived scores, an unknown ID, unavailable subgroup precision, error recovery, both history lengths and all 36 criteria. No populated lookup or key was captured.

All six frontend tests passed with `node --test --test-isolation=none tests/*.test.cjs` from `frontend/` on Node 24. The [lab tests](../frontend/tests/research-lab.test.cjs) check local requests, exact IDs, mismatched results, missing values and history selection. The [existing evidence tests](../frontend/tests/research-evidence.test.cjs) now resolve shared UI imports and render the current CEEW case view.

The [local verification record](../artifacts/ui-review/phase7.10/verification.json) lists 16 production screenshots. All 18 captured plots showed the three model series after switching to direct responsive chart sizing. Review [desktop](../artifacts/ui-review/phase7.10/performance-desktop.png), [tablet](../artifacts/ui-review/phase7.10/performance-tablet.png), [phone](../artifacts/ui-review/phase7.10/performance-mobile.png), [gap effects](../artifacts/ui-review/phase7.10/robustness-desktop.png) and [acceptance](../artifacts/ui-review/phase7.10/acceptance-mobile.png). These files stay local.

No retraining, evaluation replay, threshold or operational scoring changes, commit or push. **Phase 7.10 accepted.**

## Phase 8.1 — 28 December 2026

The [engineering guide and feasibility matrix](phase_8_1_electrical_foundation.md) document the [calculation package](../src/electrical/), configurable screens, physical assumptions, quality flags and reproducible commands. Run `python -B -m src.electrical.audit` against the existing local files for aggregate evidence. The [34 focused tests](../tests/test_electrical_physics.py) across physics, telemetry and energy balance passed along with 94 regressions covering accounting, simulation, CEEW, research and application behavior.

The audit checked 3,469,875 CEEW interval readings. All 7,226 complete meter-days agreed with published totals within 0.001 kWh. The 717,165 missing slots remain distinct from 251,278 all-zero candidates. Review the 38,255 slots reporting positive energy with zero current for meter resolution and channel timing. No fault cause is established. Preserve district and meter boundaries. The two unrelated daily consumption datasets lack verified physical units.

CEEW supports interval mean active kW and voltage and frequency deviations. Do not derive true PF or kVA from the released average V and A. Field loading and loss studies need synchronized RMS readings, equipment ratings, conductor data and verified topology. The existing transformer examples and virtual streams remain simulations. The guide records the legacy loop-resistance ambiguity. Operational accounting, scoring, dashboards, research endpoints, models and frozen thresholds remain unchanged. **Phase 8.1 accepted.**

## Phase 8.2 electrical diagnostics — 28 December 2026

The [engineering report](phase_8_2_electrical_diagnostics.md) covers the [event engine](../src/electrical/diagnostics.py), engineering thresholds, case reviews, sensitivity and [timing investigation](../src/electrical/investigation.py). Rebuild the [ignored local snapshot](../artifacts/electrical-diagnostics/phase-8-2/) with `python -B -m src.electrical.evaluate` and the existing Phase 6.4B inputs. Keep the SQLite events, summary, representative cases and manifest local. The [GET-only router](../src/api/routers/electrical_diagnostics.py) serves overview, events and zero-current analysis under `/api/v1/electrical/diagnostics` with the existing loopback and bearer-token restrictions.

The 81 CEEW meters yielded 100,164 Bareilly and 21,813 Mathura records including recovery markers and overlapping quality screens. Of 25,995 candidate interruptions, 25,778 have immediate candidate recovery. Preserve 717,165 missing slots separately. No outage or fault is confirmed. Current outliers use per-meter quartiles. Field overcurrent remains unavailable without compatible ratings.

Two Bareilly meters account for 36,718 of the 38,255 positive-kWh / zero-A observations. Shifting current by ±3 or ±6 minutes increases mismatches at district level. Prioritize raw current reporting settings, register timing and independent supply records for those meters. Do not shift the source, erase observed kWh or infer theft. No simulated evidence or SGCC data entered the evaluation.

All 22 new tests and 97 existing checks passed. An independent reconstruction matched all 121,977 records. The Phase 7.7 and 7.8 frozen checksums matched. No dependency, retraining, operational scoring or frontend changes. **Phase 8.2 accepted.**

## Phase 8.3 transformer and feeder intelligence — 28 December 2026

The [engineering report](phase_8_3_transformer_feeder.md) documents the audit, [transformer calculations](../src/energy_accounting/transformer.py), [synchronized feeder accounting](../src/energy_accounting/feeder.py) and [event rules](../src/energy_accounting/feeder_events.py). Existing daily accounting, simulated streams and the real CEEW diagnostics remain separate. The new study uses one synthetic transformer and a shared load bus per scenario. No field topology or nameplate was inferred.

Rebuild the [local artifacts](../artifacts/electrical-diagnostics/phase-8-3/) with `python -B -m src.simulator.distribution_study`. The study and validation files cover 11 deterministic scenarios, 132 intervals and eight events. The [GET-only API](../src/api/routers/feeder_diagnostics.py) exposes `/overview`, `/scenarios/{scenario}` and `/events` under `/api/v1/electrical/feeders` using the existing local research access controls. Every response identifies simulation evidence.

The imbalanced scenario reached 110% of rated current on one phase at 65% total kVA. Elevated feeder resistance raised technical loss without any unexplained residual. Missing and shifted records withheld the affected balances. Measurement and model error bounds constrain interpretation of signed residuals. A discrepancy cannot establish theft. Field use requires verified meter maps, co-timed electrical measurements, ratings, winding and no-load data, conductor resistances and documented error bounds.

All 30 focused and 119 existing tests passed. Consecutive builds produced identical study bytes. Phase 8.2 evidence and frozen research checksums were preserved. No new dependencies, ML retraining, operational scoring or frontend changes. **Phase 8.3 accepted.**

## Phase 8.4 power quality and physical consistency — 28–29 December 2026

The [engineering report](phase_8_4_power_quality.md) covers the [quality engine](../src/electrical/power_quality.py), [waveform analysis](../src/electrical/waveform.py), uncertainty bounds, correction assumptions and real measurement availability. Rebuild field evidence with `python -B -m src.electrical.quality_field` using the accepted CEEW inputs and Phase 8.2 snapshot. Rebuild eight synthetic cases independently with `python -B -m src.simulator.power_quality_study`. Keep the [diagnostic artifacts](../artifacts/electrical-diagnostics/phase-8-4/) local.

All 49,445 exported voltage and frequency events across 81 meters matched the prior archive and original readings. The three-minute aggregates lack verified waveforms, co-timed RMS pairs and phase assignments. Keep harmonic distortion, PF, reactive loading, phase imbalance and correction unavailable for CEEW. The synthetic distortion case gave displacement PF 0.980 and true PF 0.872. No capacitor recommendation follows from this example.

The [GET-only router](../src/api/routers/power_quality.py) serves separate field and simulation views under `/api/v1/electrical/power-quality` with the existing local research controls. All 28 new and 149 existing tests passed. Accepted electrical files, evidence and frozen hashes were preserved. No new dependencies, retraining, operational scoring or frontend changes. **Phase 8.4 accepted. Phase 8 closed.**

## Phase 9.1 electrical fault reasoning — 29 December 2026

The [engineering report](phase_9_1_electrical_fault_reasoning.md) documents the [rules and evidence contract](../src/fault_reasoning/), source boundaries, severity choices, alternative explanations and reproducible checks. Rebuild the [private case archive](../artifacts/electrical-diagnostics/phase-9-1/) with `python -B -m src.fault_reasoning.study` from the accepted Phase 8.2–8.4 snapshots. The [GET-only API](../src/api/routers/fault_reasoning.py) under `/api/v1/electrical/reasoning` uses the existing loopback and local key restrictions.

The 121,977 source event IDs mapped exactly once into 118,668 field windows. Multiple hypotheses coexist in 2,909 windows. All 724 telemetry gaps remain unresolved. A further 12 synthetic network cases and eight independent power-quality fixtures test the rules. The engine distinguishes insufficient evidence from no triggered rule. Severity is engineering review priority. Do not infer fault probabilities, theft or confirmed defects from these cases.

All 20 new tests and 177 existing checks passed. Accepted Phase 8 files, research APIs and frozen evidence were preserved. No new dependencies, retraining, scoring changes or frontend edits. **Phase 9.1 accepted.** Commit `e29c2db` records the checkpoint through this phase.

## Phase 9.2 evidence fusion and diagnostic ranking — 30 December 2026

The [engineering report](phase_9_2_evidence_fusion.md) explains the [rubric](../src/evidence_fusion/rubric.py), source boundaries, reproducible checks and policy sensitivity. The [engine](../src/evidence_fusion/engine.py) ranks findings within one case, preserves Phase 9.1 severity and prioritizes verification. Equal support can produce ties. These ordinal judgments cannot establish probability, cause, theft or a confirmed fault.

Among 118,668 field windows, 2,909 had simultaneous hypotheses and 1,360 tied for first. All 724 telemetry gaps stayed unresolved. Removing the missing-context deduction changed the leading set in 334 Bareilly and 444 Mathura windows. Keep statistical current outliers separate from rating-based overload. The 12 network runs and eight power-quality fixtures remain separate from each other and from CEEW.

Use `python -B -m src.evidence_fusion.study` with the accepted local Phase 8 and 9.1 inputs. The matching Windows environment used Python 3.13.9 and NumPy 2.3.5. The application environment differs in 15 synthetic waveform values. Preserve the exact replay check. Keep the [four ledgers and summary files](../artifacts/electrical-diagnostics/phase-9-2/) local. The [GET-only API](../src/api/routers/evidence_fusion.py) under `/api/v1/electrical/fusion` requires direct loopback and the existing research key.

All 32 focused tests and 237 regressions passed. Two isolated builds matched all six files byte for byte. A separate scan matched 121,147 findings and all 121,977 unique field event IDs. Prior electrical files and frozen research checksums were unchanged. No new dependencies, ML retraining, operational scoring changes or frontend edits. **Phase 9.2 accepted** at `7614ca3`.

## Phase 9.3 end-to-end diagnostic validation — 30 December 2026

The [engineering report](phase_9_3_diagnostic_validation.md) documents the [locked design](../config/phase_9_3_frozen.json), [pipeline](../src/diagnostic_validation/), validation tables, investigation reports and limitations. Use Python 3.13.9 with NumPy 2.3.5. Run `python -B -m src.diagnostic_validation.study` for preview and add `--final` to replay the frozen simulation panel. Run `python -B -m src.diagnostic_validation.field` separately with the local CEEW and accepted electrical inputs. Keep [all outputs](../artifacts/electrical-diagnostics/phase-9-3/) local.

All 1,344 held-out simulations reproduced. Clean top-1 and top-3 were 80.70% and 92.98% across 228 positives with fractional credit for ties. Eight biased-register cases stayed within the measurement and model allowance. There were zero false alarms in 84 clean controls and 16 in the corresponding noisy controls, all near thresholds. All 564 required abstentions occurred across the four conditions. Missing readings and clock mismatch reduced original-primary top-3 to 15.79% and 10.53%. Median inference through report rendering was 6.32 ms and p95 was 12.19 ms.

All 3,469,875 observed CEEW slots reconciled through 121,977 events and 118,668 case reports. All 724 gaps remained unresolved. No field accuracy estimate is available. All 16 focused tests and 269 regressions passed. Existing archives and research pins matched. No new dependencies, ML retraining, operational scoring changes or frontend edits. Keep SGCC offline. Reserve new configurations for future changes. **Phase 9.3 accepted at `409d7b8`. Phase 9 closed.**

## Phase 10.1 IoT architecture and telemetry reliability — 31 December 2026

The [architecture and results](phase_10_1_telemetry_reliability.md) cover the [v1 telemetry layer](../src/telemetry/), including daily stream adaptation, MQTT-style delivery, bounded ordering, gap finalization, clock evidence, channel quality and heartbeat tracking. One writer owns each in-memory device session. Run `advance` during silence. A new trusted session is required after a reset. No live broker, ESP32, persistent ingestion service or operational scoring integration was enabled.

Run `python -B -m src.telemetry.study` and `.\venv\python.exe -B -m unittest tests.test_telemetry`. Add `--baseline` to the study only with the matching local Phase 9.3 held-out simulation ledger. Keep [replay tables and manifests](../artifacts/electrical-diagnostics/phase-10-1/) local. All six files reproduced. All 22 focused tests and 285 regressions passed. Research pins, earlier electrical files, the validation lock and all 100 Phase 9.3 files matched.

The daily replay emitted 150 unique readings and suppressed 150 retries. Among 960 simulated household watches, timely retries and verified clock offsets each reproduced the corresponding clean rankings. In the mixed condition coverage was 66/96, abstention 30/96 and conditional top-1/top-3 93.75%/100% on 48 covered positives. Across all 64 positives those scores fell to 70.31%/75%. Unrecovered loss and uncorrected clock mismatch each left zero decisions. Unknown readings stayed unknown. No field accuracy claim, new dependencies, model training, electrical changes, operational scoring changes or frontend edits. **Phase 10.1 accepted at `377ea7d`.**

## Phase 10.2 MQTT and virtual smart meters — 31 December 2026

The [startup and engineering guide](phase_10_2_local_mqtt.md) covers [virtual meters](../src/telemetry/live.py), authenticated Mosquitto, Paho QoS 1, the [SQLite journal](../src/telemetry/journal.py), the [GET-only API](../src/api/routers/telemetry.py) and recovery tests. Use `.\venv\python.exe -B -m src.telemetry.live` for four virtual devices on `127.0.0.1:18883` and `.\venv\python.exe -B -m src.telemetry.validation` for isolated validation. A private extracted Mosquitto 2.1.4 runtime is available locally. A new checkout needs broker binaries. Paho 2.2.0 was already installed.

Resume the same fleet size and interval from `database/virtual-telemetry.sqlite3`. Keep databases, WAL files, credentials, broker binaries and `artifacts/mqtt-local/` outside Git. The API under `/api/v1/telemetry/simulated/devices` requires the existing private research key and direct loopback. Only the simulated stream source is accepted. The local outbox shares SQLite with the receiver. Broker queues are volatile. Prolonged outages can exhaust bounded retries or cause explicit gaps. No external device or remote network access is enabled.

All 16 focused tests and 307 regressions passed. Real broker and receiver restart checks preserved ordering and suppressed duplicates. A second Python process recovered the first process's sessions and history. Eight devices committed all 192 paced and 384 burst readings. Throughput reached 33.13 and 172.02 readings/s respectively. Publish-to-commit p95 rose from 31.48 ms to 1,271.17 ms. Frozen research, diagnostics and prior validation files matched. No new Python dependencies, scoring changes, model training, hardware purchases or frontend edits. **Phase 10.2 accepted at `003e37e`.**

## Phase 10.3 Live electrical diagnostic pipeline — 31 December 2026

Use the [engineering guide](phase_10_3_live_diagnostics.md) for setup, authenticated API queries, validation tables and reproduction commands. Run `.\venv\python.exe -B -m src.telemetry.live` to start MQTT and the [diagnostic worker](../src/live_diagnostics/processor.py). Start the API separately on loopback. The [read-only routes](../src/api/routers/live_diagnostics.py) expose measurements, screen events, alert histories and investigations for simulated sessions only. Keep `database/virtual-telemetry.sqlite3` and `database/virtual-telemetry-diagnostics.sqlite3` together, including their WAL state. Keep credentials, databases and `artifacts/mqtt-local/phase-10-3/` local.

The worker computes per-reading power and deviations and applies the existing Phase 8 and 9 engines to closed three-minute windows. Incomplete or misaligned evidence cannot establish a supply interruption. A gap can make an alert unverified. Only fresh measurements can establish recovery. Reports, event state and progress commit together. Worker restart and duplicate delivery preserved a single undervoltage episode. The four-device wall-clock run yielded four quiet reports and zero alerts.

Run `.\venv\python.exe -B -m src.live_diagnostics.validation`, then repeat with `src.live_diagnostics.stress` and `src.live_diagnostics.examples`. All 96 simulated MQTT outcomes and rankings matched offline inference. In each group, coverage was 44/48 with four abstentions. Conditional top-1 and top-3 were 93.75% and 100% on 32 covered positives. False alarms were 0/12 clean and 1/12 noisy. No field accuracy estimate is available.

Paced publish-to-report p95 was 82.60 ms. Limiting outstanding readings to four per meter reduced peak pre-commit backlog from 337 to 32 and burst p95 from 3.06 s to 0.48 s. Including publisher wait, p95 rose from 4.21 s to 4.32 s. A ten-second stop left 13 explicit gaps and 19 observations. Final queues drained. Expired readings remain missing. Long outages and sustained loads beyond processing capacity remain limitations.

All 19 focused tests and 323 regressions passed. The frozen ML, electrical and validation checks matched. No retraining, new dependencies, hardware, frontend edits or operational scoring changes. **Phase 10.3 accepted at `4267756`.**

## Phase 10.4 ESP32 firmware and embedded integration — 31 December 2026

Read the [engineering and setup guide](phase_10_4_esp32_dc.md) for firmware builds, low-voltage wiring, private broker setup, flashing commands, test results and pending physical checks. Both [PlatformIO profiles](../firmware/esp32/platformio.ini) compiled and linked for `esp32dev`. The Arduino application includes INA219 register reads, an explicit mock build, timed DC energy integration, Wi-Fi, TLS MQTT, QoS 1, heartbeat and a boot generation saved in NVS. The checked-in settings leave the radio disabled. Keep `local_config.h`, certificates, credentials and all firmware builds outside Git.

Use the existing private Mosquitto runtime, Paho, OpenSSL and g++ with `.\venv\python.exe -B -m src.telemetry.dc_validation`. The [host driver](../firmware/esp32/host/exercise.cpp) ran the production C++ measurement and queue code through Paho and an authenticated loopback TLS broker. A broker stop, receiver restart, lost receipt, duplicate and simulated boot change produced nine unique readings and zero remaining backlog. The 24-slot overflow test retained 16 readings and marked eight slots missing. The ring is volatile. A power cut can lose unacknowledged readings.

The [receiver](../src/telemetry/dc_mqtt.py) uses a dedicated private broker for future board tests. Mock and physical devices use distinct accounts, origins and [DC databases](../src/telemetry/dc.py). Watts derive from the measured voltage and current pair. Frequency remains null. Harmonics, reactive power and power factor are unavailable. The AC journal and diagnostic adapter reject both DC profiles. The virtual broker stays on loopback.

All 13 focused tests and 342 regressions passed. Frozen research, electrical and validation checks matched. No electrical algorithm, model, scoring or frontend changes. No board was detected, flashed or purchased. Wi-Fi, the ESP32 MQTT stack, NVS survival, sensor readings, calibration and wiring remain physically unverified. Use only an isolated current-limited DC bench. Never connect to household mains. **Phase 10.4 software and firmware accepted at `d8309d2`.**

## Phase 10.5 End-to-end IoT validation — 1 January 2027

See the [engineering report](phase_10_5_iot_validation.md) for startup, reproduction commands and results. The [validation suite](../src/iot_validation/) starts private test brokers and temporary databases. Use `.\venv\python.exe -B -m src.iot_validation.load live 8` for a single live exercise, `src.iot_validation.recovery` for outages, TLS and restart checks and `src.iot_validation.panel` for the paired diagnostic trials. Keep local results under ignored `artifacts/mqtt-local/phase-10-5/`. The normal launcher remains limited to 32 devices.

The 8- and 64-meter runs and the 32-meter repeat delivered all scheduled readings. The first 32-meter run missed 1,248 before publication and correctly withheld 32 decisions. At 64 meters, 11,520 readings produced 64 quiet investigations with 771 ms p95 from due time to calculation and zero remaining backlog. A bounded checkpoint cache reuses decoded receiver state only on an exact SQLite match. The burst comparison found a trade-off between publisher delay and downstream queueing. Grouped publisher writes remain experimental.

With eight meters, a 10 s broker outage produced 54 missing slots out of 128 under the default 5 s allowance. A separate 20 s allowance retained all 128 with later gap detection. Defaults remain unchanged. The restart exercise recovered an unsent reading, a buffered successor and a pending diagnostic projection exactly once. TLS login, topic isolation, HTTP access controls, alert escalation, withholding, recovery and recurrence passed. Host C++ mock telemetry reached the isolated DC store. Unsupported AC quantities stayed unavailable. Physical ESP32, sensor and power-loss behavior remain unverified.

All 192 simulation pairs matched offline outcomes and ordered rankings. Clean and noisy coverage was 44/48 each. Conditional top-1 and top-3 were 93.75% and 100% clean, 84.38% and 87.50% noisy. False alarms were 0/12 and 3/12 controls. Entirely missing and clock-shifted focal windows produced 96 abstentions, so conditional accuracy is undefined in both groups. These measures apply only to labelled simulations.

All 13 focused tests and all 587 tests in the full run passed. Frozen research, electrical and validation checks matched. No new dependencies, retraining, frontend edits or operational scoring changes. The [Phase 11 contract](phase_11_telemetry_contract.md) covers private AC reads and gaps in current support. **Await approval before Phase 11.**
