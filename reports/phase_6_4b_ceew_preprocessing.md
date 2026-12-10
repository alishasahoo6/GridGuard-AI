# Phase 6.4B — Isolated CEEW telemetry preprocessing

## Sources and reproduction

The source is CEEW's *High frequency smart meter data from two districts in India (Mathura and Bareilly)*, Harvard Dataverse v2.0, **CC0 1.0**. The approved pilot uses the smallest interval original per district, Bareilly 2019 and Mathura 2021, plus both published daily series. The acquisition script pins the release and limits the four downloads to the approved scope and size. The Dataverse catalog MD5s match the original CSV downloads. The first Bareilly daily probe was Dataverse's 1,006,555-byte transformed TAB rendition, which had a different checksum. It was preserved as an unused local probe. The run records catalog MD5 and local SHA-256 for each input. [Dataset release](https://doi.org/10.7910/DVN/GOCHJH) · [Publisher field guide](https://dataverse.harvard.edu/api/access/datafile/5425483)

| Input | Dataverse file ID | Original bytes |
|---|---:|---:|
| Bareilly 2019 intervals | 5425325 | 142,557,800 |
| Mathura 2021 intervals | 5425312 | 26,711,040 |
| Bareilly daily aggregates | 5425327 | 978,437 |
| Mathura daily aggregates | 5425326 | 578,103 |
| **Total original data** | | **170,825,380** |

The total including the unused rendition and downloaded release metadata is approximately **171.84 MB**, below the **250 MB** ceiling. All files stay in the ignored research tree.

```powershell
& ./src/detection/download_ceew_phase_6_4b.ps1
python -B -m src.detection.research_phase_6_4b --run-id phase-6-4b-reproduction-01
python -B -m unittest tests.test_research_phase_6_4b -v
```

The downloader validates existing inputs and skips verified files. The preprocessor verifies them again and requires a fresh run ID. It uses the existing Python dependencies. The SGCC pipeline, frozen Phase 6.2 model, Phase 6.3 artifacts, and application are outside the run's input and output paths.

## Data quality and aggregation

- Original source values remain in the checksummed files. A compressed quality overlay maps flags back by one-based data record number, excluding the header. Unlisted source records have zero flags and were used for rollups. Known columns specify energy (kWh), average voltage (V), average current (A), and frequency (Hz). The input validator checks district meter format, offset-naive timestamps, 180-second grid alignment, missing and malformed fields, negative readings, screening bands, and cross-channel contradictions. Screening bands (207–253 V and 45–55 Hz for nonzero values) flag readings for review and are not regulatory compliance criteria.
- Equal parsed readings at the same meter timestamp are counted once, and contradictory duplicate keys are kept in the original and excluded from rollups. Missing telemetry means an expected timestamp has no on-grid source record. Conflicts and unavailable channel values reduce usable coverage under separate fields. Measured energy zeros remain in the energy sum. All four channels simultaneously zero triggers a candidate interruption flag. No absent slots are filled. No interruption is adjudicated by the pipeline.
- The local calendar uses the source's timestamp labels and expects 480 slots per day within each meter's observed span. `Asia/Kolkata` remains plausible but unconfirmed. The output includes observed partial kWh, complete-day kWh, counts and coverage, and voltage/current/frequency count, mean, minimum, maximum and sample standard deviation. Channel statistics retain valid zeros, including candidate interruption intervals. Flag totals can overlap.
- Reconcile by district, meter and source calendar date. A priori, derive mean active kW only where each district shows at least 30 complete matched days and at least 95% of complete pairs agree within 0.001 kWh. This tests the interval energy interpretation. Observed-interval average power is observed kWh divided by valid interval hours. Complete-day average power uses 24 hours. Partial-day averages describe observed intervals and can be biased by missingness. There is no direct power channel or confirmed interruption event field.

## Split and Phase 6.4C plan

The daily outputs contain **same-day** statistics and the outcome kWh. For forecasting, generate lags relative to an explicit issue time. Do not feed target-day statistics into a day-ahead forecast. For anomaly triage, define whether a score is issued after the complete meter-day or during it, and construct features accordingly.

The proposed known-meter split uses approximately 60%/20%/20% contiguous calendar blocks per district. The grouped track assigns disjoint meter groups within each district with fixed SHA-256 ordering, uses train groups in the early block, validation groups in the middle block and test groups in the late block. Meter IDs proxy households because no replacement or linking map was verified. The manifests precede feature window construction. A future run should purge crossing target windows, preserve only permitted historical context, and fit transformations and thresholds on training and validation as appropriate. The two district pilots represent different years, so a district comparison includes calendar shift.

Phase 6.4C should start with complete-day day-ahead forecasting baselines and audit out-of-sample coverage, especially on the shorter Mathura window. Then compare CEEW-only Isolation Forest rankings with robust residual and coverage baselines at a fixed review budget. Separately review candidate interruptions against utility or device records when available. The source has no verified theft labels, and the preprocessing artifacts contain no target for theft.

## Completed pilot results

| Result | Bareilly | Mathura |
|---|---:|---:|
| Interval rows | 2,919,315 | 550,560 |
| Meters | 46 | 35 |
| Observed date span | 2019-05-09 to 2019-12-31 | 2021-01-01 to 2021-02-20 |
| Meter-days within observed spans | 7,046 | 1,677 |
| Missing timestamp slots | 462,765 / 3,382,080 (13.68%) | 254,400 / 804,960 (31.60%) |
| Fully missing meter-days | 961 | 530 |
| Gaps between successive observations longer than three minutes | 463 | 261 |
| Zero-energy rows with positive voltage | 290,932 | 47,926 |
| All-zero candidate interruption slots | 184,728 | 66,550 |
| Nonzero voltage outside the screening band | 942,036 | 292,202 |
| Nonzero frequency outside the screening band | 1,042 | 12 |
| Cross-channel inconsistency flags | 1,772 | 45 |
| Complete meter-days agreeing with published kWh | 6,079 / 6,079 | 1,147 / 1,147 |
| Partial meter-days agreeing with published kWh | 6 / 6 | No pairs |

Neither source had duplicate meter-time keys, invalid meter IDs, invalid or off-grid timestamps, blank or malformed measurement cells, or negative channel values. The missing telemetry above consists of absent timestamps. Cadence was 180 seconds outside the reported longer gaps. Candidate interruption counts measure flagged three-minute rows, with no implication of event counts or confirmed outage duration.

Both districts passed the reconciliation gate and include derived average active kW. For the complete matched days the energy differences were at floating-point rounding scale. The agreement verifies reproduction of the publisher's aggregation, with no independent check of meter calibration or outage encoding. Six Bareilly partial observations also match the published daily value. They remain partial because a published match cannot establish coverage of missing intervals. Exclude incomplete days from the initial forecasting target and report sensitivity to candidate interruption intervals.

The temporal cut dates were **2019-09-28 / 2019-11-14** for Bareilly and **2021-01-31 / 2021-02-10** for Mathura. In the grouped manifest, Bareilly has 1,635 train, 423 validation and 394 test meter-days, and Mathura has 604, 70 and 66, before quality filtering. That small Mathura test block should be treated as a limited feasibility check. Split counts include calendar entries with unavailable readings.

Preprocessing took **56.9 seconds** after acquisition. **Three focused regression tests passed**. A separate check of the emitted files reproduced complete-day reconciliation counts, coverage arithmetic, power calculations, and grouped split separation. No models were trained.

### Generated artifacts

- [Provenance and input SHA-256 fingerprints](../artifacts/ml-research/phase-6-4b-preprocessing/provenance.json) · [Machine-readable results](../artifacts/ml-research/phase-6-4b-preprocessing/results.json)
- [Bareilly features](../artifacts/ml-research/phase-6-4b-preprocessing/bareilly_features.csv) · [Mathura features](../artifacts/ml-research/phase-6-4b-preprocessing/mathura_features.csv)
- [Bareilly reconciliation](../artifacts/ml-research/phase-6-4b-preprocessing/bareilly_reconciliation.csv) · [Mathura reconciliation](../artifacts/ml-research/phase-6-4b-preprocessing/mathura_reconciliation.csv)
- [Bareilly quality overlay](../artifacts/ml-research/phase-6-4b-preprocessing/bareilly_interval_quality.csv.gz) · [Mathura quality overlay](../artifacts/ml-research/phase-6-4b-preprocessing/mathura_interval_quality.csv.gz)
- [Bareilly proposed splits](../artifacts/ml-research/phase-6-4b-preprocessing/bareilly_splits.csv) · [Mathura proposed splits](../artifacts/ml-research/phase-6-4b-preprocessing/mathura_splits.csv)
