# Phase 7.9 · Frozen ML research API

27 December 2026 · [Phase 7.8 accepted](phase_7_8_final_evaluation.md) · Optimization cycle closed · Local access instructions updated for Phase 7.10

**Neither confirmation track met the [frozen criteria](phase_7_7_validation_protocol.md).** Keep the [Phase 7.3B](phase_7_3b_robust_temporal.md) clean and robust blends as offline comparators. MiniROCKET remains the matched reference. Acceptance of the evaluation records its completion. It confers no deployment approval.

The [research router](../src/api/routers/research.py) reads saved evidence for the [ML Research Lab](../frontend/src/app/research/page.tsx). It has no training, inference, threshold selection, review submission or enforcement action. Operational scoring, consumer rankings, alerts and the Phase 6 evidence routes remain separate.

## Using the local API

Phase 7.10 requires a direct loopback connection and a bearer key on all nine routes. Provision the [matching archive](#reproducing-the-view) and choose a random key in a private password manager. From the repository root, run the following in the existing API environment. The prompt hides the key. Disabling access logs keeps exact IDs out of routine request logs.

```powershell
$key = Read-Host "Local research key" -AsSecureString
$env:GRIDGUARD_RESEARCH_TOKEN = [System.Net.NetworkCredential]::new('', $key).Password
try {
    python -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
} finally {
    Remove-Item Env:GRIDGUARD_RESEARCH_TOKEN
    $key.Dispose()
}
```

Start the frontend in a separate terminal with no key in its environment. From `frontend/`, run `npm run build` then `npm run start -- --hostname 127.0.0.1 --port 3000`. Open [ML Research Lab](http://127.0.0.1:3000/research) and enter the same key. The app holds it in memory until you lock the lab or reload. The API status badge reports service health only. A missing server key disables research access without disabling the other dashboards.

Only use this setup on an authorized local machine. Do not publish, proxy or tunnel either service. The shared key provides no individual user accounts. The lookup path contains the exact ID and may appear in browser network tools. Keep developer traces private. Never put the key in a URL, a `NEXT_PUBLIC_` variable or a screenshot.

Use [interactive documentation](http://127.0.0.1:8000/docs) or [OpenAPI JSON](http://127.0.0.1:8000/openapi.json). The [response schemas](../src/api/research_schemas.py) define contract `7.9.v1`. All paths below use **GET** under `/api/v1/research`.

| Path | Parameters | Response |
|---|---|---|
| `/overview` | None | Seven panels, available scenarios, source, proxy, denominators, final linkage coverage, status and limitations |
| `/models` | None | Model definitions, 18 fold-specific policies, training P90, thresholds, blend weights, fitted artifact digests, software versions, ordered features and evaluation hashes |
| `/metrics` | `track`, optional `scenario` | All three frozen arms, confusion counts, ranking and threshold metrics, absolute and paired 95% intervals |
| `/comparisons` | Final `track` | Matched intact results and intervals on each archived baseline's original test intersection |
| `/budgets` | `track`, optional `scenario` | Inspections, proxy positives found, remaining selections, precision, recall and lift |
| `/robustness` | `track` | Every simulated gap plus intact results, lost readings, ranking changes and false positive burden |
| `/subgroups` | `track`, optional `scenario` | Nine overlapping slices per model, denominators, rates and errors at the frozen cutoffs |
| `/acceptance` | None | All 36 confirmation checks with original operators, limits, observed values, decisions, P@500 feasibility and deployment limits |
| `/predictions/{consumer_id}` | Exact ID, `track`, optional `scenario` | Three saved scores and flags, assigned fold policies, model hashes, source keys and readings removed |

For direct API checks, use **Authorize** in the local interactive docs or supply the same key in a separate PowerShell window.

```powershell
$base = 'http://127.0.0.1:8000/api/v1/research'
$key = Read-Host "Local research key" -AsSecureString
$headers = @{ Authorization = 'Bearer ' + [System.Net.NetworkCredential]::new('', $key).Password }
try {
    (Invoke-RestMethod "$base/overview" -Headers $headers).panels
    (Invoke-RestMethod "$base/metrics?track=confirmation_1035" -Headers $headers).items
    (Invoke-RestMethod "$base/budgets?track=confirmation_1035&scenario=recent90" -Headers $headers).items
    (Invoke-RestMethod "$base/acceptance" -Headers $headers).p500_feasibility
} finally {
    $headers.Clear()
    $key.Dispose()
}
```

A missing or incorrect bearer key returns `401`. Disabled access, a nonlocal address, a disallowed browser origin or a forwarded connection returns `403`. Successful responses use `Cache-Control: private, no-store`.

### Panel selection

| `track` | Scored | Proxy positives | Use |
|---|---:|---:|---|
| `development_365` | 21,164 | 1,855 | Grouped out-of-fold development |
| `development_1035` | 12,659 | 936 | Grouped out-of-fold development |
| `confirmation_365` | 7,036 | 610 | Secondary confirmation, criteria unmet |
| `confirmation_1035` | 4,222 | 307 | Primary confirmation, criteria unmet |
| `historical_365` | 11,164 | 1,016 | Historical union, descriptive |
| `historical_1035` | 6,735 | 500 | Historical union, descriptive |
| `external_365` | 9,513 | 1,199 | External B, descriptive |

SGCC histories end on 31 October 2016. The long panel is a subset of the corresponding short panel. Never add the two populations. External B covers 2015 only. Preserve its separate CHK_STATE label and unresolved provenance. The historical union counts shared IDs once. Its Phase 6 and legacy test intersections overlap, so compare models within the same `original_test` and `matched_id_sha256`.

The `scenario` default is `clean` for intact histories. `recent7`, `recent30`, `recent60` and `recent90` remove a contiguous block from the terminal year. Only the long tracks include `early90`, a deletion in the first 670 days. Each simulation starts from the original history and retains membership and cutoffs. A simulated gap cannot establish a physical outage.

### Frontend contract

- Read `/overview` first and use its `panels[].track` and `scenarios` values for selectors. Keep development, confirmation and descriptive results visibly separate. In final coverage, `fraction` uses the original population. The retention criterion uses the history-eligible denominator.
- Keep the `disclosure` visible. All successful responses include `research_only=true`, `deployment_ready=false`, `automatic_enforcement=false`, `label_type=retrospective_proxy`, `schema_version`, `protocol_id` and `artifacts`. FLAG and CHK_STATE are undated proxies with uncertain equivalence. A positive flag cannot confirm theft. A negative flag cannot establish that a field inspection cleared the consumer.
- Join results by track, scenario and model ID. The model `clean` and the scenario `clean` are distinct dimensions. Every scenario includes `rocket`, `clean` and `robust`. Avoid choosing the highest score or substituting robust automatically. Treat fold codes and IDs as case-sensitive strings with leading zeros preserved.
- Render `ap` as average precision and `roc` as ROC-AUC. Rates are fractions. `p50`, `p100` and `p500` measure precision in ranked prefixes. `fp20`, `fp35` and `fp50` count proxy negatives at matched 20%, 35% and 50% recall using known outcomes. These prefixes are retrospective diagnostics. `alerts` counts saved positive flags at the original cutoffs.
- Each interval gives `estimate`, `low`, `high` and `valid_draws`. For `reference=absolute` the estimate is the metric itself. Other entries subtract the named reference, expressed as `scenario/model` in metrics and as the archived model in matched comparisons. The paired 95% intervals condition on the fits and roster. They omit training and selection uncertainty.
- Budget `other_flags` counts selected proxy negatives. Final tables cover 50, 100 and 500 places. Intact development uses the [Phase 7.4](phase_7_4_error_intelligence.md) table from 25 to 2,000. For development stresses the API derives counts, recall and lift from the exact saved P@K, K and class totals. It never creates a dispatch list.
- Subgroups use the original terminal-year profile. They cover load at or above the assigned training P90, missing runs of at least 30 days, zero runs of at least 30 days, coverage below 75%, their complements and observed zeros only. Preserve undefined final subgroup rates as `null`. Development retains the original nested policy and rates. Gap changes compare each model to itself on intact histories. Unrecorded development support fields are `null`.
- For a known ID, request one track and scenario at a time. `items[].score` and `saved_flag` come from the named `score_key` and its flag array. `items[].fit` identifies the model, phase, training folds, threshold and hashes. Responses specify `Cache-Control: private, no-store`. The API exposes no roster, consumer outcomes, raw telemetry or model binaries. Do not use predictions to create operational review priorities or enforcement actions.
- Handle `404` as no saved prediction for the requested ID and panel, `422` as an invalid selection and `503` as unavailable or inconsistent research evidence. Validation errors include an array of issues in `detail`. Both `404` and `503` return a string in `detail`. Show unavailable data explicitly. Never substitute a zero, another panel or an operational score. Mutating methods on these paths return `405`.

## Decision and P@500 feasibility

On long confirmation the clean blend reached AP 0.50007 and P@100 of 75%, compared with 0.44817 and 64% for the reference. High-load recall fell by 5.88 percentage points. On short confirmation clean AP fell to 0.31203 from 0.32148. With recent 90-day gaps the robust blend's false positives rose from 449 to 2,085 on short confirmation and from 199 to 810 on long confirmation.

**The long-track clean P@500 target is mathematically infeasible on this roster.** The 4,222 consumers include only 307 proxy positives. Even a perfect ranking yields at most 307 / 500 = **61.4%**. The unchanged 70% criterion requires 350 positives, a shortfall of 43. The observed clean result was 192 / 500 = **38.4%**. The check remains failed. No waiver, adjusted denominator or revised target applies. The separate long AP, ROC-AUC, F1, high-load recall and robust false-positive checks also failed. The short track has no absolute 70% requirement.

Previously exposed cohorts and undated flags cannot establish forward performance, intervention benefit or a probability of theft. Deployment would require independent, service-linked pre-decision histories, dated adjudications, verified negatives, known inspection sampling, a future service-disjoint cohort and review costs. Neither track supports operational deployment.

## Reproducing the view

The [artifact reader](../src/api/research_artifacts.py) hashes the exact bytes it parses on each request. The expected SHA-256 of the accepted Phase 7.8 `verification.json` is `f53179b1fe05687bdcfa599d66df5d968827bc116329c0f46d3db7ed5ab68a16`. It binds the [freeze](../config/phase_7_7_frozen.json), final tables, seal and predictions to protocol `8669d9c16a22245c7cb06c82b8e8cea9bbd1e4bf518ba62d924c1e47fe827f00`. Each response's `artifacts` maps the files verified for that request to their digests. The hashes under `fits` and `evaluation_sha256` describe original artifacts. The API never loads fitted weights.

Preserve exact bytes, including line endings. Provision the matching local archive under `artifacts/ml-research/` and keep it out of Git.

| Directory | Inputs |
|---|---|
| `phase-7-8-evaluation` | `verification.json` and the nine CSVs for coverage, metrics, intervals, budgets, robustness, subgroups, acceptance, matched results and matched intervals |
| `phase-7-7-final` | `sealed_predictions.json` and the five track-named NPZ panels for final lookups |
| `phase-7-3b-masked` | `verification.json`, `comparison.csv`, `intervals.csv`, `subgroups.csv`, `support.csv` and the `year/predictions` and `common/predictions` row orders and scenario NPZs |
| `phase-7-4-errors` | `budgets.csv` for intact development |

The freeze pins development verification, both `order.csv` files and the intact and recent-90 arrays. The reader additionally pins the seven other development stress arrays and the Phase 7.4 budget table. It reads NPZ arrays with pickle disabled. Missing or changed files affect the requests that need them. Restore the accepted copies. Do not rerun the one-shot evaluation.

The reference combines MiniROCKET, 27 terminal-year summaries and LightGBM. Both blends average the reference and CNN equally with identity calibration. Clean uses the plain CNN at 365 days and the summary CNN at 1,035 days. Robust uses the gap-trained CNN at both widths. Development maps held-out folds 0, 1 and 2 to training pairs `12`, `02` and `01`. Final lookup reads the sealed component assignment. The saved flag must match the fold's inclusive threshold. No research runtime packages are needed by the API.

## Verification

```powershell
python -B -m unittest -v tests.test_research_api
python -B -m unittest -v tests.test_api tests.test_research_evidence_api tests.test_review_history tests.test_alert_service tests.test_inspection_priority tests.test_model_evaluation tests.test_false_positive_analysis
.\scratch\phase72-env\Scripts\python.exe -B -m unittest -v tests.test_research_phase_7_7 tests.test_research_phase_7_8
```

Phase 7.10 passed all 13 [focused tests](../tests/test_research_api.py), including local authorization, 41 application regressions and 30 synthetic protocol and evaluation tests. The private aggregate tests skip when the verification record is absent. The last command uses the existing isolated research environment. A separate Phase 7.9 read-only check matched all 4,880 final table rows by count and checked 342 saved scores and flags across 114 lookups covering every panel and scenario. No consumer IDs were recorded in this report.

All 22 files in the Phase 7.8 verification record and all 18 fitted artifacts and 18 policy files matched their original SHA-256 values. The Phase 7.8 delivery record retains the handoff hash from that date. The [current handoff](project_status_handoff.md) now includes Phase 7.9.
