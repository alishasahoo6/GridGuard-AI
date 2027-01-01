# GridGuard AI ⚡

**Intelligent Electricity Theft Detection and Smart Grid Anomaly Monitoring**

GridGuard AI is a software-centric electricity analytics platform engineered to detect non-technical losses (NTL / electricity theft), diagnose meter malfunctions, recognize communication dropouts, reconcile feeder/transformer energy balance, and continuously monitor smart-meter streams through an integrated virtual simulator.

## Electrical calculations

The [Phase 8.1 guide and feasibility matrix](reports/phase_8_1_electrical_foundation.md) explain which quantities the local datasets support. The [offline Python package](src/electrical/) covers AC power, interval integration, configurable voltage and frequency screens, equipment loading, resistive losses and energy balances. Run `python -B -m src.electrical.audit` with the local pilot files or `python -B -m unittest discover -s tests -p "test_electrical_*.py"` without private data.

The [Phase 8.2 diagnostic report](reports/phase_8_2_electrical_diagnostics.md) covers both CEEW pilots, event timing, threshold sensitivity and positive-energy readings with zero current. Run `python -B -m src.electrical.evaluate` with the local reconciled pilot to generate the private event archive. The three GET endpoints under `/api/v1/electrical/diagnostics` use the existing local research key and serve saved evidence only.

The [Phase 8.3 engineering report](reports/phase_8_3_transformer_feeder.md) covers transformer loading, conductor losses, efficiency and synchronized feeder balances with uncertainty. Rebuild 11 synthetic scenarios with `python -B -m src.simulator.distribution_study`. The GET endpoints under `/api/v1/electrical/feeders` serve only these simulations.

The [Phase 8.4 power-quality report](reports/phase_8_4_power_quality.md) details voltage and frequency deviations on real CEEW records and separate synthetic checks for power factor, harmonics, imbalance and measurement uncertainty. The GET endpoints under `/api/v1/electrical/power-quality` keep field and simulation evidence separate.

The [Phase 9.1 reasoning report](reports/phase_9_1_electrical_fault_reasoning.md) describes rule-based review of candidate electrical problems and their counterevidence. Build the local case archive with `python -B -m src.fault_reasoning.study` and inspect it through the read-only endpoints under `/api/v1/electrical/reasoning`.

The [Phase 9.2 evidence fusion report](reports/phase_9_2_evidence_fusion.md) explains how to rank competing hypotheses within one case and prioritize checks. Use `python -B -m src.evidence_fusion.study` with the matching Phase 8 and 9.1 archives and waveform environment. The private GET endpoints under `/api/v1/electrical/fusion` preserve ties, gaps and source identity. Evidence strength is separate from severity and operational scoring.

The [Phase 9.3 validation report](reports/phase_9_3_diagnostic_validation.md) covers the full path from raw measurements to ranked investigation reports. Run `python -B -m src.diagnostic_validation.study` for the simulation preview. The locked held-out suite and the separate CEEW replay have distinct commands. Only simulations have diagnostic labels.

## IoT telemetry

The [Phase 10.1 architecture and reliability report](reports/phase_10_1_telemetry_reliability.md) documents the [v1 receiver](src/telemetry/), MQTT message contract, ordering deadlines, clock checks and diagnostic abstention. Run `python -B -m src.telemetry.study` to replay virtual devices locally without a broker or hardware. The existing streaming API and operational scorer are unchanged.

The [Phase 10.2 MQTT guide](reports/phase_10_2_local_mqtt.md) covers broker setup, durable delivery, restart recovery, API access and measured throughput. With Eclipse Mosquitto and its password tool available, start four virtual meters and a private loopback broker using `.\venv\python.exe -B -m src.telemetry.live`. Run `.\venv\python.exe -B -m src.telemetry.validation` for an isolated real MQTT exercise. Only simulated readings enter the new SQLite journal.

The [Phase 10.3 live diagnostics guide](reports/phase_10_3_live_diagnostics.md) describes the electrical calculations, three-minute diagnostic windows, report API and alert lifecycle. The same `src.telemetry.live` command starts the diagnostic worker. Use `.\venv\python.exe -B -m src.live_diagnostics.validation` to compare MQTT decisions with the frozen offline pipeline and `.\venv\python.exe -B -m src.live_diagnostics.stress` to reproduce the queue and outage tests.

