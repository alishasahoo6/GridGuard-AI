# GridGuard AI — Project Status Handoff

**Purpose:** Give another AI assistant enough verified context about the project to assess its current state and suggest useful next prompts.

**Workspace review date:** 2026-12-09  
**Project version in settings:** `0.1.0-alpha`  
**Validation:** `python -m unittest discover tests -v` — 144 tests passed after installing the already-declared `reportlab` dependency.

> This describes the current working tree, not a tagged release. The repository had extensive modified and untracked files during this review; implementation status and results should be rechecked before treating them as committed or release-ready.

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

**Checkpoint status.** Two commits are proposed, with Phase 5.1 application changes and repository-wide ignore rules first, followed by Phase 6.1 research code, tests and documentation. Approval is pending and Phase 6.2 is paused.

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
