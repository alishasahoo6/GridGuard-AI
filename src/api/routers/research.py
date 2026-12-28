"""GET-only exploration of saved research results, isolated from operational scoring."""
import csv
import os
import secrets
from math import ceil
from typing import Annotated, get_args
from zipfile import BadZipFile

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.api import research_schemas as schema
from src.api.research_artifacts import (
    COHORTS, DEV, DEV_BUDGETS, REVIEW, Archive, panel,
)


bearer = HTTPBearer(auto_error=False, scheme_name="LocalResearchKey")


def local_research_access(
    request: Request, response: Response,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    """Require a direct local connection and the operator's key before reading any files."""
    if (request.client is None or request.client.host not in {"127.0.0.1", "::1"}
            or request.url.hostname not in {"localhost", "127.0.0.1", "::1"}
            or any(h in request.headers for h in ("forwarded", "x-forwarded-for", "x-forwarded-host"))
            or request.headers.get("origin") not in {
                None, "http://localhost:3000", "http://127.0.0.1:3000",
                "http://localhost:8000", "http://127.0.0.1:8000",
            }):
        raise HTTPException(403, "Research access requires a direct local connection")
    expected = os.getenv("GRIDGUARD_RESEARCH_TOKEN", "").strip()
    if not expected:
        raise HTTPException(403, "Local research access is disabled")
    if not credentials or not secrets.compare_digest(credentials.credentials.encode(), expected.encode()):
        raise HTTPException(401, "Local research key required", headers={"WWW-Authenticate": "Bearer"})
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(
    prefix="/api/v1/research", tags=["Frozen ML research"],
    dependencies=[Depends(local_research_access)],
    responses={
        401: {"model": schema.ResearchError, "description": "Local research key required"},
        403: {"model": schema.ResearchError, "description": "Local research access denied"},
        503: {"model": schema.ResearchError, "description": "Research artifact unavailable or inconsistent"},
    },
)

LIMITATIONS = [
    "Both confirmation tracks failed the frozen criteria. Historical and external results are descriptive only.",
    "The long SGCC cohort is nested inside the short cohort. Do not pool the tracks.",
    "Prior exposure, uncertain proxy equivalence and overlapping dates prevent independent or forward validation.",
    "Simulated gaps increased false positives at frozen cutoffs. Neither blend is an automatic fallback.",
    "Deployment would require service-linked pre-decision histories, dated adjudications, verified negatives, "
    "known inspection sampling, a future independent cohort and review costs.",
]


def open_archive():
    try:
        yield Archive()
    except (OSError, ValueError, KeyError, IndexError, csv.Error, BadZipFile) as exc:
        raise HTTPException(503, "Frozen research artifacts unavailable or inconsistent") from exc


Store = Annotated[Archive, Depends(open_archive)]


def select(track: schema.Track, scenario: schema.Scenario = "clean"):
    selection = panel(track)
    if scenario not in selection.scenarios:
        raise RequestValidationError([{
            "loc": ("query", "scenario"), "type": "value_error", "input": scenario,
            "msg": "early90 requires a 1035-day track",
        }])
    return selection, scenario


Case = Annotated[tuple[schema.Panel, schema.Scenario], Depends(select)]


def development_metrics(store, days, scenario=None):
    for row in store.development_rows("comparison", days, scenario):
        alerts = int(row["true_positives"]) + int(row["false_positives"])
        yield row["scenario"], schema.Metric(**row, alerts=alerts)


@router.get("/overview")
def overview(store: Store) -> schema.Overview:
    """Discover eligible tracks, evaluated populations and their research status."""
    panels = []
    for days in COHORTS:
        _, metric = next(development_metrics(store, days, "clean"))
        panels.append(schema.PanelSummary(
            **panel(f"development_{days}").model_dump(), scored=metric.n, positives=metric.positives,
            prevalence=metric.positives / metric.n, decision="development only", coverage=None,
        ))
    for row in store.rows(f"{REVIEW}/coverage.csv"):
        track = row["track"]
        coverage = schema.Coverage(**row, roster_sha256=store.lock["audit"]["tracks"][track]["roster"])
        panels.append(schema.PanelSummary(
            **panel(track).model_dump(), scored=row["scored"], positives=row["positives"],
            prevalence=row["prevalence"], decision=row["decision"], coverage=coverage,
        ))
    return schema.Overview(panels=panels, limitations=LIMITATIONS, **store.provenance())


@router.get("/models")
def models(store: Store) -> schema.Models:
    """Inspect the two frozen blends, matched reference and original fold policies."""
    fits = [store.fit_metadata(days, scope, model) for days in COHORTS
            for scope in get_args(schema.Scope) for model in get_args(schema.Model)]
    return schema.Models(
        models={
            "rocket": "MiniROCKET and LightGBM hybrid with 27 terminal-year summaries",
            "clean": "Equal blend of rocket and the plain CNN at 365 days or summary CNN at 1035 days",
            "robust": "Equal blend of rocket and the gap-trained CNN without summaries",
        },
        fits=fits, python=store.lock["python"], packages=store.lock["packages"],
        summary_features=store.lock["features"], tree_params=store.lock["tree"]["params"],
        verified_input_count=store.review["verified_inputs"], evaluation_sha256=store.review["sha256"],
        **store.provenance(),
    )


@router.get("/metrics")
def metrics(store: Store, case: Case) -> schema.Metrics:
    """Compare three frozen models on one panel with absolute and paired 95% intervals."""
    selection, scenario = case
    if selection.stage == "development":
        items = [m for _, m in development_metrics(store, selection.history_days, scenario)]
        intervals = list(store.development_rows("intervals", selection.history_days, scenario))
    else:
        items = store.final_rows("metrics", selection.track, scenario)
        intervals = store.final_rows("intervals", selection.track, scenario)
    return schema.Metrics(panel=selection, scenario=scenario, items=items, intervals=intervals,
                          **store.provenance())


@router.get("/comparisons")
def comparisons(store: Store, track: schema.FinalTrack) -> schema.Comparisons:
    """Compare with archived baselines only on the matching original test intersections."""
    return schema.Comparisons(
        panel=panel(track), items=store.final_rows("matched", track),
        intervals=store.final_rows("matched_intervals", track), **store.provenance(),
    )


def development_budgets(store, days, scenario):
    if scenario == "clean":
        clean = "clean_signal_blend" if days == 365 else "summary_blend"
        models = {"rocket": "rocket", clean: "clean", "gap_blend": "robust"}
        for r in store.rows(DEV_BUDGETS):
            if r["cohort"] == COHORTS[days] and r["model"] in models:
                yield schema.Budget(
                    model=models[r["model"]], inspections=r["budget"], positives_found=r["tp"],
                    other_flags=r["fp"], precision=r["precision"], recall=r["recall"], lift=r["lift"],
                )
    else:
        # Gap studies saved exact P@K and class counts, without a separate budget table.
        for _, metric in development_metrics(store, days, scenario):
            for k in (50, 100, 500):
                precision = getattr(metric, f"p{k}")
                hits = round(k * precision)
                yield schema.Budget(
                    model=metric.model, inspections=k, positives_found=hits, other_flags=k - hits,
                    precision=precision, recall=hits / metric.positives,
                    lift=precision / (metric.positives / metric.n),
                )


@router.get("/budgets")
def budgets(store: Store, case: Case) -> schema.Budgets:
    """Inspect proxy yield at saved inspection capacities, independently of cutoffs."""
    selection, scenario = case
    if selection.stage == "development":
        items = list(development_budgets(store, selection.history_days, scenario))
    else:
        items = store.final_rows("budgets", selection.track, scenario)
    return schema.Budgets(panel=selection, scenario=scenario, items=items, **store.provenance())


def development_gaps(store, days):
    support = {r["scenario"]: r["removed"] for r in store.rows(f"{DEV}/support.csv")
               if r["cohort"] == COHORTS[days]}
    metrics = list(development_metrics(store, days))
    intact = {m.model: m for case, m in metrics if case == "clean"}
    for case, m in metrics:
        base = intact[m.model]
        yield schema.Gap(
            scenario=case, model=m.model, mean_removed=0 if case == "clean" else support[case],
            unchanged=m.n if case == "clean" else None, mean_observed=None,
            ap=m.ap, ap_change=m.ap - base.ap, p100=m.p100, p500=m.p500,
            fp=m.false_positives, fp_change=m.false_positives - base.false_positives,
            fn=m.false_negatives, fp35=m.fp35, alerts=m.alerts, alert_change=m.alerts - base.alerts,
        )


@router.get("/robustness")
def robustness(store: Store, track: schema.Track) -> schema.Robustness:
    """Show intact results and simulated contiguous deletions at fixed thresholds."""
    selection = panel(track)
    if selection.stage == "development":
        items = list(development_gaps(store, selection.history_days))
    else:
        items = store.final_rows("robustness", track)
    return schema.Robustness(panel=selection, items=items, **store.provenance())


@router.get("/subgroups")
def subgroups(store: Store, case: Case) -> schema.Subgroups:
    """Inspect frozen-cutoff errors by original load, coverage, gap and zero slices."""
    selection, scenario = case
    if selection.stage == "development":
        items = []
        for r in store.development_rows("subgroups", selection.history_days, scenario):
            if r["policy"] == "nested":
                pos = int(r["true_positives"]) + int(r["false_negatives"])
                neg = int(r["true_negatives"]) + int(r["false_positives"])
                items.append(schema.Subgroup(**r, subgroup=r["group"], n=pos + neg, positives=pos, negatives=neg))
    else:
        items = store.final_rows("subgroups", selection.track, scenario)
    return schema.Subgroups(panel=selection, scenario=scenario, items=items, **store.provenance())


@router.get("/acceptance")
def acceptance(store: Store) -> schema.Acceptance:
    """Return every locked confirmation check, including the infeasible long-track target."""
    checks = [schema.Criterion(**r) for r in store.rows(f"{REVIEW}/acceptance.csv")]
    long = {(c.criterion, c.measure): c for c in checks if c.track == "confirmation_1035"}
    positives = int(long["support", "positives"].actual)
    target = long["long_targets", "p500"]
    k = 500
    required = ceil(target.limit * k)
    feasibility = schema.Feasibility(
        inspections=k, proxy_positives=positives, required_positives=required,
        ceiling=min(positives, k) / k, target=target.limit, observed=target.actual,
        feasible=positives >= required, passed=target.passed,
        explanation=(
            f"Even perfect ranking can place only {positives} proxy positives in {k} slots "
            f"({positives / k:.1%}). The frozen {target.limit:.0%} target requires {required}. "
            "The criterion remains unchanged and failed."
        ),
    )
    return schema.Acceptance(checks=checks, p500_feasibility=feasibility,
                             limitations=LIMITATIONS, **store.provenance())


@router.get("/predictions/{consumer_id}", responses={
    404: {"model": schema.ResearchError, "description": "No saved prediction in this panel"},
})
def predictions(
    store: Store, case: Case,
    consumer_id: Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")],
) -> schema.Predictions:
    """Look up an exact, case-sensitive ID in one saved panel. No inference or fallback."""
    selection, scenario = case
    result = store.lookup(selection, scenario, consumer_id)
    if result is None:
        raise HTTPException(404, "No saved prediction for this ID in the selected track")
    return result
