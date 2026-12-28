"""Out-of-sample stress checks for the matched window experiment, with no refits."""
import argparse
from pathlib import Path
from time import perf_counter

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
from src.detection.research_phase_7_2a import FOLDS, digest, read, save
from src.detection.research_phase_7_2b import Budget, checkpoint


def score(out, folder, location, width, frame, altered, stats, columns, budget):
    ids = frame.index.to_numpy()
    names = ["combined", "tree", "tree_mask"]
    if width == 365:
        names.append(study.FIXED)
    scores = {a: np.full(len(frame), np.nan) for a in names}
    flags = {a: np.zeros(len(frame), bool) for a in names}
    for scope in study.ROLLS:
        budget.check()
        _, test = bank.split(frame,scope)
        file = folder / f"{location}_{width}_{scope}.npz"
        if file.with_suffix(".json").exists():
            if digest(file) != read(file.with_suffix(".json"))["sha256"]:
                raise ValueError("Changed stress scores")
            with np.load(file) as saved:
                np.testing.assert_array_equal(test, saved["rows"])
                for a in names:
                    scores[a][test], flags[a][test] = saved[a], saved[a+"_flag"]
            continue
        start = perf_counter()
        x = {"stats":stats[test]}
        result = {"rows":test}
        for name in names:
            base = "calendar_controls" if name == "tree_mask" else "fits"
            path = out / base / f"common_{width}" / scope / name
            study.verify_fit(path,True)
            bundle = joblib.load(path.with_suffix(".joblib"))
            if bundle["stat_columns"] and bundle["stat_columns"] != columns:
                raise ValueError("Profile schema changed")
            for ch, transform in bundle["transforms"].items():
                if ch not in x:
                    x[ch] = transform.transform(altered[test,-width:],ids[test])
            values = study.predict(bundle["model"],study.design(x,bundle["channels"],slice(None)))
            scores[name][test] = result[name] = values
            flags[name][test] = result[name+"_flag"] = values >= bundle["decision"]["threshold"]
        checkpoint(file,**result)
        save(file.with_suffix(".json"),dict(sha256=digest(file),seconds=perf_counter()-start))
        budget.record("history stress")
        print(file.name, round(perf_counter()-start,2), flush=True)
    if not np.isfinite(list(scores.values())).all():
        raise ValueError("Incomplete stress scores")
    return {f"{width}_{a}":(scores[a],flags[a]) for a in names}


def run(out):
    set_num_threads(bank.THREADS)
    budget = Budget(out,bank.LIMIT)
    if budget.info["status"] not in ("calendar complete","history stress","study complete"):
        raise ValueError("Run the matched timing controls first")
    start = perf_counter()
    folder = out / "history_gaps"
    folder.mkdir(exist_ok=True)
    calendar = out / "calendar_controls"
    config = dict(source=digest(Path(__file__)), seed=study.GAP_SEED, days=90,
                  clean=digest(out / "common_predictions.csv"),controls=digest(calendar / "matched_predictions.csv"))
    if (config["clean"] != read(out / "results.json")["outputs"]["common_predictions.csv"] or
        config["controls"] != read(calendar / "results.json")["outputs"]["matched_predictions.csv"] or
        ((folder / "config.json").exists() and read(folder / "config.json") != config)):
        raise ValueError("Study inputs changed")
    save(folder / "config.json",config)
    membership, profiles, _, matrix = data.load(out)
    frame = bank.cohort(membership,"common")
    ids = frame.index.to_numpy()
    raw = matrix[ids]
    y = frame.target_label.to_numpy()
    fractions = np.random.default_rng(study.GAP_SEED).random(len(membership))[ids]
    pred = frame[["consumer_id","target_label","phase_7_partition"]].copy()
    clean = {}
    for path in (out / "common_predictions.csv",calendar / "matched_predictions.csv"):
        clean_frame = pd.read_csv(path,dtype={"consumer_id":str},float_precision="round_trip")
        np.testing.assert_array_equal(clean_frame.consumer_id,frame.consumer_id)
        for key in clean_frame.columns:
            if key.endswith("_flag"):
                clean[key[:-5]] = clean_frame[key[:-5]].to_numpy(),clean_frame[key].to_numpy()
    rows = []
    for location, days, widths in (("recent",slice(-365,None),data.WINDOWS),
                                    ("early",slice(0,670),(1035,))):
        altered = raw.copy()
        changed, starts = gaps.perturb(raw[:,days],fractions,90)
        altered[:,days] = changed
        pred[location+"_offset"] = starts + (670 if location=="recent" else 0)
        removed = np.isfinite(raw).sum(axis=1) - np.isfinite(altered).sum(axis=1)
        pred[location+"_removed"] = removed
        columns = list(profiles.columns)
        stats = (gaps.compute_profiles(altered[:,-365:],ids,columns) if location=="recent"
                 else profiles.loc[ids].to_numpy(dtype=float))
        for width in widths:
            results = score(out,folder,location,width,frame,altered,stats,columns,budget)
            for arm,(values,flags) in results.items():
                pred[location+"_"+arm], pred[location+"_"+arm+"_flag"] = values, flags
                for name in ("all",*FOLDS):
                    keep = np.ones(len(y),bool) if name == "all" else frame.phase_7_partition.eq(name).to_numpy()
                    scores = metrics.measure(y[keep],values[keep],flags[keep])
                    base = metrics.measure(y[keep],clean[arm][0][keep],clean[arm][1][keep])
                    rows.append(dict(gap=location,model=arm,fold=name,removed=removed[keep].mean(),
                                     clean_ap=base["ap"],delta_ap=scores["ap"]-base["ap"],**scores))
    pred.to_csv(folder / "predictions.csv",index=False)
    summary = pd.DataFrame(rows)
    summary.to_csv(folder / "comparison.csv",index=False)
    print(summary[summary.fold=="all"][["gap","model","ap","delta_ap","p500","fp35"]].to_string(index=False))
    save(folder / "results.json",dict(seconds=perf_counter()-start,
         outputs={f.name:digest(f) for f in folder.glob("*.csv")}))
    budget.record("study complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id",required=True)
    with threadpool_limits(limits=bank.THREADS):
        run(data.run_path(parser.parse_args().run_id))
