"""Phase 7.3C. Fold-local synchronized gaps, profiles and nested CNN fits."""
from copy import deepcopy
import hashlib
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import torch

from src.detection import research_phase_7_3b as cnn
from src.detection import research_phase_7_3b_train as previous
from src.detection.research_phase_7_3b import d, read, save, digest, memory
from src.detection.research_phase_7_2b import checkpoint

OUT = d.STUDIES / "phase-7-3c-hybrid"
FROZEN = cnn.out
SCOPES = previous.SCOPES
REVIEW = "cb6094d71d95b47dadb806aad18096f4f0a2abec1d14d5dd7157dd166b8a55f5"
FILES = {"common": "befbdd0ccfc2a84d283118753168eaec43d922f0da92ab4da0114b94248605a8",
         "year": "5c43528880fe99b381892a71ed930621962952cf7372e432234782f3075a4c05"}
ARMS = {"common": ["hybrid", "cost"], "year": ["stats", "hybrid"]}
GAP_SEED = 73401
RATE = .55
WEIGHTS = {"stats": 1., "hybrid": 1., "cost": 2.}
QUALITY = [.75, .85]
SEED = 733
DRAWS = 300


def protocol():
    return dict(trainer=digest(Path(__file__)), seed=SEED, gap_seed=GAP_SEED, gap_probability=RATE,
                lengths=list(d.LENGTHS), profiles=27, clean="stats", augmented=["hybrid", "cost"],
                arms=ARMS, positive_weight=WEIGHTS, frozen_files=FILES, review=REVIEW,
                epochs=15, patience=4, threads=4, torch=str(torch.__version__), batch=cnn.B,
                fusion="equal probabilities", calibration="inner Platt on logits, C=1",
                thresholds=["inner_max_f1", "calibrated_expected_f1_half"],
                coverage_floors=QUALITY, draws=DRAWS)


def verify_frozen(name):
    if digest(FROZEN/"verification.json") != REVIEW:
        raise ValueError("Phase 7.3B verification record changed")
    folder = FROZEN/name
    files = sorted(i for i in folder.rglob("*") if i.is_file() and
                   i.relative_to(folder).parts[0] in {"predictions", "stats", "augmented"})
    if hashlib.sha256("".join(map(digest, files)).encode()).hexdigest() != FILES[name]:
        raise ValueError("Frozen checkpoints or predictions changed")
    cfg = read(FROZEN/"config.json")
    if (digest(FROZEN/"config.json") != "8c9828a72bacad053c1a0caa2eb8fa3aad520a218cdf95749808773ca98c2ecf"
            or cfg["code"] != digest(Path(cnn.__file__)) or cfg["data"] != digest(Path(d.__file__))
            or str(torch.__version__) != cfg["torch"]
            or digest(Path(previous.__file__)) != "d67e70a3aeca6cdd4e93af885904bdc25a1b01b38905908b580c66f88ba7a57c"):
        raise ValueError("CNN runtime changed")


def cohort(name, source):
    verify_frozen(name)
    c = d.cohort(name, source)
    order = pd.read_csv(FROZEN/name/"predictions/order.csv", dtype={"consumer_id": str})
    pd.testing.assert_frame_equal(order, c.frame.reset_index(drop=True))
    if len(c.profiles.columns) != 27 or not c.profiles.index.equals(c.frame.index):
        raise ValueError("Profile alignment failed")
    return c


def gap_plan(size, width, fold, epoch):
    # Independent of labels, train order, loss, validation and evaluation gaps.
    rng = np.random.default_rng([GAP_SEED, width, int(fold), epoch])
    lengths = rng.choice(d.LENGTHS, size)
    starts = rng.integers(0, width - lengths + 1)
    lengths[rng.random(size) >= RATE] = 0
    return starts, lengths


def mask_block(rows, starts, lengths):
    days = np.arange(rows.shape[1])[None, :] - starts[:, None]
    rows[(days >= 0) & (days < lengths[:, None])] = np.nan


def refresh(rows, ids, columns, starts, lengths):
    # A deletion strictly before the final year leaves its 27 statistics identical.
    recent = (lengths > 0) & (starts + lengths > rows.shape[1] - 365)
    ix = np.flatnonzero(recent)
    if not len(ix):
        return ix, np.empty((0, len(columns)))
    damaged = rows[ix, -365:].copy()
    mask_block(damaged, starts[ix] - (rows.shape[1] - 365), lengths[ix])
    stats = d.gaps.compute_profiles(damaged, ids[ix], columns)
    if not np.isfinite(stats).all():
        raise ValueError("Non-finite recomputed summaries")
    return ix, stats


def replacements(c, fold, epoch, ids):
    np.testing.assert_array_equal(ids, c.split(fold)[0])
    folder = OUT/c.name/"training_gaps"/fold
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/f"{epoch:02}.npz"
    meta = path.with_suffix(".json")
    starts, lengths = gap_plan(len(ids), c.readings.shape[1], fold, epoch)
    if meta.exists():
        if read(meta)["sha256"] != digest(path):
            raise ValueError("Modified training gaps")
        with np.load(path) as values:
            np.testing.assert_array_equal(values["rows"], ids)
            np.testing.assert_array_equal(values["starts"], starts)
            np.testing.assert_array_equal(values["lengths"], lengths)
            return starts, lengths, values["ix"], values["stats"]
    ix, stats = refresh(c.readings[ids], c.ids[ids], list(c.profiles.columns), starts, lengths)
    checkpoint(path, rows=ids, starts=starts, lengths=lengths, ix=ix, stats=stats)
    save(meta, dict(sha256=digest(path), changed=len(ix), masked=int((lengths > 0).sum())))
    return starts, lengths, ix, stats


