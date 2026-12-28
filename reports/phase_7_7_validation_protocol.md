# GridGuard AI · Phase 7.7 frozen validation protocol

26 December 2026 · [Phase 7.6 accepted](phase_7_6_dataset_enrichment.md) · Research only · Final evaluation awaiting explicit approval

**No candidate is genuinely untouched.** Confirmation is the primary retrospective replication sample for this model family. Both historical holdouts are secondary diagnostics. External B is optional descriptive transfer, subject to separate authorization. There is no independently adjudicated theft test here. No evaluation scores were generated, no excluded predictions or individual outcomes were read, and no model, calibration or threshold was fitted in Phase 7.7.

## Eligibility and prior exposure

The [audit](../src/detection/research_phase_7_7_audit.py) verifies the frozen split against both historical manifests by ID. File hashes cover opaque bytes. Only identity, membership, eligibility, history keys and dated readings enter the audit. CSV projections omit proxy labels and error flags. Calendar fingerprints and coverage were reproduced for every valid ID. All counts below are outcome-blind.

| Source | Prior exposure | Intended use after approval |
|---|---|---|
| SGCC confirmation, 7,158 | [Phase 7.1](phase_7_1_ml_foundation.md) evaluated two HGB policies here. All rows also appeared in the older train or validation pools. The Phase 6 split placed 5,874 in training and 1,284 in validation. | First application of these frozen comparators to this screened roster under the documented workflow. Cannot claim a pristine test. |
| SGCC legacy seed 42, 6,356 | Earlier operational evaluations. Some rows were subsequently used for Phase 6 development. | Historical union only. |
| SGCC Phase 6 holdout, 6,330 | Previously evaluated in [Phase 6.1](phase_6_1_ml_research.md) and [Phase 6.2](phase_6_2_supervised_benchmark.md). | Union with legacy, counting 908 common IDs once. The 11,778 designated rows include 34 legacy-only records failing coverage. |
| External B, 9,957 records | Previously scored in both Phase 6 studies. One malformed ID and 443 valid IDs below the coverage floor. Original acquisition terms and independence unresolved. | Optional separate 365-day diagnostic. Resolve provenance and authorization before including it. |
| Earlier development, quarantine and CEEW | Selection, fitting, diagnostics or a different forecasting task. | Never candidates for final scoring. The development-only benchmark below checks implementation fidelity. |

The original three inner folds contained 21,445 IDs. Preserve all [7.3A exclusions](phase_7_3a_time_series_classification.md), including the 281 later quarantined rows. Exclude links to **all** inner IDs, including these 281. No promotion of the 1,602 exact and 230 near holdout-linked quarantine records into the designated holdouts.

### Duplicate audit and frozen denominators

Seed a connected-component graph with the Phase 7.1 components and 7.3A audit groups. Check IDs, then exact and up-to-three-slot differences in the last 365 positions using raw values, signed-log float32 values and a scale-normalized sensitivity check. Missingness counts as a state and observed zero remains distinct. Four interleaved blocks guarantee at least one identical block for every qualifying pair. Verify candidates without a bucket cap. A raw or signed-log pair within three differences over 1,035 days must also meet the last-year bound. Shorter-window screening therefore errs toward exclusion. Shared missingness masks alone do not link consumers.

No exact final-year history matched development among the two eligible SGCC candidate pools. The uncapped graph connected **120 confirmation and 572 historical** rows to the original inner pool, including 119 and 567 linked to retained development. Also exclude components spanning both candidate pools on both sides. Counts overlap. Exclude their union once. The graph measures similarity and can connect unrelated low-activity meters. It cannot resolve changes of ID, load scale or arbitrary time shifts. Quarantine is fixed before outcomes and may alter prevalence.

For B, check ID and relative-position links against A, then separately compare January–December 2015 against those same dates in A. Quarantine any affected external component. There were zero literal ID overlaps. The unfiltered files shared two exact relative-window groups and one aligned-calendar group. **No eligible B row linked to A** under either check. This does not prove independent provenance. No readings are pooled, copied across consumers or used to fill another source.

