"""Predeclared, conditional retrospective comparisons. No threshold estimation."""
import numpy as np

from src.detection import research_phase_7_3a_metrics as metrics
from src.detection.research_phase_7_2b_evaluation import counts, subgroups
from src.detection.research_phase_7_7_frozen import MODELS

DRAWS = 300
SEED = 733
PRIMARY = ("clean/clean", "recent90/robust")


def slices(x, p90):
    masks = subgroups(x, p90)
    return {k: np.asarray(v, dtype=bool) for k, v in masks.items()}


def group_counts(y, flags, mask):
    result = counts(y[mask], flags[mask])
    n = int(mask.sum())
    pos = int(y[mask].sum())
    result.update(n=n, positives=pos, negatives=n-pos)
    if pos == n:
        result["false_positive_rate"] = None
    if pos == 0:
        result["recall"] = None
    if not flags[mask].any():
        result["precision"] = None
    if not pos and not flags[mask].any():
        result["f1"] = None
    return result


def references(key):
    case, model = key.split("/")
    if model != "rocket":
        yield case + "/rocket"
    if case != "clean":
        yield "clean/" + model
    if model == "robust":
        yield case + "/clean"


def intervals(y, groups, predictions, draws=DRAWS):
    """One resampled component multiplicity vector for every arm and stress case."""
    _, group = np.unique(groups, return_inverse=True)
    n = int(group.max()) + 1
    rng = np.random.default_rng(SEED)
    ranks = {k: metrics.Ranked(y, *v) for k, v in predictions.items()}
    samples = {k: [] for k in ranks}
    valid = 0
    for _ in range(draws):
        weights = np.bincount(rng.integers(n, size=n), minlength=n)[group]
        hits, size = int(y @ weights), int(weights.sum())
        if size < 500 or hits == 0 or hits == size:
            continue
        valid += 1
        for k, ranked in ranks.items():
            samples[k].append(ranked.draw(weights))
    results = {}
    if valid:
        for key, rows in samples.items():
            table = results[key] = {}
            for ref in ("absolute", *references(key)):
                delta = np.asarray(rows)
                if ref != "absolute":
                    delta = delta - samples[ref]
                ci = np.percentile(delta, [2.5, 97.5], axis=0)
                table[ref] = dict(zip(metrics.FIELDS, ci.T.tolist(), strict=True))
    return {"requested": draws, "valid": valid, "bounds": results}


def acceptance(report, width):
    """Only confirmation can pass a retrospective research gate."""
    p, ci = report["metrics"], report["intervals"]
    intake = report["coverage"]
    clean, robust = (p[k] for k in PRIMARY)
    base, damaged = p["clean/rocket"], p["recent90/rocket"]
    if (ci["valid"] < .95 * ci["requested"] or
            min(clean["positives"], clean["n"] - clean["positives"]) < 50):
        return {"status": "insufficient evidence"}
    high = [r["slices"]["high_load"] for r in (clean, base)]
    if min(high[0]["positives"], high[0]["negatives"]) < 20:
        return {"status": "insufficient high-load support"}
    bounds = ci["bounds"]
    checks = {
        "retention": intake["retained"] >= .90 * intake["history_eligible"],
        "clean_ap": bounds["clean/clean"]["clean/rocket"]["ap"][0] > 0,
        "clean_f1": clean["f1"] >= base["f1"],
        "clean_budget": all(clean[k] >= base[k] for k in ("p100", "p500")),
        "high_load_fpr": high[0]["false_positive_rate"] <= high[1]["false_positive_rate"],
        "high_load_recall": high[0]["recall"] >= high[1]["recall"] - .05,
        "robust_ap": all(bounds["recent90/robust"][ref]["ap"][0] > 0
                         for ref in ("recent90/rocket", "recent90/clean")),
        "robust_budget": robust["p500"] >= damaged["p500"],
        "fixed_fp_limit": robust["false_positives"] <= 2 * p["clean/robust"]["false_positives"],
    }
    if width == 1035:
        checks["long_targets"] = (clean["ap"] >= .60 and clean["roc"] >= .90 and
                                  clean["f1"] >= .65 and clean["p500"] >= .70)
    return {"status": "research criteria met" if all(checks.values()) else "criteria unmet",
            "checks": {k: bool(v) for k, v in checks.items()}}


def evaluate(track, y, predictions, masks, support, draws=DRAWS):
    y = np.asarray(y)
    if (y.shape != (len(track.ids),) or not np.isin(y, [0, 1]).all()
            or not np.all(track.ids[:-1] < track.ids[1:])):
        raise ValueError("Invalid proxy labels or noncanonical ID order")
    if set(predictions) != {f"{case}/{arm}" for case in support for arm in MODELS}:
        raise ValueError("Incomplete comparator panel")
    if any(p.shape != y.shape or d.shape != y.shape or d.dtype != bool
           or not np.isfinite(p).all() or np.any((p < 0) | (p > 1))
           for p, d in predictions.values()):
        raise ValueError("Invalid predictions")
    report = dict(coverage=dict(track.coverage, scored=len(y)), support=support)
    if len(y) < 500 or np.unique(y).size != 2:
        return dict(report, decision={"status": "insufficient evidence"})
    points = {}
    for key, (p, flags) in predictions.items():
        row = metrics.measure(y, p, flags)
        row["alerts"] = int(flags.sum())
        row["slices"] = {k: group_counts(y, flags, mask) for k, mask in masks.items()}
        points[key] = row
    report["metrics"] = points
    report["intervals"] = intervals(y, track.groups, predictions, draws)
    report["decision"] = (acceptance(report, track.width) if track.cohort == "confirmation"
                          else {"status": "descriptive only"})
    return report