def training_view(c, scope, epoch, train):
    np.testing.assert_array_equal(train, c.split(scope)[0])
    raw = c.readings[train].copy()
    stats = c.profiles.to_numpy()[train].copy()
    for fold in scope:
        ids = c.split(fold)[0]
        loc = np.searchsorted(train, ids)
        np.testing.assert_array_equal(train[loc], ids)
        starts, lengths, ix, fresh = replacements(c, fold, epoch, ids)
        subset = raw[loc]
        mask_block(subset, starts, lengths)
        raw[loc] = subset
        stats[loc[ix]] = fresh
    return cnn.arrays(raw, stats, "absolute")


def load_fit(folder):
    record = read(folder/"complete.json")
    for key in ("model.pt", "curve.json"):
        if record[key] != digest(folder/key):
            raise ValueError("Invalid fit checkpoint")
    return torch.load(folder/"model.pt", weights_only=True)


def fit(c, data, arm, scope, valid="", epochs=15):
    folder = OUT/c.name/arm/(scope+"to"+valid if valid else scope)
    folder.mkdir(parents=True, exist_ok=True)
    if (folder/"complete.json").exists():
        model = load_fit(folder)
        if not valid and model["epoch"] != epochs:
            raise ValueError("Wrong outer refit length")
        return model
    train = c.split(scope)[0]
    val = c.split(valid)[0] if valid else np.array([], dtype=int)
    if np.intersect1d(train, val).size:
        raise ValueError("Overlapping training and validation")
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    net = cnn.Net(c.readings.shape[1], stats=True)
    opt = torch.optim.AdamW(net.parameters(), lr=.002, weight_decay=.01)
    scale = cnn.scaler(data, train)
    weight = torch.tensor(WEIGHTS[arm])
    labels = torch.tensor(c.y[train], dtype=torch.float32)
    local = np.arange(len(train))
    clean = tuple(x[train] for x in data)
    curve, best = [], -1.
    for epoch in range(1, epochs + 1):
        t = perf_counter()
        inputs = clean if arm == "stats" else training_view(c, scope, epoch, train)
        prep = perf_counter() - t
        cnn.step(net, opt, labels, inputs, local, scale, False, weight)
        score = cnn.predict(net, data, val, scale, weight.log()) if valid else None
        ap = float(cnn.ap(c.y[val], score)) if valid else None
        curve.append(dict(epoch=epoch, ap=ap, prep=prep, seconds=perf_counter()-t))
        if not valid or ap > best:
            best = ap
            result = dict(state=deepcopy(net.state_dict()), scale=scale, epoch=epoch,
                          offset=weight.log(), stats=True, ap=ap)
        save(folder/"curve.json", curve)
        print(c.name, arm, folder.name, curve[-1], flush=True)
        if epoch - result["epoch"] >= 4:
            break
    torch.save(result, folder/"model.tmp")
    (folder/"model.tmp").replace(folder/"model.pt")
    save(folder/"complete.json", {file: digest(folder/file) for file in ("curve.json", "model.pt")})
    return result


def fit_arm(c, arm):
    start = perf_counter()
    data = cnn.arrays(c.readings, c.profiles.to_numpy(), "absolute")
    for scope in SCOPES:
        train, test = c.split(scope)
        paths, epochs = {}, []
        for a, b in (scope, scope[::-1]):
            val = c.split(b)[0]
            model = fit(c, data, arm, a, valid=b)
            paths[a] = np.full(len(c.y), np.nan)
            paths[a][val] = previous.infer(model, data, val)
            epochs.append(model["epoch"])
        inner = d.inner_scores(c.frame, scope, paths)
        n = (sum(epochs)+1)//2
        refit = fit(c, data, arm, scope, epochs=n)
        outer = previous.infer(refit, data, test)
        folder = OUT/c.name/arm/scope
        checkpoint(folder/"scores.npz", train=train, test=test, inner=inner, outer=outer)
        save(folder/"refit.json", dict(epochs=epochs, refit=n, scores=digest(folder/"scores.npz"),
                                      inner_ap=float(cnn.ap(c.y[train], inner))))
    print("completed", c.name, arm, round(perf_counter()-start, 2), memory(), flush=True)


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = OUT/"config.json"
    if cfg.exists() and read(cfg) != protocol():
        raise ValueError("Training protocol changed")
    save(cfg, protocol())
    src = d.inputs()
    for name, arms in ARMS.items():
        c = cohort(name, src)
        for arm in arms:
            fit_arm(c, arm)
    curves = []
    for path in sorted(OUT.glob("*/*/*/curve.json")):
        cohort_name, arm, scope, _ = path.relative_to(OUT).parts
        for row in read(path):
            curves.append(dict(cohort=cohort_name, arm=arm, scope=scope, **row))
    table = pd.DataFrame(curves)
    table.to_csv(OUT/"learning_curves.csv", index=False)
    save(OUT/"training.json", dict(seconds=float(table.seconds.sum()), epochs=len(table),
                                  preprocessing=float(table.prep.sum()), **memory()))


if __name__ == "__main__":
    run()