| Cohort and track | Original rows | History eligible | Excluded by links | Retained | Components | Coverage of original |
|---|---:|---:|---:|---:|---:|---:|
| Confirmation 365 | 7,158 | 7,158 | 122 | 7,036 | 7,030 | 98.30% |
| Confirmation 1,035 | 7,158 | 4,295 | 73 | 4,222 | 4,221 | 58.98% |
| Historical union 365 | 11,778 | 11,744 | 580 | 11,164 | 11,120 | 94.79% |
| Historical union 1,035 | 11,778 | 7,051 | 316 | 6,735 | 6,713 | 57.18% |
| External 365 | 9,957 | 9,513 | 0 | 9,513 | 8,778 | 95.54% |

The historical 365-day union retains 5,014 legacy-only, 882 shared and 5,268 Phase-6-only IDs. The corresponding long counts are 3,035, 533 and 3,167. Consumers are the metric unit. Keep within-cohort repeats together for routing and uncertainty. The long track is nested inside the short track, so never add their counts or treat them as independent experiments.

## Frozen inputs and decisions

- **365 days.** SGCC uses 2015-11-02 through 2016-10-31. B uses 2015-01-01 through 2015-12-31. Require at least 183 observed slots. B overlaps the SGCC development calendar and ends earlier. This is a different measurement and proxy regime with no forward-time claim.
- **1,035 days.** SGCC only, 2014-01-01 through 2016-10-31. Require 153 of the first 305 days and 183 of each following 365 days. Restore the universally absent 2016-09-18 as missing. No interpolation, padding, repeating years or treating unavailable readings as zero. Below the 365-day minimum, abstain. Run both eligible tracks separately. For a single case summary prefer the long track when eligible, otherwise the short track. Never pick a length, model or cutoff by its score or by the size of a simulated gap.
- **Shared reference.** Reuse [7.3A](phase_7_3a_time_series_classification.md) MiniROCKET signed-log absolute and observed-mask transforms with their saved centering, biases and dilations. Each contributes 1,008 columns alongside the ordered 27 terminal-year [summaries](../src/features/consumer_profiles.py). Keep the fitted 800-tree LightGBM configuration and artifacts. Preserve observed zeros and finite negatives. Compute month features from the actual source dates.
- **[7.3B comparators](phase_7_3b_robust_temporal.md).** Keep the saved partial-convolution CNNs, observation and zero indicators, training means and scales, clipping, batch-normalization state and zero logit offsets. Clean uses the summary CNN at 1,035 days and the original plain clean CNN at 365 days. Robust uses the gap-trained CNN without summaries at both lengths. Each blend is exactly half MiniROCKET probability and half the corresponding sigmoid probability. Calibration is identity. No 7.3C Platt scaling, electrical challenger, blending across folds or new fitting.
- **Routing choice for new rows.** Existing artifacts contain three outer refits per track and no single full-pool model or cutoff. Assign each component once using its lexicographically first source ID. Hash the ASCII string `gridguard-7.7/{cohort}/{member}` with SHA-256. Interpret the first eight bytes as unsigned big-endian, modulo three, indexing `12, 02, 01`. The digits identify training folds. Share the assignment across widths, models and stresses. This new deterministic routing rule preserves each paired refit and its own decision policy. Its mixed score scales may affect pooled ranks. No outcome-dependent routing.
- **Decision.** Use score ≥ stored threshold. Each cutoff came from pooled inner predictions in the corresponding outer training set. The [machine-readable freeze](../config/phase_7_7_frozen.json) fixes full precision, folds, model hashes, epochs, P90 values, inputs, roster digests and software versions. Rounded display below.

| Days | Training folds | MiniROCKET | Clean blend | Robust blend | Training P90 |
|---|---|---:|---:|---:|---:|
| 365 | 12 | .157900 | .163437 | .166575 | 17.81256 |
| 365 | 02 | .185428 | .178677 | .220023 | 17.84272 |
| 365 | 01 | .135609 | .157332 | .128985 | 17.84970 |
| 1,035 | 12 | .178062 | .206967 | .152542 | 16.84354 |
| 1,035 | 02 | .157843 | .251714 | .179697 | 16.84838 |
| 1,035 | 01 | .151518 | .235753 | .185901 | 16.84198 |

