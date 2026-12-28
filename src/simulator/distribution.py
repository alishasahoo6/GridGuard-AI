"""Deterministic, fully synthetic radial network. No operational records or real meter IDs."""
from cmath import rect
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import acos, fsum, pi, sqrt

from src.electrical.energy import EnergyWindow, PowerInterval, Source
from src.energy_accounting.feeder import BoundedEnergy, Feeder, Secondary
from src.energy_accounting.transformer import Transformer


START = datetime(2026, 1, 1, tzinfo=timezone.utc)
STEP = timedelta(minutes=15)
PROFILE = (.30, .34, .38, .40, .60, .65, .70, .65, .40, .38, .34, .30)
ACTIVE = range(4, 8)
PF = .95
METER_FRACTION = .005
METER_FLOOR_KWH = .001
MODEL_FRACTION = .10

SCENARIOS = {
    "normal": "Balanced service with a varying load.",
    "overload": "All three phases at 115% of rated current for one hour.",
    "single_phase": "Single-phase service at 110% for one interval only.",
    "technical_losses": "Higher-resistance phase and neutral conductors throughout the run.",
    "unmetered_consumption": "Additional load on each phase at the common bus, outside the meters.",
    "meter_error": "One downstream meter reads 12% high.",
    "small_meter_error": "One downstream meter reads 0.4% high, inside the specified bounds.",
    "missing_telemetry": "One downstream meter is absent for four intervals.",
    "timestamp_mismatch": "One downstream meter labels both boundaries five minutes late.",
    "phase_imbalance": "Unequal phase loads with one overloaded winding and a loaded neutral.",
    "no_load": "Energized transformer with zero downstream demand for one hour.",
}


@dataclass(frozen=True)
class Simulation:
    inlet: BoundedEnergy
    consumers: tuple[BoundedEnergy, ...]
    secondary: Secondary
    truth: dict


def topology(scenario: str) -> Feeder:
    if scenario not in SCENARIOS:
        raise ValueError("Unknown network scenario")
    single = scenario == "single_phase"
    unit = Transformer(Source.TRANSFORMER_DEMO, "SIM-T1", 1 if single else 3,
                       25 if single else 100, 230 if single else 400,
                       .38 if single else 1.4, .08 if single else .30,
                       "Phase 8.3 illustrative equivalent winding and no-load data")
    resistance = .02 if single else .135 if scenario == "technical_losses" else .025
    return Feeder("SIM-F1", unit, "SIM-IN", tuple(f"SIM-{p}" for p in "ABC"[:unit.phases]),
                  (resistance,) * (unit.phases + 1), "Synthetic feeder with a shared load bus")


def _meter(point, start, kwh):
    window = EnergyWindow(Source.TRANSFORMER_DEMO, point, start, start + STEP, kwh, STEP.total_seconds())
    return BoundedEnergy(window, kwh * METER_FRACTION + METER_FLOOR_KWH)


def simulate(scenario: str):
    """Generate source phasors and meter readings separately from the diagnostic calculations."""
    network = topology(scenario)
    unit = network.transformer
    n = unit.phases
    v = unit.rated_secondary_v / (sqrt(3) if n == 3 else 1)
    rated_a = unit.rated_kva * 1000 / (n * v)
    winding_r = 1000 * unit.rated_copper_kw / (n * rated_a ** 2)
    hours = STEP.total_seconds() / 3600
    angles = [0, -2 * pi / 3, 2 * pi / 3][:n]
    voltages = [rect(v, angle) for angle in angles]

    for index, fraction in enumerate(PROFILE):
        start = START + index * STEP
        injection = scenario if index in ACTIVE else None
        fractions = [fraction] * n
        if injection == "overload":
            fractions = [1.15] * n
        elif injection == "single_phase" and index == ACTIVE.start:
            fractions = [1.10]
        elif injection == "phase_imbalance":
            fractions = [1.10, .45, .40]
        elif injection == "no_load":
            fractions = [0.0] * n
        extra = .12 if injection == "unmetered_consumption" else 0.0
        phasors = [rect(rated_a, angle - acos(PF)) for angle in angles]
        metered = [i * f for i, f in zip(phasors, fractions)]
        omitted = [i * extra for i in phasors]
        currents = [i + u for i, u in zip(metered, omitted)]
        # Outgoing currents produce a common neutral potential at the receiving bus.
        neutral = sum(currents)
        neutral_drop = neutral * network.conductor_ohm[-1]
        receiving = [vs - current * r - neutral_drop for vs, current, r in
                     zip(voltages, currents, network.conductor_ohm)]

        def power(volts, amps):
            return (volts * amps.conjugate()).real / 1000

        output_kw = fsum(power(vs, i) for vs, i in zip(voltages, currents))
        load_kwh = [power(vr, i) * hours for vr, i in zip(receiving, metered)]
        unmetered = fsum(power(vr, i) * hours for vr, i in zip(receiving, omitted))
        line_kwh = output_kw * hours - fsum(load_kwh) - unmetered
        winding_kw = fsum(abs(i) ** 2 * winding_r for i in currents) / 1000
        head_kwh = (output_kw + unit.no_load_kw + winding_kw) * hours
        output = PowerInterval(unit.source, unit.point, start, start + STEP, output_kw)
        secondary = Secondary(output, (v,) * n, tuple(abs(i) for i in currents), abs(neutral), True)

        reported = list(load_kwh)
        if injection == "meter_error":
            reported[0] *= 1.12
        elif injection == "small_meter_error":
            reported[0] *= 1.004
        readings = []
        for point, value in zip(network.consumers, reported):
            stamp = start
            if point == network.consumers[0]:
                if injection == "missing_telemetry":
                    continue
                if injection == "timestamp_mismatch":
                    stamp += timedelta(minutes=5)
            readings.append(_meter(point, stamp, value))
        truth = dict(metered_load_kwh=fsum(load_kwh), unmetered_kwh=unmetered,
                     meter_error_kwh=fsum(reported) - fsum(load_kwh),
                     feeder_loss_kwh=line_kwh, winding_loss_kwh=winding_kw * hours,
                     core_loss_kwh=unit.no_load_kw * hours, receiving_rms_v=[abs(x) for x in receiving])
        yield Simulation(_meter(network.inlet, start, head_kwh), tuple(readings), secondary, truth)
