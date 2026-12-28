"""Read-only Phase 7.4 development audit. No model fitting or threshold selection."""
from collections import defaultdict
import hashlib
from itertools import combinations, product
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, f1_score, precision_recall_curve

from src.detection import research_phase_7_3b_data as frozen
from src.detection.research_phase_7_2a import digest, read, save

OUT = frozen.STUDIES / "phase-7-4-errors"
B = frozen.STUDIES / "phase-7-3b-masked"
C = frozen.STUDIES / "phase-7-3c-hybrid"
HASHES = {
    "common": [
        "32e1673ef146ca7678984cf407cbdc28cd4cb7eb032b9929f42a2568784968d1",
        "2de92d699a10d873a7704ce916ff4d02e11f4cc41ed254b6ca124a65542133fe",
        "2af3e1f6095f3c0884cedc8d2b6aa3747e894881ac7f5d77b1762895b6a555a7"],
    "year": [
        "0a56e52f1afccca4ddcf18dfec15b122a3e629b385232ba4022d132d2c49d6ef",
        "6ea4990ba9818d02065959efe4e4b910925f298055ec62ea888b4f9658f6ea75",
        "793f5a94e572db7b8cdf1e0245e4df1173f4634b61a091b2d85d110ec8f4827e"]}
PANEL = ("summary_blend", "gap_blend", "tabular", "rocket", "gap_cnn")
BUDGETS = (25, 50, 100, 250, 500, 1000, 2000)
SEED = 740
STRESS = {"common": "3543a23827961435b31a007aa1cc25af512c8cdf6da309240b20676ddb6f4d9e",
          "year": "750817a1212dc9946c3491dd4d6f61c2c64f164bbb95129caadcaa05b48856dc"}


def data(name, source):
    frame, profiles, matrix = source
    roster = frozen.bank.cohort(frame, name)
    expected = frozen.EXPECTED[name][:2]
    if (len(roster), int(roster.target_label.sum())) != expected or roster.quarantine.any():
        raise ValueError("Changed membership")
    if not roster.consumer_id.is_monotonic_increasing or roster.consumer_id.duplicated().any():
        raise ValueError("Invalid stable consumer ordering")
    if set(roster.phase_7_partition) != set(frozen.FOLDS) or not roster.target_label.isin([0, 1]).all():
        raise ValueError("Unexpected partitions or proxy labels")
    folder = C/name/"predictions"
    files = [folder/"order.csv", folder/"clean.npz", B/name/"predictions/clean.npz"]
    if list(map(digest, files)) != HASHES[name]:
        raise ValueError("Frozen row order or prediction archive changed")
    a = frozen.FROZEN/(name+"_predictions.csv")
    if digest(a) != read(frozen.FROZEN/"results.json")["outputs"][a.name]:
        raise ValueError("Changed Phase 7.3A predictions")
    prior = pd.read_csv(a, dtype={"consumer_id": str}, float_precision="round_trip")
    order = pd.read_csv(files[0], dtype={"consumer_id": str})
    pd.testing.assert_frame_equal(order, roster.reset_index(drop=True))
    pd.testing.assert_frame_equal(order, prior[roster.columns])
    width = frozen.WINDOWS[name]
    x = profiles.loc[roster.index].reset_index(drop=True)
    raw = matrix[roster.index, -width:]
    latest = raw[:, -365:]
    observed = np.isfinite(latest).sum(1)
    np.testing.assert_array_equal(observed, x.valid_days_count)
    np.testing.assert_array_equal(observed, order.observed_365)
    np.testing.assert_array_equal((latest == 0).sum(1), x.zero_reading_count)
    # The archived extractor rounds mean_consumption to four decimal places.
    np.testing.assert_allclose(np.nanmean(latest, axis=1), x.mean_consumption, atol=.000050001, rtol=0)
    with np.load(files[1]) as c, np.load(files[2]) as b:
        np.testing.assert_array_equal(observed, c["observed"])
        for key in set(c.files) & set(b.files):
            np.testing.assert_array_equal(c[key], b[key])
        for suffix in ("", "_flag"):
            np.testing.assert_array_equal(c["rocket"+suffix], prior[f"{width}_tree"+suffix])
        for arm, key in (("summary_blend", "blend_stats"), ("gap_blend", "blend_augmented"),
                         ("rocket", "rocket"), ("gap_cnn", "augmented"),
                         ("summary_cnn", "stats"), ("hybrid_blend", "blend_hybrid")):
            order[arm] = c[key]
            order[arm+"_flag"] = c[key+"_flag"]
        if name == "year":
            order["clean_signal_blend"] = b["blend_clean"]
            order["clean_signal_blend_flag"] = b["blend_clean_flag"]
    order["tabular"] = prior["365_fixed_72a"]
    order["tabular_flag"] = prior["365_fixed_72a_flag"]
    for col in order.filter(regex="_flag$"):
        if order[col].dtype != bool or not order[col[:-5]].between(0, 1).all():
            raise ValueError("Invalid decisions")
    return order, raw, x


