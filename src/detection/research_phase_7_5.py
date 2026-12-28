"""Phase 7.5. Fit nested development challengers and lock clean and stress predictions."""
import hashlib
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.special import expit, logit
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

from src.detection import research_phase_7_3b_data as d
from src.detection import research_phase_7_5_features as features
from src.detection.research_phase_7_2a import digest, make_model, read, save
from src.detection.research_phase_7_2b import checkpoint
from src.detection.research_phase_7_3a_rocket import memory

OUT = d.STUDIES / "phase-7-5-electrical"
ARCHIVE = d.STUDIES / "phase-7-3b-masked"
SCOPES = ("01", "02", "12")
PINS = {"common": "2ecfb77bfb9c0ad9ad1f6b3e47913a4a0aca877c83ca4f189466661c90cb887b",
        "year": "62b57eab6b671c2b94ad223b9388110b1dbe0f0bfdd56a46c38e96e8ae7c1483"}
CNN = {"common": "stats", "year": "clean"}
FROZEN = ("frozen_clean", "frozen_gap")
TREE_WEIGHT = .2
THREADS = 4


def protocol():
    return dict(trainer=digest(Path(__file__)), features=digest(Path(features.__file__)),
                groups=features.GROUPS, profiles=27, calendar=d.INPUT_HASH, checks=PINS,
                rocket=d.FIT_HASHES, scopes=list(d.bank.SCOPES), cnn=CNN, gap_seed=d.accepted.GAP_SEED,
                tree=d.accepted.TREE, tree_weight=TREE_WEIGHT, seed=42, threads=THREADS,
                stack="inner logit logistic C=1, rocket, clean CNN, gap CNN, tree",
                threshold="lowest maximizer of pooled inner F1",
                versions={p: version(p) for p in ("lightgbm", "scikit-learn", "numpy", "pandas",
                                                  "scipy", "numba", "joblib")})


def scenarios(name):
    return ["clean", *(f"recent{n}" for n in d.LENGTHS)] + (["early90"] if name == "common" else [])


def baseline_path(name, scope):
    return d.FROZEN / "fits" / (name+"_365") / scope / d.accepted.FIXED


def verify_archive(c):
    """Pin the exact files read, including the one-year plain CNN. No PyTorch fit or inference."""
    folder = ARCHIVE/c.name
    scores = folder/"predictions"
    files = [scores/"order.csv", *sorted(scores/(case+".npz") for case in scenarios(c.name)),
             *sorted(baseline_path(c.name, s).with_suffix(".json") for s in d.bank.SCOPES)]
    for scope in SCOPES:
        for arm in (CNN[c.name], "augmented"):
            files.append(folder/arm/scope/"policy.json")
    if hashlib.sha256(b"".join(bytes.fromhex(digest(p)) for p in files)).hexdigest() != PINS[c.name]:
        raise ValueError("Archived order, scores or fit manifests changed")
    order = pd.read_csv(files[0], dtype={"consumer_id": str})
    pd.testing.assert_frame_equal(order, c.frame.reset_index(drop=True))
    if not order.consumer_id.is_monotonic_increasing or c.frame.quarantine.any():
        raise ValueError("Invalid retained roster")


def columns(profiles, local):
    available = set(local.columns) | set(features.GROUPS["peers"])
    groups = {g: [k for k in keys if k in available] for g, keys in features.GROUPS.items()}
    if any(not keys for keys in groups.values()) or available != {k for keys in groups.values() for k in keys}:
        raise ValueError("Feature group mismatch")
    result = {"baseline": list(profiles.columns)}
    for omitted in (None, *groups):
        name = "full" if omitted is None else "minus_"+omitted
        result[name] = list(profiles.columns) + [k for g in groups if g != omitted for k in groups[g]]
    return result


def design(profiles, local, weeks, peers, ix, train_groups=None):
    p = profiles.iloc[ix].reset_index(drop=True)
    peer = peers.transform(p, weeks[ix], train_groups)
    frame = pd.concat([p, local.iloc[ix].reset_index(drop=True), peer], axis=1, verify_integrity=True)
    if np.isinf(frame.to_numpy()).any():
        raise ValueError("Invalid feature")
    return frame


def archived_tree(c, scope):
    path = baseline_path(c.name, scope)
    d.accepted.verify_fit(path, scope in SCOPES)
    train, valid = c.split(scope)
    with np.load(path.with_suffix(".npz")) as z:
        np.testing.assert_array_equal(z["train"], train)
        np.testing.assert_array_equal(z["valid"], valid)
        return z["scores"][:, 0]


def baseline_model(c, scope):
    path = baseline_path(c.name, scope)
    d.accepted.verify_fit(path, True)
    bundle = joblib.load(path.with_suffix(".joblib"))
    if bundle["stat_columns"] != list(c.profiles.columns) or list(bundle["channels"]) != ["stats"]:
        raise ValueError("Wrong baseline")
    return bundle["model"].booster_


