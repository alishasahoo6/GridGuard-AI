"""Ordinal review criteria. Each finding gets a single capped family of support."""
from dataclasses import dataclass
from math import isfinite

from src.energy_accounting.feeder_events import CHECKS
from src.energy_accounting.transformer import exceeds
from src.fault_reasoning.engine import FIELD_POLICY
from src.fault_reasoning.model import NETWORK, QUALITY


@dataclass(frozen=True)
class Policy:
    persistence_minutes: int | None = FIELD_POLICY.elevated_minutes
    contradiction_cost: int = 2
    missing_cost: int = 1
    residual_multiple: float = 2.0

    def __post_init__(self):
        minutes = self.persistence_minutes
        if minutes is not None and (type(minutes) is not int or minutes <= 0):
            raise ValueError("Use positive whole minutes or disable persistence with None")
        for cost in (self.contradiction_cost, self.missing_cost):
            if type(cost) is not int or not 0 <= cost <= 3:
                raise ValueError("Expected a cost between zero and three")
        value = self.residual_multiple
        if type(value) not in (int, float) or not isfinite(value) or value < 1:
            raise ValueError("Residual stress multiple must be finite and at least one")


DEFAULT = Policy()

# The names point to values and units in the case. Neither the number of inputs
# nor the number of supporting sentences determines the weight of a family.
FIELD_FAMILIES = {
    "supply_interruption": ("meter_supply", 2, "voltage_max current_max frequency_max energy"),
    "supply_recovery": ("meter_supply", 2, "previous_all_zero voltage_min frequency_min"),
    "undervoltage": ("meter_supply", 3, "voltage_min voltage_max voltage_excess"),
    "overvoltage": ("meter_supply", 3, "voltage_min voltage_max voltage_excess"),
    "frequency_deviation": ("meter_supply", 3, "frequency_min frequency_max frequency_excess"),
    "abnormal_loading": ("meter_current", 3, "current_min current_max current_fence"),
    "meter_inconsistency": ("channel_agreement", 3,
                            "supply_conflicts zero_current_conflicts invalid_channels "
                            "energy current_max frequency_max voltage_min voltage_max"),
}
IMBALANCE = ("phase_measurements", 3, "current_imbalance voltage_imbalance neutral_peak")
LOSS = ("loss_model", 2, "high_loss technical_loss_peak winding_energy core_energy line_energy")
NETWORK_FAMILIES = {
    "abnormal_loading": ("phase_measurements", 3, "loading peak_phase phases overloaded_phases"),
    "phase_overload": ("phase_measurements", 3, "peak_phase phases overloaded_phases"),
    "phase_imbalance": IMBALANCE,
    "transformer_technical_loss": LOSS,
    "feeder_technical_loss": LOSS,
    "unexplained_energy_imbalance": ("boundary_balance", 3, "residual error_bound"),
    "communication_failure": ("roster_coverage", 2, "missing_consumers reporting_consumers"),
}
QUALITY_FAMILIES = {
    "phase_imbalance": IMBALANCE,
    "poor_power_factor": ("power_sample", 3, "true_pf displacement_pf reactive reactive_share"),
    "harmonic_distortion": ("power_sample", 3, "voltage_thd current_thd voltage_fundamental "
                            "current_fundamental waveform_verified"),
    "meter_inconsistency": ("power_sample", 3, "active reactive apparent reported_pf "
                            "nominal_conflicts outside_bounds"),
}


def network_blockers(x):
    """Check prerequisites even when a value appears to be within its limit."""
    blocked = {}
    if "peak_phase" in x and "phases" not in x:
        blocked["phase_overload"] = ["Verify the phase count before interpreting peak current."]
    if ("current_imbalance" in x or "voltage_imbalance" in x) and x.get("phases") != 3:
        blocked["phase_imbalance"] = ["Verify three-phase coverage before comparing phases."]

    clock = [] if x.get("time_mismatch") is False else [CHECKS["timestamp_mismatch"]]
    if x.get("missing_consumers"):
        blocked["communication_failure"] = clock.copy()
        if not x.get("reporting_consumers"):
            blocked["communication_failure"].append(CHECKS["incomplete_telemetry"])
    balance = clock.copy()
    if x.get("missing_consumers") != 0 or not x.get("reporting_consumers"):
        balance.append("Verify the complete reporting roster at the boundary.")
    if "residual" in x or "error_bound" in x:
        blocked["unexplained_energy_imbalance"] = balance
    if x.get("high_loss"):
        blocked["transformer_technical_loss"] = blocked["feeder_technical_loss"] = balance
    return {kind: checks for kind, checks in blocked.items() if checks}


