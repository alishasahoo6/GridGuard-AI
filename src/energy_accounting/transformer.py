"""Secondary-side transformer and conductor calculations. All electrical inputs are co-timed RMS."""
from dataclasses import dataclass
from math import fsum, isclose
from typing import Sequence

from src.electrical.energy import Source
from src.electrical.physics import (
    Circuit, Value, _optional, _positive, apparent_power_kva, line_current_a,
    resistive_loss_kw,
)


@dataclass(frozen=True)
class Transformer:
    """Use actual secondary ratings. Voltage is terminal V for one phase or line-line V for three."""
    source: Source
    point: str
    phases: int
    rated_kva: Value
    rated_secondary_v: Value
    rated_copper_kw: Value
    no_load_kw: Value
    reference: str

    def __post_init__(self):
        if self.source is not Source.METERED_NETWORK and self.source is not Source.TRANSFORMER_DEMO:
            raise ValueError("Require a mapped network or an explicit transformer simulation")
        if not all(isinstance(s, str) and s.strip() for s in (self.point, self.reference)):
            raise ValueError("Identify the transformer and document the parameter source")
        if type(self.phases) is not int or self.phases not in (1, 3):
            raise ValueError("Use one or three phases")
        for name in ("rated_kva", "rated_secondary_v"):
            if getattr(self, name) is not None:
                _positive(name, getattr(self, name))
        for name in ("rated_copper_kw", "no_load_kw"):
            _optional(name, getattr(self, name), minimum=0)

    @property
    def rated_line_a(self) -> Value:
        circuit = Circuit.SINGLE_PHASE if self.phases == 1 else Circuit.THREE_PHASE_LL
        return line_current_a(self.rated_kva, self.rated_secondary_v, circuit=circuit)


def _rms(values: Sequence[Value], count: int, unit: str):
    if len(values) != count:
        raise ValueError(f"Expected {count} RMS values in {unit}")
    return tuple(_optional(unit, x, minimum=0) for x in values)


def phase_imbalance_pct(values: Sequence[Value]) -> Value:
    """Maximum absolute departure from the three-magnitude mean as a percentage of that mean."""
    phases = _rms(values, 3, "phase magnitudes")
    if None in phases:
        return None
    mean = fsum(phases) / 3
    return None if mean == 0 else 100 * max(abs(v - mean) for v in phases) / mean


def copper_loss_kw(currents_a: Sequence[Value], rated_line_a: Value, rated_copper_kw: Value) -> Value:
    """Total winding I²R at the specified temperature, equal per-phase equivalent resistance."""
    if len(currents_a) not in (1, 3):
        raise ValueError("Supply one current or three phase currents")
    currents = _rms(currents_a, len(currents_a), "A")
    full = _optional("rated_copper_kw", rated_copper_kw, minimum=0)
    if rated_line_a is None:
        return None
    rated = _positive("rated_line_a", rated_line_a)
    if full is None or None in currents:
        return None
    return full * fsum((i / rated) ** 2 for i in currents) / len(currents)


def core_loss_kw(no_load_kw: Value, energized: bool | None) -> Value:
    """Constant no-load approximation at rated excitation. None means excitation is unknown."""
    loss = _optional("no_load_kw", no_load_kw, minimum=0)
    if energized is not None and type(energized) is not bool:
        raise ValueError("Supply the verified excitation state")
    if energized is None:
        return None
    return loss if energized else 0.0


def feeder_loss_kw(currents_a: Sequence[Value], resistances_ohm: Sequence[Value]) -> Value:
    """One RMS current and operating AC resistance per physical path, including any return."""
    if len(currents_a) != len(resistances_ohm) or not len(currents_a):
        raise ValueError("Pair each current with its path resistance")
    losses = [resistive_loss_kw(i, r, equal_conductors=1)
              for i, r in zip(currents_a, resistances_ohm)]
    return None if None in losses else fsum(losses)


def efficiency_pct(output_kw: Value, transformer_loss_kw: Value) -> Value:
    """Forward active-power efficiency at the transformer terminals, excluding feeder losses."""
    output = _optional("output_kw", output_kw, minimum=0)
    loss = _optional("transformer_loss_kw", transformer_loss_kw, minimum=0)
    if output is None or loss is None or output + loss == 0:
        return None
    return 100 * output / (output + loss)


def exceeds(value: Value, limit: float) -> bool | None:
    """Strict upper comparison with a floating-point tie tolerance, separate from instrument error."""
    if value is None:
        return None
    return value > limit and not isclose(value, limit, rel_tol=1e-12)


@dataclass(frozen=True)
class Performance:
    apparent_kva: Value
    rated_line_a: Value
    loading_pct: Value
    peak_phase_loading_pct: Value
    kva_overload: bool | None
    current_overload: bool | None
    overloaded: bool | None
    current_imbalance_pct: Value
    voltage_imbalance_pct: Value
    copper_kw: Value
    core_kw: Value
    efficiency_pct: Value

    @property
    def loss_kw(self) -> Value:
        return None if self.copper_kw is None or self.core_kw is None else self.copper_kw + self.core_kw


def assess_transformer(unit: Transformer, *, voltages_v: Sequence[Value], currents_a: Sequence[Value],
                       output_kw: Value, energized: bool | None, balanced: bool = False,
                       loading_limit_pct: float = 100.0) -> Performance:
    """One terminal pair, three phase-to-neutral pairs, or one explicitly balanced LL pair.

    For unequal phase loading use arithmetic phase kVA and separately test peak line current.
    A single balanced pair provides no independent phase imbalance evidence.
    """
    if type(balanced) is not bool or (balanced and unit.phases != 3):
        raise ValueError("Balanced LL representation requires a three-phase unit")
    limit = _positive("loading_limit_pct", loading_limit_pct)
    n = 1 if balanced else unit.phases
    volts = _rms(voltages_v, n, "V")
    amps = _rms(currents_a, n, "A")
    output = _optional("output_kw", output_kw, minimum=0)
    core = core_loss_kw(unit.no_load_kw, energized)
    if energized is False and any(x is not None and x > 0 for x in (*volts, *amps, output)):
        raise ValueError("Positive measurements contradict a de-energized forward-only transformer")
    circuit = Circuit.THREE_PHASE_LL if balanced else Circuit.SINGLE_PHASE
    phase_kva = [apparent_power_kva(v, i, circuit=circuit) for v, i in zip(volts, amps)]
    apparent = None if None in phase_kva else fsum(phase_kva)
    if apparent is not None and exceeds(output, apparent):
        raise ValueError("Active output exceeds the available apparent power")
    rated = unit.rated_line_a
    loading = (100 * apparent / unit.rated_kva
               if apparent is not None and unit.rated_kva is not None else None)
    peak = 100 * max(amps) / rated if rated is not None and None not in amps else None
    kva_high, current_high = exceeds(loading, limit), exceeds(peak, limit)
    if True in (kva_high, current_high):
        overloaded = True
    elif kva_high is None or current_high is None:
        overloaded = None
    else:
        overloaded = False
    copper = copper_loss_kw(amps, rated, unit.rated_copper_kw)
    loss = None if copper is None or core is None else copper + core
    return Performance(apparent, rated, loading, peak, kva_high, current_high, overloaded,
                       phase_imbalance_pct(amps) if n == 3 else None,
                       phase_imbalance_pct(volts) if n == 3 else None,
                       copper, core, efficiency_pct(output, loss))
