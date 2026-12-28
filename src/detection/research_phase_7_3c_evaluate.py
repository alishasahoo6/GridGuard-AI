"""Full-cohort metrics, separate quality gates and paired component bootstrap."""
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from src.detection import research_phase_7_3a_metrics as metrics
from src.detection import research_phase_7_3c as study
from src.detection import research_phase_7_3c_predict as predict
from src.detection.research_phase_7_3c import OUT, SCOPES, d, read, save, digest
from src.detection.research_phase_7_2b_evaluation import counts, subgroups, top_mask


def calibration(y, score):
    p = np.clip(score, 1e-12, 1-1e-12)
    bins = np.minimum((score * 10).astype(int), 9)
    err = np.bincount(bins, weights=score-y, minlength=10)
    return dict(brier=float(np.mean((y-score)**2)), ece=float(np.abs(err).sum()/len(y)),
                log_loss=float(-np.mean(y*np.log(p) + (1-y)*np.log1p(-p))))


def selective(y, flags, observed, floor):
    # Abstention never changes scores or decisions and carries no credit for review.
    accept = observed >= int(np.ceil(365*floor))
    deferred = ~accept
    pos = y.astype(bool)
    hits = int((accept & flags & pos).sum())
    fp = int((accept & flags & ~pos).sum())
    lost = int((deferred & flags & pos).sum())
    missed = int((accept & ~flags & pos).sum())
    deferred_pos = int(pos[deferred].sum())
    eligible_pos = int(pos[accept].sum())
    return dict(floor=floor, n=len(y), accepted=int(accept.sum()), coverage=accept.mean(),
                positives=int(pos.sum()), deferred=int(deferred.sum()), deferred_positives=deferred_pos,
                lost_tp=lost, avoided_fp=int((deferred & flags & ~pos).sum()), accepted_tp=hits,
                accepted_fp=fp, accepted_fn=missed, missed_without_review=missed+deferred_pos,
                effective_recall=hits/pos.sum() if pos.any() else np.nan,
                accepted_recall=hits/eligible_pos if eligible_pos else np.nan,
                accepted_precision=hits/(hits+fp) if hits+fp else np.nan,
                accepted_f1=2*hits/(eligible_pos+hits+fp) if eligible_pos+hits+fp else np.nan)


def references(case, model):
    names = ["blend_stats", "blend_augmented", "blend_hybrid"]
    if model.startswith("platt_"):
        names.append("blend_"+model[6:])
    if model.startswith("blend_"):
        names.append(model[6:])
    if model in ("hybrid", "cost"):
        names.extend(["stats", "augmented", "hybrid"])
    if model == "stack":
        names.append("platt_hybrid")
    refs = [(case, name) for name in dict.fromkeys(names) if name != model]
    if case != "clean":
        refs.append(("clean", model))
    return refs


def paired(c, arms, points, draws=study.DRAWS):
    y = c.y
    _, group = np.unique(c.frame.audit_group, return_inverse=True)
    n = int(group.max()) + 1
    fields = (*metrics.FIELDS, "brier")
    sam = {}
    # Resetting the same generator pairs draws across all cases and models.
    for key, (score, flag) in arms.items():
        rng = np.random.default_rng(study.SEED)
        ranked = metrics.Ranked(y, score, flag)
        unit = np.ones(len(y), int)
        np.testing.assert_allclose(ranked.draw(unit), [points[key][m] for m in metrics.FIELDS],
                                   rtol=0, atol=1e-12)
        errs = (score-y)**2
        block = np.empty((draws, len(fields)))
        for i in range(draws):
            w = np.bincount(rng.integers(n, size=n), minlength=n)[group]
            block[i, :-1] = ranked.draw(w)
            block[i, -1] = (errs*w).sum()/w.sum()
        sam[key] = block
    for key, sample in sam.items():
        case, model = key
        for ref in [None, *references(case, model)]:
            diff = sample - (sam[ref] if ref else 0.)
            bounds = np.percentile(diff, [2.5, 97.5], axis=0)
            for j, metric in enumerate(fields):
                yield dict(cohort=c.name, scenario=case, model=model,
                           reference="/".join(ref) if ref else "", metric=metric, draws=draws,
                           estimate=points[key][metric] - (points[ref][metric] if ref else 0.),
                           low=bounds[0, j], high=bounds[1, j])


def quality_intervals(c, case, observed, arms, draws=study.DRAWS):
    # Marginal quality and paired effect of accepting only adequately observed inputs.
    y = c.y
    _, group = np.unique(c.frame.audit_group, return_inverse=True)
    n = int(group.max()) + 1
    for floor in study.QUALITY:
        deferred = observed < int(np.ceil(365*floor))
        terms = {("all", "population"): np.ones(len(y)), ("all", "positives"): y,
                 ("all", "deferred"): deferred, ("all", "deferred_positives"): deferred*y}
        for (scenario, model), (_, flag) in arms.items():
            if scenario != case or not model.startswith(("blend_", "platt_", "stack")):
                continue
            terms[model, "lost_tp"] = flag * deferred * y
            terms[model, "avoided_fp"] = flag * deferred * (1-y)
        matrix = np.stack([np.bincount(group, weights=term, minlength=n) for term in terms.values()])
        rng = np.random.default_rng(study.SEED)
        samples = np.empty((len(terms), draws+1))
        samples[:, 0] = matrix.sum(axis=1)
        for i in range(draws):
            w = np.bincount(rng.integers(n, size=n), minlength=n)
            samples[:, i+1] = matrix @ w
        results = dict(zip(terms, samples))
        results["all", "coverage"] = 1 - samples[2]/samples[0]
        for (model, metric), sample in results.items():
            low, high = np.percentile(sample[1:], [2.5, 97.5])
            yield dict(cohort=c.name, scenario=case, floor=floor, model=model, metric=metric,
                       draws=draws, estimate=sample[0], low=low, high=high)


