"""Elapsed-time review events for a single physical or simulated feeder."""
from dataclasses import dataclass
from math import fsum
from typing import Iterable

from src.electrical.energy import _bounds
from src.electrical.physics import _number, _positive

from .feeder import FeederInterval
from .transformer import exceeds


@dataclass(frozen=True)
class EventPolicy:
    """Illustrative engineering review choices, independent of protection settings."""
    overload_minutes: float = 30
    loss_minutes: float = 30
    technical_loss_pct: float = 6
    minimum_loading_pct: float = 20
    current_imbalance_pct: float = 15
    voltage_imbalance_pct: float = 2

    def __post_init__(self):
        for name in ("overload_minutes", "loss_minutes", "technical_loss_pct",
                     "current_imbalance_pct", "voltage_imbalance_pct"):
            _positive(name, getattr(self, name))
        _number("minimum_loading_pct", self.minimum_loading_pct, minimum=0)


CHECKS = {
    "sustained_overload": "Check actual nameplate, phase demand, cooling, temperatures and duration.",
    "high_technical_loss": "Verify conductor paths, operating resistance, RMS currents and loss tests.",
    "positive_residual": "Check omitted services, meter under-registration, timing and model error.",
    "negative_residual": "Check duplicate mapping, meter gain, reverse flow and loss assumptions.",
    "current_imbalance": "Check phase allocation, neutral current and current transformer ratios.",
    "voltage_imbalance": "Compare all phase voltages, connections and instrument calibration.",
    "incomplete_telemetry": "Recover missing intervals and check the meter roster and collection logs.",
    "timestamp_mismatch": "Verify clock offsets, interval boundaries and synchronization before comparing.",
    "technical_loss_unavailable": "Verify conductor, excitation and transformer loss inputs.",
    "uncertainty_unavailable": "Obtain documented absolute meter and loss-model error bounds.",
}


def _signals(row: FeederInterval, policy: EventPolicy):
    signals = {}
    unit = row.transformer
    if unit is not None:
        if unit.overloaded:
            signals["sustained_overload"] = max(x for x in (unit.loading_pct, unit.peak_phase_loading_pct)
                                               if x is not None)
        if (unit.loading_pct is not None and unit.loading_pct >= policy.minimum_loading_pct
                and exceeds(row.technical_loss_pct, policy.technical_loss_pct)):
            signals["high_technical_loss"] = row.technical_loss_pct
        if exceeds(unit.current_imbalance_pct, policy.current_imbalance_pct):
            signals["current_imbalance"] = unit.current_imbalance_pct
        if exceeds(unit.voltage_imbalance_pct, policy.voltage_imbalance_pct):
            signals["voltage_imbalance"] = unit.voltage_imbalance_pct
    result = row.accounting
    if result.status != "within_bounds":
        signals[result.status] = (result.balance.residual_kwh if result.status in
                                  ("positive_residual", "negative_residual") else None)
    return signals


def _event(kind, run, policy):
    first, last = run[0][0], run[-1][0]
    start, end = _bounds(first.inlet.start, last.inlet.end)
    minutes = (end - start).total_seconds() / 60
    if kind == "sustained_overload" and minutes < policy.overload_minutes:
        return None
    if kind in ("high_technical_loss", "positive_residual", "negative_residual") and minutes < policy.loss_minutes:
        return None
    values = [value for row, value in run if value is not None]
    evidence = {}
    if kind in ("positive_residual", "negative_residual"):
        evidence.update(residual_kwh=fsum(values),
                        bound_kwh=fsum(row.accounting.residual_bound_kwh for row, _ in run))
    elif values:
        evidence["peak_pct"] = max(values)
    else:
        evidence["quality"] = sorted({q for row, _ in run for q in row.accounting.quality})
    return dict(kind=kind, source=first.network.transformer.source.value,
                feeder_id=first.network.feeder_id, transformer_id=first.network.transformer.point,
                start=start.isoformat(), end_exclusive=end.isoformat(), minutes=minutes,
                intervals=len(run), evidence=evidence, engineering_check=CHECKS[kind])


def detect_events(intervals: Iterable[FeederInterval], policy: EventPolicy = EventPolicy()) -> list[dict]:
    """Run each screen separately. A gap breaks all runs, an unknown input breaks dependent runs."""
    network = previous = None
    active, events = {}, []

    def close(kind):
        event = _event(kind, active.pop(kind), policy)
        if event:
            events.append(event)

    for row in intervals:
        if network is None:
            network = row.network
        if row.network != network:
            raise ValueError("Cannot join different feeder configurations")
        start, end = _bounds(row.inlet.start, row.inlet.end)
        if previous is not None:
            if (start.tzinfo is None) != (previous.tzinfo is None) or start < previous:
                raise ValueError("Inconsistent clock, duplicate or overlapping interval")
            if start != previous:
                for kind in list(active):
                    close(kind)
        signals = _signals(row, policy)
        for kind in list(active):
            if kind not in signals:
                close(kind)
        for kind, value in signals.items():
            active.setdefault(kind, []).append((row, value))
        previous = end
    for kind in list(active):
        close(kind)
    return sorted(events, key=lambda event: (event["start"], event["kind"]))
