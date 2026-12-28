"""Retrospective daily-energy features. No IDs, labels or population fit in local()."""
from dataclasses import dataclass
import warnings

import numpy as np
import pandas as pd
from numba import njit


GROUPS = {
    "seasonal": ["month_trough", "annual_shift", "annual_shape"],
    "sustained": ["low_weeks", "low_depth"],
    "change": ["step_down", "step_up", "step_age", "step_persistence", "recovery_rate"],
    "weekly": ["weekday_repeat", "weekend_contrast"],
    "cycles": ["completed_cycles"],
    "robust": ["positive_floor", "jump_to_noise", "jitter_shift"],
    "peers": ["peer_alignment", "peer_shortfall"],
}


def divide(x, y):
    return np.divide(x, y, out=np.full(np.broadcast_shapes(np.shape(x), np.shape(y)), np.nan),
                     where=y > 0)


def supported_mean(x, minimum):
    n = np.isfinite(x).sum(axis=-1)
    return np.where(n >= minimum, np.nansum(x, axis=-1) / np.maximum(n, 1), np.nan)


def correlation(x, y, minimum):
    valid = np.isfinite(x) & np.isfinite(y)

    def center(values):
        masked = np.where(valid, values, np.nan)
        return np.where(valid, masked - supported_mean(masked, 1)[:, None], 0.)

    a, b = center(x), center(y)
    den = np.sqrt((a*a).sum(1)*(b*b).sum(1))
    return np.where((valid.sum(1) >= minimum) & (den > 1e-12), divide((a*b).sum(1), den), np.nan)


def seasonal(raw, dates):
    # Group by actual calendar months, including leap February. Ignore thin months.
    period = dates.to_period("M")
    months = np.column_stack([supported_mean(raw[:, period == p], 20) for p in period.unique()])
    left = np.minimum(months[:, :-2], months[:, 2:])
    trough = divide(np.maximum(0., left-months[:, 1:-1]), left)
    out = {"month_trough": np.nanmax(trough, axis=1)}
    if months.shape[1] >= 24:
        current = months[:, -12:]
        # Walk backward from each month a year ago, including a partial first year.
        previous = np.column_stack([np.nanmean(months[:, j-24::-12], axis=1) for j in range(12)])
        shift = divide(current-previous, np.maximum(current, previous))
        out["annual_shift"] = np.where(np.isfinite(shift).sum(1) >= 6, np.nanmedian(shift, axis=1), np.nan)
        out["annual_shape"] = correlation(current, previous, 6)
    return out


@njit(cache=True)
def episodes(weeks, scale):
    """Separated complete cycles and longest low run. An unsupported week breaks both."""
    out = np.full((len(weeks), 3), np.nan)
    for i in range(len(weeks)):
        s = scale[i]
        if not s > 0:
            continue
        run, consecutive, high = 0, 0, 0
        depth, cycles, longest = 0., 0, 0
        armed, dropped = False, False
        for w in weeks[i]:
            if not np.isfinite(w):
                run, consecutive, high = 0, 0, 0
                armed, dropped = False, False
                continue
            consecutive += 1
            if consecutive == 2 and np.isnan(out[i, 0]):
                out[i, 0] = 0.
            if consecutive >= 6:
                out[i, 2] = cycles
            if w <= .5*s:
                if run == 0:
                    depth = 0.
                run += 1
                depth += 1.-w/s
                if run >= 2:
                    if run > longest:
                        longest = run
                        out[i, 0], out[i, 1] = run, depth/run
                    if armed:
                        dropped = True
            else:
                run = 0
            high = high+1 if w >= .8*s else 0
            if high == 2:
                if dropped:
                    cycles += 1
                    out[i, 2] = cycles
                armed, dropped = True, False
    return out


@njit(cache=True)
def changes(weeks, scale):
    """Compare adjacent four-week blocks. Follow-up never bridges an unsupported week."""
    n, width = weeks.shape
    out = np.full((n, 5), np.nan)
    for i in range(n):
        if not scale[i] > 0:
            continue
        row = weeks[i]
        strongest, fall = 0., 0.
        boundary, down = -1, -1
        midpoint, target = 0., 0.
        rising = False
        for t in range(4, width-3):
            before, after = row[t-4:t].mean(), row[t:t+4].mean()
            if not np.isfinite(before + after):
                continue
            step = (after-before) / max(before, after, .25*scale[i])
            if np.isnan(out[i, 0]):
                out[i, 0], out[i, 1] = 0., 0.
            out[i, 0] = max(out[i, 0], -step)
            out[i, 1] = max(out[i, 1], step)
            if abs(step) > strongest:
                strongest, boundary = abs(step), t
                midpoint, rising = (before+after)/2, step > 0
            if -step > fall:
                fall, down, target = -step, t, after+.8*(before-after)
        if strongest >= .25:
            out[i, 2] = width-boundary
            more = row[boundary+4:boundary+8]
            if len(more) == 4 and np.isfinite(more).all():
                out[i, 3] = (more >= midpoint).mean() if rising else (more <= midpoint).mean()
        if fall >= .25:
            for lag, w in enumerate(row[down+4:down+12]):
                if not np.isfinite(w):
                    break
                if w >= target:
                    out[i, 4] = 1./(lag+1)
                    break
                if lag == 7:
                    out[i, 4] = 0.
    return out


def jitter(rows):
    a, b = rows[:, :-1], rows[:, 1:]
    return np.nanmedian(divide(np.abs(a-b), a+b), axis=1)


