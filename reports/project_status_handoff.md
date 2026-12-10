# Phase 6 checkpoint and local provisioning

Phase 6.6 is the current application state. Run FastAPI with `python -m uvicorn src.api.app:app --port 8000` and run `npm run dev` from frontend using the existing project dependencies. Provision authorized operational SGCC rankings and feature tables locally under data/processed (consumer_anomaly_rankings.csv, features_dataset_a.csv and features_dataset_b.csv).

Under artifacts/ml-research/phase-6-5a-evidence, provision sgcc_cases.json, ceew_cases.json and ceew_telemetry_gaps.json. Under phase-6-4c-baselines, provision the four validation prediction CSVs covering both districts and both chronological and household-grouped tracks. Use matching outputs from the documented runs. Missing inputs produce unavailable evidence. To regenerate evidence, follow the Phase 6.5A report and retain the Phase 6.1 SGCC feature/split outputs, Phase 6.2 frozen classifier and validation outputs, and the Phase 6.4B and 6.4C CEEW inputs and outputs.

FastAPI requires write access to database/ for local SQLite review history. Preserve the database independently of Git. SGCC redistribution terms remain unresolved. CEEW v2.0 is documented as CC0, while this repository keeps downloads and case-level derivatives local. Exact reproduction depends on access to matching local inputs and frozen artifacts.

# GridGuard AI — Project Status Handoff

**Purpose:** Give another AI assistant enough verified context about the project to assess its current state and suggest useful next prompts.

**Workspace review date:** 2026-12-09  
**Project version in settings:** `0.1.0-alpha`  
**Validation:** `python -m unittest discover tests -v` — 144 tests passed after installing the already-declared `reportlab` dependency.

> This describes the current working tree, not a tagged release. The repository had extensive modified and untracked files during this review; implementation status and results should be rechecked before treating them as committed or release-ready.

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
