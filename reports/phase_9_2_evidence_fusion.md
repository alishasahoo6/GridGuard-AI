# Phase 9.2 — Evidence fusion and diagnostic ranking

30 December 2026 · Engineering review

## What the ranking answers

**Which measurements should an engineer verify first within this case?** The [ranking engine](../src/evidence_fusion/engine.py) keeps all [Phase 9.1 hypotheses](phase_9_1_electrical_fault_reasoning.md), including their severity, supporting observations, counterevidence, missing measurements and alternatives. It adds an evidence breakdown, tied ranks and a checklist. Severity describes the urgency of review. Evidence strength describes support for a particular screen. Neither establishes a probability, a confirmed fault or theft.

In 2,909 field windows with competing explanations, 1,360 had multiple findings tied for first. The largest change in review order came from removing the penalty for missing context. That changed the leading set in 778 windows. **Obtain a compatible current rating and measurement basis before interpreting outlying current as overload.** All 724 gaps remain unresolved.

## Evidence boundaries

The [offline study](../src/evidence_fusion/study.py) reconstructs cases using the accepted [Phase 8.2 field events](phase_8_2_electrical_diagnostics.md), [8.3 feeder inputs](phase_8_3_transformer_feeder.md) and [8.4 power-quality evidence](phase_8_4_power_quality.md). It compares each reconstructed case with the corresponding entry in the checked Phase 9.1 database before publishing any ledgers. A missing, extra or changed case stops the build.

- **New inputs.** `rank(*packets)` uses the [Phase 9.1 evidence contract](../src/fault_reasoning/model.py). Combine disjoint measurements only when the source, equipment, run, time boundaries and provenance digest agree. Duplicate channels, wrong units, nonfinite values and unsupported sources are rejected. Producers must verify the original identity and provenance. Checksums only establish consistency with local reference files.
- **Field windows.** Keep Bareilly and Mathura separate. Use the original three-minute clock and exact meter windows. Preserve observed zeros in V, A, Hz and kWh. Missing readings stay unavailable. A gap alone leaves both supply and communications unresolved. Field readings cannot establish true power factor, harmonics or phase loading.
- **Network runs.** Use synchronized intervals on the simulation clock. A signed energy comparison needs the complete roster, residual and absolute error bound in kWh. Missing clock or roster evidence prevents clearing a balance even when its reported magnitude is small. A separate, complete loading check may still rank. A phase-specific interpretation requires the phase count.
- **Power-quality fixtures.** Each undated synthetic sample stands alone. A matching scenario name cannot join it to a feeder. Harmonic checks require a verified waveform and a positive corresponding fundamental. Nominal inconsistencies within the supplied uncertainty stay unresolved.
- **Archived inputs.** `rank_case(case)` is for integrity-checked Phase 9.1 records. It reconstructs typed readings and replays the rules. It checks event identity, interval counts, duration, window, peak measurements and signed balances before crediting event runs. Neither entry point accepts offline SGCC predictions as electrical measurements.

## How points and checks are assigned

The [rubric](../src/evidence_fusion/rubric.py) uses explicit engineering choices. The values have no fitted or probabilistic interpretation. Each hypothesis gets one support family and at most one adjustment per term. Every response lists the contributing measurement keys, shared inputs or families, applied terms and any blocking prerequisites. Follow those keys into `measurements` for values and units.

| Term | Default | When it applies |
|---|---:|---|
| Support | +3 | Direct voltage, frequency, current, phase, power-quality, consistency or bounded balance screen |
| Support | +2 | Indirect supply transition, missing-report pattern or modeled loss location |
| Persistence | +1 | At least 15 minutes of verified continuous evidence across multiple observations |
| Contradiction | −2 | Disagreeing supply channels weaken a field voltage, frequency or abnormal current interpretation |
| Uncertainty | −1 | Absolute residual exceeds the supplied allowance but falls within twice that allowance, including equality at the expanded bound |
| Missing context | −1 | One or more relevant gaps in channel coverage, rating and RMS basis, communications logs or displacement power factor |

The extra point for persistence distinguishes a sustained screen from a momentary one. A conflicting observation carries twice the deduction of a missing cross-check. The expanded allowance tests sensitivity to an understated error budget. It leaves the original signed residual and uncertainty unchanged. Unquantified uncertainty, including unknown current resolution, stays visible. The broader list of recommended measurements does not multiply penalties.