def duplicate_audit(frame, rows, window):
    """Expand distinct near-pattern links into consumer pairs, including exact copies."""
    group = defaultdict(list)
    bits = np.ascontiguousarray(rows).copy()
    bits[bits == 0] = 0.
    bits[np.isnan(bits)] = np.nan
    for i, row in enumerate(bits):
        group[row.tobytes()].append(i)
    groups = {indices[0]: indices for indices in group.values()}
    folds = frame.phase_7_partition.to_numpy()
    components = frame.audit_group.to_numpy()
    y = frame.target_label.to_numpy()
    near = []
    # Phase 7.3A calls join(root, member) for exact copies, then join(root, root)
    # for distinct patterns within three slots. There is no candidate bucket cap.
    def link(left, right):
        if left in groups and right in groups:
            near.append((left, right))
    audit, _ = frozen.source.links(rows, folds, components, link)
    if audit["cross_exact_groups"] or audit["cross_near_pairs"] or audit["links_across_components"]:
        raise ValueError("Invalid retained component boundary")
    pairs = []
    indicators = {k: np.zeros(len(y), bool) for k in ("copy", "near", "conflict")}
    summary = []
    for kind in ("copy", "near"):
        seen, mixed = set(), set()
        count = conflicts = 0
        if kind == "copy":
            candidates = (combinations(ids, 2) for ids in groups.values() if len(ids) > 1)
        else:
            candidates = (product(groups[i], groups[j]) for i, j in near)
        for links in candidates:
            for i, j in links:
                distance = int(np.sum((rows[i] != rows[j]) & ~(np.isnan(rows[i]) & np.isnan(rows[j]))))
                if distance > 3 or (distance == 0) != (kind == "copy"):
                    raise ValueError("Link semantics changed")
                conflict = bool(y[i] != y[j])
                pairs.append(dict(window=window, kind=kind, left=frame.consumer_id.iat[i],
                                  right=frame.consumer_id.iat[j], different_days=distance,
                                  label_left=y[i], label_right=y[j], disagreement=conflict, fold=folds[i]))
                seen.update((i, j))
                count += 1
                if conflict:
                    mixed.update((i, j))
                    conflicts += 1
        indicators[kind][list(seen)] = True
        indicators["conflict"][list(mixed)] = True
        summary.append(dict(window=window, kind=kind, pairs=count, consumers=len(seen),
                            opposite_label_pairs=conflicts, consumers_in_conflicts=len(mixed),
                            cross_fold_pairs=0, pattern_links=audit["repeated_groups" if kind == "copy" else "near_pairs"]))
    return summary, pairs, indicators


