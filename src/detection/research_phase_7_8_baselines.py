"""Supplemental paired contrasts on exact intersections with archived holdout scores."""
import hashlib

import numpy as np
import pandas as pd

from src.detection import research_phase_7_3a_metrics as stats
from src.detection import research_phase_7_7_audit as audit
from src.detection.research_phase_7_2a import ROOT, STUDIES, digest, read
from src.detection.research_phase_7_7_metrics import DRAWS, SEED

BASELINE_PIN = "7fe62899a90dec197af59a3d1ec4493e9f64a8aae8a73c110c9b554ae9776dc2"
BASE = audit.BASE
SUPERVISED = STUDIES / "phase-6-2-supervised"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def evidence_key(ids):
    return hashlib.sha256("\n".join(ids).encode("ascii")).hexdigest()


def historical_scores(out):
    manifest = out / "baseline_sources.json"
    require(digest(manifest) == BASELINE_PIN, "Changed baseline inventory")
    for path, checksum in read(manifest).items():
        require(digest(ROOT / path) == checksum, "Changed historical input " + path)

    def load(path, partition=None):
        data = pd.read_csv(path, dtype={"consumer_id": str}, float_precision="round_trip")
        if partition:
            data = data.loc[data.partition == partition]
        require(not data.consumer_id.isna().any(), "Missing historical ID")
        return data.set_index("consumer_id", verify_integrity=True).sort_index()

    result = {}
    decisions = read(audit.SPLIT.parent / "sgcc_frozen_decisions.json")
    require(decisions["split_sha256"] == digest(audit.SPLIT), "Confirmation split mismatch")
    confirm = load(audit.SPLIT.parent / "sgcc_confirmation_predictions.csv")
    cols = (decisions["baseline"], decisions["winner"])
    result["phase71"] = (confirm, {c: decisions["thresholds"][c] for c in cols})
    # This is the saved Phase 3 Isolation Forest score, not a later refit.
    legacy = load(ROOT / "data/processed/consumer_anomaly_rankings.csv").rename(
        columns={"candidate_label": "target_label", "anomaly_score": "legacy_iforest"})
    result["legacy"] = (legacy, {"legacy_iforest": .20})
    selected = read(SUPERVISED / "frozen_selection.json")["thresholds"]
    earlier = read(BASE / "frozen_thresholds.json")
    require(selected["isolation_forest"] == earlier["isolation_forest"]["threshold"],
            "Isolation Forest cutoff disagreement")
    for source, partition, name in (("primary", "holdout", "phase6"), ("external", "external", "external")):
        old = load(BASE / f"{source}_scores.csv", partition)
        new = load(SUPERVISED / f"{partition}_scores.csv", partition)
        pd.testing.assert_index_equal(old.index, new.index)
        for col in ("history_group", "target_label", "isolation_forest"):
            np.testing.assert_array_equal(old[col], new[col])
        new["statistical"] = old.statistical
        result[name] = (new, {**selected, "statistical": earlier["statistical"]["threshold"]})

    a, b, _ = audit.manifests()
    expected = {"legacy": a.index[a.legacy_partition == "holdout"],
                "phase6": a.index[a.partition == "holdout"],
                "external": b.index[b.partition == "external"],
                "phase71": a.index[a.phase_7_partition == "confirmation"]}
    for name, (frame, _) in result.items():
        pd.testing.assert_index_equal(frame.index, expected[name])
        if name != "legacy":
            src = b if name == "external" else a
            np.testing.assert_array_equal(frame.history_group, src.loc[frame.index, "history_group"])
    return result


def match(ids, y, case, archived, panel):
    """Intersect only original test IDs, retaining the new panel's canonical order."""
    frame, cutoffs = archived
    keep = np.isin(ids, frame.index)
    if case in ("external", "phase71"):
        require(keep.all(), "Unexpected loss of complete matched cohort")
    matched = frame.loc[ids[keep]]
    require(matched.index.is_unique and keep.sum() >= 500, "Insufficient or repeated matches")
    np.testing.assert_array_equal(matched.target_label.to_numpy(), y[keep])
    arms = {name: (p[keep], d[keep]) for name, (p, d) in panel.items()}
    for arm, cutoff in cutoffs.items():
        p = matched[arm].to_numpy(float)
        require(np.isfinite(p).all(), "Missing historical scores")
        arms[arm] = p, p >= cutoff
    return keep, arms


def paired(y, groups, arms, draws=DRAWS):
    """Same component, seed, draw count, tie handling and metrics as the primary study."""
    _, codes = np.unique(groups, return_inverse=True)
    n = codes.max() + 1
    rng = np.random.default_rng(SEED)
    ranks = {name: stats.Ranked(y, *values) for name, values in arms.items()}
    samples = {name: [] for name in ranks}
    for _ in range(draws):
        weights = np.bincount(rng.integers(n, size=n), minlength=n)[codes]
        size, positive = weights.sum(), y @ weights
        if size < 500 or positive in (0, size):
            continue
        for name, rank in ranks.items():
            samples[name].append(rank.draw(weights))
    return {k: np.asarray(v) for k, v in samples.items()}


def compare(track, ids, groups, y, panel, archives):
    values, bounds = [], []
    cohort = track.split("_")[0]
    for case in {"confirmation": ["phase71"], "historical": ["phase6", "legacy"],
                 "external": ["external"]}[cohort]:
        frame, cutoffs = archives[case]
        keep, arms = match(ids, y, case, (frame, cutoffs), panel)
        labels = y[keep]
        info = dict(track=track, original_test=case, archived_n=len(frame), matched_n=len(labels),
                    components=len(set(groups[keep])), matched_id_sha256=evidence_key(ids[keep]))
        rows = {k: stats.measure(labels, *v) for k, v in arms.items()}
        samples = paired(labels, groups[keep], arms)
        for name, point in rows.items():
            values.append(dict(**info, model=name, cutoff=cutoffs.get(name, "scope-specific"), **point))
            refs = ["absolute"] + (list(cutoffs) if name in panel else [])
            for ref in refs:
                data = samples[name] if ref == "absolute" else samples[name] - samples[ref]
                require(len(data) > 0, "No valid bootstrap replicates")
                lo, hi = np.percentile(data, [2.5, 97.5], axis=0)
                for i, metric in enumerate(stats.FIELDS):
                    estimate = point[metric] - (0 if ref == "absolute" else rows[ref][metric])
                    bounds.append(dict(track=track, original_test=case, matched_n=len(labels),
                                       model=name, reference=ref, metric=metric, estimate=estimate,
                                       low=lo[i], high=hi[i], valid_draws=len(data)))
    return values, bounds