def block(raw, dates):
    width = raw.shape[1] // 7
    daily = raw[:, -7*width:].reshape(len(raw), width, 7)
    weeks = supported_mean(daily, 5)
    scale = np.nanpercentile(weeks, 75, axis=1)
    fields = seasonal(raw, dates)
    run, depth, cycles = episodes(weeks, scale).T
    fields.update(low_weeks=run, low_depth=depth, completed_cycles=cycles)
    fields.update(zip(GROUPS["change"], changes(weeks, scale).T, strict=True))

    a, b, c = raw[:, 7:], raw[:, 6:-1], raw[:, :-7]
    ok = np.isfinite(a) & np.isfinite(b) & np.isfinite(c)
    lag1 = np.nanmedian(np.where(ok, np.abs(a-b), np.nan), axis=1)
    lag7 = np.nanmedian(np.where(ok, np.abs(a-c), np.nan), axis=1)
    fields["weekday_repeat"] = np.where(ok.sum(1) >= 28, divide(lag1, lag1+lag7), np.nan)
    weekend = dates.dayofweek.to_numpy()[-7:] >= 5
    sat, work = supported_mean(daily[:, :, weekend], 2), supported_mean(daily[:, :, ~weekend], 4)
    fields["weekend_contrast"] = np.nanmedian(divide(sat-work, sat+work), axis=1)

    positive = np.where(raw > 0, raw, np.nan)
    p10, p50 = np.nanpercentile(positive, [10, 50], axis=1)
    fields["positive_floor"] = np.where(np.isfinite(positive).sum(1) >= 28, divide(p10, p50), np.nan)
    delta = np.abs(np.diff(raw, axis=1))
    noise, jump = np.nanpercentile(delta, [50, 99], axis=1)
    fields["jump_to_noise"] = np.where(np.isfinite(delta).sum(1) >= 100,
                                         divide(jump, jump+noise+.1*scale), np.nan)
    early, late = weeks[:, :width//3], weeks[:, -(width//3):]
    supported = (np.isfinite(early).sum(1) >= 8) & (np.isfinite(late).sum(1) >= 8)
    k = raw.shape[1]//3
    fields["jitter_shift"] = np.where(supported, jitter(raw[:, -k:])-jitter(raw[:, :k]), np.nan)
    return pd.DataFrame(fields), weeks


def local(raw, dates):
    """Bound peak memory. Empty slices deliberately produce native LightGBM missing values."""
    if (raw.ndim != 2 or raw.shape[1] != len(dates) or len(dates) not in (365, 1035)
            or not dates.equals(pd.date_range(end=dates[-1], periods=len(dates)))
            or np.isinf(raw).any() or (raw < 0).any()):
        raise ValueError("Expected the nonnegative daily SGCC calendar with NaN gaps")
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", "All-NaN slice encountered", RuntimeWarning)
        warnings.filterwarnings("ignore", "Mean of empty slice", RuntimeWarning)
        chunks = [block(raw[i:i+512], dates) for i in range(0, len(raw), 512)]
    return pd.concat([x for x, _ in chunks], ignore_index=True), np.vstack([w for _, w in chunks])


@dataclass
class Peers:
    """Training load deciles split at their median CV. Only clean training curves enter the bank."""
    edges: np.ndarray
    boundaries: np.ndarray
    totals: np.ndarray
    counts: np.ndarray

    def membership(self, profiles):
        bands = np.searchsorted(self.edges, profiles.mean_consumption.to_numpy())
        return bands*2 + (profiles.cv_consumption.to_numpy() > self.boundaries[bands])

    @staticmethod
    def relative(profiles, weeks):
        load = profiles.mean_consumption.to_numpy()[:, None]
        return np.where(load > 0, divide(weeks, weeks+load), np.nan)

    @classmethod
    def fit(cls, profiles, weeks):
        edges = profiles.mean_consumption.quantile(np.arange(1, 10)/10).to_numpy()
        bands = np.searchsorted(edges, profiles.mean_consumption.to_numpy())
        median = profiles.cv_consumption.groupby(bands).median().reindex(range(10)).to_numpy()
        bank = cls(edges, median, np.zeros((20, weeks.shape[1])), np.zeros((20, weeks.shape[1]), int))
        bins = bank.membership(profiles)
        values = bank.relative(profiles, weeks)
        np.add.at(bank.totals, bins, np.nan_to_num(values))
        np.add.at(bank.counts, bins, np.isfinite(values))
        return bank

    def transform(self, profiles, weeks, training_groups=None):
        bins = self.membership(profiles)
        total, count = self.totals[bins], self.counts[bins]
        values = self.relative(profiles, weeks)
        # Subtract every member of the focal training component in the same stratum.
        if training_groups is not None:
            _, index = np.unique(np.column_stack([training_groups, bins]), axis=0, return_inverse=True)
            for data, dest in ((np.nan_to_num(values), total), (np.isfinite(values), count)):
                own = np.zeros_like(dest)
                np.add.at(own, index, data)
                dest -= own[index]
        expected = np.where(count >= 30, divide(total, count), np.nan)
        residual = np.lib.stride_tricks.sliding_window_view(expected-values, 4, axis=1).mean(-1)
        worst = np.where(np.isfinite(residual), residual, -np.inf).max(1)
        return pd.DataFrame(dict(peer_alignment=correlation(values, expected, 12),
                                 peer_shortfall=np.where(np.isfinite(worst), worst, np.nan)))
