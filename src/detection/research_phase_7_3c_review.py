"""Independent checks on recorded fits, OOF decisions and selective prediction accounting."""
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import brier_score_loss

from src.detection import research_phase_7_3c as study
from src.detection import research_phase_7_3c_predict as predict
from src.detection import research_phase_7_3c_evaluate as evaluate
from src.detection.research_phase_7_3a_verify import check_metrics
from src.detection.research_phase_7_3c import OUT, FROZEN, SCOPES, cnn, d, read, save, digest


def check_fits(c):
    clean = cnn.arrays(c.readings, c.profiles.to_numpy(), "absolute")
    n = 0
    for arm in study.ARMS[c.name]:
        for scope in SCOPES:
            train, test = c.split(scope)
            group = c.frame.audit_group
            scores = np.full(len(c.y), np.nan)
            epochs = []
            for a, b in (scope, scope[::-1]):
                fit, val = c.split(a)[0], c.split(b)[0]
                if (set(group.iloc[fit]) & set(group.iloc[val])
                        or set(group.iloc[test]) & set(group.iloc[train])):
                    raise ValueError("Shared audit group")
                np.testing.assert_array_equal(np.sort(np.r_[fit, val]), train)
                folder = OUT/c.name/arm/(a+"to"+b)
                model = study.load_fit(folder)
                curve = read(folder/"curve.json")
                best = np.argmax([row["ap"] for row in curve])+1
                assert model["epoch"] == best and len(curve) <= 15
                assert len(curve) == 15 or len(curve)-best == 4
                for value, expected in zip(model["scale"], cnn.scaler(clean, fit)):
                    torch.testing.assert_close(value, expected, atol=0, rtol=0)
                scores[val] = study.previous.infer(model, clean, val)
                epochs.append(best)
                n += 1
            np.testing.assert_array_equal(np.flatnonzero(np.isfinite(scores)), train)
            inner, outer = predict.fitted_scores(c, scope, arm)
            np.testing.assert_array_equal(scores[train], inner)
            model = study.load_fit(OUT/c.name/arm/scope)
            assert model["epoch"] == (sum(epochs)+1)//2
            for value, expected in zip(model["scale"], cnn.scaler(clean, train)):
                torch.testing.assert_close(value, expected, atol=0, rtol=0)
            np.testing.assert_array_equal(outer, study.previous.infer(model, clean, test))
            n += 1
    return n


def check_cache(c):
    total = masked = refreshed = verified = 0
    # Independently regenerate sampled rows by direct Python slicing, including unaltered ones.
    rng = np.random.default_rng(735)
    for path in sorted((OUT/c.name/"training_gaps").glob("*/*.npz")):
        fold = path.parent.name
        rows = c.split(fold)[0]
        start, length, ix, stats = study.replacements(c, fold, int(path.stem), rows)
        total += len(rows)
        masked += int((length > 0).sum())
        refreshed += len(ix)
        expected = (length > 0) & (start + length > c.readings.shape[1]-365)
        np.testing.assert_array_equal(ix, np.flatnonzero(expected))
        sample = np.r_[rng.choice(ix, 6, replace=False), rng.choice(np.flatnonzero(~expected), 2, replace=False)]
        raw = c.readings[rows[sample]].copy()
        for r, j in zip(raw, sample):
            r[start[j]:start[j]+length[j]] = np.nan
        fresh = d.gaps.compute_profiles(raw[:, -365:], c.ids[rows[sample]], list(c.profiles.columns))
        target = c.profiles.iloc[rows].to_numpy().copy()
        target[ix] = stats
        np.testing.assert_allclose(fresh, target[sample], atol=1e-10, rtol=0)
        verified += len(sample)
    return dict(planned_rows=total, masked_rows=masked, updated_rows=refreshed, sample_checked=verified)


def check_exports(c, tables):
    folder = OUT/c.name/"predictions"
    policy = read(folder/"policies.json")
    assert policy["policies"] == predict.policies_for(c)
    frame = pd.read_csv(folder/"order.csv", dtype={"consumer_id": str})
    pd.testing.assert_frame_equal(frame, c.frame.reset_index(drop=True))
    n, abstentions = 0, 0
    y = c.y
    for path in sorted(folder.glob("*.npz")):
        assert digest(path) == read(path.with_suffix(".json"))["sha256"]
        with np.load(path) as z, np.load(FROZEN/c.name/"predictions"/path.name) as prior:
            for key in z.files:
                if key in prior:
                    np.testing.assert_array_equal(z[key], prior[key])
                assert np.isfinite(z[key]).all()
            pred = pd.concat([frame, pd.DataFrame(dict(z))], axis=1)
        case = path.stem
        for key in ("comparison", "folds"):
            rows = tables[key]
            subset = rows[(rows.cohort == c.name) & (rows.scenario == case)]
            check_metrics(subset, pred, c.name)
            n += len(subset)
            for r in subset.itertuples():
                take = (frame.phase_7_partition == r.fold).to_numpy() if key == "folds" else np.ones(len(y), bool)
                np.testing.assert_allclose(brier_score_loss(y[take], pred[r.model][take]), r.brier, atol=1e-12)
                chosen = pred[r.model+"_flag"].to_numpy()[take]
                assert (chosen & (y[take] == 1)).sum() == r.true_positives
                assert (chosen & (y[take] == 0)).sum() == r.false_positives
        rows = tables["abstention"]
        for r in rows[(rows.cohort == c.name) & (rows.scenario == case)].itertuples():
            reject = pred.observed.to_numpy()/365 < r.floor
            chosen = pred[r.model+"_flag"].to_numpy()
            assert len(y) == r.accepted + r.deferred
            assert y[reject].sum() == r.deferred_positives
            assert r.accepted_tp + r.accepted_fn + r.deferred_positives == y.sum()
            assert r.accepted_tp + r.lost_tp == y[chosen].sum()
            assert r.accepted_fp + r.avoided_fp == (1-y[chosen]).sum()
            assert r.missed_without_review == y[(~chosen)|reject].sum()
            abstentions += 1
    return n, abstentions


