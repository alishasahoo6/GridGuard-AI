"""Fit decisions only from inner paths, then apply locked policies to aligned histories."""
from time import perf_counter

import numpy as np
from scipy.special import expit, logit
from sklearn.linear_model import LogisticRegression

from src.detection import research_phase_7_3c as study
from src.detection.research_phase_7_3c import (
    ARMS, OUT, FROZEN, SCOPES, Path, checkpoint, cnn, d, digest, previous, read, save
)


def design(*scores):
    x = np.column_stack(scores).astype(np.float64)
    if not np.isfinite(x).all() or (x < 0).any() or (x > 1).any():
        raise ValueError("Expected probabilities")
    return logit(np.clip(x, 1e-9, 1-1e-9))


def probabilities(policy, *scores):
    return expit(design(*scores) @ np.asarray(policy["coef"]) + policy["intercept"])


def half_f1(prob):
    """Plug-in F1. Replace TP and total positives by sums of inner probabilities."""
    p = np.sort(prob)[::-1]
    return float(np.max(p.cumsum() / (np.arange(1, len(p)+1) + p.sum())))


def logistic(y, *scores):
    x = design(*scores)
    fit = LogisticRegression(C=1., solver="lbfgs", tol=1e-9, max_iter=500).fit(x, y)
    if fit.n_iter_[0] >= fit.max_iter:
        raise ValueError("Logistic model failed to converge")
    info = dict(coef=fit.coef_[0].tolist(), intercept=float(fit.intercept_[0]))
    info["expected"] = half_f1(probabilities(info, *scores))
    return info


def calibrate(y, score):
    info = logistic(y, score)
    if info["coef"][0] <= 0:
        raise ValueError("Expected increasing calibration")
    info["raw"] = d.cutoff(y, score)
    info["mapped"] = float(probabilities(info, [info["raw"]])[0])
    return info


def models(c):
    return ["stats", "augmented", *ARMS[c.name]] if c.name == "common" else ["augmented", *ARMS[c.name]]


def frozen(c, arm):
    return arm not in ARMS[c.name]


def fitted_scores(c, scope, arm):
    root = FROZEN if frozen(c, arm) else OUT
    folder = root/c.name/arm/scope
    info = read(folder/("policy.json" if root == FROZEN else "refit.json"))
    if digest(folder/"scores.npz") != info["scores"]:
        raise ValueError("Changed checkpoint scores")
    train, test = c.split(scope)
    with np.load(folder/"scores.npz") as saved:
        np.testing.assert_array_equal(saved["train"], train)
        np.testing.assert_array_equal(saved["test"], test)
        return saved["inner"].astype(float), saved["outer"].astype(float)


def fit_policies(y_train, rocket_inner, inner):
    # No outer labels, refit scores, stress or quality selection in this function.
    policies = {"rocket": {"raw": d.cutoff(y_train, rocket_inner)}}
    for arm, score in inner.items():
        policies[arm] = {"raw": d.cutoff(y_train, score)}
        blend = (score + rocket_inner) / 2
        policies["blend_"+arm] = calibrate(y_train, blend)
    policies["stack"] = logistic(y_train, inner["hybrid"], rocket_inner)
    return policies


def policies_for(c):
    policies = {}
    for scope in SCOPES:
        train, _ = c.split(scope)
        ref = d.inner_scores(c.frame, scope, c.scores)
        inner = {a: fitted_scores(c, scope, a)[0] for a in models(c)}
        p = fit_policies(c.y[train], ref, inner)
        if p["rocket"]["raw"] != c.decisions[scope]:
            raise ValueError("Comparator threshold changed")
        for arm in inner:
            if frozen(c, arm):
                archived = read(FROZEN/c.name/arm/scope/"policy.json")
                if p[arm]["raw"] != archived["threshold"] or p["blend_"+arm]["raw"] != archived["blend"]:
                    raise ValueError("CNN threshold changed")
        policies[scope] = p
    return policies