def _field_minutes(scope, x, kind):
    # Phase 9.1 already gated on full observed coverage. Extremes on the
    # abnormal side prove persistence of the reported screen across all slots.
    if kind == "supply_recovery" or x["observed"] < 2:
        return None
    if kind == "meter_inconsistency":
        counts = ("supply_conflicts", "zero_current_conflicts", "invalid_channels")
        if not any(x.get(key) == x["observed"] for key in counts):
            return None
    return (scope.end - scope.start).total_seconds() / 60


def criteria(scope, x, item, durations, blocked):
    """Extract support and caveats before applying any review weights."""
    kind = item["hypothesis"]
    missing = []
    minutes = None
    counter = "context_only" if item["contradictory_evidence"] else "none"
    uncertainty = "unquantified"
    if scope.source == NETWORK:
        family, points, keys = NETWORK_FAMILIES[kind]
        minutes = durations.get(kind)
        if kind == "communication_failure":
            missing.append("Packet acknowledgements and meter uptime are unavailable.")
        if family == "boundary_balance":
            uncertainty = "outside_bound"
    elif scope.source == QUALITY:
        family, points, keys = QUALITY_FAMILIES[kind]
        if kind == "meter_inconsistency":
            uncertainty = "outside_supplied_bounds"
        if kind == "poor_power_factor" and "displacement_pf" not in x:
            missing.append("Displacement PF is unavailable to separate mechanisms.")
    else:
        family, points, keys = FIELD_FAMILIES[kind]
        minutes = _field_minutes(scope, x, kind)
        if item["contradictory_evidence"]:
            counter = "supply_channel_conflict"
        if kind == "abnormal_loading":
            missing.append("The statistical fence lacks a verified current rating and RMS basis.")
        if kind != "meter_inconsistency" and (x.get("invalid_channels") or any(
                key not in x for key in ("voltage_min", "voltage_max", "frequency_min",
                                         "frequency_max", "current_min", "current_max", "energy"))):
            missing.append("Incomplete channel coverage restricts same-meter cross-checks.")
        if kind == "meter_inconsistency" and (x.get("zero_current_conflicts") or (
                x.get("energy", 0) > 0 and x.get("current_max") == 0)):
            uncertainty = "current_resolution_unknown"
    return dict(family=family, inputs=[key for key in keys.split() if key in x],
                basis="direct_screen" if points == 3 else "indirect_or_modeled",
                persistence_minutes=minutes, counterevidence=counter,
                support=points,
                uncertainty=uncertainty, missing_context=missing, blockers=blocked.get(kind, []))


def strength(facts, values, policy):
    """Return additive terms, retaining the sign of the underlying energy residual."""
    minutes = facts["persistence_minutes"]
    persistent = (minutes is not None and policy.persistence_minutes is not None
                  and minutes >= policy.persistence_minutes)
    uncertainty = facts["uncertainty"]
    fragile = False
    if uncertainty == "outside_bound":
        bound = values["error_bound"]
        fragile = not exceeds(abs(values["residual"]), policy.residual_multiple * bound)
        uncertainty = "within_expanded_bound" if fragile else "outside_expanded_bound"
    terms = dict(support=facts["support"], persistence=int(persistent),
                 contradiction=-policy.contradiction_cost
                 if facts["counterevidence"] == "supply_channel_conflict" else 0,
                 uncertainty=-int(fragile),
                 missing=-policy.missing_cost if facts["missing_context"] else 0)
    points = sum(terms.values())
    if facts["blockers"] or points <= 0:
        band = "insufficient_evidence"
    elif points == 1:
        band = "limited"
    elif points < 4:
        band = "moderate"
    else:
        band = "strong"
    details = {key: value for key, value in facts.items() if key != "support"}
    return dict(details, uncertainty=uncertainty, terms=terms, points=points, band=band)