def train_trees(c, local, weeks, specs, folder):
    """Six training scopes. A fixed one-fold fit serves both valid inner directions."""
    paths = {arm: {} for arm in specs}
    summaries = []
    groups = c.frame.audit_group.to_numpy()
    y = c.y
    for scope in d.bank.SCOPES:
        start = perf_counter()
        root = folder/scope
        root.mkdir(exist_ok=True)
        train, valid = c.split(scope)
        if np.intersect1d(groups[train], groups[valid]).size:
            raise ValueError("Audit component crossing")
        bank = features.Peers.fit(c.profiles.iloc[train], weeks[train])
        x = design(c.profiles, local, weeks, bank, train, groups[train])
        v = design(c.profiles, local, weeks, bank, valid)
        checkpoint(root/"peers.npz", **vars(bank))
        corr = x.corr(method="spearman").abs()
        for col in specs["full"][27:]:
            other = corr[col].drop(col).dropna()
            summaries.append(dict(scope=scope, feature=col, observed=int(x[col].count()), n=len(train),
                                  closest=other.idxmax(), abs_spearman=other.max()))
        scores = {"baseline": archived_tree(c, scope)}
        for arm, names in specs.items():
            if arm != "baseline":
                model = make_model(d.accepted.TREE, THREADS).fit(x[names], y[train])
                scores[arm] = model.booster_.predict(v[names], num_threads=THREADS)
                if scope in SCOPES:
                    model.booster_.save_model(str(root/(arm+".txt")))
            values = np.full(len(y), np.nan)
            values[valid] = scores[arm]
            paths[arm][scope] = values
        checkpoint(root/"trees.npz", train=train, valid=valid, **scores)
        print(c.name, scope, "trees", round(perf_counter()-start, 2), flush=True)
    pd.DataFrame(summaries).to_csv(folder/"support.csv", index=False)
    return paths


def cnn_scores(c, scope, arm):
    folder = ARCHIVE/c.name/arm/scope
    policy = read(folder/"policy.json")
    if digest(folder/"scores.npz") != policy["scores"]:
        raise ValueError("Changed CNN scores")
    train, test = c.split(scope)
    with np.load(folder/"scores.npz") as z:
        np.testing.assert_array_equal(z["train"], train)
        np.testing.assert_array_equal(z["test"], test)
        return z["inner"].astype(float), z["outer"].astype(float), policy["blend"]


def logits(*scores):
    values = np.column_stack(scores)
    if not np.isfinite(values).all() or values.min() < 0 or values.max() > 1:
        raise ValueError("Expected finite probabilities")
    return logit(np.clip(values, 1e-9, 1-1e-9))


def combine(trees, rocket, clean, gap, stacks):
    scores = dict(trees)
    scores["frozen_clean"] = (rocket+clean)/2
    scores["frozen_gap"] = (rocket+gap)/2
    for prefix, arm in (("control", "baseline"), ("fusion", "full")):
        for label in ("clean", "gap"):
            scores[prefix+"_"+label] = ((1-TREE_WEIGHT)*scores["frozen_"+label]
                                         + TREE_WEIGHT*trees[arm])
        fit = stacks[arm]
        x = logits(rocket, clean, gap, trees[arm])
        scores[prefix+"_stack"] = expit(x @ fit["coef"] + fit["intercept"])
    return scores


def policy(y_train, trees, rocket, clean, gap):
    """All arguments are restricted to the two inner validation paths for one outer pool."""
    stacks = {}
    for arm in ("baseline", "full"):
        fit = LogisticRegression(C=1., tol=1e-9, max_iter=500).fit(
            logits(rocket, clean, gap, trees[arm]), y_train)
        if fit.n_iter_[0] >= fit.max_iter:
            raise ValueError("Incomplete logistic fit")
        stacks[arm] = dict(coef=fit.coef_[0].tolist(), intercept=float(fit.intercept_[0]))
    scores = combine(trees, rocket, clean, gap, stacks)
    return dict(stacks=stacks, thresholds={a: d.cutoff(y_train, s) for a, s in scores.items()})


def lock(c, paths):
    policies = {}
    with np.load(ARCHIVE/c.name/"predictions/clean.npz") as clean:
        for scope in SCOPES:
            train, test = c.split(scope)
            trees = {a: d.inner_scores(c.frame, scope, p) for a, p in paths.items()}
            inner = []
            expected = {}
            for key, arm in zip(FROZEN, (CNN[c.name], "augmented"), strict=True):
                score, outer, expected[key] = cnn_scores(c, scope, arm)
                np.testing.assert_array_equal(outer, clean[arm][test])
                inner.append(score)
            ref = d.inner_scores(c.frame, scope, c.scores)
            np.testing.assert_array_equal(c.scores[scope][test], clean["rocket"][test])
            p = policy(c.y[train], trees, ref, *inner)
            if any(p["thresholds"][k] != threshold for k, threshold in expected.items()):
                raise ValueError("Archived fusion policy mismatch")
            policies[scope] = p
    return policies