def decisions(policy, rocket, scores):
    result = {}

    def add(name, values, threshold):
        result[name] = values
        result[name+"_flag"] = values >= threshold

    add("rocket", rocket, policy["rocket"]["raw"])
    for arm, score in scores.items():
        add(arm, score, policy[arm]["raw"])
        name = "blend_"+arm
        p = policy[name]
        mean = (score + rocket) / 2
        add(name, mean, p["raw"])
        calibrated = probabilities(p, mean)
        # Mapping an empirically optimal threshold monotonically must preserve flags.
        np.testing.assert_array_equal(calibrated >= p["mapped"], result[name+"_flag"])
        add("platt_"+arm, calibrated, p["expected"])
    add("stack", probabilities(policy["stack"], scores["hybrid"], rocket), policy["stack"]["expected"])
    return result


def scenario(c, fractions, days, location, policies):
    case = location+str(days) if days else "clean"
    folder = OUT/c.name/"predictions"
    path = folder/(case+".npz")
    meta = path.with_suffix(".json")
    reference = FROZEN/c.name/"predictions"/path.name
    if meta.exists():
        if digest(path) != read(meta)["sha256"]:
            raise ValueError("Changed exported predictions")
        return
    start = perf_counter()
    raw, stats = c.readings, c.profiles.to_numpy()
    records = {}
    with np.load(reference) as old:
        if days:
            raw, offsets = d.artificial(raw, c.ids, days, location, fractions)
            removed = np.isfinite(c.readings).sum(1) - np.isfinite(raw).sum(1)
            np.testing.assert_array_equal(offsets, old["start"])
            np.testing.assert_array_equal(removed, old["removed"])
            records.update(start=offsets, removed=removed)
            if location == "recent":
                stats = d.gaps.compute_profiles(raw[:, -365:], c.ids, list(c.profiles.columns))
        observed = np.isfinite(raw[:, -365:]).sum(1)
        np.testing.assert_array_equal(observed, stats[:, c.profiles.columns.get_loc("valid_days_count")])
        records["observed"] = observed
        data = cnn.arrays(raw, stats, "absolute")
        seen = np.zeros(len(c.y), dtype=int)
        for scope in SCOPES:
            _, test = c.split(scope)
            seen[test] += 1
            ref = old["rocket"][test]
            if not days:
                np.testing.assert_array_equal(ref, c.scores[scope][test])
            scores = {}
            for arm in models(c):
                if frozen(c, arm):
                    scores[arm] = old[arm][test]
                else:
                    model = study.load_fit(OUT/c.name/arm/scope)
                    scores[arm] = previous.infer(model, data, test).astype(float)
                if not days:
                    np.testing.assert_array_equal(scores[arm], fitted_scores(c, scope, arm)[1])
            values = decisions(policies[scope], ref, scores)
            for key, value in values.items():
                if key in old:
                    np.testing.assert_array_equal(old[key][test], value)
                if key not in records:
                    records[key] = np.empty(len(c.y), dtype=value.dtype)
                records[key][test] = value
        np.testing.assert_array_equal(seen, np.ones(len(seen)))
    checkpoint(path, **records)
    save(meta, dict(sha256=digest(path), seconds=perf_counter()-start))
    print(c.name, case, read(meta)["seconds"], flush=True)


def run(names=ARMS):
    if read(OUT/"config.json") != study.protocol():
        raise ValueError("Training plan mismatch")
    src = d.inputs()
    fractions = np.random.default_rng(d.accepted.GAP_SEED).random(len(src[0]))
    for name in names:
        c = study.cohort(name, src)
        folder = OUT/name/"predictions"
        folder.mkdir(exist_ok=True)
        policy = policies_for(c)
        manifest = folder/"policies.json"
        info = dict(policies=policy, source=digest(Path(__file__)), config=digest(OUT/"config.json"),
                    checkpoints={f"{arm}/{scope}": digest(OUT/name/arm/scope/"complete.json")
                                 for arm in ARMS[name] for scope in SCOPES})
        if manifest.exists() and read(manifest) != info:
            raise ValueError("Inconsistent decision policy")
        save(manifest, info)
        c.frame.to_csv(folder/"order.csv", index=False)
        for days in (0, *d.LENGTHS):
            scenario(c, fractions, days, "recent", policy)
        if name == "common":
            scenario(c, fractions, 90, "early", policy)


if __name__ == "__main__":
    run()