## Predeclared analyses

**Primary question.** On 1,035-day confirmation, does the clean blend improve intact-history average precision over the paired MiniROCKET reference? Does the robust blend improve AP over both alternatives after a recent 90-day deletion? Repeat on 365-day confirmation as a separate, secondary question. Evaluate every arm in every scenario on exactly the same consumers. Always report both tracks, all outcomes and failed checks. No model selection on this evidence.

**Metrics.** The [metric implementation](../src/detection/research_phase_7_7_metrics.py) reports AP using recall increments, ROC-AUC with tied ranks, precision, recall, F1, TP, FP, TN, FN, false-positive rate, alert count and P@100/500. It also returns P@50 and FP at the first ranked prefix recovering 20%, 35% and 50% of known positives. These prefixes are descriptive. No change to policy is permitted. Use descending probability then ascending string ID for top K. Count each consumer once. On the overall panel, undefined positive-call precision is zero. Return insufficient evidence below 500 rows or with one proxy class. Report source, valid-ID, annual, history, linkage and scored denominators. A missing score fails the panel.

**Subgroups.** Use original terminal-year profiles throughout. Report support by class, confusion counts, precision, recall, F1 and FPR for training-P90 high load and its complement, missing and zero runs of at least 30 days and their complements, coverage below 75% versus higher coverage, and all observed readings zero. A missing subgroup denominator gives null. Slices overlap. No threshold is learned within a slice.

**Robustness.** Remove 7, 30, 60 and 90 consecutive slots inside the last 365 days. Also remove 90 slots inside the first 670 days of the long track. Derive a uniform fraction from the leading 53 bits of SHA-256 of `7308/{cohort}/{consumer}`, divided by 2^53. Map to the inclusive range of valid starts by flooring the fraction times the number of positions. Identical fractions pair models and common consumers across tracks. Perturb the original history afresh each time. Preserve existing gaps and membership, recompute affected summaries, retain cutoffs and record actual observations lost. These are simulated telemetry deletions. No physical outage or theft event is inferred.

**Uncertainty.** Use 300 paired component-bootstrap draws with replacement, seed 733, fixed models, scores, flags and coverage. Compute 2.5th and 97.5th percentiles for each metric in the interval table, for contrasts with the same-scenario reference, for stress minus intact, and for robust minus clean blend. Skip replicate panels below 500 or lacking a class. Report the valid count. Intervals are conditional on the fitted artifacts and prior development. These exploratory comparisons have no family-wise error guarantee.

### Acceptance criteria fixed before scoring

These are proposed research criteria. They cannot authorize deployment. Assess each confirmation track independently. Neither historical nor external performance can rescue a failed criterion.

1. Require complete verification, at least 50 examples per class, at least 20 per class in the high-load slice, and at least 285 valid draws. Otherwise stop or declare insufficient evidence. Retain at least 90% of the history-eligible cohort after linkage screening.
2. Require a positive lower 95% bound on clean AP gain over MiniROCKET. Require clean F1, P@100 and P@500 at least as high as the reference. High-load FPR must not increase and high-load recall may fall by at most five absolute percentage points.
3. Require positive lower bounds for both robust AP gains under recent 90-day loss. Require P@500 at least as high as damaged MiniROCKET and no more than twice the robust blend's own clean FP count at its original cutoffs.
4. On 1,035 days also require clean AP ≥ .60, ROC-AUC ≥ .90, F1 ≥ .65 and P@500 ≥ .70. The shorter track has different eligibility and uses only the preceding comparative criteria. All applicable conditions must pass.

The class support, retention, recall tolerance and FP limits are prespecified study choices, without a utility cost model. A failed check stays visible. Do not rerun with altered cutoffs, exclusions, calibration, weights, deletion schedules or acceptance rules.

## Reproduction and run control

[Runner](../src/detection/research_phase_7_7.py) · [Inference](../src/detection/research_phase_7_7_frozen.py) · [Tests](../tests/test_research_phase_7_7.py) · [Existing research environment](../requirements-research-7-3b.txt)