def weekly_changes(raw, mean):
    # Two adjacent four-week means. Missing values supply neither load nor support.
    eligible = np.zeros(len(raw), bool)
    up, down = eligible.copy(), eligible.copy()
    best = np.zeros(len(raw))
    date = np.full(len(raw), -1, int)
    for split in range(28, 338, 7):
        a, b = raw[:, split-28:split], raw[:, split:split+28]
        n, m = np.isfinite(a).sum(1), np.isfinite(b).sum(1)
        left = np.nansum(a, axis=1)/np.maximum(n, 1)
        right = np.nansum(b, axis=1)/np.maximum(m, 1)
        valid = (n >= 21) & (m >= 21)
        eligible |= valid
        large = valid & (np.abs(left-right) >= np.maximum(1., mean/2))
        rise = large & (right >= 2*left)
        fall = large & (left >= 2*right)
        up |= rise
        down |= fall
        ix = (rise | fall) & (np.abs(right-left) > np.abs(best))
        best[ix], date[ix] = (right-left)[ix], split
    return eligible, up, down, best, date


def monthly(raw, dates):
    months = dates.to_period("M")
    out = []
    for month in months.unique():
        block = raw[:, months == month]
        n = np.isfinite(block).sum(1)
        out.append(np.where(n >= 20, np.nansum(block, axis=1)/np.maximum(n, 1), np.nan))
    return np.column_stack(out)


def seasonality(raw):
    # Compare like months even across the 2016 leap year.
    dates = frozen.source.CALENDAR
    m = monthly(raw[:, -365:], dates[-365:])
    n = np.isfinite(m).sum(1)
    mean = np.nansum(m, axis=1)/np.maximum(n, 1)
    std = np.sqrt(np.nansum((m-mean[:, None])**2, axis=1)/np.maximum(n, 1))
    cv = np.divide(std, mean, out=np.full(len(m), np.nan), where=(n >= 9) & (mean > 0))
    corr = np.full(len(m), np.nan)
    if raw.shape[1] >= 730:
        # November through October, dropping the extra November 1 at the boundary.
        prev = monthly(raw[:, -730:-366], dates[-730:-366])
        paired = np.isfinite(m) & np.isfinite(prev)
        count = paired.sum(1)
        def centered(values):
            v = np.where(paired, values, 0.)
            return np.where(paired, v - v.sum(1)[:, None]/np.maximum(count[:, None], 1), 0.)
        u, v = centered(m), centered(prev)
        denom = np.sqrt((u*u).sum(1)*(v*v).sum(1))
        np.divide((u*v).sum(1), denom, out=corr, where=(count >= 9) & (denom > 1e-10))
    return cv, corr


def describe(frame, x, raw):
    latest = raw[:, -365:]
    mean = x.mean_consumption.to_numpy()
    cut = np.zeros(len(x))
    for fold in frozen.FOLDS:
        held = frame.phase_7_partition.eq(fold).to_numpy()
        cut[held] = np.quantile(mean[~held], .9)
    valid, up, down, change, index = weekly_changes(latest, mean)
    cv, corr = seasonality(raw)
    features = pd.DataFrame(dict(mean=mean, high_cut=cut, observed=x.valid_days_count,
                                 missing_streak=x.max_missing_streak, zero_streak=x.max_zero_streak,
                                 change=change, change_split=index, month_cv=cv, year_correlation=corr))
    flags = dict(high_load=mean >= cut, long_zero=x.max_zero_streak.to_numpy() >= 30,
                 zero_only=x.zero_reading_count.to_numpy() == x.valid_days_count.to_numpy(),
                 long_gap=x.max_missing_streak.to_numpy() >= 30,
                 low_coverage=x.usable_history_ratio.to_numpy() < .75,
                 abrupt_up=up, abrupt_down=down, abrupt=up | down, change_unknown=~valid,
                 variable_months=cv >= .3, months_unknown=~np.isfinite(cv))
    if raw.shape[1] >= 730:
        flags.update(repeating_season=(cv >= .3) & (corr >= .6), repeat_unknown=~np.isfinite(corr))
    flags["quality_gap"] = flags["long_gap"] | flags["low_coverage"]
    flags["high_with_shift"] = flags["high_load"] & flags["abrupt"]
    flags["zero_with_gap"] = flags["long_zero"] & flags["quality_gap"]
    flags["two_way_change"] = up & down
    flags["drop_without_rise"] = down & ~up
    flags["rise_without_drop"] = up & ~down
    flags["shift_without_gap_or_zero"] = (up | down) & ~flags["long_zero"] & ~flags["quality_gap"]
    if "repeating_season" in flags:
        flags["repeating_shift"] = flags["repeating_season"] & (up | down)
        flags["nonrepeating_shift"] = np.isfinite(corr) & (corr < .6) & (up | down)
    return features, flags


