"""Integrate interval means without bridging gaps. Balance only mapped, aligned meters."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from math import fsum
from typing import Iterable, Optional

from .physics import Value, _number, _optional, active_energy_kwh


class Source(str, Enum):
    """Sources with explicit energy units. The two unit-unknown daily files are excluded."""

    CEEW_BAREILLY = "ceew_bareilly_2019"
    CEEW_MATHURA = "ceew_mathura_2021"
    VIRTUAL_IOT = "simulated_daily_iot"
    METER_DEMO = "simulated_interval_meter"
    TRANSFORMER_DEMO = "simulated_transformer"
    METERED_NETWORK = "verified_metered_network"

    @property
    def simulated(self) -> bool:
        return self in (Source.VIRTUAL_IOT, Source.METER_DEMO, Source.TRANSFORMER_DEMO)


def _time(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value != value:
        raise ValueError("Expected a valid datetime")
    return value.astimezone(timezone.utc) if value.utcoffset() is not None else value


def _bounds(start: datetime, end: datetime) -> tuple[datetime, datetime]:
    start, end = _time(start), _time(end)
    if (start.tzinfo is None) != (end.tzinfo is None) or start >= end:
        raise ValueError("Require a positive interval and consistent timezone awareness")
    return start, end


def _point(source: Source, point: str) -> None:
    if not isinstance(source, Source) or not isinstance(point, str) or not point.strip():
        raise ValueError("An explicit source and measurement point are required")


@dataclass(frozen=True)
class PowerInterval:
    """A single measurement point's mean kW over the half-open interval [start, end)."""

    source: Source
    point: str
    start: datetime
    end: datetime
    active_kw: Value

    def __post_init__(self):
        _point(self.source, self.point)
        _bounds(self.start, self.end)
        _optional("active_kw", self.active_kw)


@dataclass(frozen=True)
class EnergyWindow:
    """Observed energy over covered seconds only. Explicit coverage prevents partial totals."""

    source: Source
    point: str
    start: datetime
    end: datetime
    observed_kwh: Value
    covered_s: float

    def __post_init__(self):
        _point(self.source, self.point)
        _bounds(self.start, self.end)
        _optional("observed_kwh", self.observed_kwh)
        seconds = _number("covered_s", self.covered_s, minimum=0)
        if seconds > self.duration_s or (seconds == 0) != (self.observed_kwh is None):
            raise ValueError("Coverage is inconsistent with the window or energy observation")

    @property
    def duration_s(self) -> float:
        return (_time(self.end) - _time(self.start)).total_seconds()

    @property
    def coverage(self) -> float:
        return self.covered_s / self.duration_s

    @property
    def complete_kwh(self) -> Value:
        return self.observed_kwh if self.covered_s == self.duration_s else None


def integrate_active_power(intervals: Iterable[PowerInterval], *, source: Source, point: str,
                           start: datetime, end: datetime) -> EnergyWindow:
    """Sum kW times elapsed hours for one ordered series. Gaps and None are uncovered."""
    first, stop = _bounds(start, end)
    previous = first
    covered = timedelta()
    energies = []
    for row in intervals:
        if row.source is not source or row.point != point:
            raise ValueError("Cannot combine different sources or measurement points")
        left, right = _bounds(row.start, row.end)
        if (left.tzinfo is None) != (first.tzinfo is None):
            raise ValueError("Inconsistent timezone awareness")
        if left < previous or right > stop:
            raise ValueError("Interval is outside the window, unordered, duplicated or overlapping")
        previous = right
        if row.active_kw is not None:
            covered += right - left
            energies.append(active_energy_kwh(row.active_kw, (right - left).total_seconds()))
    return EnergyWindow(source, point, start, end, fsum(energies) if energies else None,
                        covered.total_seconds())


@dataclass(frozen=True)
class EnergyBalance:
    source: Source
    downstream_kwh: Value
    discrepancy_kwh: Value
    discrepancy_pct: Value
    technical_loss_kwh: Value
    residual_kwh: Value
    residual_pct: Value
    flags: tuple[str, ...]


def energy_balance(upstream: EnergyWindow, downstream: Iterable[EnergyWindow], *,
                   expected_points: Iterable[str],
                   technical_loss: Optional[EnergyWindow] = None) -> EnergyBalance:
    """Gross-import, single-boundary balance in kWh. Supply only verified, aligned totals.

    The caller declares the network mapping. No energy substitutes for missing meters
    or unknown losses. Negative residuals remain visible. No diagnosis follows.
    """
    if upstream.source not in (Source.TRANSFORMER_DEMO, Source.METERED_NETWORK):
        raise ValueError("This source has no established upstream/downstream topology")
    if isinstance(expected_points, str):
        raise ValueError("Supply a collection of mapped points")
    mapped = list(expected_points)
    expected = set(mapped)
    if not expected or len(expected) != len(mapped) or upstream.point in expected:
        raise ValueError("Expected distinct downstream points and a separate upstream meter")
    for point in expected:
        _point(upstream.source, point)

    def validate(row: EnergyWindow):
        if (row.source is not upstream.source or _bounds(row.start, row.end)
                != _bounds(upstream.start, upstream.end)):
            raise ValueError("Source or time boundary mismatch")
        if row.observed_kwh is not None and row.observed_kwh < 0:
            raise ValueError("Gross-import accounting requires nonnegative energy")

    validate(upstream)
    meters = {}
    for row in downstream:
        validate(row)
        if row.point not in expected or row.point in meters:
            raise ValueError("Unexpected or duplicate downstream point")
        meters[row.point] = row.complete_kwh
    flags = []
    if upstream.complete_kwh is None:
        flags.append("incomplete_upstream")
    if meters.keys() != expected or None in meters.values():
        flags.append("incomplete_downstream")
        total = None
    else:
        total = fsum(meters.values())
    loss = None
    if technical_loss is not None:
        validate(technical_loss)
        loss = technical_loss.complete_kwh
    if loss is None:
        flags.append("technical_loss_unavailable")
    supplied = upstream.complete_kwh
    if supplied is None or total is None:
        return EnergyBalance(upstream.source, total, None, None, loss, None, None, tuple(flags))
    difference = supplied - total
    residual = difference - loss if loss is not None else None
    if supplied == 0:
        flags.append("zero_input_percentage_undefined")
    if difference < 0:
        flags.append("downstream_exceeds_input")
    if loss is not None and loss > supplied:
        flags.append("technical_loss_exceeds_input")
    if residual is not None and residual < 0:
        flags.append("negative_residual")

    def pct(value):
        return None if value is None or supplied == 0 else value / supplied * 100.0

    return EnergyBalance(upstream.source, total, difference, pct(difference), loss,
                         residual, pct(residual), tuple(flags))
