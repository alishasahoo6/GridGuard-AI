"""Read-only verification and aggregate exports for the approved Phase 7.7 run.

This module neither runs models nor starts/restarts evaluation. It consumes only
a completed, sealed run and the separately pinned historical baseline archive.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from src.detection import research_phase_7_7 as protocol
from src.detection import research_phase_7_8_baselines as history
from src.detection.research_phase_7_2a import ROOT, STUDIES, digest, read, save
from src.detection.research_phase_7_7 import FINAL, audit, frozen, metrics
from src.detection.research_phase_7_8_baselines import require

OUT = STUDIES / "phase-7-8-evaluation"
ID = "8669d9c16a22245c7cb06c82b8e8cea9bbd1e4bf518ba62d924c1e47fe827f00"
METRICS = ("ap", "roc", "f1", "precision", "recall", "p50", "p100", "p500", "fp20", "fp35", "fp50")
SLICES = ("high_load", "other_load", "long_gap", "short_gap", "low_coverage", "high_coverage",
          "long_zero", "short_zero", "observed_zero_only")


def completed():
    require((FINAL / "results.json").is_file(), "A completed frozen evaluation is required")
    lock = frozen.verify()
    data = read(FINAL / "results.json")
    seal = read(FINAL / "sealed_predictions.json")
    before = read(FINAL / "preflight.json")
    require(protocol.protocol_id() == seal["protocol"] == ID and seal["inputs"] == frozen.LOCK_DIGEST,
            "Unexpected protocol")
    require(seal["audit"] == lock["audit"] and seal["include_external"], "Incorrect scope")
    require({**before, "panels": seal["panels"]} == seal, "Preflight mismatch")
    require({k: data[k] for k in seal} == seal, "Final run differs from sealed manifest")
    require(set(data["results"]) == set(seal["panels"]) == set(lock["audit"]["tracks"]),
            "Missing track")
    for name, checksum in seal["panels"].items():
        require(digest(FINAL / (name + ".npz")) == checksum, "Changed prediction file")
    return data, lock


def confusion(y, flags, row, subgroup=False):
    tp = int(np.count_nonzero(flags & (y == 1)))
    fp = int(np.count_nonzero(flags & (y == 0)))
    fn, tn = int(y.sum())-tp, int((y == 0).sum())-fp
    require((tp, fp, fn, tn) == tuple(row[k] for k in
            ("true_positives", "false_positives", "false_negatives", "true_negatives")),
            "Confusion counts differ")
    require(len(y) == row["n"] and int(y.sum()) == row["positives"], "Support differs")
    for key, num, den in [("precision", tp, tp+fp), ("recall", tp, tp+fn),
                          ("false_positive_rate", fp, fp+tn), ("f1", 2*tp, 2*tp+fp+fn)]:
        expected = num/den if den else (None if subgroup else 0)
        require(row[key] == expected, "Rate mismatch: " + key)


def verify_ranking(y, ids, scores, row):
    order = np.lexsort((ids, -scores))
    positive = np.cumsum(y[order])
    expected = {"ap": average_precision_score(y, scores), "roc": roc_auc_score(y, scores)}
    for k in (50, 100, 500):
        expected[f"p{k}"] = positive[k-1] / k
    for r in (20, 35, 50):
        need = (int(y.sum())*r + 99)//100
        expected[f"fp{r}"] = int(np.flatnonzero(positive >= need)[0])+1-need
    for key, value in expected.items():
        require(abs(row[key] - value) < 1e-12, "Ranking mismatch: " + key)
    return order


def verify_policy(p, flags, thresholds):
    require(np.isfinite(p).all() and np.all((p >= 0) & (p <= 1)), "Invalid probability")
    require(flags.dtype == bool and np.array_equal(flags, p >= thresholds), "Frozen decision mismatch")


def verify_roster(track, arrays, expected, lock, manifest, dev):
    ids, groups, scopes = (arrays[k] for k in ("ids", "component", "scope"))
    cohort, width = track.split("_")
    require(len(ids) == expected["retained"] and (ids[1:] > ids[:-1]).all(), "ID order changed")
    t = audit.Track(cohort, int(width), ids, groups, scopes, None, None, None)
    require(t.fingerprint() == expected["roster"], "Frozen roster hash changed")
    require(len(set(groups)) == expected["components"], "Component count changed")
    require(all(audit.route(cohort, g) == s for g, s in zip(groups, scopes, strict=True)),
            "Changed model assignment")
    source = manifest.loc[ids]
    require(source.exclusion.eq("").all() and not len(source.index.intersection(dev.index)),
            "Excluded row or training ID")
    if cohort != "external":
        role = "confirmation" if cohort == "confirmation" else "designated_holdout"
        require(source.phase_7_partition.eq(role).all(), "Unexpected SGCC partition")
        require(not source.component.isin(dev.component).any(), "Old component crossed training")
    else:
        require(source.partition.eq("external").all() and width == "365", "Wrong external track")
    require(not source.history_group.isin(dev.history_group).any(), "Exact development history")
    policies = [lock["policies"][f"{width}_{s}"] for s in scopes]
    require(np.array_equal(arrays["train_p90"], [p["p90"] for p in policies]), "Changed load boundary")
    for first, second in zip(SLICES[:8:2], SLICES[1:8:2], strict=True):
        require(np.array_equal(arrays["slice_"+first], ~arrays["slice_"+second]), "Subgroup mismatch")
    return t, {m: np.array([p[m] if m == "rocket" else p[m]["threshold"] for p in policies])
               for m in frozen.MODELS}


def budget_rows(context, y, order):
    for k in (50, 100, 500):
        found = int(y[order[:k]].sum())
        yield dict(**context, inspections=k, positives_found=found, other_flags=k-found,
                   precision=found/k, recall=found/int(y.sum()), lift=(found/k)/float(y.mean()))


def verify_intervals(track, report):
    ci = report["intervals"]
    require(ci["requested"] == 300 and 0 < ci["valid"] <= 300, "Invalid bootstrap count")
    points = report["metrics"]
    require(set(ci["bounds"]) == set(points), "Incomplete interval panel")
    for key, intervals in ci["bounds"].items():
        case, arm = key.split("/")
        require(set(intervals) == {"absolute", *metrics.references(key)}, "Missing contrast")
        for reference, bounds in intervals.items():
            require(set(bounds) == set(METRICS), "Interval field mismatch")
            for metric in METRICS:
                lo, hi = bounds[metric]
                require(np.isfinite([lo, hi]).all() and lo <= hi, "Invalid interval")
                value = points[key][metric]
                if reference != "absolute":
                    value -= points[reference][metric]
                yield dict(track=track, scenario=case, model=arm, reference=reference, metric=metric,
                           estimate=value, low=lo, high=hi, valid_draws=ci["valid"])


def acceptance_rows(track, report):
    decision = report["decision"]
    if not track.startswith("confirmation_"):
        require(decision == {"status": "descriptive only"}, "Ineligible acceptance cohort")
        return
    width = int(track.split("_")[1])
    require(metrics.acceptance(report, width) == decision, "Stored decision does not reproduce")
    rows, ci = report["metrics"], report["intervals"]
    intact, base = rows["clean/clean"], rows["clean/rocket"]
    stress, damaged = rows["recent90/robust"], rows["recent90/rocket"]
    h, b = (r["slices"]["high_load"] for r in (intact, base))
    lower = ci["bounds"]["recent90/robust"]
    coverage = report["coverage"]
    checks = [
        ("support", "positives", intact["positives"], ">=", 50),
        ("support", "negatives", intact["n"]-intact["positives"], ">=", 50),
        ("support", "high_load_positives", h["positives"], ">=", 20),
        ("support", "high_load_negatives", h["negatives"], ">=", 20),
        ("support", "valid_draws", ci["valid"], ">=", 285),
        ("retention", "retained_fraction", coverage["retained"]/coverage["history_eligible"], ">=", .90),
        ("clean_ap", "lower_ap_gain", ci["bounds"]["clean/clean"]["clean/rocket"]["ap"][0], ">", 0),
        ("clean_f1", "f1", intact["f1"], ">=", base["f1"]),
        ("clean_budget", "p100", intact["p100"], ">=", base["p100"]),
        ("clean_budget", "p500", intact["p500"], ">=", base["p500"]),
        ("high_load_fpr", "high_load_fpr", h["false_positive_rate"], "<=", b["false_positive_rate"]),
        ("high_load_recall", "high_load_recall", h["recall"], ">=", b["recall"]-.05),
        ("robust_ap", "lower_gain_vs_rocket", lower["recent90/rocket"]["ap"][0], ">", 0),
        ("robust_ap", "lower_gain_vs_clean", lower["recent90/clean"]["ap"][0], ">", 0),
        ("robust_budget", "p500_recent90", stress["p500"], ">=", damaged["p500"]),
        ("fixed_fp_limit", "fp_recent90", stress["false_positives"], "<=",
         2*rows["clean/robust"]["false_positives"])]
    if width == 1035:
        checks += [("long_targets", k, intact[k], ">=", v)
                   for k, v in (("ap", .6), ("roc", .90), ("f1", .65), ("p500", .70))]
    verified = {}
    for key, measure, actual, op, limit in checks:
        passed = {">=": actual >= limit, "<=": actual <= limit, ">": actual > limit}[op]
        verified[key] = verified.get(key, True) and passed
        yield dict(track=track, criterion=key, measure=measure, actual=actual, comparison=op,
                   limit=limit, passed=passed, panel_status=decision["status"])
    support = verified.pop("support")
    if support:
        require(verified == decision["checks"], "Criterion accounting disagreement")
    else:
        require(decision["status"].startswith("insufficient"), "Missing support gate")


def flatten(track, t, y, arrays, thresholds, report, tables):
    coverage = report["coverage"]
    require(coverage["scored"] == len(y) == coverage["retained"], "Partial scoring")
    tables["coverage"].append(dict(track=track, **coverage, components=len(set(t.groups)),
        positives=int(y.sum()), prevalence=float(y.mean()), decision=report["decision"]["status"]))
    tables["intervals"].extend(verify_intervals(track, report))
    tables["acceptance"].extend(acceptance_rows(track, report))
    points = report["metrics"]
    require(set(points) == {f"{c}/{m}" for c in protocol.scenarios(t.width) for m in frozen.MODELS},
            "Incomplete panel")
    intact = {}
    for case in protocol.scenarios(t.width):
        support = report["support"][case]
        removed = arrays[case+"_removed"]
        starts = arrays[case+"_start"]
        require(support["mean_removed"] == removed.mean() and support["unchanged"] == (removed == 0).sum(),
                "Incorrect gap support")
        if case == "clean":
            require(np.all(starts == -1) and not removed.any(), "Damaged original inputs")
        else:
            early = case == "early90"
            days = 90 if early else int(case[6:])
            offset, end = (0, 670) if early else (t.width-365, t.width)
            expected = offset + np.floor(protocol.gap_fractions(t)*(end-offset-days+1)).astype(int)
            require(np.array_equal(starts, expected) and ((0 <= removed) & (removed <= days)).all(),
                    "Gap schedule disagreement")
        reference = arrays[case+"_rocket"]
        for arm in frozen.MODELS:
            key = case+"/"+arm
            context = dict(track=track, scenario=case, model=arm)
            row = points[key]
            p, flags = arrays[case+"_"+arm], arrays[case+"_"+arm+"_flag"]
            verify_policy(p, flags, thresholds[arm])
            if arm != "rocket":
                implied = 2*p-reference
                require(((implied >= -1e-12) & (implied <= 1+1e-12)).all(), "Impossible blend")
            if case == "clean":
                intact[arm] = (p, flags)
            confusion(y, flags, row)
            require(row["alerts"] == int(flags.sum()), "Alert count mismatch")
            order = verify_ranking(y, t.ids, p, row)
            tables["budgets"].extend(budget_rows(context, y, order))
            tables["metrics"].append({**context, **{k: v for k, v in row.items() if k != "slices"}})
            for group in SLICES:
                mask = arrays["slice_" + group]
                subset = row["slices"][group]
                confusion(y[mask], flags[mask], subset, True)
                tables["subgroups"].append(dict(**context, subgroup=group, **subset))
            original = points["clean/" + arm]
            tables["robustness"].append(dict(**context, **support, ap=row["ap"],
                ap_change=row["ap"]-original["ap"], p100=row["p100"], p500=row["p500"],
                fp=row["false_positives"], fp_change=row["false_positives"]-original["false_positives"],
                fn=row["false_negatives"], fp35=row["fp35"], alerts=row["alerts"],
                alert_change=row["alerts"]-original["alerts"]))
    return intact


def export():
    data, lock = completed()
    sgcc, external, dev = audit.manifests()
    archives = history.historical_scores(OUT)
    tables = {k: [] for k in ("coverage", "metrics", "intervals", "budgets", "robustness",
                              "subgroups", "acceptance", "matched", "matched_intervals")}
    short = {}
    for name, report in sorted(data["results"].items(), key=lambda item: -int(item[0].endswith("_365"))):
        path = FINAL / (name+".npz")
        with np.load(path, allow_pickle=False) as z:
            arrays = {k: z[k] for k in z.files}
        b = name.startswith("external_")
        t, thresholds = verify_roster(name, arrays, data["audit"]["tracks"][name], lock,
                                      external if b else sgcc, dev)
        if t.width == 365:
            short[t.cohort] = dict(zip(t.ids, zip(t.groups, t.scopes), strict=True))
        else:
            require(all(short[t.cohort][k] == (g, s) for k, g, s in zip(t.ids, t.groups, t.scopes)),
                    "History routing changed across widths")
        y = protocol.read_targets(audit.BASE / "external_manifest.csv" if b else audit.SPLIT, t.ids)
        intact = flatten(name, t, y, arrays, thresholds, report, tables)
        values, ci = history.compare(name, t.ids, t.groups, y, intact, archives)
        tables["matched"].extend(values)
        tables["matched_intervals"].extend(ci)
        print("Verified", name, len(t.ids), "matched rows", len(values), flush=True)
    for i, cohort in enumerate(audit.COHORTS):
        for other in audit.COHORTS[:i]:
            require(short[cohort].keys().isdisjoint(short[other]), "Cross-panel ID overlap")
            require({g for g, _ in short[cohort].values()}.isdisjoint(g for g, _ in short[other].values()),
                    "Cross-panel component overlap")
    require(len(tables["metrics"]) == 81 and len(tables["subgroups"]) == 729, "Incomplete tables")
    for key, rows in tables.items():
        pd.DataFrame(rows).to_csv(OUT / (key+".csv"), index=False)
    frozen.verify()
    files = [FINAL / name for name in ("preflight.json", "sealed_predictions.json", "results.json")]
    files += [FINAL / (k+".npz") for k in data["panels"]]
    files += [OUT / (key+".csv") for key in tables]
    files += [OUT / x for x in ("start.json", "runtime.json", "baseline_sources.json")]
    files += [Path(history.__file__), Path(__file__)]
    save(OUT / "verification.json", dict(protocol=ID, lock=frozen.LOCK_DIGEST,
         verified_inputs=len(lock["files"]), baseline_manifest=history.BASELINE_PIN,
         row_counts={k: len(v) for k, v in tables.items()},
         sha256={p.relative_to(ROOT).as_posix(): digest(p) for p in files}))
    print("Aggregate tables saved in", OUT)


if __name__ == "__main__":
    export()
