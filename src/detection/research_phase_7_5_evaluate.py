"""Read locked Phase 7.5 predictions before joining the private Phase 7.4 audit."""
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from src.detection import research_phase_7_3a_metrics as metrics
from src.detection import research_phase_7_4 as audit
from src.detection import research_phase_7_5 as study
from src.detection.research_phase_7_2b_evaluation import counts, top_mask
from src.detection.research_phase_7_5 import OUT, FROZEN, SCOPES, d, read, save, digest

AUDIT = "0d4b081d3db4c6ee40e4912001620b3e27a802850a223eac36db21abda6e8db3"
DRAWS = 300
SEED = 733


def verify():
    record = read(OUT/"predictions.json")
    if (record["config"] != digest(OUT/"config.json") or read(OUT/"config.json") != study.protocol()
            or digest(audit.OUT/"manifest.json") != AUDIT):
        raise ValueError("Changed prediction or audit protocol")
    for file, expected in record["files"].items():
        if digest(OUT/file) != expected:
            raise ValueError(f"Changed prediction artifact {file}")


def diagnostics(c):
    path = audit.OUT/(c.name+"_cases.csv")
    if digest(path) != read(audit.OUT/"manifest.json")["outputs"][path.name]:
        raise ValueError("Audit cases changed")
    frame = pd.read_csv(path, dtype={"consumer_id": str})
    pd.testing.assert_frame_equal(frame[c.frame.columns], c.frame.reset_index(drop=True))
    calls = frame[[key+"_flag" for key in audit.PANEL]].to_numpy()
    missed = (c.y == 1) & ~calls.any(1)
    false = (c.y == 0) & calls.all(1)
    np.testing.assert_array_equal(missed, frame.unanimous_fn)
    np.testing.assert_array_equal(false, frame.unanimous_fp)
    high = frame.high_load.to_numpy()
    for scope in SCOPES:
        train, test = c.split(scope)
        load = c.profiles.mean_consumption
        np.testing.assert_array_equal(high[test], load.iloc[test] >= load.iloc[train].quantile(.9))
    abrupt = frame.abrupt.to_numpy()
    if c.name == "common" and (missed.sum(), false.sum(), (high & false).sum()) != (246, 105, 72):
        raise ValueError("Wrong five-system diagnostic panel")
    return dict(persistent_fn=missed, persistent_high_fp=high & false,
                abrupt_persistent_fn=abrupt & missed, high_load=high, abrupt=abrupt,
                abrupt_down=frame.abrupt_down.to_numpy(), long_gap=frame.long_gap.to_numpy(),
                long_zero=frame.long_zero.to_numpy(), low_coverage=frame.low_coverage.to_numpy(),
                zero_only=frame.zero_only.to_numpy())


def check_policies(c):
    """Replay training-only decisions, including one-fold tree paths and archived CNN indices."""
    root = OUT/c.name
    pd.testing.assert_frame_equal(pd.read_csv(root/"order.csv", dtype={"consumer_id": str}),
                                  c.frame.reset_index(drop=True))
    specs = read(root/"schema.json")
    paths = {k: {} for k in specs}
    for scope in d.bank.SCOPES:
        train, valid = c.split(scope)
        with np.load(root/scope/"trees.npz") as z:
            np.testing.assert_array_equal(train, z["train"])
            np.testing.assert_array_equal(valid, z["valid"])
            np.testing.assert_array_equal(study.archived_tree(c, scope), z["baseline"])
            for arm in specs:
                score = np.full(len(c.frame), np.nan)
                score[valid] = z[arm]
                paths[arm][scope] = score
    policies = study.lock(c, paths)
    if policies != read(root/"policies.json"):
        raise ValueError("Policy replay failed")
    return policies


