"""Paired clock-shift tests and empirical reporting increments for the CEEW pilot."""
from collections import Counter
from math import gcd

import numpy as np

from .diagnostics import CONFLICT, INTERRUPTION, MeterTrace, runs


def _increment(values: np.ndarray) -> int:
    """GCD in millionths, rejecting unsupported precision instead of inventing a step."""
    scaled = values[np.isfinite(values)] * 1_000_000
    if not np.allclose(scaled, np.rint(scaled), rtol=0, atol=1e-6):
        raise ValueError("Reporting precision exceeds the pilot analysis grid")
    return int(np.gcd.reduce(np.rint(scaled).astype(np.int64), initial=0))


def _energy_stats(energy):
    if not len(energy):
        return None
    return dict(min=float(min(energy)), median=float(np.median(energy)),
                p95=float(np.percentile(energy, 95)), max=float(max(energy)),
                total=round(float(np.sum(energy)), 6))


def alignment(trace: MeterTrace) -> dict:
    """Count zero I[t+lag] for identical positive-E[t] centers at all five lags."""
    e, i = trace.energy, trace.current
    match = trace.flags[CONFLICT]
    complete = trace.observed & np.isfinite(i) & np.isfinite(e)
    centers = np.zeros(len(e), dtype=bool)
    if len(e) >= 5:
        centers[2:-2] = np.lib.stride_tricks.sliding_window_view(complete, 5).all(axis=1)
    indices = np.flatnonzero(centers & (e > 0))
    cases = np.flatnonzero(centers & match)
    previous, following = i[cases - 1], i[cases + 1]
    zero = trace.flags[INTERRUPTION]
    return dict(
        eligible_positive_energy=len(indices),
        **{f"zero_a_lag_{lag * 3}_min": int(np.count_nonzero(i[indices + lag] == 0))
           for lag in range(-2, 3)},
        eligible_conflicts=len(cases),
        positive_a_on_both_sides=int(np.sum((previous > 0) & (following > 0))),
        zero_a_on_both_sides=int(np.sum((previous == 0) & (following == 0))),
        adjacent_to_all_zero=int(np.sum(zero[cases - 1] | zero[cases + 1])),
        zero_a_all_five=int(np.all([i[cases + lag] == 0 for lag in range(-2, 3)], axis=0).sum()),
    )


class Investigation:
    """One district. Input meter IDs are never copied into the output."""
    def __init__(self):
        self.rows = []
        self.steps = Counter()
        self.energies = []

    def add(self, trace: MeterTrace, alias: str):
        e, v, i, f = trace.energy, trace.voltage, trace.current, trace.frequency
        increments = {}
        for label, channel in (("kwh", e), ("a", i), ("v", v), ("hz", f)):
            step = _increment(channel)
            self.steps[label] = gcd(self.steps[label], step)
            increments[label] = step / 1_000_000 if step else None
        conflict = trace.flags[CONFLICT]
        loc = np.flatnonzero(conflict)
        energy = e[loc]
        self.energies.append(energy)
        spans = runs(conflict)
        longest = max((hi - lo for lo, hi in spans.tolist()), default=0)
        live = (v > 0) & (f > 0)
        positive = i[i > 0]
        # Within-meter counterexamples to a deterministic cutoff in reported kWh.
        comparable = np.unique(e[live & (i > 0) & (e > 0)])
        shared = np.isin(e[live & conflict], comparable)
        self.rows.append(dict(
            meter=alias, first=trace.stamp(loc[0]) if len(loc) else None,
            last=trace.stamp(loc[-1]) if len(loc) else None,
            longest_minutes=3 * longest, energy_kwh=_energy_stats(energy),
            reporting_step=increments, min_positive_a=float(positive.min()) if positive.size else None,
            alignment=alignment(trace),
            counts=dict(
                conflicts=len(loc), runs=len(spans), observed=int(trace.observed.sum()),
                positive_energy=int(np.sum(e > 0)), positive_current=int(np.sum(i > 0)),
                zero_current=int(np.sum(i == 0)), at_001_kwh=int(np.sum(energy == 0.001)),
                zero_v=int(np.sum(v[loc] == 0)), zero_hz=int(np.sum(f[loc] == 0)),
                positive_v_and_hz=int(np.sum((v[loc] > 0) & (f[loc] > 0))),
                live_same_kwh_also_positive_a=int(shared.sum()),
            ),
        ))

    def result(self):
        ranked = sorted(self.rows, key=lambda r: -r["counts"]["conflicts"])

        def totals(rows, key):
            return {name: sum(row[key][name] for row in rows) for name in ranked[0][key]}

        return dict(
            counts=totals(ranked, "counts"), alignment=totals(ranked, "alignment"),
            affected_meters=sum(r["counts"]["conflicts"] > 0 for r in ranked),
            top_two_conflicts=totals(ranked[:2], "counts")["conflicts"],
            others_alignment=totals(ranked[2:], "alignment"),
            energy_kwh=_energy_stats(np.concatenate(self.energies)),
            reporting_step={name: step / 1_000_000 if step else None for name, step in self.steps.items()},
            meters=ranked,
        )
