"""Exploratory timing and window controls after the strong 365-day mask + summary result."""
import argparse
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from numba import set_num_threads
from scipy.cluster.hierarchy import DisjointSet
from threadpoolctl import threadpool_limits

from src.detection import research_phase_7_3a as study
from src.detection import research_phase_7_3a_bank as bank
from src.detection import research_phase_7_3a_data as data
from src.detection import research_phase_7_3a_metrics as metrics
from src.detection.research_phase_7_2a import FOLDS, digest, read, save
from src.detection.research_phase_7_2b import Budget

SEEDS = {"rotate": 734, "permute": 735}
ARMS = {"mask": ("mask",), "tree_mask": ("mask","stats")}


def change_calendar(valid, ids, kind):
    """A mask-only input carrier. Numeric values never enter the mask transform."""
    shifted = np.empty_like(valid)
    for i, key in enumerate(ids):
        rng = np.random.default_rng([SEEDS[kind], int(key)])
        if kind == "rotate":
            shifted[i] = np.roll(valid[i], rng.integers(1, valid.shape[1]))
        else:
            shifted[i] = rng.permutation(valid[i])
    np.testing.assert_array_equal(valid.sum(axis=1), shifted.sum(axis=1))
    return np.where(shifted, np.float32(1), np.float32(np.nan))


def calendar_groups(frame, valid):
    """Join original audit groups through shared exact calendars for a sensitivity interval."""
    keys = pd.factorize(pd.Series([row.tobytes() for row in np.packbits(valid,axis=1)]))[0]
    union = DisjointSet(range(len(frame)))
    for labels in (keys, frame.audit_group.to_numpy()):
        first = {}
        for i, key in enumerate(labels):
            union.merge(first.setdefault(key, i), i)
    counts = np.zeros(len(frame), dtype=int)
    for scope in study.ROLLS:
        train, test = bank.split(frame, scope)
        counts[test] = np.bincount(keys[train], minlength=int(keys.max())+1)[keys[test]]
    return keys, np.array([union[i] for i in range(len(frame))]), counts


def controls(folder, frame, profiles, budget, mask=None, bank_root=None, width=None):
    """Either perturb masks on the primary roster or use saved common-cohort channels."""
    ids = frame.index.to_numpy()
    y = frame.target_label.to_numpy()
    specs = ARMS if mask is not None else {
        "tree_mask": ARMS["tree_mask"], "tree_shuffle731": ("shuffle731","mask","stats")}
    scores = {a: np.full(len(frame),np.nan) for a in specs}
    flags = {a: np.zeros(len(frame),bool) for a in specs}
    folder.mkdir(exist_ok=True)
    for scope in bank.SCOPES:
        budget.check()
        train, test = bank.split(frame, scope)
        target = folder / scope
        target.mkdir(exist_ok=True)
        inputs = dict(stats=profiles.loc[ids].to_numpy(dtype=float))
        rockets = {}
        if mask is not None:
            source = folder / "channels" / scope
            source.mkdir(parents=True, exist_ok=True)
            bank.build(source,"mask",mask,ids,train)
        else:
            source = bank_root / f"common_{width}_{scope}"
            rockets["shuffle731"], inputs["shuffle731"] = bank.unpack(source,"shuffle731",train)
        rockets["mask"], inputs["mask"] = bank.unpack(source,"mask",train)
        outer = scope in study.ROLLS
        decisions = study.fold_policy(folder, frame, scope, specs) if outer else {}
        if outer:
            save(target / "policy.json", decisions)
        for name, channels in specs.items():
            budget.check()
            path = target / name
            study.fit_one(path, name, channels, inputs, rockets, train, test, y,
                          decisions.get(name), list(profiles.columns))
            budget.record("calendar controls")
            if outer:
                bundle = joblib.load(path.with_suffix(".joblib"))
                pred = study.predict(bundle["model"], study.design(inputs, channels, test))
                with np.load(path.with_suffix(".npz")) as saved:
                    np.testing.assert_array_equal(saved["valid"],test)
                    np.testing.assert_allclose(saved["scores"][:,0],pred,rtol=0,atol=1e-10)
                scores[name][test] = pred
                flags[name][test] = pred >= decisions[name]["threshold"]
    if not np.isfinite(list(scores.values())).all():
        raise ValueError("Incomplete calendar OOF")
    return {a: (scores[a],flags[a]) for a in specs}


