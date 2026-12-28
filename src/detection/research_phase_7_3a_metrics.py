"""Paired evaluation of locked OOF scores, including ties and component resampling."""
import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from src.detection.research_phase_7_2a import BUDGETS, matched_recall
from src.detection.research_phase_7_2b_evaluation import counts, top_mask

TARGETS = (.2, .35, .5)
FIELDS = ("ap", "roc", "p50", "p100", "p500", "f1", "precision", "recall", "fp20", "fp35", "fp50")
DRAWS = 500
SEED = 7309


def measure(y, scores, decisions):
    stats = counts(y, decisions)
    stats.update(ap=float(average_precision_score(y, scores)), roc=float(roc_auc_score(y, scores)),
                 n=len(y), positives=int(y.sum()))
    for k in BUDGETS:
        stats[f"p{k}"] = y[top_mask(scores, k)].mean()
    prefixes = matched_recall(y, scores, TARGETS)
    for recall in TARGETS:
        stats[f"fp{int(100*recall)}"] = prefixes[str(recall)]["fp"]
    return stats


def recoveries(y, missed, scores, flags, base_scores, base_flags):
    """Compare the cost of recovering prior errors at frozen decisions and equal budgets."""
    targets = matched_recall(y, scores, TARGETS)
    reference = matched_recall(y, base_scores, TARGETS)
    cuts = {"nested": (flags, base_flags)}
    for k in (*BUDGETS, int(base_flags.sum())):
        cuts[f"top_{k}"] = top_mask(scores, k), top_mask(base_scores, k)
    for p in TARGETS:
        cuts[f"recall_{int(100*p)}"] = (top_mask(scores, targets[str(p)]["inspections"]),
                                        top_mask(base_scores, reference[str(p)]["inspections"]))
    for mode, (chosen, base) in cuts.items():
        yield dict(policy=mode, prior_misses=int(missed.sum()), recovered=int(missed[chosen].sum()),
                   recovered_by_base=int(missed[base].sum()),
                   recovered_beyond_base=int(missed[chosen & ~base].sum()),
                   gained_tp=int(y[chosen & ~base].sum()), lost_tp=int(y[base & ~chosen].sum()),
                   inspections=int(chosen.sum()), shared=int((chosen & base).sum()),
                   **counts(y, chosen))


class Ranked:
    """Keep one stable order per arm. AP and ROC aggregate tied scores at group ends."""
    def __init__(self, y, scores, flags):
        self.order = np.argsort(-scores, kind="stable")
        self.y = y[self.order]
        sorted_scores = scores[self.order]
        self.ends = np.flatnonzero(np.r_[sorted_scores[1:] != sorted_scores[:-1], True])
        self.flags = flags[self.order]

    def draw(self, weights):
        w = weights[self.order]
        p = self.y*w
        tp = p.cumsum()
        total = w.cumsum()
        positives = tp[-1]
        negatives = total[-1] - positives
        hits, seen = tp[self.ends], total[self.ends]
        pos = np.diff(hits, prepend=0)
        neg = np.diff(seen-hits, prepend=0)
        ap = np.sum(pos * (hits / np.maximum(1, seen))) / positives
        roc = np.sum(pos * (negatives - (seen-hits) + neg*.5)) / (positives * negatives)
        budgets = np.minimum(BUDGETS, total[-1])
        ix = np.searchsorted(total, budgets)
        precision_k = (tp[ix] - self.y[ix]*(total[ix]-budgets))/budgets
        goals = np.ceil(np.array(TARGETS) * positives - 1e-10).astype(int)
        j = np.searchsorted(tp, goals)
        fp = total[j] - tp[j]
        t = p[self.flags].sum()
        chosen = w[self.flags].sum()
        return (ap, roc, *precision_k, 2*t/(positives+chosen), t/max(1, chosen), t/positives, *fp)


def contrasts(name, arms):
    base = "365_fixed_72a"
    if name.startswith("gap"):
        days, arm = name.split("_", 1)
        return [days + "_fixed_72a", "365_" + arm]
    width, arm = name.split("_", 1)
    keys = [base]
    if width != "365":
        keys += ["365_" + arm]
    if width == "1035":
        keys += ["730_" + arm, "pad_" + arm]
    controls = {
        "combined": ("values", "mask", "shape_mask", "shuffle731", "shuffle732", "shuffle733"),
        "combined_stats": ("combined", "stats", "mask_stats", "shape_mask_stats",
                           "shuffle731_stats", "shuffle732_stats", "shuffle733_stats"),
        "values": ("shape",), "tree": ("combined_stats", "tree_mask", "tree_shuffle731"),
    }
    keys.extend(width + "_" + a for a in controls.get(arm, ()))
    return [k for k in dict.fromkeys(keys) if k in arms and k != name]


def uncertainty(y, groups, arms, points, draws=DRAWS):
    """Each contrast uses identical resampled history components. Scores and decisions stay fixed."""
    _, inverse = np.unique(groups, return_inverse=True)
    n = int(inverse.max())+1
    evaluated = {a: Ranked(y, s, flag) for a, (s, flag) in arms.items()}
    samples = {a: np.empty((draws, len(FIELDS))) for a in arms}
    rng = np.random.default_rng(SEED)
    for a, ranked in evaluated.items():
        point = [points[a][f] for f in FIELDS]
        np.testing.assert_allclose(ranked.draw(np.ones(len(y), dtype=int)), point, rtol=0, atol=1e-12)
    for i in range(draws):
        weights = np.bincount(rng.integers(n, size=n), minlength=n)[inverse]
        for a, ranked in evaluated.items():
            samples[a][i] = ranked.draw(weights)
    for a, values in samples.items():
        for other in ["", *contrasts(a, arms)]:
            if other == a:
                continue
            bounds = np.percentile(values - (samples[other] if other else 0), [2.5, 97.5], axis=0)
            for j, field in enumerate(FIELDS):
                yield dict(model=a, reference=other, metric=field, draws=draws,
                           estimate=points[a][field] - (points[other][field] if other else 0),
                           lo=bounds[0,j], hi=bounds[1,j])