def losses(y, score, selected):
    """Two equivalent allocations of 1-AP. Include all rows of a tied threshold."""
    order = np.argsort(-score, kind="stable")
    truth = y[order]
    ends = np.flatnonzero(np.r_[score[order][1:] != score[order][:-1], True])
    size = np.diff(ends, prepend=-1)
    p = truth.sum()
    hits = truth.cumsum()[ends]
    precision = hits/(ends+1)
    # Charge each positive for all negatives included by its score threshold.
    pos = truth * np.repeat(1-precision, size) / p
    # Charge those same losses to the negatives responsible for them.
    unit = np.diff(hits, prepend=0)/(ends+1)/p
    neg = (1-truth) * np.repeat(unit[::-1].cumsum()[::-1], size)
    inv = np.argsort(order)
    f = (y != selected)/(p+selected.sum())
    deficit = 1-average_precision_score(y, score)
    np.testing.assert_allclose([pos.sum(), neg.sum()], deficit, atol=1e-12)
    np.testing.assert_allclose(f.sum(), 1-f1_score(y, selected), atol=1e-12)
    return dict(rank=inv+1, f1_loss=f, ap_on_positive=pos[inv], ap_on_negative=neg[inv])


def measures(y, selected, loss, subset):
    pos = y.astype(bool)
    tp = int((subset & selected & pos).sum())
    fp = int((subset & selected & ~pos).sum())
    fn = int((subset & ~selected & pos).sum())
    n = int(subset.sum())
    def ratio(num, den):
        return num/den if den else np.nan
    out = dict(n=n, positives=tp+fn, tp=tp, fp=fp, fn=fn, tn=n-tp-fp-fn,
               precision=ratio(tp,tp+fp), recall=ratio(tp,tp+fn), fpr=ratio(fp,n-tp-fn),
               fp_share=ratio(fp,(selected & ~pos).sum()), fn_share=ratio(fn,(~selected & pos).sum()))
    for key, values in loss.items():
        if key == "rank":
            continue
        out[key] = values[subset].sum()
        out[key+"_share"] = ratio(out[key], values.sum())
    return out


def allocate(flags, y, selected, loss):
    """Split each row's mass equally across main traits to avoid double counting."""
    traits = ["high_load", "long_zero", "quality_gap", "abrupt"]
    traits.append("repeating_season" if "repeating_season" in flags else "variable_months")
    masks = np.column_stack([flags[t] for t in traits])
    masks = np.column_stack([masks, ~masks.any(axis=1)])
    weights = masks / masks.sum(1, keepdims=True)
    counts = dict(people=np.ones(len(y)), fp=(y == 0) & selected, fn=(y == 1) & ~selected,
                  **{k:v for k,v in loss.items() if k != "rank"})
    rows = []
    for name, w in zip(traits+["none_of_five"], weights.T):
        row = dict(group=name)
        for metric, array in counts.items():
            row[metric] = float(w @ array.astype(float))
            row[metric+"_share"] = row[metric]/array.sum() if array.sum() else np.nan
        rows.append(row)
    for key, values in counts.items():
        np.testing.assert_allclose(sum(r[key] for r in rows), values.sum(), atol=1e-10)
    return rows


def capacity(y, score, budgets=BUDGETS):
    order = np.argsort(-score, kind="stable")
    hits = y[order].cumsum()
    prior_n = prior_found = 0
    for k in budgets:
        tp = int(hits[k-1])
        yield dict(budget=k, coverage=k/len(y), tp=tp, fp=k-tp, fn=int(hits[-1])-tp,
                   precision=tp/k, recall=tp/hits[-1], f1=2*tp/(k+hits[-1]),
                   extra_visits=k-prior_n, extra_tp=tp-prior_found, marginal=(tp-prior_found)/(k-prior_n),
                   random_yield=k*y.mean(), lift=tp/(k*y.mean()),
                   tied_boundary=bool(k < len(y) and score[order[k-1]] == score[order[k]]))
        prior_n, prior_found = k, tp