def decisions(c, case, policies):
    with np.load(OUT/c.name/(case+".npz")) as z, np.load(
            study.ARCHIVE/c.name/"predictions"/(case+".npz")) as old:
        if case != "clean":
            for key in ("start", "removed"):
                np.testing.assert_array_equal(z[key], old[key])
        models = {m: (z[m], z[m+"_flag"]) for m in policies[SCOPES[0]]["thresholds"]}
        for scope in SCOPES:
            _, test = c.split(scope)
            p = policies[scope]
            trees = {m: models[m][0][test] for m in read(OUT/c.name/"schema.json")}
            scores = study.combine(trees, old["rocket"][test], old[study.CNN[c.name]][test],
                                   old["augmented"][test], p["stacks"])
            for arm, score in scores.items():
                np.testing.assert_allclose(models[arm][0][test], score, rtol=0, atol=1e-14)
                np.testing.assert_array_equal(models[arm][1][test], score >= p["thresholds"][arm])
        for arm, component in zip(FROZEN, (study.CNN[c.name], "augmented"), strict=True):
            for suffix in ("", "_flag"):
                np.testing.assert_array_equal(z[arm+suffix], old["blend_"+component+suffix])
        if case == "clean" or (c.name == "year" and case != "recent60"):
            key = ("365" if case == "clean" else case.replace("recent", "gap"))+"_fixed_72a"
            archived = pd.read_csv(d.FROZEN/(c.name+"_predictions.csv"), float_precision="round_trip",
                                   usecols=[key, key+"_flag"])
            for suffix in ("", "_flag"):
                np.testing.assert_array_equal(z["baseline"+suffix], archived[key+suffix])
        return models, dict(mean_observed=z["observed"].mean(), total_zeros=z["zeros"].sum(),
                            mean_removed=z["removed"].mean() if case != "clean" else 0.)


def movements(y, chosen, base, masks):
    """Keep gross recoveries, new mistakes and displaced correct alerts together."""
    gain, loss = chosen & ~base, ~chosen & base
    pos, neg = y == 1, y == 0
    high, shift = masks["high_load"], masks["abrupt"]
    missed, false = masks["persistent_fn"], masks["persistent_high_fp"]
    return dict(n=len(y), alerts=int(chosen.sum()), reference_alerts=int(base.sum()),
                prior_fn=missed.sum(), recovered=(chosen & missed).sum(),
                recovered_reference=(base & missed).sum(),
                abrupt_prior_fn=(missed & shift).sum(), abrupt_recovered=(chosen & missed & shift).sum(),
                prior_high_fp=false.sum(), cleared=(~chosen & false).sum(),
                cleared_reference=(~base & false).sum(), gained_tp=(gain & pos).sum(),
                lost_tp=(loss & pos).sum(), new_fp=(gain & neg).sum(), removed_fp=(loss & neg).sum(),
                high_gained_tp=(gain & pos & high).sum(), high_lost_tp=(loss & pos & high).sum(),
                high_new_fp=(gain & neg & high).sum(), high_removed_fp=(loss & neg & high).sum(),
                abrupt_gained_tp=(gain & pos & shift).sum(), abrupt_lost_tp=(loss & pos & shift).sum(),
                **counts(y, chosen))


def selections(y, score, flag, clean_tp):
    order = np.argsort(-score, kind="stable")
    targets = {"recall35": int(np.ceil(.35*y.sum()-1e-10)), "clean_tp": clean_tp}
    sizes = {key: int(np.searchsorted(y[order].cumsum(), target)+1) for key, target in targets.items()}
    return dict(locked=flag, top100=top_mask(score, 100), top500=top_mask(score, 500),
                **{key: top_mask(score, size) for key, size in sizes.items()})


def comparisons(case, model):
    other = list(FROZEN)
    if model == "full":
        other.extend(["baseline", *["minus_"+g for g in study.features.GROUPS]])
    if model.startswith("fusion_"):
        other.extend([model.replace("fusion_", "control_"), "full"])
    if model == "fusion_stack":
        other.extend(["fusion_clean", "fusion_gap"])
    refs = [(case, name) for name in other if name != model]
    if case != "clean":
        refs.append(("clean", model))
    return refs


def component_draws(groups, draws):
    """A single multiplicity per history component shared by all models and scenarios."""
    rng = np.random.default_rng(SEED)
    _, index = np.unique(groups, return_inverse=True)
    n = index.max()+1
    weights = np.empty((draws, len(index)), dtype=np.int32)
    for w in weights:
        w[:] = np.bincount(rng.integers(n, size=n), minlength=n)[index]
    return weights