def matched_controls(out, folder, membership, profiles, budget):
    frame = bank.cohort(membership,"common")
    y = frame.target_label.to_numpy()
    path = out / "common_predictions.csv"
    if digest(path) != read(out / "results.json")["outputs"][path.name]:
        raise ValueError("Changed matched scores")
    pred = pd.read_csv(path, dtype={"consumer_id":str}, float_precision="round_trip")
    pd.testing.assert_frame_equal(frame.reset_index(drop=True),pred[frame.columns])
    existing = ["365_fixed_72a", *(f"{w}_tree" for w in data.WINDOWS)]
    arms = {a:(pred[a].to_numpy(), pred[a+"_flag"].to_numpy()) for a in existing}
    output = frame[["consumer_id","phase_7_partition","target_label"]].copy()
    for width in data.WINDOWS:
        condition = f"common_{width}"
        print("Matched controls",width,flush=True)
        extra = controls(folder / condition,frame,profiles,budget,bank_root=out / "bank",width=width)
        for a, result in extra.items():
            name = f"{width}_{a}"
            arms[name] = result
            output[name], output[name + "_flag"] = result
    output.to_csv(folder / "matched_predictions.csv",index=False)
    rows, points = [], {}
    for name,(s,f) in arms.items():
        points[name] = metrics.measure(y,s,f)
        print(name, round(points[name]["ap"],6), flush=True)
        for label in ("all", *FOLDS):
            ix = np.ones(len(y),bool) if label == "all" else frame.phase_7_partition.eq(label).to_numpy()
            rows.append(dict(model=name,group=label,recovered=int((frame.missed.to_numpy() & ix & f).sum()),
                             **metrics.measure(y[ix],s[ix],f[ix])))
    pd.DataFrame(rows).to_csv(folder / "matched_comparison.csv",index=False)
    intervals = metrics.uncertainty(y,frame.audit_group.to_numpy(),arms,points)
    pd.DataFrame(intervals).to_csv(folder / "matched_intervals.csv",index=False)


def run(out):
    started = perf_counter()
    set_num_threads(bank.THREADS)
    budget = Budget(out,bank.LIMIT)
    if budget.info["status"] not in ("complete","calendar controls","calendar complete"):
        raise ValueError("Finish the primary study first")
    if read(out / "config.json") != study.config(out):
        raise ValueError("Changed primary study")
    folder = out / "calendar_controls"
    folder.mkdir(exist_ok=True)
    config = dict(source=digest(Path(__file__)), seeds=SEEDS, primary=digest(out / "results.json"),
                  inputs=digest(out / "year_predictions.csv"), arms={k:list(v) for k,v in ARMS.items()})
    if config["inputs"] != read(out / "results.json")["outputs"]["year_predictions.csv"]:
        raise ValueError("Changed primary predictions")
    if (folder / "config.json").exists() and read(folder / "config.json") != config:
        raise ValueError("Changed timing control protocol")
    save(folder / "config.json",config)
    membership, profiles, _, matrix = data.load(out)
    frame = bank.cohort(membership, "year")
    ids = frame.index.to_numpy()
    y = frame.target_label.to_numpy()
    pred = pd.read_csv(out / "year_predictions.csv", dtype={"consumer_id":str}, float_precision="round_trip")
    pd.testing.assert_frame_equal(frame.reset_index(drop=True),pred[frame.columns])
    valid = np.isfinite(matrix[ids,-365:])
    keys, clusters, support = calendar_groups(frame,valid)
    primary = ("365_fixed_72a","365_mask","365_tree_mask","365_combined","365_tree")
    arms = {a: (pred[a].to_numpy(),pred[a+"_flag"].to_numpy()) for a in primary}
    output = frame[["consumer_id","phase_7_partition","target_label"]].copy()
    output["same_mask_in_train"] = support
    checks = {}
    for kind in SEEDS:
        carrier = change_calendar(valid, ids, kind)
        checks[kind], _ = data.links(np.isfinite(carrier).astype(np.float32),
                                    frame.phase_7_partition.to_numpy(), frame.component.to_numpy())
        for a, result in controls(folder / kind,frame,profiles,budget,mask=carrier).items():
            name = f"{kind}_{a}"
            arms[name] = result
            output[name], output[name + "_flag"] = result
    output.to_csv(folder / "predictions.csv",index=False)
    summaries = []
    slices = {"all":np.ones(len(y),bool),"seen":support>0,"unseen":support==0,
              **{fold:frame.phase_7_partition.eq(fold).to_numpy() for fold in FOLDS}}
    points = {}
    for name, (score,flag) in arms.items():
        for label, ix in slices.items():
            stats = metrics.measure(y[ix],score[ix],flag[ix])
            summaries.append(dict(model=name,group=label,**stats))
            if label == "all":
                points[name] = stats
                print(name, round(stats["ap"],6), flush=True)
    pd.DataFrame(summaries).to_csv(folder / "comparison.csv",index=False)
    intervals = []
    for unit, groups in (("audit_group", frame.audit_group.to_numpy()), ("calendar_union",clusters)):
        for row in metrics.uncertainty(y,groups,arms,points):
            intervals.append(dict(unit=unit,**row))
    pd.DataFrame(intervals).to_csv(folder / "intervals.csv",index=False)
    matched_controls(out,folder,membership,profiles,budget)
    save(folder / "results.json",dict(calendars=int(keys.max()+1),seen=int((support>0).sum()),
         calendar_unions=len(np.unique(clusters)), largest_union=int(np.bincount(clusters).max()),
         checks=checks, seconds=perf_counter()-started, outputs={p.name:digest(p) for p in folder.glob("*.csv")}))
    budget.record("calendar complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id",required=True)
    with threadpool_limits(limits=bank.THREADS):
        run(data.run_path(parser.parse_args().run_id))
