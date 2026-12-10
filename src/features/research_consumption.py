"""Fixed-calendar research descriptors for daily consumption histories."""

import numpy as np

from src.features.consumer_profiles import compute_max_streak_1d


SCHEMA = "consumption-dynamics-v1"
GROUPS = {
    "drop_and_recovery": ("sustained_drop_days", "recovery_fraction", "largest_level_step"),
    "local_dynamics": ("median_rolling_cv", "direction_transition_entropy"),
    "periodicity": ("weekday_variance_fraction", "lag1_autocorrelation"),
}
NAMES = tuple(name for fields in GROUPS.values() for name in fields)


def rolling_sum(values, width):
    cumulative = np.r_[0., values.cumsum(dtype=float)]
    return cumulative[width:] - cumulative[:-width]


def drop_and_recovery(x, observed):
    usable = observed & (x >= 0)
    reference_values = x[:56][usable[:56]]
    if len(reference_values) < 28:
        return np.nan, np.nan
    reference = np.median(reference_values)
    if reference <= 0:
        return np.nan, np.nan
    low = usable & (x < .5 * reference)
    low[:56] = False
    streak = compute_max_streak_1d(low)
    boundaries = np.flatnonzero(np.diff(np.r_[False, low, False]))
    results = []
    for begin, end in boundaries.reshape(-1, 2):
        if end - begin < 7 or end + 14 > len(x) or usable[end:end + 14].sum() < 10:
            continue
        restored = usable[end:end + 14] & (x[end:end + 14] >= .8 * reference)
        results.append(compute_max_streak_1d(restored) >= 3)
    return float(streak), float(np.mean(results)) if results else np.nan


def local_variability(x, observed):
    width = 28
    counts = rolling_sum(observed, width)
    totals = rolling_sum(x, width)
    abs_totals = rolling_sum(np.abs(x), width)
    squares = rolling_sum(x * x, width)
    valid = counts >= 21
    if not valid.any():
        return np.nan
    mean = totals[valid] / counts[valid]
    means_abs = abs_totals[valid] / counts[valid]
    std = np.sqrt(np.maximum(0., squares[valid] / counts[valid] - mean ** 2))
    ratios = np.divide(std, means_abs, out=np.zeros_like(std), where=means_abs > 0)
    return float(np.median(ratios))


def largest_step(x, observed):
    width = 14
    counts = rolling_sum(observed, width)
    totals = rolling_sum(x, width)
    valid = (counts[:-width] >= 10) & (counts[width:] >= 10)
    if not valid.any():
        return np.nan
    before = totals[:-width][valid] / counts[:-width][valid]
    after = totals[width:][valid] / counts[width:][valid]
    denom = np.abs(before) + np.abs(after)
    change = np.divide(np.abs(after - before), denom, out=np.zeros_like(denom), where=denom > 0)
    return float(np.max(change))


def transition_entropy(x, observed):
    consecutive = observed[:-2] & observed[1:-1] & observed[2:]
    if consecutive.sum() < 30:
        return np.nan
    directions = np.sign(np.diff(x)).astype(int) + 1
    joints = np.bincount((3 * directions[:-1] + directions[1:])[consecutive], minlength=9).reshape(3, 3)
    rows, cols = np.nonzero(joints)
    counts = joints[rows, cols]
    return float(-np.sum(counts * np.log(counts / joints.sum(axis=1)[rows])) / (counts.sum() * np.log(3)))


def periodicity(x, observed, weekdays):
    counts = np.bincount(weekdays[observed], minlength=7)
    weekday_fraction = np.nan
    if np.all(counts >= 4):
        means = np.bincount(weekdays[observed], weights=x[observed], minlength=7) / counts
        mean = x[observed].mean()
        total = np.sum((x[observed] - mean) ** 2)
        weekday_fraction = float(np.clip(np.sum(counts * (means - mean) ** 2) / total, 0, 1)) if total > 0 else 0.
    pairs = observed[:-1] & observed[1:]
    if pairs.sum() < 30:
        return weekday_fraction, np.nan
    left, right = x[:-1][pairs], x[1:][pairs]
    left -= left.mean()
    right -= right.mean()
    scale = np.linalg.norm(left) * np.linalg.norm(right)
    return weekday_fraction, float(np.clip(np.dot(left, right) / scale, -1, 1)) if scale > 0 else np.nan


def describe(readings, weekdays):
    observed = np.isfinite(readings)
    x = np.where(observed, readings, 0.)
    # Scaling within one history keeps formulas dimensionless and cumulative sums stable.
    scale = np.max(np.abs(x))
    if scale > 0:
        x = x / scale
    drop, recovery = drop_and_recovery(x, observed)
    weekly, lag = periodicity(x, observed, weekdays)
    return (drop, recovery, largest_step(x, observed), local_variability(x, observed),
            transition_entropy(x, observed), weekly, lag)