Multiple expressions of the same reading earn one support term. Voltage extrema, integrated excess and recurrence cannot add three votes. True and displacement power factor can describe one sample. A normal displacement factor challenges a phase-shift explanation while low true power factor can still coexist with distortion. The engine records this as context. It never adds points across hypotheses or compares cases.

**Persistence requires evidence for the specific finding.** A complete field window can prove a screen held throughout by its extrema. A channel conflict must cover every slot for one conflict type. A recovery marker earns no duration. Network credit requires an event spanning the same window. The combined overload event alone cannot show that both total and phase overload lasted throughout a run. Sustained modeled loss applies to total loss, with the larger component guiding the location check. Undated fixtures receive no persistence credit.

Sum the terms. A blocker or a nonpositive total withholds rank. One point is limited, two or three are moderate, and four are strong. Equal totals have equal rank, for example `1, 1, 2`. Alphabetical display within a tie has no priority meaning. A shared verification action appears once at the earliest applicable priority. Missing prerequisites take priority one. If nothing can rank, the case can return `insufficient_evidence` with recovery steps. A completed screen without a finding returns `no_rule_triggered`.

## Findings and sensitivity

| Source | Cases | Multiple hypotheses | Tied first | Insufficient | No rule triggered | Limited / moderate / strong findings |
|---|---:|---:|---:|---:|---:|---:|
| Bareilly | 97,560 | 2,226 | 948 | 463 | 0 | 2 / 81,009 / 18,576 |
| Mathura | 21,108 | 683 | 412 | 261 | 0 | 0 / 16,515 / 5,026 |
| Simulated network | 12 | 2 | 2 | 1 | 3 | 1 / 5 / 4 |
| Synthetic power quality | 8 | 2 | 2 | 1 | 0 | 0 / 9 / 0 |

The field windows come from event-selected records. Several hypotheses can describe one window. Counts measure diagnostic coverage and cannot estimate fault prevalence or ranking accuracy. There are no independent adjudications for these findings.

Each sensitivity run changes one policy choice. The table counts **cases** in which any hypothesis changed points, band or membership in first place. In this study the cases with any change in numeric rank were exactly those with a different first-place set.

| Policy change | Field cases with changed points | Changed band | Changed first in Bareilly | Changed first in Mathura | Network cases with changed points |
|---|---:|---:|---:|---:|---:|
| Remove missing-context cost | 16,646 | 4,764 | 334 | 444 | 1 |
| Disable persistence | 37,845 | 23,588 | 48 | 28 | 5 |
| Require 60 minutes | 22,073 | 12,326 | 12 | 6 | 0 |
| Remove contradiction cost | 5 | 5 | 5 | 0 | 0 |
| Expand the residual allowance fourfold | 0 | 0 | 0 | 0 | 1 |

No simulation changed its leading set. No power-quality fixture changed points. The field signal most sensitive to missing context was current above a per-meter statistical fence. In **246 Bareilly and 402 Mathura windows**, that screen and supply recovery were the only findings and tied at two points each. Removing the one-point deduction would put current first. Even a strong reported deviation needs independent verification.

### Reproducible scenario checks

| Simulation | Expected review |
|---|---|
| `overload` and `single_phase` | Aggregate and phase overload tie at three in the first run, with one shared action. A single overloaded interval in the second run also gets three. Neither gets an unproven duration bonus |
| `phase_imbalance` in the network | A 110% phase peak with 65% aggregate loading supports phase overload and imbalance, each at four. Check phase allocation, neutral current, nameplate and thermal history |
| `technical_losses` and `winding_stress` | Sustained high total loss gives three points. The dominant modeled component directs the first check to the line in one run and the transformer in the other |
| `unmetered_consumption` and `meter_error` | +11.256 ± 0.898 kWh and −2.444 ± 0.802 kWh both receive four. At four times the allowance the negative case falls to three. Review meter ratios, synchronization and the service map |
| `missing_telemetry` and `timestamp_mismatch` | Localized missing reports get one point pending uptime and packet checks. Mismatched clocks withhold the balance |
| `harmonic_distortion` and `shared_fifth` | Both true power factor and distortion tie at three. Check synchronized waveforms and harmonic content |
| `within_uncertainty` and `inconsistent_measurements` | The first remains unresolved. Only the second supports a three-point measurement inconsistency outside the supplied bounds |

## Reproduction and local API

