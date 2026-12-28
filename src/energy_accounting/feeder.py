"""Synchronized, gross-import feeder accounting on a declared single-transformer radial path."""
from dataclasses import dataclass, replace
from math import fsum, ulp
from typing import Iterable

from src.electrical.energy import EnergyBalance, EnergyWindow, PowerInterval, _bounds, energy_balance
from src.electrical.physics import Value, _optional, active_energy_kwh

from .transformer import Performance, Transformer, assess_transformer, feeder_loss_kw


@dataclass(frozen=True)
class Feeder:
    """One upstream meter, one transformer, one common load bus and its complete meter map."""
    feeder_id: str
    transformer: Transformer
    inlet: str
    consumers: tuple[str, ...]
    conductor_ohm: tuple[Value, ...]  # phase path(s), then neutral
    reference: str

    def __post_init__(self):
        if not isinstance(self.consumers, tuple) or not self.consumers:
            raise ValueError("Declare every downstream meter")
        points = (self.inlet, self.transformer.point, self.loss_point, *self.consumers)
        if (not all(isinstance(x, str) and x.strip() for x in (*points, self.feeder_id, self.reference))
                or len(set(points)) != len(points)):
            raise ValueError("Document the feeder map and supply distinct measurement points")
        if not isinstance(self.conductor_ohm, tuple) or len(self.conductor_ohm) != self.transformer.phases + 1:
            raise ValueError("Include each phase and its shared return exactly once")
        for resistance in self.conductor_ohm:
            _optional("conductor_ohm", resistance, minimum=0)

    @property
    def loss_point(self):
        return self.transformer.point + "/technical-loss"


@dataclass(frozen=True)
class BoundedEnergy:
    """Absolute error bound for a window in kWh. An unknown bound is distinct from exact zero."""
    window: EnergyWindow
    error_kwh: Value

    def __post_init__(self):
        _optional("error_kwh", self.error_kwh, minimum=0)
        _optional("gross_import_kwh", self.window.observed_kwh, minimum=0)


@dataclass(frozen=True)
class Reconciliation:
    balance: EnergyBalance | None
    measurement_bound_kwh: Value
    loss_bound_kwh: Value
    residual_bound_kwh: Value
    residual_low_kwh: Value
    residual_high_kwh: Value
    status: str
    quality: tuple[str, ...]


def reconcile_feeder(network: Feeder, inlet: BoundedEnergy, consumers: Iterable[BoundedEnergy],
                     technical_loss: BoundedEnergy | None) -> Reconciliation:
    """Compare identical windows only. Sum absolute bounds without an independence assumption."""
    source = network.transformer.source
    head = inlet.window
    readings = tuple(consumers)
    points = [m.window.point for m in readings]
    if head.point != network.inlet or not set(points).issubset(network.consumers):
        raise ValueError("Meter outside the declared boundary")
    if len(set(points)) != len(points):
        raise ValueError("Duplicate consumer")
    if technical_loss is not None and technical_loss.window.point != network.loss_point:
        raise ValueError("Unexpected technical loss point")
    windows = [head, *(m.window for m in readings)]
    if technical_loss is not None:
        windows.append(technical_loss.window)
    if any(w.source is not source for w in windows):
        raise ValueError("Cannot mix real and simulated network evidence")
    stamp = _bounds(head.start, head.end)
    quality = [f"timestamp_mismatch:{w.point}" for w in windows if _bounds(w.start, w.end) != stamp]
    mismatched = bool(quality)
    quality.extend(f"missing_meter:{point}" for point in network.consumers if point not in points)
    quality.extend(f"incomplete:{w.point}" for w in windows if w.complete_kwh is None)
    if mismatched:
        return Reconciliation(None, None, None, None, None, None, "timestamp_mismatch", tuple(quality))

    balance = energy_balance(head, (m.window for m in readings), expected_points=network.consumers,
                             technical_loss=technical_loss.window if technical_loss else None)
    # Suppress only cancellation noise in the derived difference. Keep the meter inputs intact.
    tolerance = 0.0
    if balance.residual_kwh is not None:
        tolerance = 16 * ulp(max(head.complete_kwh, balance.downstream_kwh, balance.technical_loss_kwh))
        if abs(balance.residual_kwh) <= tolerance:
            balance = replace(balance, residual_kwh=0.0, residual_pct=0.0 if head.complete_kwh else None,
                              flags=tuple(f for f in balance.flags if f != "negative_residual"))
    quality.extend(balance.flags)
    residual = balance.residual_kwh
    errors = [inlet.error_kwh, *(m.error_kwh for m in readings)]
    meter_bound = (fsum(errors) if balance.discrepancy_kwh is not None and None not in errors else None)
    model_bound = technical_loss.error_kwh if balance.technical_loss_kwh is not None else None
    bound = low = high = None
    if balance.discrepancy_kwh is None:
        status = "incomplete_telemetry"
    elif residual is None:
        status = "technical_loss_unavailable"
    elif meter_bound is None or model_bound is None:
        status = "uncertainty_unavailable"
    else:
        bound = meter_bound + model_bound
        low, high = residual - bound, residual + bound
        status = ("positive_residual" if low > tolerance else
                  "negative_residual" if high < -tolerance else "within_bounds")
    return Reconciliation(balance, meter_bound, model_bound, bound, low, high, status, tuple(quality))