def check_profiles(raw, profiles):
    recent = raw[:, -365:]
    np.testing.assert_array_equal(np.isfinite(recent).sum(1), profiles.valid_days_count)
    np.testing.assert_array_equal((recent == 0).sum(1), profiles.zero_reading_count)


def stress(c, case, fractions, frozen):
    length = int(case.removeprefix("recent")) if case.startswith("recent") else 90
    location = "early" if case == "early90" else "recent"
    raw, starts = d.artificial(c.readings, c.ids, length, location, fractions)
    removed = np.isfinite(c.readings).sum(1)-np.isfinite(raw).sum(1)
    np.testing.assert_array_equal(starts, frozen["start"])
    np.testing.assert_array_equal(removed, frozen["removed"])
    profiles = c.profiles
    if location == "recent":
        data = d.gaps.compute_profiles(raw[:, -365:], c.ids, list(profiles.columns))
        profiles = pd.DataFrame(data, columns=profiles.columns)
    check_profiles(raw, profiles)
    local, weeks = features.local(raw, d.source.CALENDAR[-raw.shape[1]:])
    return profiles, local, weeks, dict(start=starts, removed=removed)


def scenario(c, case, clean_view, fractions, specs, policies, folder):
    start = perf_counter()
    with np.load(ARCHIVE/c.name/"predictions"/(case+".npz")) as frozen:
        if case == "clean":
            profiles, local, weeks, records = c.profiles, *clean_view, {}
        else:
            profiles, local, weeks, records = stress(c, case, fractions, frozen)
        records["observed"] = profiles.valid_days_count.to_numpy()
        records["zeros"] = profiles.zero_reading_count.to_numpy()
        seen = np.zeros(len(c.frame), int)
        for scope in SCOPES:
            root = folder/scope
            _, test = c.split(scope)
            seen[test] += 1
            with np.load(root/"peers.npz") as saved:
                x = design(profiles, local, weeks, features.Peers(**saved), test)
            trees = {}
            for arm, names in specs.items():
                if arm == "baseline":
                    model = baseline_model(c, scope)
                else:
                    model = lgb.Booster(model_file=str(root/(arm+".txt")))
                    if model.feature_name() != names:
                        raise ValueError("Schema mismatch")
                trees[arm] = model.predict(x[names], num_threads=THREADS)
            if case == "clean":
                with np.load(root/"trees.npz") as prior:
                    for arm, score in trees.items():
                        np.testing.assert_array_equal(prior[arm], score)
            p = policies[scope]
            scores = combine(trees, frozen["rocket"][test], frozen[CNN[c.name]][test],
                             frozen["augmented"][test], p["stacks"])
            for arm, score in scores.items():
                flag = score >= p["thresholds"][arm]
                if arm in FROZEN:
                    ref = "blend_" + (CNN[c.name] if arm == "frozen_clean" else "augmented")
                    np.testing.assert_array_equal(score, frozen[ref][test])
                    np.testing.assert_array_equal(flag, frozen[ref+"_flag"][test])
                if arm not in records:
                    records[arm] = np.empty(len(seen))
                    records[arm+"_flag"] = np.empty(len(seen), bool)
                if not np.isfinite(score).all():
                    raise ValueError("Incomplete predictions")
                records[arm][test], records[arm+"_flag"][test] = score, flag
        np.testing.assert_array_equal(seen, 1)
    checkpoint(folder/(case+".npz"), **records)
    print(c.name, case, "scored", round(perf_counter()-start, 2), memory(), flush=True)


def run():
    start = perf_counter()
    src = d.inputs()
    fractions = np.random.default_rng(d.accepted.GAP_SEED).random(len(src[0]))
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = OUT/"config.json"
    if cfg.exists() and read(cfg) != protocol():
        raise ValueError("Use an empty Phase 7.5 directory for a new protocol")
    save(cfg, protocol())
    for name in PINS:
        c = d.cohort(name, src)
        verify_archive(c)
        folder = OUT/name
        folder.mkdir(exist_ok=True)
        c.frame.to_csv(folder/"order.csv", index=False)
        check_profiles(c.readings, c.profiles)
        local, weeks = features.local(c.readings, d.source.CALENDAR[-c.readings.shape[1]:])
        specs = columns(c.profiles, local)
        save(folder/"schema.json", specs)
        paths = train_trees(c, local, weeks, specs, folder)
        policies = lock(c, paths)
        save(folder/"policies.json", policies)
        for case in scenarios(name):
            scenario(c, case, (local, weeks), fractions, specs, policies, folder)
        verify_archive(c)
        print(name, "completed at", round(perf_counter()-start, 2), flush=True)
    files = {str(p.relative_to(OUT).as_posix()): digest(p)
             for name in PINS for p in sorted((OUT/name).rglob("*")) if p.is_file()}
    save(OUT/"predictions.json", dict(config=digest(cfg), files=files, seconds=perf_counter()-start,
                                      **memory()))


if __name__ == "__main__":
    with threadpool_limits(limits=THREADS):
        run()