Use the accepted local Phase 8.2–8.4 files and the Phase 9.1 archive. Run from the project root. The exact replay on Windows used the existing **Python 3.13.9 and NumPy 2.3.5** environment. The first command checks the eight waveform and scalar or phase fixtures before the longer replay. The second publishes only the Phase 9.2 study.

```powershell
python -B -c "from src.fault_reasoning.scenarios import quality_cases; print(len(list(quality_cases())))"
python -B -m src.evidence_fusion.study
```

Python 3.12.16 with NumPy 2.5.5 produced 15 small differences in synthetic waveform results. The exact comparison correctly stopped that build. Use the original environment for archive replay. Preserve the accepted source files and checksums.

The [local directory](../artifacts/electrical-diagnostics/phase-9-2/) holds four source-specific compressed CSV ledgers, `summary.json` and `summary.sha256`. Each ledger contains one row per finding or one blank finding row for a case without hypotheses. The summary binds the policy, case database digest, ledger checksums, counts and sensitivity results. Keep case IDs, ledgers, summaries, request paths and responses local.

To compare a new replay with the existing study without replacing it, run this Python snippet in the matching environment.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from src.evidence_fusion.archive import DIRECTORY, summary
from src.evidence_fusion.study import build

with TemporaryDirectory(dir=DIRECTORY.parent) as tmp:
    fresh = Path(tmp)
    assert build(fresh) == summary(fresh) == summary()
    for path in fresh.iterdir():
        assert path.read_bytes() == (DIRECTORY / path.name).read_bytes()
```

The [GET-only router](../src/api/routers/evidence_fusion.py) requires the existing [direct loopback and research key controls](phase_7_9_research_api.md#using-the-local-api). Success responses are private and no-store. The [reader](../src/evidence_fusion/archive.py) verifies the study and matching reasoning archive before returning rankings computed for a bounded page. No request writes files, accepts new measurements or changes the policy.

| GET under `/api/v1/electrical/fusion` | Use |
|---|---|
| `/overview` | Read the default policy, five sensitivity variants, source counts, rule names and local example IDs |
| `/{group}/cases` | Choose `bareilly`, `mathura`, `network` or `power_quality`. Filter by `hypothesis`, `outcome`, `run` or `equipment`. A matching case retains all alternatives. Use `next_after` as `after` with unchanged filters. The default limit is 25 and the maximum is 100 |
| `/{group}/cases/{identifier}` | Inspect one scoped case, signed measurements, terms, explanations and ordered checks. Cross-group lookups return 404 |

Missing or wrong credentials return 401. Disabled or indirect access returns 403. Invalid filters return 422. Unavailable or inconsistent archives return 503. Restore matching local files before retrying.

## Verification record

The [engine and study tests](../tests/test_evidence_fusion.py) and [API tests](../tests/test_evidence_fusion_api.py) ran in the existing application environment. Saved-archive tests require the private files. All **32 focused tests and 237 regression checks passed**. To repeat the checks in PowerShell, use the local application interpreter.

```powershell
.\venv\python.exe -B -m unittest tests.test_evidence_fusion tests.test_evidence_fusion_api
$regression = @(
    "tests.test_electrical_physics", "tests.test_electrical_telemetry", "tests.test_electrical_energy"
    "tests.test_electrical_diagnostics", "tests.test_electrical_diagnostics_api", "tests.test_electrical_power_quality"
    "tests.test_electrical_power_quality_api", "tests.test_transformer_feeder", "tests.test_distribution_study"
    "tests.test_fault_reasoning", "tests.test_fault_reasoning_api", "tests.test_energy_accounting"
    "tests.test_simulator", "tests.test_scenario_evaluator", "tests.test_research_phase_6_4b"
    "tests.test_research_api", "tests.test_research_evidence_api", "tests.test_api"
    "tests.test_app", "tests.test_review_history", "tests.test_cause_assessment"
    "tests.test_alert_service", "tests.test_inspection_priority"
)
.\venv\python.exe -B -m unittest @regression
```

Two temporary builds reproduced all six study files byte for byte. A separate scan of the read-only SQLite database and all **121,876 ledger rows** matched 118,688 cases, 121,147 findings and 121,977 unique field event IDs. The scan checked severity, points, terms, bands, dense ranks, verification actions and grouped counts. All 15 prior electrical files, 67 Phase 7.7 entries, 22 Phase 7.8 entries and nine research API pins passed checksum checks.

Phase 9.1 is accepted. No new dependencies, retraining, operational scoring changes or frontend edits. **Phase 9.3 requires approval.**