def charts(tables):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False,
                         "font.size": 10, "axes.titleweight": "bold", "axes.titlepad": 10})
    df = tables["comparison"]
    names = {"blend_stats": "Clean CNN + summaries", "blend_augmented": "Gap CNN",
             "blend_hybrid": "Gap CNN + summaries", "blend_cost": "Gap CNN + summaries, 2× loss"}
    palette = ["#556780", "#b35112", "#00836d", "#7254a4"]
    cases = ["clean"] + ["recent"+str(n) for n in d.LENGTHS]
    days = [0, *d.LENGTHS]
    fig, grid = plt.subplots(2, 2, figsize=(11, 7.6))
    for col, cohort in enumerate(study.ARMS):
        for row, field in enumerate(("ap", "false_positives")):
            ax = grid[row, col]
            for color, (arm, title) in zip(palette, names.items()):
                sub = df[(df.cohort == cohort) & (df.model == arm)].set_index("scenario")
                if len(sub):
                    ax.plot(days, sub.loc[cases, field], label=title, color=color, lw=2, marker="o", ms=4)
            if row == 0:
                ax.set_title(f"{d.WINDOWS[cohort]:,}-day histories")
            else:
                ax.set_xlabel("Consecutive days removed in the last year")
            ax.set_ylabel("Average precision" if row == 0 else "False positives at locked cutoffs")
            ax.set_xticks(days)
            ax.grid(axis="y", alpha=.18)
    handles, labels = grid[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(.5, .95), ncol=2, frameon=False)
    fig.suptitle("Equal-weight ensembles with MiniROCKET", weight="bold", fontsize=15)
    fig.tight_layout(rect=(0, 0, 1, .88))
    fig.savefig(OUT/"gap_response.png", dpi=145)
    plt.close(fig)

    df = tables["learning_curves"]
    fig, axes = plt.subplots(2, 2, figsize=(10.5, 6.6), sharex=True, sharey=True)
    titles = {"stats": "Clean", "hybrid": "Gap augmentation", "cost": "Gap augmentation, 2× loss"}
    for ax, ((cohort, arm), series) in zip(axes.flat, df.groupby(["cohort", "arm"], sort=False)):
        for scope, epochs in series.dropna(subset=["ap"]).groupby("scope"):
            ax.plot(epochs.epoch, epochs.ap, label=scope.replace("to", " → "), lw=1.5)
        ax.set_title(f"{d.WINDOWS[cohort]:,} days · {titles[arm]}")
        ax.set_xticks([1, 5, 10, 15])
        ax.grid(alpha=.18)
    fig.supxlabel("Epoch")
    fig.supylabel("Inner validation average precision")
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="upper center", frameon=False, ncol=6)
    fig.tight_layout(rect=(0, 0, 1, .93))
    fig.savefig(OUT/"learning_curves.png", dpi=145)
    plt.close(fig)


def run():
    results = read(OUT/"results.json")
    assert results["evaluator"] == digest(Path(evaluate.__file__))
    assert results["predict"] == digest(Path(predict.__file__))
    assert read(OUT/"config.json") == study.protocol()
    tables = {}
    for filename, checksum in results["tables"].items():
        assert digest(OUT/filename) == checksum
        tables[Path(filename).stem] = pd.read_csv(OUT/filename, float_precision="round_trip")
    src = d.inputs()
    summary = {}
    for name in study.ARMS:
        c = study.cohort(name, src)
        models = check_fits(c)
        cache = check_cache(c)
        metrics, abstentions = check_exports(c, tables)
        summary[name] = dict(models=models, metrics=metrics, abstentions=abstentions, **cache)
        print(name, summary[name], flush=True)
    charts(tables)
    save(OUT/"verification.json", dict(cohorts=summary, code=digest(Path(__file__)),
                                       results=digest(OUT/"results.json")))


if __name__ == "__main__":
    run()