def budget_intervals(y, groups, scores, draws=300):
    # Fixed-score paired history-component bootstrap. Replicas occupy inspection slots.
    _, ids = np.unique(groups, return_inverse=True)
    n = ids.max()+1
    rng = np.random.default_rng(SEED)
    ordered = {m: np.argsort(-s, kind="stable") for m,s in scores.items()}
    k = np.array(BUDGETS)
    estimates = {m: np.empty((draws, len(k))) for m in scores}
    for draw in range(draws):
        w = np.bincount(rng.integers(n, size=n), minlength=n)[ids]
        for m, order in ordered.items():
            total = w[order].cumsum()
            hits = (y[order]*w[order]).cumsum()
            end = np.searchsorted(total, k)
            estimates[m][draw] = (hits[end] - (total[end]-k)*y[order[end]])/k
    for m, values in estimates.items():
        for ref in ("", "gap_blend"):
            if m == ref:
                continue
            contrasts = values - (estimates[ref] if ref else 0)
            bounds = np.percentile(contrasts, [2.5,97.5], axis=0)
            for j, budget in enumerate(k):
                point = y[ordered[m][:budget]].mean() - (y[ordered[ref][:budget]].mean() if ref else 0)
                yield dict(model=m, reference=ref, budget=budget, precision_or_delta=point,
                           low=bounds[0,j], high=bounds[1,j], draws=draws)


def disagreement(frame):
    calls = frame[[m+"_flag" for m in PANEL]].to_numpy()
    y = frame.target_label.to_numpy()
    v = calls.sum(1)
    both = calls[:, :2]
    hi = np.max(frame[["summary_blend_rank","gap_blend_rank"]].to_numpy(), axis=1)
    lo = np.min(frame[["summary_blend_rank","gap_blend_rank"]].to_numpy(), axis=1)
    k = int(np.floor(.05*len(frame)))
    shared_fp = (y == 0) & both.all(axis=1)
    shared_fn = (y == 1) & ~both.any(axis=1)
    all_fp = (y == 0) & (v == len(PANEL))
    all_fn = (y == 1) & (v == 0)
    scores = frame[list(PANEL[:2])].to_numpy()
    extras = frame[["summary_cnn_flag", "hybrid_blend_flag"]].to_numpy()
    return dict(shared_fp=shared_fp, shared_fn=shared_fn, unanimous_fp=all_fp, unanimous_fn=all_fn,
                extreme_fp=all_fp & (hi <= k), extreme_fn=all_fn & (lo > len(y)-k),
                high_score_fp=all_fp & (scores.min(axis=1) >= .8),
                low_score_fn=all_fn & (scores.max(axis=1) <= .01),
                seven_fp=all_fp & extras.all(axis=1), seven_fn=all_fn & ~extras.any(axis=1),
                model_split=(v >= 2) & (v <= 3), mixed_component=frame.groupby("audit_group")
                .target_label.transform("nunique").gt(1).to_numpy())


def add(table, key, **values):
    table[key].append(values)


