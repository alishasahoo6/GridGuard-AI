"""Verify saved pooled/fold metrics and replay sampled held-out data through every tree."""
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score

from src.detection import research_phase_7_5 as study
from src.detection import research_phase_7_5_evaluate as ev
from src.detection.research_phase_7_5 import OUT, SCOPES, d, digest, features, read, save


def check_row(row, y, score, flag):
    ranked = y[np.argsort(-score, kind="stable")]
    hits = np.flatnonzero(ranked)+1
    goals = np.ceil(np.array([.2, .35, .5])*len(hits)-1e-10).astype(int)
    np.testing.assert_array_equal(hits[goals-1]-goals, [row.fp20, row.fp35, row.fp50])
    expected = [average_precision_score(y, score), roc_auc_score(y, score), f1_score(y, flag),
                ranked[:100].mean(), ranked[:500].mean()]
    np.testing.assert_allclose([row.ap, row.roc, row.f1, row.p100, row.p500], expected,
                               rtol=0, atol=1e-12)
    np.testing.assert_array_equal([row.n, row.positives, row.true_positives, row.false_positives],
                                  [len(y), y.sum(), y[flag].sum(), (1-y[flag]).sum()])


def replay(c, case, scope, ix, z, columns):
    root = OUT/c.name/scope
    raw = c.readings[ix].copy()
    if case != "clean":
        length = int(case.replace("recent", "").replace("early", ""))
        for row, offset in zip(raw, z["start"][ix], strict=True):
            row[offset:offset+length] = np.nan
        np.testing.assert_array_equal(np.isfinite(c.readings[ix]).sum(1)-np.isfinite(raw).sum(1),
                                      z["removed"][ix])
    latest = raw[:, -365:]
    np.testing.assert_array_equal(np.isfinite(latest).sum(1), z["observed"][ix])
    np.testing.assert_array_equal((latest == 0).sum(1), z["zeros"][ix])
    stats = d.gaps.compute_profiles(latest, c.ids[ix], columns["baseline"])
    profiles = pd.DataFrame(stats, columns=columns["baseline"])
    local, weeks = features.local(raw, d.source.CALENDAR[-raw.shape[1]:])
    with np.load(root/"peers.npz") as data:
        peers = features.Peers(**data)
        x = study.design(profiles, local, weeks, peers, np.arange(len(ix)))
    for arm, names in columns.items():
        if arm == "baseline":
            booster = study.baseline_model(c, scope)
        else:
            booster = study.lgb.Booster(model_file=str(root/(arm+".txt")))
        prediction = booster.predict(x[names], num_threads=study.THREADS)
        np.testing.assert_array_equal(prediction, z[arm][ix])


def run():
    start = perf_counter()
    ev.verify()
    results = read(OUT/"results.json")
    if (digest(OUT/"predictions.json") != results["predictions"]
            or results["evaluator"] != digest(Path(ev.__file__))):
        raise ValueError("Evaluation changed")
    for path, checksum in results["tables"].items():
        if digest(OUT/path) != checksum:
            raise ValueError("Evaluation table changed")
    pooled = pd.read_csv(OUT/"comparison.csv").set_index(["cohort", "scenario", "model"])
    folds = pd.read_csv(OUT/"folds.csv").set_index(["cohort", "scenario", "model", "fold"])
    src = d.inputs()
    rng = np.random.default_rng(750)
    checks = rows = banks = 0
    for name in study.PINS:
        c = d.cohort(name, src)
        study.verify_archive(c)
        y = c.y
        root = OUT/name
        columns = read(root/"schema.json")
        width = c.readings.shape[1]//7
        weeks = features.supported_mean(c.readings[:, -7*width:].reshape(len(y), width, 7), 5)
        for scope in d.bank.SCOPES:
            train, _ = c.split(scope)
            bank = features.Peers.fit(c.profiles.iloc[train], weeks[train])
            with np.load(root/scope/"peers.npz") as actual:
                for key, expected in vars(bank).items():
                    np.testing.assert_array_equal(actual[key], expected)
            banks += 1
        for case in study.scenarios(name):
            with np.load(root/(case+".npz")) as z:
                for scope in SCOPES:
                    ix = rng.choice(c.split(scope)[1], 32, replace=False)
                    replay(c, case, scope, ix, z, columns)
                    rows += len(ix)
                for key in (k for k in z.files if k.endswith("_flag")):
                    arm = key[:-5]
                    score, flag = z[arm], z[key]
                    check_row(pooled.loc[name, case, arm], y, score, flag)
                    checks += 1
                    for fold in d.FOLDS:
                        ix = c.frame.phase_7_partition.eq(fold).to_numpy()
                        check_row(folds.loc[name, case, arm, fold], y[ix], score[ix], flag[ix])
                        checks += 1
            print(name, case, checks, flush=True)
    if checks != len(pooled)+len(folds):
        raise ValueError("Missing comparison")
    record = dict(results=digest(OUT/"results.json"), reviewer=digest(Path(__file__)),
                  seconds=perf_counter()-start, metric_rows=checks, sampled_histories=rows,
                  sampled_tree_scores=rows*len(columns), verified_peer_banks=banks)
    save(OUT/"verification.json", record)
    print(record, flush=True)


if __name__ == "__main__":
    with study.threadpool_limits(limits=study.THREADS):
        run()
