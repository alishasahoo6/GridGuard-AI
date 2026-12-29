"""Predeclared labels and metrics. These values are unavailable to the inference code."""
from dataclasses import dataclass
from math import fsum

from src.fault_reasoning.model import METER_DEMO, NETWORK, QUALITY

# The first entry is the designated engineering question. Other expected screens
# are valid co-occurring findings. An empty tuple is a control unless marked below.
CATALOG = {
    "meter": {
        "normal": (), "vacant": (), "near_voltage": (),
        "interruption": ("supply_interruption",),
        "restoration": ("supply_recovery",),
        "sag": ("undervoltage",), "rise": ("overvoltage",),
        "lost_current": ("meter_inconsistency",),
        "conflict": ("meter_inconsistency", "undervoltage"),
        "heavy_sag": ("undervoltage", "abnormal_loading"),
        "low_and_fast": ("frequency_deviation", "undervoltage"),
        "blackout_of_data": (),
    },
    "network": {
        "normal": (), "near_rating": (),
        "transformer": ("abnormal_loading", "phase_overload"),
        "one_winding": ("phase_overload", "phase_imbalance"),
        "line": ("feeder_technical_loss",), "copper": ("transformer_technical_loss",),
        "register_gain": ("unexplained_energy_imbalance",),
        "register_loss": ("unexplained_energy_imbalance",),
        "missing_service": ("communication_failure",),
        "shifted_service": (),
        "compound": ("feeder_technical_loss", "phase_imbalance", "phase_overload",
                     "abnormal_loading", "unexplained_energy_imbalance"),
    },
    "wave": {
        "normal": (), "near_distortion": (),
        "distorted": ("harmonic_distortion",),
        "lagging": ("poor_power_factor",),
        "distorted_lagging": ("harmonic_distortion", "poor_power_factor"),
    },
}
UNRESOLVED = {"blackout_of_data", "shifted_service"}
CONDITIONS = ("clean", "noise", "missing", "skew")
# Different physical parameters, not just different samples of instrument noise.
# (replicate seed, kVA, line V, focal meter slots, harmonic order, waveform cycles)
PREVIEW = ((31, 100, 400, 5, 5, 10), (67, 50, 415, 1, 7, 8))
HELD_OUT = (
    (103, 63, 380, 2, 3, 6), (191, 80, 410, 3, 9, 12),
    (229, 125, 420, 4, 11, 14), (313, 160, 390, 6, 13, 16),
    (449, 200, 425, 7, 15, 18), (521, 250, 405, 8, 17, 20),
    (673, 75, 395, 9, 19, 7), (797, 90, 385, 10, 21, 9),
    (881, 120, 430, 11, 23, 11), (941, 150, 376, 12, 25, 13),
    (997, 180, 398, 15, 27, 15), (1091, 225, 403, 20, 29, 17),
)


@dataclass(frozen=True)
class Trial:
    family: str
    scenario: str
    config: tuple
    condition: str


def trials(configs):
    for family, scenarios in CATALOG.items():
        for name in scenarios:
            for config in configs:
                for condition in CONDITIONS:
                    yield Trial(family, name, config, condition)


def observable(trial):
    """Expected supported assertions after loss of evidence, separate from original labels."""
    original = CATALOG[trial.family][trial.scenario]
    if trial.condition in ("clean", "noise"):
        return original, trial.scenario in UNRESOLVED
    if trial.family != "network":
        return (), True
    independent = tuple(h for h in original if h in ("phase_overload", "phase_imbalance", "abnormal_loading"))
    if trial.condition == "missing" and trial.scenario != "shifted_service":
        return (*independent, "communication_failure"), False
    return independent, not independent


def credit(rows, primary, k):
    """Expected hit among k positions under uniform permutations within an exact tie."""
    rank = next((r["rank"] for r in rows if r["hypothesis"] == primary), None)
    if rank is None:
        return 0.
    before = sum(r["rank"] is not None and r["rank"] < rank for r in rows)
    tied = sum(r["rank"] == rank for r in rows)
    return min(1., max(0., (k - before) / tied))


def score(trial, case):
    source = {"meter": METER_DEMO, "network": NETWORK, "wave": QUALITY}[trial.family]
    if case["scope"]["is_simulated"] is not True or case["scope"]["source"] != source:
        raise ValueError("Accuracy requires a labelled simulation")
    truth = CATALOG[trial.family][trial.scenario]
    primary = truth[0] if truth else None
    expected, abstain = observable(trial)
    rows = [r for r in case["hypotheses"] if r["rank"] is not None]
    actual = {r["hypothesis"] for r in rows}
    extra = actual.difference(expected)
    missing = set(expected).difference(actual)
    control = not truth and trial.scenario not in UNRESOLVED
    withheld = case["outcome"] == "insufficient_evidence"
    return dict(family=trial.family, scenario=trial.scenario, seed=trial.config[0],
                condition=trial.condition, primary=primary, expected=" ".join(expected),
                outcome=case["outcome"], ranked=" ".join(f"{r['rank']}={r['hypothesis']}" for r in rows),
                top1=credit(rows, primary, 1) if primary else None,
                top3=credit(rows, primary, 3) if primary else None,
                primary_found=int(primary in actual) if primary else None,
                tied_first=int(sum(r["rank"] == 1 for r in rows) > 1),
                control=int(control), false_alarm=int(control and bool(extra)),
                control_alert=int(control and bool(rows)), assertions=len(actual),
                unsupported=" ".join(sorted(extra)), incorrect=len(extra),
                missed=" ".join(sorted(missing)), missed_count=len(missing), required=len(expected),
                should_abstain=int(abstain), abstained=int(withheld), correct_abstention=int(abstain and withheld),
                exact=int(not missing and not extra and abstain == withheld))


def summarize(rows):
    def total(k):
        return sum(r[k] for r in rows)

    def mean(k):
        values = [r[k] for r in rows if r[k] is not None]
        return fsum(values) / len(values) if values else None

    return dict(cases=len(rows), positives=sum(r["primary"] is not None for r in rows),
                top1=mean("top1"), top3=mean("top3"), primary_found=mean("primary_found"),
                exact_cases=total("exact"), tied_first=total("tied_first"),
                controls=total("control"), control_alerts=total("control_alert"),
                false_alarms=total("false_alarm"), incorrect=total("incorrect"),
                cases_with_errors=sum(bool(r["incorrect"]) for r in rows),
                assertions=total("assertions"), missed=total("missed_count"), required=total("required"),
                insufficient_expected=total("should_abstain"), abstained=total("abstained"),
                correct_abstentions=total("correct_abstention"))