def stress(name, frame, raw, flags, tables):
    """Frozen 7.3C exports include both reference series and original row order."""
    checks = [C/name/"predictions"/f"recent{days}.npz" for days in frozen.LENGTHS]
    if hashlib.sha256("".join(map(digest, checks)).encode()).hexdigest() != STRESS[name]:
        raise ValueError("Stress archive changed")
    neg = frame.target_label.eq(0).to_numpy()
    y = frame.target_label.to_numpy()
    persistent = {key: frame[key].to_numpy() == neg for key in ("summary_blend_flag", "gap_blend_flag")}
    for days, path in zip(frozen.LENGTHS, checks):
        with np.load(path) as z:
            np.testing.assert_array_equal(z["observed"] + z["removed"], frame.observed_365)
            if (z["start"] < raw.shape[1]-365).any() or (z["start"]+days > raw.shape[1]).any():
                raise ValueError("Unexpected gap placement")
            removed = np.isfinite(raw[np.arange(len(y))[:,None], z["start"][:,None]+np.arange(days)]).sum(1)
            np.testing.assert_array_equal(removed, z["removed"])
            for model, source in zip(PANEL[:2], ("blend_stats","blend_augmented")):
                baseline = frame[model+"_flag"].to_numpy()
                altered = z[source+"_flag"]
                persistent[model+"_flag"] &= (altered == neg)
                scores = z[source]
                k = np.argsort(-scores, kind="stable")[:500]
                for key, mask in {"all":np.ones(len(y),bool), **flags}.items():
                    add(tables, "stress", days=days, model=model, group=key, n=int(mask.sum()),
                        new_fp=int((mask & neg & ~baseline & altered).sum()),
                        retained_fp=int((mask & neg & baseline & altered).sum()),
                        clean_tn=int((mask & neg & ~baseline).sum()),
                        new_fn=int((mask & ~neg & baseline & ~altered).sum()),
                        retained_fn=int((mask & ~neg & ~baseline & ~altered).sum()),
                        top500_tp=int((mask[k] & ~neg[k]).sum()), top500_fp=int((mask[k] & neg[k]).sum()))
    both = np.logical_and.reduce(list(persistent.values()))
    return dict(all_gaps_fp=both & neg, all_gaps_fn=both & ~neg)


def analyze(name, source):
    frame, raw, profiles = data(name, source)
    y = frame.target_label.to_numpy()
    features, flags = describe(frame, profiles, raw)
    tables = defaultdict(list)
    for day, v in zip(frozen.source.CALENDAR[-raw.shape[1]:], raw.T):
        add(tables, "calendar", date=day.date().isoformat(), observed=int(np.isfinite(v).sum()),
            observed_zero=int((v==0).sum()), missing=int(np.isnan(v).sum()), coverage=np.isfinite(v).mean())
    for width in sorted({365, raw.shape[1]}):
        summary, pairs, evidence = duplicate_audit(frame, raw[:, -width:], width)
        tables["duplicates"].extend(summary)
        tables["history_pairs"].extend(pairs)
        for key, signal in evidence.items():
            flags[f"{key}_{width}"] = signal
    models = [s[:-5] for s in frame if s.endswith("_flag")]
    losses_by_arm = {}
    for model in models:
        score, chosen = frame[model].to_numpy(), frame[model+"_flag"].to_numpy()
        loss = losses(y, score, chosen)
        losses_by_arm[model] = loss
        frame[model+"_rank"] = loss["rank"]
        add(tables,"performance",model=model,ap=average_precision_score(y,score),
            f1=f1_score(y,chosen),**measures(y, chosen, loss, np.ones(len(y),bool)))
        for row in capacity(y,score):
            add(tables, "budgets", model=model, **row)
        for other in models:
            if other == model:
                continue
            second = frame[other+"_flag"].to_numpy()
            add(tables,"overlap",model=model,other=other,
                shared_fp=int(((y==0) & chosen & second).sum()),
                shared_fn=int(((y==1) & ~chosen & ~second).sum()),
                only_first_tp=int(((y==1) & chosen & ~second).sum()),
                only_first_fp=int(((y==0) & chosen & ~second).sum()))
    if name == "common":
        np.testing.assert_allclose([average_precision_score(y,frame[m]) for m in PANEL[:2]],
                                   [.58117,.56734], rtol=0, atol=5.1e-6)
    tables["budget_intervals"].extend(budget_intervals(y, frame.audit_group,
                                       {m:frame[m].to_numpy() for m in PANEL[:2]}))
    votes = frame[[m+"_flag" for m in PANEL]].sum(axis=1).to_numpy()
    frame["positive_votes"] = votes
    errors = disagreement(frame)
    errors.update(stress(name, frame, raw, flags, tables))
    # Strength of agreement is descriptive. These columns must never become replacement labels.
    all_rows = np.ones(len(frame), dtype=bool)
    groups = {"all": all_rows, **flags, **errors}
    for fold in frozen.FOLDS:
        groups[fold] = frame.phase_7_partition.eq(fold).to_numpy()
    for i in range(len(PANEL)+1):
        groups[f"votes_{i}"] = votes == i
    for key, subset in groups.items():
        add(tables, "persistence", group=key, n=int(subset.sum()), positives=int(y[subset].sum()),
            **{e:int((mask & subset).sum()) for e,mask in errors.items()})
    for model in PANEL[:2]:
        score = frame[model].to_numpy()
        chosen = frame[model+"_flag"].to_numpy()
        loss = losses_by_arm[model]
        for field, values in loss.items():
            if field != "rank":
                frame[model+"_"+field] = values
        for key, subset in groups.items():
            add(tables,"slices",model=model,group=key,**measures(y, chosen, loss, subset))
        for row in allocate(flags, y, chosen, loss):
            add(tables,"attribution",model=model,**row)
        # Exact disjoint partition by observed marker combinations for sensitivity checks.
        traits = ["high_load", "long_zero", "quality_gap", "abrupt",
                  "repeating_season" if name == "common" else "variable_months"]
        code = sum(flags[key].astype(int) << j for j,key in enumerate(traits))
        for value in np.unique(code):
            label = "+".join(key for j,key in enumerate(traits) if value & (1 << j)) or "none_of_five"
            add(tables,"combinations",model=model,group=label,**measures(y,chosen,loss,code==value))
        precision, recall, thresholds = precision_recall_curve(y,score)
        for p,r,t in zip(precision[:-1], recall[:-1], thresholds):
            add(tables,"pr_curve",model=model,threshold=t,precision=p,recall=r,
                inspections=int(round(r*y.sum()/p)) if p else int((score>=t).sum()))
        other_rank = frame[(PANEL[1] if model == PANEL[0] else PANEL[0])+"_rank"].to_numpy()
        for k in BUDGETS:
            top = loss["rank"] <= k
            add(tables, "inspection_mix", model=model, budget=k, shared_top=int((top & (other_rank <= k)).sum()),
                **{key+"_fp":int((mask & top & (y==0)).sum()) for key,mask in flags.items()})
    result = pd.concat([frame, features, pd.DataFrame(flags), pd.DataFrame(errors)], axis=1)
    return result, tables