def assessment(c):
    folder = OUT/c.name/"predictions"
    policies = read(folder/"policies.json")
    if policies["source"] != digest(Path(predict.__file__)) or policies["config"] != digest(OUT/"config.json"):
        raise ValueError("Prediction protocol changed")
    tables = {name: [] for name in ("comparison", "folds", "subgroups", "abstention", "thresholds",
                                    "intervals", "quality_intervals", "support")}
    arms, points = {}, {}
    p90 = np.empty(len(c.y))
    for scope in SCOPES:
        train, test = c.split(scope)
        p90[test] = c.profiles.iloc[train].mean_consumption.quantile(.9)
    slices = subgroups(c.profiles, p90)
    cases = ["clean", *["recent"+str(n) for n in d.LENGTHS]]
    if c.name == "common":
        cases.append("early90")
    for case in cases:
        path = folder/(case+".npz")
        if digest(path) != read(path.with_suffix(".json"))["sha256"]:
            raise ValueError("Prediction integrity check failed")
        with np.load(path) as z:
            observed = z["observed"]
            tables["support"].append(dict(cohort=c.name, scenario=case, n=len(c.y),
                                          mean_observed=observed.mean(),
                                          mean_removed=z["removed"].mean() if case != "clean" else 0.))
            for flag_name in (k for k in z.files if k.endswith("_flag")):
                model = flag_name[:-5]
                score, flag = z[model], z[flag_name]
                key = (case, model)
                info = dict(cohort=c.name, scenario=case, model=model)
                arms[key] = (score, flag)
                point = metrics.measure(c.y, score, flag)
                points[key] = dict(**point, **calibration(c.y, score))
                tables["comparison"].append(dict(**info, **points[key]))
                for fold in d.FOLDS:
                    ix = c.frame.phase_7_partition.eq(fold).to_numpy()
                    tables["folds"].append(dict(**info, fold=fold, **metrics.measure(c.y[ix], score[ix], flag[ix]),
                                                **calibration(c.y[ix], score[ix])))
                for floor in study.QUALITY:
                    tables["abstention"].append(dict(**info, **selective(c.y, flag, observed, floor)))
                k = metrics.matched_recall(c.y, score, [.35])["0.35"]["inspections"]
                for policy, chosen in (("locked", flag), ("recall35", top_mask(score, k))):
                    for group, ix in slices.items():
                        tables["subgroups"].append(dict(**info, policy=policy, group=group,
                                                        **counts(c.y[ix], chosen[ix])))
                for policy, chosen in (("locked", flag), ("fixed_0.5", score >= .5)):
                    tables["thresholds"].append(dict(**info, policy=policy, **counts(c.y, chosen)))
        tables["quality_intervals"].extend(quality_intervals(c, case, observed, arms))
    tables["intervals"].extend(paired(c, arms, points))
    return tables


def run(names=study.ARMS):
    if read(OUT/"config.json") != study.protocol():
        raise ValueError("Training protocol changed")
    src = d.inputs()
    for name in names:
        t = perf_counter()
        tables = assessment(study.cohort(name, src))
        folder = OUT/name/"tables"
        folder.mkdir(exist_ok=True)
        for table, rows in tables.items():
            pd.DataFrame(rows).to_csv(folder/(table+".csv"), index=False)
        save(folder/"audit.json", dict(evaluator=digest(Path(__file__)), predict=digest(Path(predict.__file__)),
                                       tables={p.name: digest(p) for p in folder.glob("*.csv")}))
        print(name, "evaluated", perf_counter()-t, flush=True)
    folders = [OUT/name/"tables" for name in study.ARMS]
    if not all((f/"audit.json").exists() for f in folders) or not (OUT/"training.json").exists():
        return
    for folder in folders:
        audit = read(folder/"audit.json")
        if (audit["evaluator"] != digest(Path(__file__)) or audit["predict"] != digest(Path(predict.__file__))
                or any(digest(folder/k) != v for k, v in audit["tables"].items())):
            raise ValueError("Invalid partial evaluation")
    for file in audit["tables"]:
        data = [pd.read_csv(f/file, float_precision="round_trip") for f in folders]
        pd.concat(data, ignore_index=True).to_csv(OUT/file, index=False)
    save(OUT/"results.json", dict(evaluator=digest(Path(__file__)), predict=digest(Path(predict.__file__)),
                                  draws=study.DRAWS, tables={p.name: digest(p) for p in OUT.glob("*.csv")}))


if __name__ == "__main__":
    run()