The following commands are safe before approval. Run from the repository root with the matching local artifacts.

```powershell
$py = './scratch/phase72-env/Scripts/python.exe'
$env:OMP_NUM_THREADS = '4'
$env:OPENBLAS_NUM_THREADS = '4'
$env:MKL_NUM_THREADS = '4'
$env:NUMBA_NUM_THREADS = '4'
$env:NUMEXPR_NUM_THREADS = '4'
$env:NUMBA_CACHE_DIR = Join-Path $PWD 'scratch/phase77-numba'
& $py -B -m src.detection.research_phase_7_7 audit
& $py -B -m src.detection.research_phase_7_7 benchmark
& $py -B -m unittest discover -s tests -p 'test_research_phase_7*.py'
```

- The default action runs only the blind audit. The benchmark reads only the development calendar and archived development predictions for inference. Both verify the lock, including opaque source checksums. The [freeze](../config/phase_7_7_frozen.json) pins 67 files plus the Python and package versions. The 6 tree bundles and 12 CNN checkpoints total 5,360,321 bytes. Local raw data, prior artifacts and the matching research environment are required. The code alone cannot recreate those fitted states.
- Lock SHA-256 is `54ac177cbb2aab9bbb31d086c54b9830c28666de33241ac23a6e3645b2fffc77`. The approved version must match protocol ID `8669d9c16a22245c7cb06c82b8e8cea9bbd1e4bf518ba62d924c1e47fe827f00`, derived from the lock digest and four runner modules. Any mismatch requires review before scoring.
- **Only after explicit approval**, the separate `evaluate` action requires `--approve-final` with that protocol ID. Supplying the identifier is an operator safeguard. It cannot establish consent by itself. Omit `--include-external` unless B was independently cleared and expressly included in the approved scope. The runner refuses a second launch if the final directory exists. Choose scope before first use.
- Every approved run must pass the blind audit and development replay first. Save the preflight, all prediction panels and their SHA-256 values under ignored `artifacts/ml-research/phase-7-7-final/`. Recheck the lock and panels, write `sealed_predictions.json`, then allowlist only scored IDs for outcome lookup. Save private `results.json` with all metrics. No per-consumer material belongs in Git. Preserve any partial run for review. There is no automatic restart or policy selection.

### Measured readiness and estimated time

The audit took 35.7 seconds. The separate warm development replay took 11.8 seconds including verification. It used 128 retained development consumers per outer fold, per length, on intact and archived recent-90 inputs. Across three outputs, **all 4,608 flag comparisons matched** with maximum absolute score error 1.49 × 10⁻⁸, below the 10⁻⁷ limit. These are replay checks, including repeat decisions for the same consumers.

| Four-thread CPU, warm median of five 128-row batches | Profiles | Tree and both CNNs | Joint inference per row |
|---|---:|---:|---:|
| 365 | 238 ms | 116 ms | 0.91 ms |
| 1,035 | 224 ms | 269 ms | 2.10 ms |

Windows peak working set was approximately 1,117 MiB during the standalone audit and 415–477 MiB in separate development replays. Allow at least 3 GiB of free memory for a combined run. Medians describe offline batch throughput. Single-request latency, concurrent load and production memory have not been measured.

Plan **12–17 minutes** for the four SGCC panels, or **15–20 minutes** including B. SGCC requires 91,000 short and 65,742 long consumer-scenario passes, with one common tree per pair. B adds 47,565 short passes. The estimate includes feature extraction, verification, bootstrap and local output overhead. Actual time depends on CPU contention and compilation cache. No excluded cohort was timed.

**Deployment limit.** The undated FLAG and CHK_STATE proxies have unknown equivalence, selection and onset. A high rank cannot date an incident or establish theft, economic benefit, an actionable probability or suitability for enforcement. Before any operational proposal, obtain service-linked pre-decision histories, independently dated and cleared inspections, sampling probabilities, a future service-disjoint cohort and utility-specific review costs. Keep optimization, promotion and final evaluation paused pending the stated approvals.
