"""Final private audit, including prediction-only accounting for the original shared misses."""
import argparse
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from numba import set_num_threads
from sklearn.metrics import average_precision_score, roc_auc_score, f1_score
from threadpoolctl import threadpool_limits

from src.detection import research_phase_7_3a as study
from src.detection import research_phase_7_3a_bank as bank
from src.detection import research_phase_7_3a_data as data
from src.detection.research_phase_7_2a import FOLDS, digest, read, save
from src.detection.research_phase_7_2b import Budget


def check_metrics(rows, predictions, name):
    labels = predictions.target_label.to_numpy()
    for row in rows.itertuples():
        take = (predictions.phase_7_partition == row.fold).to_numpy() if hasattr(row, "fold") else np.ones(
            len(labels), dtype=bool)
        y = labels[take]
        score = predictions[row.model].to_numpy()[take]
        flag = predictions[row.model + "_flag"].to_numpy()[take]
        ranked = y[np.argsort(-score, kind="stable")]
        observed = [average_precision_score(y, score), roc_auc_score(y, score), f1_score(y, flag),
                    *(ranked[:k].mean() for k in (50,100,500))]
        expected = [row.ap, row.roc, row.f1, row.p50, row.p100, row.p500]
        pos = np.flatnonzero(ranked)
        for percent in (20,35,50):
            goal = (len(pos)*percent + 99)//100
            observed.append(pos[goal-1]+1-goal)
            expected.append(getattr(row, f"fp{percent}"))
        np.testing.assert_allclose(observed, expected, atol=1e-12, rtol=0, err_msg=f"{name} {row.model}")


def accounting(out, frame, profiles, matrix, primary):
    """Score only the new cross-fold links from the original allowlist, without fitting.

    These excluded components never enter paired comparisons, tuning or bootstrap.
    The supplemental counts answer what happened to the remainder of the original 1,107.
    """
    excluded = frame[frame.quarantine]
    if (set(excluded.audit_group) & set(primary.audit_group) or
            set(excluded.component) & set(primary.component) or len(excluded) + len(primary) != len(frame)):
        raise ValueError("Audit isolation failed")
    arms = study.specifications("year",365)
    excluded = excluded.copy()
    for scope, number in study.ROLLS.items():
        rows = excluded.index[excluded.phase_7_partition == FOLDS[int(number)]].to_numpy()
        raw = matrix[rows, -365:]
        channels = {"stats": profiles.loc[rows].to_numpy(dtype=float)}
        for arm in arms:
            path = out / "fits/year_365" / scope / arm
            study.verify_fit(path, True)
            bundle = joblib.load(path.with_suffix(".joblib"))
            for key, transform in bundle["transforms"].items():
                if key not in channels:
                    channels[key] = transform.transform(raw, rows)
            prob = study.predict(bundle["model"], study.design(channels, bundle["channels"], slice(None)))
            excluded.loc[rows, arm] = prob
            excluded.loc[rows, arm+"_flag"] = prob >= bundle["decision"]["threshold"]
    if excluded.isna().any().any():
        raise ValueError("Missing diagnostic predictions")
    excluded.to_csv(out / "excluded_development_diagnostic.csv", index=False)
    rows = []
    for arm in arms:
        flag = primary[f"365_{arm}_flag"]
        separate = excluded[arm+"_flag"].astype(bool)
        a = int((primary.missed & flag).sum())
        b = int((excluded.missed & separate).sum())
        rows.append(dict(model=arm, main_misses=int(primary.missed.sum()), main_recovered=a,
                         excluded_misses=int(excluded.missed.sum()), excluded_recovered=b,
                         excluded_alerts=int(separate.sum()), excluded_fp=int((separate & (excluded.target_label==0)).sum()),
                         total_prior_misses=int(frame.missed.sum()), total_flagged_prior_misses=a+b))
    pd.DataFrame(rows).to_csv(out / "miss_accounting.csv", index=False)


def resources(out):
    log = []
    for folder, kind in (("bank", "channel"), ("fits", "fit"), ("gaps", "gap")):
        for path in sorted((out / folder).rglob("*.json")):
            info = read(path)
            if "seconds" in info:
                log.append(dict(stage=kind, item=str(path.relative_to(out).as_posix()),
                                seconds=info["seconds"], peak_mib=info["peak_mib"],
                                free_mib=info["free_mib"]))
    report = pd.DataFrame(log)
    report.to_csv(out / "runtime.csv", index=False)
    return report.groupby("stage").agg(count=("seconds","size"), seconds=("seconds","sum"),
                                       peak_mib=("peak_mib","max"), min_free_mib=("free_mib","min")).to_dict("index")


def verify(out):
    start = perf_counter()
    set_num_threads(bank.THREADS)
    budget = Budget(out,bank.LIMIT)
    if budget.info["status"] != "complete" or read(out / "config.json") != study.config(out):
        raise ValueError("Study incomplete")
    results = read(out / "results.json")
    if any(digest(out / filename) != h for filename,h in results["outputs"].items()):
        raise ValueError("Summary changed")
    frame, profiles, _, matrix = data.load(out)
    comparison, folds = [pd.read_csv(out / f"{key}.csv") for key in ("comparison","folds")]
    for name in bank.PLAN:
        pred = pd.read_csv(out / f"{name}_predictions.csv", dtype={"consumer_id":str}, float_precision="round_trip")
        expected = bank.cohort(frame, name).reset_index(drop=True)
        pd.testing.assert_frame_equal(expected, pred[expected.columns])
        check_metrics(comparison[comparison.cohort==name], pred, name)
        check_metrics(folds[folds.cohort==name], pred, name)
        if name == "year":
            accounting(out, frame, profiles, matrix, pred)
    with data.allowlisted_stream(data.RAW, frame.consumer_id) as stream:
        import hashlib
        if hashlib.sha256(stream.getbuffer()).hexdigest() != read(out / "audit.json")["sha256_selected"]:
            raise ValueError("Changed allowlisted calendar records")
    log = dict(verified_pooled=len(comparison), verified_folds=len(folds), resources=resources(out),
               verifier=digest(Path(__file__)), comparison=digest(out / "results.json"),
               accounting=digest(out / "miss_accounting.csv"), seconds=perf_counter()-start)
    save(out / "verification.json", log)
    print(log)
    budget.record("complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id",required=True)
    with threadpool_limits(limits=bank.THREADS):
        verify(data.run_path(parser.parse_args().run_id))
