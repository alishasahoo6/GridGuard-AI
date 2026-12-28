"""Engineering review guidance. Missing items are independent checks absent from these sources."""
from src.electrical.diagnostics import GUIDANCE, INTERRUPTION, RECOVERY, SUPPLY, GAP
from src.energy_accounting.feeder_events import CHECKS


def _guide(missing, alternatives, check):
    return dict(missing_measurements=missing, alternative_explanations=alternatives,
                engineering_verification=check)


GUIDES = {
    "supply_interruption": _guide(
        ["Independent bus voltage", "Meter power-down log"],
        ["Recorder zero-fill", "Meter reset or disconnection"], GUIDANCE[INTERRUPTION][1]),
    "supply_recovery": _guide(
        ["Power-up log", "Sustained voltage after the transition"],
        ["Recorder restart", "Resumption of sensor reporting"], GUIDANCE[RECOVERY][1]),
    "undervoltage": _guide(
        ["Calibrated terminal RMS voltage", "Upstream voltage at the same time"],
        ["Load-dependent voltage drop", "Voltage channel scaling error"], GUIDANCE["undervoltage"][1]),
    "overvoltage": _guide(
        ["Calibrated terminal RMS voltage", "Transformer tap history"],
        ["Light-load voltage rise", "Sensor gain or export scaling error"], GUIDANCE["overvoltage"][1]),
    "frequency_deviation": _guide(
        ["Independent frequency trace", "Instrument quality codes"],
        ["Weak voltage signal", "Frequency estimator error"], GUIDANCE["low_frequency"][1]),
    "abnormal_loading": _guide(
        ["Temperature history", "Independent current trace"],
        ["Temporary load change", "Current transducer scaling error"], CHECKS["sustained_overload"]),
    "phase_overload": _guide(
        ["Winding temperature", "Protection history"],
        ["Uneven load allocation", "Current transformer ratio error"], CHECKS["sustained_overload"]),
    "transformer_technical_loss": _guide(
        ["Independent input and secondary loss test", "Winding temperature"],
        ["Incorrect winding resistance", "Excitation outside model assumptions"], CHECKS["high_technical_loss"]),
    "feeder_technical_loss": _guide(
        ["Receiving-bus measurement", "Temperature-adjusted conductor resistance"],
        ["Incorrect conductor length", "Unmodeled neutral or branch paths"], CHECKS["high_technical_loss"]),
    "phase_imbalance": _guide(
        ["Phase angles", "Independent phase-resolved measurements"],
        ["Unequal phase loading", "Channel assignment or scaling mismatch"],
        "Verify phase labels and compare simultaneous phase and neutral measurements."),
    "poor_power_factor": _guide(
        ["Independent calibrated power analyzer", "Load duty history"],
        ["Reactive demand", "Distortion current", "Voltage and current channel misalignment"],
        "Compare true and displacement PF on synchronized waveforms. Check harmonic content before correction."),
    "harmonic_distortion": _guide(
        ["Independent spectrum at the same bus", "Upstream spectrum"],
        ["Nonlinear load", "Upstream distortion", "Sampling or instrument error"],
        "Verify the sampling chain, harmonic spectrum and upstream reference using a power-quality recorder."),
    "meter_inconsistency": _guide(
        ["Calibrated reference meter", "Channel timing and quality codes"],
        ["Different integration windows", "Resolution or zero suppression", "Scaling error"], GUIDANCE[SUPPLY][1]),
    "communication_failure": _guide(
        ["Packet acknowledgements", "Meter uptime", "Local supply log"],
        ["Power loss at a meter", "Incomplete export", "Collection service interruption"], GUIDANCE[GAP][1]),
    "unexplained_energy_imbalance": _guide(
        ["Independent boundary audit", "Calibration and loss-model checks"],
        ["Incorrect service mapping", "Meter bias", "Unmodeled physical losses"],
        "Check the signed residual against the error bounds, then verify meter ratios, clocks and the roster."),
}