def bootstrap(y, weights, score, flag, masks, point):
    ranked = metrics.Ranked(y, score, flag)
    np.testing.assert_allclose(ranked.draw(np.ones(len(y), dtype=int)),
                               [point[k] for k in metrics.FIELDS], rtol=0, atol=1e-12)
    samples = np.array([ranked.draw(w) for w in weights])
    measures = dict(zip(metrics.FIELDS, samples.T, strict=True))
    # Conditional diagnostic rates, with masks fixed before resampling.
    for metric, mask, chosen in (("persistent_recall", masks["persistent_fn"], flag),
                                 ("high_clearance", masks["persistent_high_fp"], ~flag),
                                 ("abrupt_recall", masks["abrupt"] & (y == 1), flag),
                                 ("high_fpr", masks["high_load"] & (y == 0), flag),
                                 ("high_recall", masks["high_load"] & (y == 1), flag)):
        point[metric] = chosen[mask].mean()
        measures[metric] = weights[:, mask & chosen].sum(1)/weights[:, mask].sum(1)
    return measures


def intervals(name, samples, points):
    for key, measures in samples.items():
        case, arm = key
        for ref in (None, *comparisons(case, arm)):
            for metric, sample in measures.items():
                diff = sample - (samples[ref][metric] if ref else 0.)
                low, high = np.percentile(diff, [2.5, 97.5])
                yield dict(cohort=name, scenario=case, model=arm, reference="/".join(ref) if ref else "",
                           metric=metric, estimate=points[key][metric]-(points[ref][metric] if ref else 0.),
                           low=low, high=high, draws=len(diff))


def evaluate(c, tables):
    study.verify_archive(c)
    policies = check_policies(c)
    masks = diagnostics(c)
    y = c.y
    weights = component_draws(c.frame.audit_group, DRAWS)
    samples, points = {}, {}
    for case in study.scenarios(c.name):
        models, support = decisions(c, case, policies)
        if case == "clean":
            clean_tp = int(y[models["frozen_clean"][1]].sum())
        info = dict(cohort=c.name, scenario=case)
        tables["support"].append(dict(**info, n=len(y), **support))
        selected = {arm: selections(y, *pair, clean_tp) for arm, pair in models.items()}
        for arm, (score, flag) in models.items():
            key = case, arm
            label = dict(**info, model=arm)
            point = metrics.measure(y, score, flag)
            points[key] = point
            samples[key] = bootstrap(y, weights, score, flag, masks, point)
            tables["comparison"].append(dict(**label, **point))
            for fold in d.FOLDS:
                ix = c.frame.phase_7_partition.eq(fold).to_numpy()
                tables["folds"].append(dict(**label, fold=fold, **metrics.measure(y[ix], score[ix], flag[ix])))
            for rule, chosen in selected[arm].items():
                for ref in FROZEN:
                    row = movements(y, chosen, selected[ref][rule], masks)
                    tables["transitions"].append(dict(**label, rule=rule, reference=ref, **row))
                for group, ix in masks.items():
                    tables["subgroups"].append(dict(**label, rule=rule, group=group, n=ix.sum(),
                                                    positives=y[ix].sum(), **counts(y[ix], chosen[ix])))
        if case == "clean" and c.name == "common":
            ix = masks["persistent_fn"] | masks["persistent_high_fp"]
            focus = c.frame.loc[ix, ["consumer_id", "phase_7_partition", "target_label"]].copy()
            focus["abrupt"] = masks["abrupt"][ix]
            focus["high_load"] = masks["high_load"][ix]
            for arm, (score, flag) in models.items():
                focus[arm] = score[ix]
                focus[arm+"_flag"] = flag[ix]
            focus.to_csv(OUT/"diagnostic_cases.csv", index=False)
        print(c.name, case, "verified and resampled", flush=True)
    tables["intervals"].extend(intervals(c.name, samples, points))


def run():
    start = perf_counter()
    verify()
    src = d.inputs()
    tables = defaultdict(list)
    for name in study.PINS:
        evaluate(d.cohort(name, src), tables)
    for name, rows in tables.items():
        pd.DataFrame(rows).to_csv(OUT/(name+".csv"), index=False)
    save(OUT/"results.json", dict(evaluator=digest(Path(__file__)), predictions=digest(OUT/"predictions.json"),
                                  audit=AUDIT, seed=SEED, draws=DRAWS, seconds=perf_counter()-start,
                                  tables={p.name: digest(p) for p in OUT.glob("*.csv")},
                                  **study.memory()))


if __name__ == "__main__":
    with study.threadpool_limits(limits=study.THREADS):
        run()
