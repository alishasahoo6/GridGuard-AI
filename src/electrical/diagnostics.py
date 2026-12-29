"""Offline event screens on one meter's three-minute CEEW assessments at a time."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from typing import Iterable, Iterator

import numpy as np

from .energy import Source
from .limits import CEEW_SCREEN, EngineeringLimits
from .telemetry import Assessment


SLOT = timedelta(minutes=3)
CONFLICT = "energy_with_zero_reported_current"
SUPPLY = "inconsistent_supply_channels"
INTERRUPTION = "candidate_interruption"
RECOVERY = "candidate_recovery"
GAP = "missing_telemetry"
CHANNEL = "invalid_or_missing_channel"

# Each event carries a review hypothesis and an independent follow-up, never a diagnosis.
GUIDANCE = {
    "undervoltage": ("Low supply, voltage drop under load or a sensing error.",
                     "Check a calibrated voltage trace and synchronized upstream and load records."),
    "overvoltage": ("High supply setting, light loading or a scale error.",
                    "Check transducer scaling and compare feeder voltage and tap records."),
    INTERRUPTION: ("Loss of supply or a meter reporting all channels as zero.",
                   "Compare meter power-down logs, feeder switching records and independent voltage traces."),
    RECOVERY: ("Voltage and frequency reporting resumed after an all-zero interval.",
               "Check power-up logs and subsequent stable readings before interpreting restoration."),
    "low_frequency": ("Low reported frequency, weak signal or estimator error.",
                      "Check voltage quality, timestamps and an independent frequency recorder."),
    "high_frequency": ("High reported frequency, waveform distortion or estimator error.",
                       "Compare a synchronized frequency recorder and meter diagnostics."),
    "abnormal_current": ("Unusual load, a switching transient or a sensor scale change.",
                         "Compare load schedules, current scaling and an independent measurement."),
    "overcurrent": ("Reported current exceeds the supplied compatible rating screen.",
                    "Verify rating basis, duration, protection records and independently measured current."),
    GAP: ("Possible collection gap, communications failure or loss of meter power.",
          "Check packet history and recorder uptime. Obtain independent supply evidence."),
    CHANNEL: ("Incomplete row, bad value or unexpected channel encoding.",
              "Inspect the original channel values, validity codes and meter configuration."),
    SUPPLY: ("Supply channels disagree, possibly due to different windows or sensor errors.",
             "Compare channel time bases, wiring and meter status flags."),
    CONFLICT: ("Register timing, quantization, current suppression or a reporting inconsistency.",
               "Check raw pulses, current increments, scaling and synchronized register windows."),
}


@dataclass(frozen=True)
class Policy:
    limits: EngineeringLimits = CEEW_SCREEN
    current_iqr: float = 3.0
    min_current_samples: int = 100
    repeat_hours: int = 24
    repeat_starts: int = 3
    elevated_minutes: int = 15
    high_minutes: int = 60

    def __post_init__(self):
        if not isinstance(self.limits, EngineeringLimits):
            raise ValueError("Expected sourced engineering limits")
        if (type(self.current_iqr) not in (int, float) or not isfinite(self.current_iqr)
                or self.current_iqr <= 0):
            raise ValueError("Provide a finite positive IQR multiplier")
        for x in (self.min_current_samples, self.repeat_hours, self.repeat_starts,
                  self.elevated_minutes, self.high_minutes):
            if type(x) is not int or x <= 0:
                raise ValueError("Counts and times must be positive integers")
        if (self.repeat_starts < 2 or self.min_current_samples < 2
                or self.high_minutes <= self.elevated_minutes):
            raise ValueError("Invalid recurrence, sample or severity limits")


@dataclass(frozen=True)
class MeanCurrentRating:
    """Use only a verified same-point rating explicitly applicable to three-minute mean A."""
    source: Source
    point: str
    amperes: float
    reference: str

    def __post_init__(self):
        if (type(self.amperes) not in (float, int) or not isfinite(self.amperes)
                or self.amperes <= 0 or not isinstance(self.reference, str)
                or not self.reference.strip()):
            raise ValueError("Provide positive rated A and evidence of a compatible rating")


def runs(mask: np.ndarray) -> np.ndarray:
    """Maximal true runs as [start index, exclusive end index) on a regular grid."""
    return np.flatnonzero(np.diff(mask, prepend=False, append=False)).reshape(-1, 2)


@dataclass
class MeterTrace:
    source: Source
    point: str
    start: datetime
    observed: np.ndarray
    energy: np.ndarray
    voltage: np.ndarray
    current: np.ndarray
    frequency: np.ndarray
    flags: dict[str, np.ndarray]

    @classmethod
    def from_samples(cls, samples: Iterable[Assessment], *, simulated: bool = False) -> "MeterTrace":
        """Validate identity and time before expanding only internal gaps. No imputation."""
        allowed = (Source.METER_DEMO,) if simulated else (Source.CEEW_BAREILLY, Source.CEEW_MATHURA)
        first = None
        positions, values = [], []
        marked = {kind: [] for kind in (CONFLICT, SUPPLY, INTERRUPTION)}
        problems = {}
        for sample in samples:
            p = sample.power
            if first is None:
                first = p
            if (p.source not in allowed
                    or p.source is not first.source or p.point != first.point
                    or "interval_energy_unverified" in sample.flags):
                raise ValueError("Require verified samples from one compatible source and meter")
            t = p.start
            if t.tzinfo is not None or t.minute % 3 or t.second or t.microsecond or p.end - t != SLOT:
                raise ValueError("Expected three-minute CEEW slots")
            pos = (t - first.start) // SLOT
            if positions and pos <= positions[-1]:
                raise ValueError("Duplicate or out-of-order meter slot")
            positions.append(pos)
            values.append((sample.energy_kwh, sample.mean_voltage_v,
                           sample.mean_current_a, sample.frequency_hz))
            for flag in sample.flags:
                if flag in marked:
                    marked[flag].append(pos)
                elif flag.startswith(("missing_", "invalid_", "negative_")):
                    problems.setdefault(flag, []).append(pos)
        if first is None:
            raise ValueError("No readings")
        n = positions[-1] + 1
        observed = np.zeros(n, dtype=bool)
        observed[positions] = True
        channels = np.full((4, n), np.nan)
        channels[:, observed] = np.asarray(values, dtype=float).T
        flags = {}
        for name, locations in {**marked, **problems}.items():
            flags[name] = np.zeros(n, dtype=bool)
            flags[name][locations] = True
        flags[CHANNEL] = observed & ~np.isfinite(channels).all(axis=0)
        return cls(first.source, first.point, first.start, observed, *channels, flags)

    def stamp(self, offset: int) -> str:
        return (self.start + SLOT * int(offset)).isoformat()

    def quality_masks(self):
        return {k: v for k, v in self.flags.items() if k != INTERRUPTION}

    def current_profile(self, policy: Policy) -> dict:
        usable = (self.current > 0) & (self.voltage > 0) & (self.frequency > 0) & ~self.flags[CHANNEL]
        amps = self.current[usable]
        profile = dict(samples=int(amps.size), q1_a=None, q3_a=None, upper_a=None)
        if len(amps) >= policy.min_current_samples:
            q1, q3 = np.percentile(amps, [25, 75])
            profile.update(q1_a=float(q1), q3_a=float(q3))
            if q3 > q1:
                # The CSV reports hundredths of an ampere. Remove arithmetic noise so a
                # reading exactly at a decimal fence (e.g. 4.32 A) stays inside it.
                profile["upper_a"] = round(float(q3 + policy.current_iqr * (q3 - q1)), 12)
        return profile

    def screens(self, policy: Policy, rating: MeanCurrentRating | None = None):
        """Return masks and cutoffs. No rating means no overcurrent evaluation."""
        v, f, a = self.voltage, self.frequency, self.current
        vb, fb = policy.limits.voltage_v, policy.limits.frequency_hz
        zero = self.flags[INTERRUPTION]
        live = (v > 0) & (f > 0)
        masks = {
            "undervoltage": (v > 0) & (v < vb.low),
            "overvoltage": v > vb.high,
            "low_frequency": (f > 0) & (f < fb.low),
            "high_frequency": f > fb.high,
            INTERRUPTION: zero,
            RECOVERY: live & np.r_[False, zero[:-1]],
            GAP: ~self.observed,
            **{kind: self.flags[kind] for kind in (CHANNEL, SUPPLY, CONFLICT)},
        }
        cutoffs = {"undervoltage": vb.low, "overvoltage": vb.high,
                   "low_frequency": fb.low, "high_frequency": fb.high}
        profile = self.current_profile(policy)
        upper = profile["upper_a"]
        if upper is not None:
            masks["abnormal_current"] = live & ~self.flags[CHANNEL] & (a > upper)
            cutoffs["abnormal_current"] = upper
        if rating is not None:
            if rating.source is not self.source or rating.point != self.point:
                raise ValueError("Rating belongs to a different source or meter")
            cutoffs["overcurrent"] = round(rating.amperes * policy.limits.loading_pct / 100, 12)
            masks["overcurrent"] = a > cutoffs["overcurrent"]
        return masks, cutoffs, profile

    def events(self, policy: Policy = Policy(), rating: MeanCurrentRating | None = None) -> Iterator[dict]:
        """Yield maximal runs by kind. Severity ranks review urgency, never fault probability."""
        masks, cutoffs, _ = self.screens(policy, rating)
        problems = self.quality_masks()
        for kind, mask in masks.items():
            spans = runs(mask)
            starts = spans[:, 0]
            counts = np.arange(1, len(starts) + 1) - np.searchsorted(
                starts, starts - 20 * policy.repeat_hours, side="right")
            for (lo, hi), count in zip(spans.tolist(), counts.tolist()):
                minutes = 3 * (hi - lo)
                repeated = kind != RECOVERY and count >= policy.repeat_starts
                if kind == RECOVERY:
                    severity = "info"
                elif minutes >= policy.high_minutes:
                    severity = "high"
                elif repeated or minutes >= policy.elevated_minutes or kind == "overcurrent":
                    severity = "elevated"
                else:
                    severity = "review"
                quality = {k: int(n) for k, values in problems.items()
                           if (n := np.count_nonzero(values[lo:hi]))}
                if kind == GAP:
                    quality[GAP] = hi - lo
                evidence = dict(observed_slots=0 if kind == GAP else hi - lo,
                                quality_counts=quality, cutoff=cutoffs.get(kind))
                for name, channel in (("voltage_v", self.voltage), ("current_a", self.current),
                                      ("frequency_hz", self.frequency), ("energy_kwh", self.energy)):
                    values = channel[lo:hi]
                    valid = values[np.isfinite(values)]
                    if not valid.size:
                        evidence[name] = None
                    elif name == "energy_kwh":
                        evidence[name] = dict(slots=int(valid.size), observed_sum=round(float(valid.sum()), 10))
                    else:
                        evidence[name] = dict(slots=int(valid.size), min=float(valid.min()), max=float(valid.max()))
                if kind == INTERRUPTION:
                    evidence["next_slot"] = ("record_end" if hi == len(mask) else
                                             "gap" if not self.observed[hi] else
                                             RECOVERY if masks[RECOVERY][hi] else "unresolved")
                if kind == "overcurrent":
                    evidence.update(rated_a=rating.amperes, rating_reference=rating.reference)
                reason, check = GUIDANCE[kind]
                yield dict(source=self.source.value, meter=self.point, kind=kind,
                           start=self.stamp(lo), end_exclusive=self.stamp(hi), minutes=minutes,
                           severity=severity, repeated=repeated, starts_in_window=count,
                           evidence=evidence, possible_explanation=reason, engineering_check=check)