def run():
    source = frozen.inputs()
    OUT.mkdir(parents=True, exist_ok=True)
    tables = defaultdict(list)
    cases = {}
    for name in HASHES:
        result, local = analyze(name, source)
        cases[name] = result.set_index("consumer_id")
        for key, rows in local.items():
            tables[key].extend(dict(cohort=name, **row) for row in rows)
        print(name, local["persistence"][0], flush=True)
    matched = cases["common"]
    year = cases["year"].loc[matched.index]
    for col in ("target_label","phase_7_partition","audit_group","observed"):
        np.testing.assert_array_equal(matched[col], year[col])
    for field in ("shared_fp","shared_fn","unanimous_fp","unanimous_fn","extreme_fp","extreme_fn"):
        matched[field+"_both_windows"] = matched[field] & year[field]
        add(tables, "horizons", error=field, long=int(matched[field].sum()),
            year_on_matched=int(year[field].sum()), both=int(matched[field+"_both_windows"].sum()))
    for name, frame in cases.items():
        frame.to_csv(OUT/(name+"_cases.csv"))
        review = frame[frame.extreme_fp | frame.extreme_fn | frame.high_score_fp | frame.low_score_fn |
                       frame.mixed_component | frame.conflict_365]
        review.to_csv(OUT/(name+"_review.csv"))
    for name, rows in tables.items():
        pd.DataFrame(rows).to_csv(OUT/(name+".csv"),index=False)
    save(OUT/"manifest.json",dict(source=digest(Path(__file__)), frozen=HASHES, stress=STRESS,
         calendar=frozen.INPUT_HASH, prior_predictions=frozen.RESULT_HASH, budgets=list(BUDGETS),
         panel=list(PANEL), bootstrap_seed=SEED, draws=300, tail_fraction=.05,
         outputs={file.name:digest(file) for file in sorted(OUT.glob("*.csv"))}))


if __name__ == "__main__":
    run()
