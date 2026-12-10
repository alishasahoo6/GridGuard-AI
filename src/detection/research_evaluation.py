"""Inspection-budget metrics and paired history-cluster bootstrap."""

import numpy as np
from sklearn.metrics import auc, average_precision_score, precision_recall_curve, roc_auc_score


def metric_values(labels, scores, threshold, budgets, order, weights):
    selected = scores >= threshold
    tp = int(weights[selected & (labels == 1)].sum())
    fp = int(weights[selected & (labels == 0)].sum())
    positives = int(weights[labels == 1].sum())
    negatives = int(weights.sum()) - positives
    fn, tn = positives - tp, negatives - fp
    precision, recall, _ = precision_recall_curve(labels, scores, sample_weight=weights)
    values = {
        "roc_auc": roc_auc_score(labels, scores, sample_weight=weights),
        "average_precision": average_precision_score(labels, scores, sample_weight=weights),
        "trapezoidal_pr_auc": auc(recall, precision),
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / positives,
        "f1": 2 * tp / (2 * tp + fp + fn),
        "false_positive_rate": fp / negatives,
        "true_positives": tp, "false_positives": fp, "true_negatives": tn, "false_negatives": fn,
    }
    ordered_weights = weights[order]
    preceding = ordered_weights.cumsum() - ordered_weights
    for budget in budgets:
        k = min(budget, positives + negatives)
        picked = np.minimum(ordered_weights, np.maximum(0, k - preceding))
        hits = int(picked[labels[order] == 1].sum())
        values[f"precision_at_{budget}"] = hits / k
        values[f"recall_at_{budget}"] = hits / positives
    return values


def compare_models(frame, thresholds, budgets, replicates, seed):
    """Resample history groups with replacement, pairing both models on each draw."""
    frame = frame.sort_values("consumer_id")
    labels = frame.target_label.to_numpy(dtype=int)
    groups, inverse = np.unique(frame.history_group, return_inverse=True)
    scores = {model: frame[model].to_numpy() for model in thresholds}
    # Stable ordering makes score ties deterministic by consumer ID.
    orders = {model: np.argsort(-score, kind="stable") for model, score in scores.items()}

    def evaluate(weights):
        return {
            model: metric_values(labels, score, thresholds[model], budgets, orders[model], weights)
            for model, score in scores.items()
        }

    observed = evaluate(np.ones(len(frame), dtype=int))
    rng = np.random.default_rng(seed)
    draws = {model: [] for model in scores}
    skipped = 0
    for _ in range(replicates):
        sampled = rng.integers(len(groups), size=len(groups))
        weights = np.bincount(sampled, minlength=len(groups))[inverse]
        if np.unique(labels[weights > 0]).size < 2:
            skipped += 1
            continue
        for model, metrics in evaluate(weights).items():
            draws[model].append(list(metrics.values()))
    if skipped == replicates:
        raise ValueError("No bootstrap replicate contains both labels")
    metrics = list(observed["statistical"])

    def intervals(samples):
        bounds = np.percentile(samples, [2.5, 97.5], axis=0).T.tolist()
        return dict(zip(metrics, bounds))

    return {
        "consumers": len(frame), "history_groups": len(groups),
        "positive_labels": int(labels.sum()), "replicates": replicates, "skipped": skipped,
        "point_estimates": observed,
        "ci95": {model: intervals(samples) for model, samples in draws.items()},
        "isolation_forest_minus_statistical_ci95": intervals(
            np.asarray(draws["isolation_forest"]) - np.asarray(draws["statistical"])
        ),
    }