The [Phase 10.4 ESP32 guide](reports/phase_10_4_esp32_dc.md) covers the [PlatformIO firmware](firmware/esp32/), INA219 wiring for an isolated DC bench, TLS MQTT and the separate DC receiver. Run `.\venv\python.exe -B -m src.telemetry.dc_validation` for the host C++ and authenticated loopback broker exercise. Both firmware profiles compiled. Physical validation is pending.

The [Phase 10.5 validation report](reports/phase_10_5_iot_validation.md) includes startup commands, 8/32/64-meter benchmarks, outage and restart checks, and paired diagnostic simulations. The [Phase 11 integration contract](reports/phase_11_telemetry_contract.md) describes private reads from the simulated AC fleet.

## Local dashboards

Follow the [Phase 11.1 setup and browser checks](reports/phase_11_1_dashboard_verification.md) to run the 11 Next.js dashboards. Open the [Grid Command Center](http://127.0.0.1:3000/command-center) to inspect simulated meter data and the separate offline SGCC confirmation results. The operator key stays in memory. Physical ESP32 validation is pending. Phase 12 requires approval.

## ML Research Lab

Phase 7.8 is accepted and the optimization cycle is closed. **Both confirmation tracks failed the frozen research criteria.** The Phase 7.3B clean and robust blends remain offline comparators alongside the MiniROCKET reference. The operational rankings, alerts and review workflow remain separate.

Open the [local ML Research Lab](http://127.0.0.1:3000/research) to compare the 365-day and 1,035-day panels, inspect budget and gap trade-offs, review subgroup errors or check a saved prediction by exact ID. The [local setup guide](reports/phase_7_9_research_api.md#using-the-local-api) covers the private artifacts and nine read-only endpoints. Access is disabled until the API operator sets `GRIDGUARD_RESEARCH_TOKEN`. Keep the key out of the frontend, source control and logs.

FLAG and CHK_STATE are undated retrospective proxies. A high score cannot establish theft or authorize enforcement. The long confirmation panel contained only 307 proxy positives, capping P@500 at 61.4%. The original 70% requirement remains a failed check.

---

## 📌 Executive Summary & Problem Domain

Electricity distribution utilities face immense non-technical losses (NTL) globally due to:
1. **Direct Tampering / Meter Bypass:** Diverting current before the meter or attaching bypass jumpers.
2. **Meter Slowdown / Hardware Tampering:** Applying physical magnets, altering neutral lines, or tampering with CT/PT ratios.
3. **Hardware Degradation & Faults:** Aging meter electronics causing drift or zero readings, distinct from intentional fraud.
4. **Communication Failures:** Telemetry packet loss in Advanced Metering Infrastructure (AMI) gateways misidentified as outages or theft.
5. **Legitimate Consumption Swings:** Rooftop solar injection, electric vehicle (EV) charging patterns, or prolonged consumer vacancy.

GridGuard AI addresses this by coupling **energy accounting** (transformer balance reconciliation) with **multi-class anomaly diagnostics**, **root-cause disambiguation**, and **model explainability** to deliver actionable forensic insights for grid dispatchers and field inspection crews.

---

## 📊 Datasets & Provenance

The platform data foundation is powered by two real Advanced Metering Infrastructure (AMI) datasets:

### Dataset 1: `data/raw/data.csv` (SGCC Benchmark)
- **Origin:** State Grid Corporation of China (SGCC) public research benchmark for electricity theft detection.
- **Dimensions:** 42,372 rows × 1,036 columns (~167 MB).
- **Consumer Identifier:** `CONS_NO` — 32-character hexadecimal MD5 hash strings. 100% unique, 0 missing.
- **Candidate Label:** `FLAG` — Binary proxy where `0` = unflagged (38,757 consumers, 91.47%), `1` = flagged for non-technical loss (3,615 consumers, 8.53%).
- **Temporal Coverage:** 1,034 calendar days (`2014-01-01` to `2016-10-31`).
  - *Chronological Reordering:* The raw file columns are sorted lexically (e.g., `2014/1/1`, `2014/1/10`...); our pipeline parses and strictly sorts columns chronologically.
  - *Calendar Sequence Gap:* Exactly one calendar date is absent in the 1,035-day sequence: `2016-09-18`.
- **Measurement Characteristics:** 25.64% missing readings, 13.21% zero readings, **0 negative readings**.

### Dataset 2: `data/raw/Electricity_Theft_Data.csv` (2015 Cohort)
- **Origin:** Distribution utility smart-meter cohort for calendar year 2015.
- **Dimensions:** 9,957 rows × 367 columns (~14.4 MB).
- **Consumer Identifier:** `CONS_NO` — 9 to 10 digit numerical account identifier strings (e.g., `8546920085`).
- **Candidate Label:** `CHK_STATE` — Binary proxy where `0` = unflagged (8,562 consumers, 86.00%), `1` = flagged (1,394 consumers, 14.00%), plus 1 row with NaN.
- **Temporal Coverage:** Exactly 365 days of calendar year 2015 (`2015-01-01` to `2015-12-31`). Header format `%d-%m-%y`.
- **Malformed Index Row 0 Artifact:**
  - Row 0 contains `CONS_NO: NaN`, `CHK_STATE: NaN`, and sequential day indices `1.0, 2.0, ..., 365.0`. Quarantined in `data/processed/quarantined_records.csv`.
- **Measurement Characteristics:** 13.58% missing readings, 15.15% zero readings, **1,442 negative readings** (minimum: `-82,809.93`).

---

## 🤖 Phase 3: Machine Learning & Anomaly Detection

### 1. Feature Engineering Suite
- **Consumer Profile Features (`src/features/consumer_profiles.py`):**
  - **Scale & Central Tendency:** `mean_consumption`, `median_consumption`, `p25_consumption`, `p75_consumption`, `iqr_consumption`.
  - **Volatility & Dispersion:** `std_consumption`, `cv_consumption` (coefficient of variation with safe denominator $\epsilon=10^{-4}$).
  - **Inactivity & Streaks:** `zero_reading_count`, `zero_reading_ratio`, `max_zero_streak`, `max_missing_streak`.
  - **Incremental Changes:** `mean_daily_abs_change`, `median_daily_abs_change`, `std_daily_abs_change`, `relative_daily_change`, `positive_change_frequency`, `negative_change_frequency`.
  - **Macro Shifts & Seasonality:** `half_period_drop_ratio` ($\frac{\text{mean}(\text{period}_2)}{\text{mean}(\text{period}_1)+\epsilon}$), `trend_slope` (normalized linear trend), `monthly_cv` (cross-month variance).
  - **Data Hygiene:** `valid_days_count`, `usable_history_ratio`, `negative_reading_count`, `outlier_count_high`.
- **Causal Time-Series Features (`src/features/time_series_features.py`):**
  - Causal backward-looking lags (`lag_1`, `lag_7`, `lag_14`, `lag_30`).
  - Rolling statistics over 7-day, 14-day, 30-day windows.
  - Rolling Median Absolute Deviation (MAD): $1.4826 \times \text{median}(|x - \text{median}(x)|)$.
  - Baseline deviations: $Z = \frac{x_t - \text{base\_median}}{\text{base\_mad} + \epsilon}$ (strictly prior history).
  - Persistent reduction streaks: consecutive days suppressed below 50% of historical 30-day baseline.

### 2. Partitioning Strategy & Leakage Prevention
- **Cohort:** Dataset A (`data.csv`, 42,372 consumers).
- **Split Proportions:** 70% Training (29,660 meters), 15% Validation (6,356 meters), 15% Test Holdout (6,356 meters).
- **Zero Consumer Leakage:** 100% of observations from any given meter reside in exactly one partition.
- **Stratification:** Stratified by candidate target label `FLAG` to guarantee identical 8.53% positive class representation across train, validation, and test sets.
- **Strict Preprocessing Isolation:** Feature median imputation and `RobustScaler` parameters are fit **strictly on the 70% training split**.

### 3. Anomaly Detection Methods & Evaluation Results
- **In-Distribution Test Holdout Evaluation (Dataset A: 6,356 Consumers):**
  - **Isolation Forest:** ROC-AUC `0.5994`, PR-AUC `0.1394`, F1 `0.1856`, Recall `52.03%`.
  - **Statistical Baseline:** ROC-AUC `0.5049`, PR-AUC `0.0793`, F1 `0.1441`, Recall `52.21%`.
- **Out-of-Distribution Transfer Benchmark (Dataset B: 9,956 Consumers):**
  - Evaluated on `Electricity_Theft_Data.csv` **WITHOUT REFITTING**:
  - **Isolation Forest:** ROC-AUC `0.6625`, PR-AUC `0.2728`, Recall `69.87%` (974 / 1,394 candidates detected).

---

## 🕵️ Phase 4: Evidence-Based Root-Cause Assessment, Prioritization & False-Positive Analysis

Phase 4 bridges the critical gap between raw mathematical anomaly scores and actionable field utility operations.

### 1. Evidence-Based Root-Cause Engine (`src/classification/cause_assessment.py`)
Distinguishes objective observed facts from operational hypotheses across seven domain outcome categories:
- `POSSIBLE_THEFT_OR_TAMPERING`: High baseline load with acute half-period drop ($< 0.40$) or extended unmetered zero streak after established consumption.
- `METER_MALFUNCTION`: Negative readings ($\ge 5$ days) indicative of CT polarity reversal, or frozen non-zero constant load ($\sigma = 0$ over $\ge 30$ days).
- `COMMUNICATION_FAILURE`: Severe telemetry dropout ($\ge 45\%$ missingness with $\ge 45$-day continuous blackout).
- `LEGITIMATE_ABNORMAL_CONSUMPTION`: Unoccupied or vacant premises ($\ge 90\%$ zero readings across entire history without abrupt drop).
- `SEASONAL_VARIATION`: High cross-month seasonal variability ($\text{CV}_{\text{month}} \ge 0.75$) with weather-correlated cycling.
- `NORMAL_BEHAVIOUR`: Nominal consumption within historical variance and low anomaly score.
- `REQUIRES_REVIEW`: Ambiguous or contradictory signals, or insufficient observation history ($< 30$ valid readings).

> [!IMPORTANT]
> **Confidence Policy:** `cause_confidence` is strictly set to `"NOT_AVAILABLE"` with the explicit domain justification:
> *"Calibrated cause probabilities require verified multi-class event labels (physical tamper logs, lab meter accuracy tests, gateway ping logs), which are not present in the current raw consumption dataset."*

### 2. Operational Field Inspection Prioritization (`src/classification/inspection_priority.py`)
Synthesizes anomaly severity, revenue/safety exposure, corroborating indicators, and telemetry data quality into five operational tiers:
- **Tiers:** `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `ROUTINE`.
- **Revenue Exposure:** Weights baseline load magnitude ($\ge 25\text{ units/day}$ = VERY_HIGH revenue impact).
- **Corroborating Evidence:** Counts independent physical/statistical signals (drop ratio, zero streaks, negative readings, abnormal volatility).
- **Data Quality Safeguards:** Meters with $< 30$ valid readings are automatically downgraded to `LOW` or `ROUTINE` with a clear explanation to prevent wasting field crews.
- **Telecom Re-routing:** Suspected communication failures are prioritized for AMI network/DCU maintenance rather than revenue audits.

### 3. Forensic Investigation Dossiers & Multi-Format Exports (`src/explainability/investigation_report.py`)
Generates comprehensive, immutable investigation case reports containing:
- Executive summary, inspection priority, and recommended diagnostic action.
- Telemetry baseline vs actual deviations.
- Top contributing anomaly features with directional interpretation.
- Observed facts vs competing hypotheses and contradicting constraints.
- Candidate label agreement benchmark.
- **Exports Supported:**
  - **JSON (`to_json`):** Machine-readable case file for utility billing integration.
  - **CSV (`to_csv`):** Flattened summary table for batch database ingestion.
  - **Markdown (`to_markdown`):** Full human-readable audit narrative.
  - **PDF (`generate_pdf`):** Professional vector PDF report powered by ReportLab with headers, metadata tables, findings, hypotheses, and compliance disclaimers.

### 4. Benchmark False-Positive Analysis (`reports/false_positive_analysis_report.md`)
Empirical audit of 6,356 test-cohort consumers with ground-truth candidate labels:
- **Benchmark False Positives:** 658 unlabelled consumers flagged at threshold $0.50$ (False Positive Rate: 11.32%).
- **Dominant Root-Cause Drivers:**
  - **41.6% (274 meters):** `PROLONGED_VACANCY_ZEROES` (median zero streak: 169.5 days).
  - **36.2% (238 meters):** `SEVERE_UNLABELLED_DROP` (unlabelled drop; historical audits lacked complete coverage).
  - **15.2% (100 meters):** `HIGH_DATA_MISSINGNESS` (AMI gateway blackouts misidentified as theft).
  - **2.4% (16 meters):** `EXTREME_VOLATILITY` (seasonal or small commercial intermittent usage).
  - **4.6% (30 meters):** Other subtle deviations.
- **Field Crew Dispatch Economics:**
  - At threshold $0.10$, False Alarm Rate is $64.77\%$ (3,766 false dispatches).
  - Raising threshold to $0.60$ drops the False Alarm Rate to $5.33\%$, increases precision to $19.27\%$, and cuts false dispatches by **$91.7\%$**.
  - Re-routing communication dropouts and checking vacancy registries eliminates over **$55\%$** of false field audits.

---

## 💻 Streamlit Investigation Center & Dashboard

Launch the interactive dashboard with:
```powershell
streamlit run app.py
```

### Dashboard Modules:
1. **🕵️ Investigation Center:**
   - **Consumer Investigation Dossier:** Filter review pool by priority, minimum score, or Consumer ID; view real-time metric badges, priority rationale, interactive Plotly telemetry charts with baseline means, observed facts vs hypotheses cards, and one-click JSON, CSV, and PDF downloads.
   - **False-Positive & Dispatch Audit:** Interactive charts showing root-cause driver breakdown, Precision-Recall operating trade-off curves, and cohort distribution comparisons.
2. **🤖 ML Anomaly Detection:** In-distribution ROC/PR metrics, confusion matrices, consumer anomaly rankings, and forensic explanations.
3. **📊 Data Explorer & Pipeline:** Raw dataset dimensions, calendar coverage, missing/zero reading distributions, and quarantine audit table.
4. **🏛️ Architecture & Roadmap:** Architectural pillars, module status, and release milestones.

---

## 🧪 Automated Test Suite

The repository maintains strict verification across all modules:

```powershell
# Run the complete test suite (all 67 passing unit tests)
python -m unittest discover tests -v
```

### Test Coverage Highlights:
- `tests/test_cause_assessment.py`: 9 tests verifying normal, theft, meter malfunction (negative readings and frozen register), communication failure, seasonal variation, vacancy, and insufficient history handling.
- `tests/test_inspection_priority.py`: 5 tests verifying CRITICAL escalation, ROUTINE baseline, short-history safety downgrades, and telecom routing.
- `tests/test_investigation_report.py`: 4 tests verifying report structure, JSON/CSV serialization, Markdown formatting, and ReportLab PDF binary generation.
- `tests/test_false_positive_analysis.py`: 4 tests verifying confusion counts, driver categorization, sensitivity curve sweeps, and markdown report generation.
- `tests/test_isolation_forest.py` & `test_statistical_detector.py`: Model fitting, reproducibility with seeds, and quantile learning.
- `tests/test_model_evaluation.py`: Zero consumer-level partition leakage and optimal threshold searches.
- `tests/test_consumer_profiles.py` & `test_time_series_features.py`: Statistical profile extractions, causal rolling MAD, and baseline reduction streaks.
- `tests/test_adapters.py`, `test_validation.py`, `test_compatibility.py`: Data ingestion, schema validation, and quarantine rules.

---

## 🗺️ Phased Development Roadmap

| Phase | Title | Scope & Deliverables | Status |
|---|---|---|---|
| **Phase 1** | **Project Initialization** | Directory structure, settings, `.gitignore`, `.env.example`, initial tests | **Completed** |
| **Phase 2** | **Data Foundation & Hygiene** | Ingestion pipeline, chronological date parsing, wide-to-long adapters, quarantine audit, SQLite indexing | **Completed** |
| **Phase 3** | **Profiling & Baseline ML Detection** | 25 profile features, causal time-series features, Statistical detector, Isolation Forest, non-leaking split, transfer evaluation, forensic explanations | **Completed** |
| **Phase 4** | **Root-Cause Assessment & Investigation Reports** | Evidence-based cause disambiguation, inspection prioritization, PDF/JSON/CSV investigation dossiers, empirical false-positive analysis | **Completed** |
| **Phase 5** | **Feeder/DT Energy Accounting & Virtual AMI Simulator** | Distribution transformer balance reconciliation, virtual smart-meter streaming simulator, FastAPI endpoints | Staged Next |
