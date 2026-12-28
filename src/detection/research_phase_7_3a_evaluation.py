"""Replay every saved outer model, aggregate paired predictions, check nested decisions."""
import argparse
from collections import defaultdict
import hashlib
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from numba import set_num_threads
from threadpoolctl import threadpool_limits

from src.detection import research_phase_7_3a as study
from src.detection import research_phase_7_3a_bank as bank
from src.detection import research_phase_7_3a_data as data
from src.detection import research_phase_7_3a_gaps as gaps
from src.detection import research_phase_7_3a_metrics as metrics
from src.detection.research_phase_7_2a import FOLDS, matched_recall, digest, read, save
from src.detection.research_phase_7_2b import Budget
from src.detection.research_phase_7_2b_evaluation import subgroups, counts, top_mask


def replay(out, cohort, width, frame, profiles, matrix, tables):
    key = f"{cohort}_{width}"
    arms = study.specifications(cohort, width)
    folder = out / "fits" / key
    ids = frame.index.to_numpy()
    raw = bank.window(matrix, ids, width)
    scores = {a: np.full(len(frame), np.nan) for a in arms}
    thresholds = {a: np.full(len(frame), np.nan) for a in arms}
    for scope in bank.SCOPES:
        train, valid = bank.split(frame, scope)
        outer = scope in study.ROLLS
        local = folder / scope
        path = out / "bank" / f"{key}_{scope}"
        features = {"stats": profiles.loc[ids].to_numpy(dtype=np.float64)}
        sample = valid[::max(len(valid)//16,1)]
        for ch in bank.PLAN[cohort][width]:
            rocket, features[ch] = bank.unpack(path, ch, train)
            np.testing.assert_array_equal(rocket.transform(raw[sample], ids[sample]), features[ch][sample])
            # A diagnostic on exact pooled feature collisions, distinct from raw-history links.
            keys = [hashlib.sha256(row).digest() for row in features[ch]]
            seen = {keys[i] for i in train}
            collisions = sum(keys[i] in seen for i in valid)
            tables["feature_collisions"].append(dict(study=key, scope=scope, channel=ch, valid=len(valid),
                                                      in_train=collisions, unique=len(set(keys))))
        if outer:
            decisions = study.fold_policy(folder, frame, scope, arms)
            if decisions != read(local / "policy.json"):
                raise ValueError("Rerun did not reproduce decisions")
        for arm, channels in arms.items():
            loc = local / arm
            info = study.verify_fit(loc, outer)
            if info["channels"] != list(channels):
                raise ValueError("Model inputs changed")
            with np.load(loc.with_suffix(".npz")) as saved:
                np.testing.assert_array_equal(saved["train"], train)
                np.testing.assert_array_equal(saved["valid"], valid)
                prediction = saved["scores"]
            if not outer:
                continue
            bundle = joblib.load(loc.with_suffix(".joblib"))
            if bundle["decision"] != decisions[arm] or bundle["channels"] != channels:
                raise ValueError("Bundle inconsistent with training policy")
            if "stats" in channels and bundle["stat_columns"] != list(profiles.columns):
                raise ValueError("Column order mismatch")
            for ch, rocket in bundle["transforms"].items():
                np.testing.assert_array_equal(rocket.transform(raw[sample], ids[sample]), features[ch][sample])
            x = study.design(features, channels, valid)
            pred = study.predict(bundle["model"], x)
            diff = float(np.max(np.abs(pred-prediction[:,0])))
            np.testing.assert_allclose(pred, prediction[:,0], rtol=0, atol=1e-10)
            scores[arm][valid] = prediction[:,0]
            thresholds[arm][valid] = decisions[arm]["threshold"]
            tables["selection"].append(dict(study=key, fold=study.ROLLS[scope], model=arm,
                                            max_error=diff, **decisions[arm]))
        del features
    if not np.isfinite(list(scores.values())).all() or not np.isfinite(list(thresholds.values())).all():
        raise ValueError("Incomplete outer folds")
    print("Verified", key, len(arms)*3, "outer fits", flush=True)
    return scores, thresholds


def gap_predictions(out, frame, length, tables):
    scores = {a: np.full(len(frame), np.nan) for a in gaps.ARMS}
    removed = np.zeros(len(frame), dtype=int)
    starts = np.zeros(len(frame), dtype=int)
    for scope in study.ROLLS:
        _, valid = bank.split(frame, scope)
        path = out / "gaps" / f"gap{length}_{scope}.npz"
        if digest(path) != read(path.with_suffix(".json"))["sha256"]:
            raise ValueError("Changed gap predictions")
        with np.load(path) as saved:
            np.testing.assert_array_equal(valid, saved["valid"])
            for name in scores:
                scores[name][valid] = saved[name]
            removed[valid] = saved["removed"]
            starts[valid] = saved["starts"]
    if not np.isfinite(list(scores.values())).all() or min(starts)<0 or max(starts)+length > 365:
        raise ValueError("Incomplete gap predictions")
    tables["gap_support"].append(dict(days=length, mean_removed=removed.mean(), median_removed=np.median(removed),
                                       unchanged=int((removed == 0).sum()), below_half=int(
                                           ((frame.observed_365-removed)*2 < 365).sum())))
    return scores, removed, starts


def select_nested(cohort, frame, arms, selection):
    """Secondary policy. Pick an arm and, on common rows, a window by inner AP only."""
    candidates = ["365_fixed_72a"]
    for width in ((365,) if cohort == "year" else data.WINDOWS):
        candidates.extend(f"{width}_{a}" for a in ("values", "combined", "combined_stats", "tree"))
    if cohort == "year":
        candidates.extend(["365_shape_mask", "365_tree_mask"])
    scores = np.full(len(frame), np.nan)
    flags = np.zeros(len(frame), dtype=bool)
    rows = []
    for fold, name in enumerate(FOLDS):
        inner = {r["study"].split("_", 1)[1] + "_" + r["model"]: r["inner_ap"]
                 for r in selection if r["study"].startswith(cohort + "_") and r["fold"] == str(fold)}
        best = max(candidates, key=inner.__getitem__)
        idx = frame.phase_7_partition.eq(name).to_numpy()
        scores[idx], flags[idx] = arms[best][0][idx], arms[best][1][idx]
        rows.append(dict(cohort=cohort, fold=name, chosen=best, inner_ap=inner[best],
                         candidates=" ".join(candidates)))
    if not np.isfinite(scores).all():
        raise ValueError("Incomplete nested choice")
    return (scores, flags), rows


def collect(out, cohort, frame, profiles, matrix, tables):
    columns, arms = {}, {}
    for width in bank.PLAN[cohort]:
        scores, thresholds = replay(out, cohort, width, frame, profiles, matrix, tables)
        for a in scores:
            name = f"{width}_{a}"
            columns[name] = scores[a]
            columns[name + "_flag"] = scores[a] >= thresholds[a]
            arms[name] = (columns[name], columns[name + "_flag"])
        if cohort == "year":
            for length in study.GAPS:
                modified, removed, starts = gap_predictions(out, frame, length, tables)
                columns[f"gap{length}_removed"] = removed
                columns[f"gap{length}_start"] = starts
                for a, s in modified.items():
                    name = f"gap{length}_{a}"
                    columns[name] = s
                    columns[name + "_flag"] = s >= thresholds[a]
                    arms[name] = (s, columns[name + "_flag"])
    choice, choices = select_nested(cohort, frame, arms, tables["selection"])
    tables["nested_selection"].extend(choices)
    arms["inner_choice"] = choice
    columns["inner_choice"], columns["inner_choice_flag"] = choice
    path = out / f"{cohort}_predictions.csv"
    pd.concat([frame.reset_index(drop=True), pd.DataFrame(columns)], axis=1).to_csv(path, index=False)
    return arms


def assess(cohort, frame, profiles, arms, tables):
    y = frame.target_label.to_numpy()
    missed = frame.missed.to_numpy()
    lp = profiles.loc[frame.index]
    p90 = np.empty(len(frame))
    labels = frame.phase_7_partition.to_numpy()
    for fold in FOLDS:
        p90[labels == fold] = lp.mean_consumption[labels != fold].quantile(.9)
    slices = subgroups(lp, p90)
    points = {}
    base = arms["365_fixed_72a"]
    for arm, (score, flag) in arms.items():
        key = dict(cohort=cohort, model=arm)
        points[arm] = metrics.measure(y, score, flag)
        tables["comparison"].append({**key, **points[arm]})
        for fold in FOLDS:
            ix = labels == fold
            tables["folds"].append(dict(**key, fold=fold, **metrics.measure(y[ix], score[ix], flag[ix])))
        for row in metrics.recoveries(y, missed, score, flag, *base):
            tables["recovery"].append({**key, **row})
        prefix = matched_recall(y, score, [.35])["0.35"]["inspections"]
        for policy, decisions in (("nested", flag), ("recall35", top_mask(score, prefix))):
            for name, mask in slices.items():
                tables["subgroups"].append(dict(**key, policy=policy, group=name, n=int(mask.sum()),
                                               prior_misses=int(missed[mask].sum()),
                                               recovered=int(missed[mask & decisions].sum()),
                                               **counts(y[mask], decisions[mask])))
    print(cohort, "AP", {k:round(v["ap"],5) for k,v in points.items()}, flush=True)
    for row in metrics.uncertainty(y, frame.audit_group.to_numpy(), arms, points):
        tables["intervals"].append(dict(cohort=cohort, **row))


def run(out):
    set_num_threads(bank.THREADS)
    budget = Budget(out, bank.LIMIT)
    if read(out / "config.json") != study.config(out) or budget.info["status"] not in (
            "gap scores complete", "evaluating", "complete"):
        raise ValueError("Finish all experiments first")
    if read(out / "gaps/config.json")["source"] != digest(Path(gaps.__file__)):
        raise ValueError("Gap protocol changed")
    tables = defaultdict(list)
    membership, x, previous, matrix = data.load(out)
    for name, group in [("archive",membership), ("quarantine",membership[membership.quarantine]),
                        ("year",bank.cohort(membership,"year")),
                        ("730_eligible",membership[membership.eligible_730 & ~membership.quarantine]),
                        ("common",bank.cohort(membership,"common")),
                        ("year_only",membership[~membership.eligible_1035 & ~membership.quarantine])]:
        rows = group.index
        past = previous.loc[rows]
        tables["cohorts"].append(dict(group=name, missed=int(group.missed.sum()),
                                     components=int(group.component.nunique()),
                                     clusters=int(group.audit_group.nunique()),
                                     **metrics.measure(group.target_label.to_numpy(), past.fixed_72a.to_numpy(),
                                                       past.fixed_72a_flag.to_numpy())))
    for cohort in bank.PLAN:
        budget.check()
        frame = bank.cohort(membership, cohort)
        arms = collect(out, cohort, frame, x, matrix, tables)
        assess(cohort, frame, x, arms, tables)
        budget.record("evaluating")
    for key, records in tables.items():
        pd.DataFrame(records).to_csv(out / (key + ".csv"), index=False)
    save(out / "results.json", dict(
        config=digest(out / "config.json"), source=digest(Path(__file__)),
        metrics=digest(Path(metrics.__file__)), seed=metrics.SEED, draws=metrics.DRAWS,
        outputs={p.name:digest(p) for p in out.glob("*.csv")},
        rows={k:len(v) for k,v in tables.items()}, bootstrap_unit="audit_group",
        largest_score_error=max(r["max_error"] for r in tables["selection"])))
    budget.record("complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    with threadpool_limits(limits=bank.THREADS):
        run(data.run_path(parser.parse_args().run_id))