@dataclass(frozen=True)
class Secondary:
    """Secondary readings share the output power interval, before the feeder. Three phases use LN."""
    output: PowerInterval
    voltages_v: tuple[Value, ...]
    currents_a: tuple[Value, ...]
    neutral_a: Value
    energized: bool | None


@dataclass(frozen=True)
class FeederInterval:
    network: Feeder
    inlet: EnergyWindow
    transformer: Performance | None
    feeder_loss_kw: Value
    technical_loss_kw: Value
    technical_loss_pct: Value
    accounting: Reconciliation


def analyse_interval(network: Feeder, *, inlet: BoundedEnergy, consumers: Iterable[BoundedEnergy],
                     secondary: Secondary, loss_error_kwh: Value = None,
                     loss_error_fraction: Value = None) -> FeederInterval:
    """Keep independent transformer observations when a consumer fails the feeder quality gate.

    Supply a model bound in kWh or a nonnegative fraction of the estimated loss. With neither
    input, keep the signed residual but withhold the uncertainty decision.
    """
    unit = network.transformer
    output = secondary.output
    if output.source is not unit.source or output.point != unit.point:
        raise ValueError("Wrong transformer or evidence source")
    _optional("loss_error_kwh", loss_error_kwh, minimum=0)
    _optional("loss_error_fraction", loss_error_fraction, minimum=0)
    if loss_error_fraction is not None and loss_error_kwh is not None:
        raise ValueError("Specify one loss uncertainty basis")
    start, end = _bounds(output.start, output.end)
    head = inlet.window
    duration = (end - start).total_seconds()
    performance = line = total = None
    if (start, end) == _bounds(head.start, head.end):
        performance = assess_transformer(unit, voltages_v=secondary.voltages_v,
                                         currents_a=secondary.currents_a, output_kw=output.active_kw,
                                         energized=secondary.energized)
        line = feeder_loss_kw((*secondary.currents_a, secondary.neutral_a), network.conductor_ohm)
        if line is not None and performance.loss_kw is not None:
            total = performance.loss_kw + line
    loss = active_energy_kwh(total, duration)
    if loss is not None and loss_error_fraction is not None:
        loss_error_kwh = loss * loss_error_fraction
    window = EnergyWindow(unit.source, network.loss_point, start, end, loss,
                          duration if loss is not None else 0)
    accounting = reconcile_feeder(network, inlet, consumers, BoundedEnergy(window, loss_error_kwh))
    pct = None if loss is None or head.complete_kwh in (None, 0) else 100 * loss / head.complete_kwh
    return FeederInterval(network, head, performance, line, total, pct, accounting)
