"""Deterministic, independent diagnostic rules. No ranking, labels, model predictions or priors."""
from src.electrical.diagnostics import Policy
from src.electrical.power_quality import QualityPolicy, band_check
from src.energy_accounting.transformer import exceeds

from .guidance import GUIDES
from .model import NETWORK, QUALITY, Packet, combine, units_for


FIELD_POLICY = Policy()
QUALITY_POLICY = QualityPolicy()
NETWORK_POLICY = QUALITY_POLICY.phases


class _Review:
    def __init__(self, scope, values):
        self.scope = scope
        self.x = values
        self.hypotheses = []
        self.limits = []
        self.tested = False

    def add(self, rule, severity, support, against=(), missing=()):
        guide = GUIDES[rule]
        self.hypotheses.append(dict(
            guide, hypothesis=rule, severity=severity, supporting_evidence=support,
            contradictory_evidence=list(against),
            missing_measurements=[*guide["missing_measurements"], *missing],
        ))

    def field(self):
        x = self.x
        minutes = (self.scope.end - self.scope.start).total_seconds() / 60
        slots = int(minutes / 3)
        if "observed" not in x or x["observed"] != slots:
            if x.get("observed", 0) > slots:
                raise ValueError("Observation count exceeds the interval")
            self.limits.append("Incomplete meter coverage. A gap alone cannot distinguish supply, "
                               "communications and release gaps. Check packet and power logs.")
            return
        severity = ("high" if minutes >= FIELD_POLICY.high_minutes else
                    "elevated" if minutes >= FIELD_POLICY.elevated_minutes else "review")
        for key in ("voltage", "current", "frequency"):
            low, high = x.get(key + "_min"), x.get(key + "_max")
            if low is not None and high is not None and low > high:
                raise ValueError("Reversed channel range")
        complete = all(k in x for k in ("voltage_min", "voltage_max", "frequency_min",
                                         "frequency_max", "current_min", "current_max", "energy"))
        self.tested = complete
        if not complete:
            self.limits.append("Some channels are unavailable. Only independent complete checks can run.")
        if complete and x["voltage_max"] == x["current_max"] == x["frequency_max"] == x["energy"] == 0:
            self.add("supply_interruption", severity,
                     [f"All {slots} observed slots report zero V, A, Hz and kWh over {minutes:g} minutes."])
        if (x.get("previous_all_zero") and x.get("voltage_min", 0) > 0
                and x.get("frequency_min", 0) > 0 and slots == 1):
            self.add("supply_recovery", "info",
                     ["Positive voltage and frequency immediately follow a verified four-zero run "
                      "on this meter."])
        conflicts = x.get("supply_conflicts", 0)
        zero_current = x.get("zero_current_conflicts", 0)
        if any(x.get(key, 0) > slots for key in ("supply_conflicts", "zero_current_conflicts",
                                                "invalid_channels")):
            raise ValueError("Channel issue count exceeds the observation window")
        if complete:
            if x["energy"] > 0 and x["current_max"] == 0:
                zero_current = max(1, zero_current)
            if ((x["voltage_max"] == 0 and max(x["current_max"], x["frequency_max"], x["energy"]) > 0)
                    or (x["voltage_min"] > 0 and x["frequency_max"] == 0)):
                conflicts = max(1, conflicts)
        issues = []
        if conflicts:
            issues.append("Supply channels disagree within this window.")
        if zero_current:
            issues.append("Positive interval energy coincides with zero reported current.")
        if x.get("invalid_channels"):
            issues.append("The source adapter flagged absent or unusable channels.")
        if issues:
            self.add("meter_inconsistency", severity, issues)
        caution = ["Supply channels also disagree, weakening a physical interpretation."] if conflicts else []
        for key, band, unit in (("voltage", FIELD_POLICY.limits.voltage_v, "V"),
                                ("frequency", FIELD_POLICY.limits.frequency_hz, "Hz")):
            if x.get("archive_window") and key + "_excess" not in x:
                continue
            low, high = x.get(key + "_min"), x.get(key + "_max")
            if low is None or high is None or low == 0:
                continue
            if band_check(high, band)["status"] == "low":
                direction, limit = "below", band.low
            elif band_check(low, band)["status"] == "high":
                direction, limit = "above", band.high
            else:
                continue
            self.tested = True
            kind = ("frequency_deviation" if key == "frequency" else
                    "undervoltage" if direction == "below" else "overvoltage")
            self.add(kind, severity,
                     [f"All {slots} reported slots span {low:g}–{high:g} {unit}, {direction} "
                      f"{limit:g} {unit} for {minutes:g} minutes."], caution)
        if ("current_fence" in x and exceeds(x.get("current_min"), x["current_fence"])):
            self.add("abnormal_loading", severity,
                     [f"Minimum reported mean current {x['current_min']:g} A exceeds this meter's "
                      f"{x['current_fence']:g} A statistical fence."], caution,
                     ["Verified current rating and compatible RMS basis"])

    def imbalance(self):
        x = self.x
        support = []
        for key, limit in (("current", NETWORK_POLICY.current_imbalance_pct),
                           ("voltage", NETWORK_POLICY.voltage_imbalance_pct)):
            value = x.get(key + "_imbalance")
            if value is not None:
                self.tested = True
            if exceeds(value, limit):
                support.append(f"Three-phase {key} deviation {value:.3g}% exceeds {limit:g}%.")
        if support:
            if x.get("neutral_peak", 0) > 0.01:
                support.append(f"The neutral carries up to {x['neutral_peak']:.3g} A.")
            self.add("phase_imbalance", "elevated", support)

    def network(self):
        x = self.x
        self.imbalance()
        if "loading" in x or "peak_phase" in x:
            self.tested = True
        total = exceeds(x.get("loading"), 100)
        phase = exceeds(x.get("peak_phase"), 100)
        severity = "high" if x.get("sustained") else "elevated"
        if total or (phase and x.get("phases") == 1):
            evidence = []
            if total:
                evidence.append(f"Apparent demand reached {x['loading']:.3g}% of nameplate kVA.")
            if phase:
                evidence.append(f"Current reached {x['peak_phase']:.3g}% of rating.")
            self.add("abnormal_loading", severity, evidence)
        if phase and x.get("phases") == 3:
            against = []
            if total is False:
                against.append(f"Total loading peaked at {x['loading']:.3g}%, evidence against "
                               "an aggregate transformer overload.")
            self.add("phase_overload", severity,
                     [f"At least one phase reached {x['peak_phase']:.3g}% of rated line current."], against)
        if x.get("time_mismatch"):
            self.limits.append("The meter clocks disagree. Verify register boundaries before accounting.")
            return
        if x.get("missing_consumers", 0):
            self.limits.append("The expected roster is incomplete. The energy difference is unavailable.")
            if x.get("reporting_consumers", 0):
                self.add("communication_failure", "review",
                         [f"{x['missing_consumers']} mapped meter(s) lack complete telemetry."],
                         [f"{x['reporting_consumers']} other meter(s) reported, weighing against "
                          "a feeder-wide communications failure."])
            return
        if x.get("high_loss"):
            if all(k in x for k in ("winding_energy", "core_energy", "line_energy", "technical_loss_peak")):
                tx = x["winding_energy"] + x["core_energy"]
                line = x["line_energy"]
                if tx != line:
                    kind = "transformer_technical_loss" if tx > line else "feeder_technical_loss"
                    self.add(kind, "elevated", [
                        f"Modeled technical loss reached {x['technical_loss_peak']:.3g}% of inlet energy "
                        "during a sustained high-loss event.",
                        f"Transformer {tx:.4g} kWh versus feeder {line:.4g} kWh. "
                        "Review the larger modeled component first.",
                    ])
                else:
                    self.limits.append("The modeled components tie. No dominant loss location is supported.")
            else:
                self.limits.append("Incomplete loss decomposition prevents attribution.")
        if "residual" in x and "error_bound" in x:
            self.tested = True
            r, b = x["residual"], x["error_bound"]
            if exceeds(abs(r), b):
                self.add("unexplained_energy_imbalance", "elevated", [
                    f"Signed residual {r:+.5g} kWh exceeds the ±{b:.5g} kWh combined allowance.",
                    f"The possible interval [{r-b:.5g}, {r+b:.5g}] kWh excludes zero.",
                ])
        elif "residual" in x or "error_bound" in x:
            self.limits.append("Need both a synchronized residual and its absolute error bound.")

    def quality(self):
        x = self.x
        self.imbalance()
        if x.get("outside_bounds", 0):
            self.add("meter_inconsistency", "elevated",
                     [f"{x['outside_bounds']} consistency checks exceed the supplied bounds."])
            return
        if x.get("nominal_conflicts", 0):
            self.limits.append("Nominal inconsistencies lack a contradiction beyond measurement "
                               "uncertainty. Verify calibration and resolution.")
            return
        if "true_pf" in x:
            self.tested = True
            if exceeds(QUALITY_POLICY.low_pf, abs(x["true_pf"])):
                evidence = [f"True PF {x['true_pf']:.4g} is below {QUALITY_POLICY.low_pf:g} in magnitude."]
                against = []
                if "displacement_pf" in x and abs(x["displacement_pf"]) >= QUALITY_POLICY.low_pf:
                    against.append(f"Displacement PF {x['displacement_pf']:.4g} is within the screen, "
                                   "weakening a phase-shift explanation.")
                if x.get("reactive", 0) < 0:
                    against.append("Leading reactive power weighs against a lagging inductive load.")
                if exceeds(x.get("reactive_share"), QUALITY_POLICY.reactive_share_pct):
                    evidence.append(f"Reactive share is {x['reactive_share']:.4g}% of fundamental kVA.")
                self.add("poor_power_factor", "elevated", evidence, against)
        distortion = []
        for k, limit in (("voltage", QUALITY_POLICY.voltage_thd_pct),
                         ("current", QUALITY_POLICY.current_thd_pct)):
            if k + "_thd" not in x:
                continue
            if not x.get("waveform_verified") or x.get(k + "_fundamental", 0) <= 0:
                self.limits.append(f"Missing verified sampling or {k} fundamental. THD withheld.")
                continue
            self.tested = True
            value = x[k + "_thd"]
            if exceeds(value, limit):
                distortion.append(f"{k.title()} THD {value:.4g}% exceeds {limit:g}%.")
        if distortion:
            self.add("harmonic_distortion", "elevated", distortion)


def reason(*packets: Packet) -> dict:
    """Run all applicable screens without selecting a single cause or scoring a customer."""
    scope, values = combine(packets)
    review = _Review(scope, values)
    if scope.source == NETWORK:
        review.network()
    elif scope.source == QUALITY:
        review.quality()
    else:
        review.field()
    if review.hypotheses:
        outcome = "hypotheses"
    elif review.limits or not review.tested:
        outcome = "insufficient_evidence"
        if not review.limits:
            review.limits.append("No complete, compatible measurement set for a supported rule.")
    else:
        outcome = "no_rule_triggered"
    units = units_for(scope)
    return dict(scope=scope.record(), outcome=outcome, limitations=review.limits,
                measurements={k: dict(value=v, unit=units[k]) for k, v in values.items()},
                hypotheses=review.hypotheses)
