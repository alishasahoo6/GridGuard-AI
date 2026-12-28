"""Read-only Phase 8.1 inventory. Prints only aggregate counts, never IDs or outcomes."""
from collections import Counter
import csv
from datetime import datetime
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from src.detection.research_phase_6_4b import AGREEMENT_KWH, verify_sources

from .energy import Source
from .physics import active_energy_kwh
from .telemetry import ceew_interval


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "artifacts" / "ml-research" / "phase-6-4b-input"


def daily_inventory(path: Path, date_format: str, label: str) -> dict:
    """Check dates and count raw daily readings independently of their label."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        header = next(csv.reader(handle))
    columns = [c for c in header if c not in {"CONS_NO", label}]
    dates = sorted(datetime.strptime(c, date_format).date() for c in columns)
    if len(set(dates)) != len(dates) or len(header) != len(columns) + 2:
        raise ValueError("Unexpected daily file layout")
    counts = Counter(date_columns=len(columns), absent_dates=(dates[-1] - dates[0]).days + 1 - len(dates))
    for chunk in pd.read_csv(path, usecols=["CONS_NO", *columns], chunksize=1000,
                             dtype={"CONS_NO": "string"}):
        keep = chunk["CONS_NO"].fillna("").str.strip().ne("")
        counts["excluded_no_id"] += int((~keep).sum())
        values = chunk.loc[keep, columns].to_numpy(dtype=float)
        counts["rows"] += len(values)
        counts["missing"] += int(np.isnan(values).sum())
        counts["zero"] += int((values == 0).sum())
        counts["negative"] += int((values < 0).sum())
    return {**counts, "unit_verified": False}


def ceew_inventory(directory: Path, district: str, source: Source, prior: dict) -> dict:
    """Check every pilot slot, then compare re-integrated complete days to the publication."""
    if not prior["reconciliation"]["power_semantics_gate_passed"]:
        raise ValueError("Phase 6.4B energy interpretation unverified")
    published = {}
    with (directory / f"{district}_daily.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            key = row["meter"], datetime.fromisoformat(row["Date"]).date()
            if key in published:
                raise ValueError("Duplicate published meter-day")
            published[key] = float(row["t_kWh"])
    flags, slots, totals, valid = Counter(), {}, Counter(), Counter()
    ranges = {}
    with (directory / f"{district}_interval.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle)
        if next(rows) != ["x_Timestamp", "t_kWh", "z_Avg Voltage (Volt)", "z_Avg Current (Amp)",
                          "y_Freq (Hz)", "meter"]:
            raise ValueError("Unexpected pilot columns")
        for stamp, energy, volts, amps, hz, meter in rows:
            t = datetime.fromisoformat(stamp)
            sample = ceew_interval(source=source, meter=meter, timestamp=t, energy_kwh=energy,
                                   mean_voltage_v=volts, mean_current_a=amps, frequency_hz=hz,
                                   energy_semantics_verified=True)
            flags.update(sample.flags)
            date = t.date()
            key = meter, date
            slot = 1 << (t.hour * 20 + t.minute // 3)
            if slots.get(key, 0) & slot:
                raise ValueError("Duplicate interval in pinned pilot")
            slots[key] = slots.get(key, 0) | slot
            first, last = ranges.get(meter, (date, date))
            ranges[meter] = min(first, date), max(last, date)
            recovered = active_energy_kwh(sample.power.active_kw, 180)
            if recovered is not None:
                if not math.isclose(recovered, sample.energy_kwh, rel_tol=1e-12):
                    raise ValueError("Interval kWh round trip failed")
                totals[key] += recovered
                valid[key] += 1
    expected = sum(((last - first).days + 1) * 480 for first, last in ranges.values())
    observed = sum(mask.bit_count() for mask in slots.values())
    complete = [key for key in slots if valid[key] == 480]
    agree = sum(key in published and abs(totals[key] - published[key]) <= AGREEMENT_KWH
                for key in complete)
    if (observed != prior["interval_quality"]["canonical_rows"]
            or expected != prior["daily"]["expected_slots"]
            or len(complete) != prior["daily"]["complete_energy_days"]
            or agree != prior["reconciliation"]["complete_agree_days"]):
        raise ValueError("Pilot aggregate reconciliation changed")
    return dict(meters=len(ranges), observed_slots=observed, missing_slots=expected - observed,
                valid_kw=sum(valid.values()), complete_days=len(complete), agreed_days=agree,
                flags=dict(sorted(flags.items())))


def main():
    saved = PILOT.parent / "phase-6-4b-preprocessing"
    provenance = json.loads((saved / "provenance.json").read_text(encoding="utf-8"))
    prior = json.loads((saved / "results.json").read_text(encoding="utf-8"))["districts"]
    files = verify_sources(PILOT)["files"]
    if any(info["sha256"] != provenance["files"][name]["sha256"] for name, info in files.items()):
        raise ValueError("Archive differs from the reconciled pilot")
    raw = ROOT / "data" / "raw"
    report = {
        "sgcc": daily_inventory(raw / "data.csv", "%Y/%m/%d", "FLAG"),
        "external_b": daily_inventory(raw / "Electricity_Theft_Data.csv", "%d-%m-%y", "CHK_STATE"),
        "bareilly": ceew_inventory(PILOT, "bareilly", Source.CEEW_BAREILLY, prior["bareilly"]),
        "mathura": ceew_inventory(PILOT, "mathura", Source.CEEW_MATHURA, prior["mathura"]),
    }
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
