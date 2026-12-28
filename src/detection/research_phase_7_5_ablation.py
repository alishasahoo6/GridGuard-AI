"""Secondary attribution within the fixed blends. No changes to any fitted model or policy."""
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from src.detection import research_phase_7_5 as study
from src.detection import research_phase_7_5_evaluate as ev
from src.detection.research_phase_7_5 import OUT, SCOPES, TREE_WEIGHT, d, digest, read, save


def blend(reference, tree):
    return (1-TREE_WEIGHT)*reference+TREE_WEIGHT*tree


def thresholds(c, specs):
    """Use the original clean inner MiniROCKET, CNN and ablated tree predictions."""
    paths = {arm: {} for arm in specs}
    for fold in ("0", "1", "2"):
        with np.load(OUT/c.name/fold/"trees.npz") as z:
            train, valid = c.split(fold)
            np.testing.assert_array_equal(z["train"], train)
            np.testing.assert_array_equal(z["valid"], valid)
            for arm in specs:
                paths[arm][fold] = np.full(len(c.frame), np.nan)
                paths[arm][fold][valid] = z[arm]
    result = {}
    for scope in SCOPES:
        train, _ = c.split(scope)
        ref = d.inner_scores(c.frame, scope, c.scores)
        for kind, cnn in (("clean", study.CNN[c.name]), ("gap", "augmented")):
            inner = (ref+study.cnn_scores(c, scope, cnn)[0])/2
            result[scope, kind] = {
                arm: d.cutoff(c.y[train], blend(inner, d.inner_scores(c.frame, scope, scores)))
                for arm, scores in paths.items()}
    return result


def effects(c, case, kind, scores, cuts, weights, masks):
    y = c.y
    ref = scores["frozen_"+kind]
    for arm in ("full", "baseline", *("minus_"+g for g in study.features.GROUPS)):
        score = blend(ref, scores[arm])
        flags = np.empty(len(y), bool)
        for scope in SCOPES:
            _, test = c.split(scope)
            flags[test] = score[test] >= cuts[scope, kind][arm]
        if arm in ("full", "baseline"):
            name = ("fusion_" if arm == "full" else "control_")+kind
            np.testing.assert_array_equal(score, scores[name])
            np.testing.assert_array_equal(flags, scores[name+"_flag"])
        point = ev.metrics.measure(y, score, flags)
        draws = ev.bootstrap(y, weights, score, flags, masks, point)
        if arm == "full":
            full, sample = point, draws
            continue
        for metric in draws:
            low, high = np.percentile(sample[metric]-draws[metric], [2.5, 97.5])
            yield dict(cohort=c.name, scenario=case, fusion=kind, omitted=arm.removeprefix("minus_")
                       if arm != "baseline" else "all", metric=metric, full=full[metric],
                       ablated=point[metric], difference=full[metric]-point[metric], low=low, high=high)


def run():
    start = perf_counter()
    ev.verify()
    src = d.inputs()
    folder = OUT/"ablation"
    folder.mkdir(exist_ok=True)
    rows, policies = [], {}
    for name in study.PINS:
        c = d.cohort(name, src)
        study.verify_archive(c)
        cuts = thresholds(c, read(OUT/name/"schema.json"))
        policies[name] = {"/".join(key): value for key, value in cuts.items()}
        masks = ev.diagnostics(c)
        weights = ev.component_draws(c.frame.audit_group, ev.DRAWS)
        for case in study.scenarios(name):
            with np.load(OUT/name/(case+".npz")) as scores:
                for kind in ("clean", "gap"):
                    rows.extend(effects(c, case, kind, scores, cuts, weights, masks))
            print(name, case, "fixed blend ablations", flush=True)
    save(folder/"thresholds.json", policies)
    pd.DataFrame(rows).to_csv(folder/"effects.csv", index=False)
    save(folder/"manifest.json", dict(seconds=perf_counter()-start, source=digest(Path(__file__)),
                                      evaluator=digest(Path(ev.__file__)), draws=ev.DRAWS, seed=ev.SEED,
                                      inputs=digest(OUT/"predictions.json"), audit=ev.AUDIT,
                                      files={p: digest(folder/p) for p in ("thresholds.json", "effects.csv")}))


if __name__ == "__main__":
    run()
