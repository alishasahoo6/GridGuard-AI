"""Offline preprocessing for pinned CEEW v2.0 files. No SGCC inputs."""

import argparse
import hashlib
import json
from pathlib import Path
import re
from time import perf_counter

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
DOI = "10.7910/DVN/GOCHJH"
API = "https://dataverse.harvard.edu/api/access/datafile/"
SCHEMA = "ceew-meter-day-v1"
FILES = {
    "bareilly": {"daily": 5425327, "interval": 5425325},
    "mathura": {"daily": 5425326, "interval": 5425312},
}
FIELDS = {
    "x_Timestamp": "timestamp", "t_kWh": "energy_kwh", "z_Avg Voltage (Volt)": "voltage_v",
    "z_Avg Current (Amp)": "current_a", "y_Freq (Hz)": "frequency_hz", "meter": "meter",
}
CHANNELS = ["energy_kwh", "voltage_v", "current_a", "frequency_hz"]
KEY = ["meter", "timestamp"]
DAY_KEY = ["meter", "date"]
SLOTS = 480
AGREEMENT_KWH = .001
BITS = {
    "invalid_meter": 1, "invalid_timestamp": 2, "off_grid_timestamp": 4,
    "duplicate_key": 8, "conflicting_key": 16, "missing_channel": 32,
    "malformed_channel": 64, "negative_channel": 128, "zero_energy": 256,
    "candidate_interruption": 512, "voltage_outside_screening_band": 1024,
    "frequency_outside_screening_band": 2048, "zero_energy_with_positive_voltage": 4096,
    "inconsistent_electrical_channels": 8192,
}


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")


def checksums(path):
    md5 = hashlib.md5()
    sha = hashlib.sha256()
    size = 0
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            md5.update(chunk)
            sha.update(chunk)
            size += len(chunk)
    return {"bytes": size, "md5": md5.hexdigest(), "sha256": sha.hexdigest()}


def verify_sources(directory):
    release_path = directory / "release.json"
    release = json.loads(release_path.read_text(encoding="utf-8"))["data"]
    if (release["datasetPersistentId"] != f"doi:{DOI}" or release["versionNumber"] != 2
            or release["versionMinorNumber"] != 0 or release["license"]["rightsIdentifier"] != "CC0-1.0"):
        raise ValueError("Unexpected dataset identifier, version or license")
    catalog = {entry["dataFile"]["id"]: entry["dataFile"] for entry in release["files"]
               if not entry["restricted"]}
    sources = {}
    for district, roles in FILES.items():
        for role, identifier in roles.items():
            entry = catalog[identifier]
            name = f"{district}_{role}"
            actual = checksums(directory / f"{name}.csv")
            if actual["bytes"] != entry["originalFileSize"] or actual["md5"] != entry["checksum"]["value"]:
                raise ValueError(f"Original CSV differs from Dataverse checksum for {name}")
            sources[name] = {
                **actual, "id": identifier, "url": f"{API}{identifier}?format=original",
                "original_filename": entry["originalFileName"], "catalog_checksum": entry["checksum"],
            }
    if sum(entry["bytes"] for entry in sources.values()) > 250_000_000:
        raise ValueError("Source files exceed approved download budget")
    return {"doi": DOI, "version": "2.0", "license": release["license"],
            "metadata": checksums(release_path), "files": sources}


def meter_valid(values, district):
    prefix = {"bareilly": "BR", "mathura": "MH"}[district]
    return values.str.fullmatch(fr"{prefix}[0-9]+", na=False)


def normalize_intervals(frame, district):
    if set(frame.columns) != set(FIELDS):
        raise ValueError(f"Unexpected interval header: {list(frame.columns)}")
    frame = frame.rename(columns=FIELDS).reset_index(drop=True)
    frame["timestamp"] = pd.to_datetime(frame.timestamp, format="ISO8601", errors="coerce")
    if isinstance(frame.timestamp.dtype, pd.DatetimeTZDtype) or not pd.api.types.is_datetime64_any_dtype(frame.timestamp):
        raise ValueError("Expected offset-naive timestamps")
    frame["meter"] = frame.meter.astype("string").str.strip()
    bad_meter = ~meter_valid(frame.meter, district)
    bad_time = frame.timestamp.isna()
    off_grid = ~bad_time & frame.timestamp.ne(frame.timestamp.dt.floor("3min"))
    flags = np.zeros(len(frame), dtype=np.uint16)

    def mark(flag, mask):
        flags[mask.to_numpy(dtype=bool)] |= BITS[flag]

    mark("invalid_meter", bad_meter)
    mark("invalid_timestamp", bad_time)
    mark("off_grid_timestamp", off_grid)
    for channel in CHANNELS:
        source = frame[channel]
        blank = source.isna() | source.astype("string").str.strip().isin(["", "NA", "NaN", "nan", "NULL"])
        values = pd.to_numeric(source, errors="coerce").astype(float)
        malformed = ~blank & ~np.isfinite(values)
        mark("missing_channel", blank)
        mark("malformed_channel", malformed)
        mark("negative_channel", values.lt(0))
        frame[channel] = values.where(np.isfinite(values))

    mark("zero_energy", frame.energy_kwh.eq(0))
    mark("zero_energy_with_positive_voltage", frame.energy_kwh.eq(0) & frame.voltage_v.gt(0))
    mark("candidate_interruption", frame[CHANNELS].eq(0).all(axis=1))
    mark("voltage_outside_screening_band", frame.voltage_v.gt(0) & ~frame.voltage_v.between(207, 253))
    mark("frequency_outside_screening_band", frame.frequency_hz.gt(0) & ~frame.frequency_hz.between(45, 55))
    mark("inconsistent_electrical_channels",
         (frame.voltage_v.eq(0) & (frame.current_a.gt(0) | frame.energy_kwh.gt(0) | frame.frequency_hz.gt(0)))
         | (frame.voltage_v.gt(0) & frame.frequency_hz.eq(0)))
    usable_key = ~(bad_meter | bad_time | off_grid)
    eligible = frame.loc[usable_key, KEY + CHANNELS]
    duplicated = eligible.duplicated(KEY, keep=False)
    repeats = eligible.loc[duplicated]
    variants = repeats.drop_duplicates(KEY + CHANNELS)
    conflict_keys = variants.loc[variants.duplicated(KEY, keep=False), KEY].drop_duplicates()
    conflict_rows = repeats.index[pd.MultiIndex.from_frame(repeats[KEY]).isin(
        pd.MultiIndex.from_frame(conflict_keys)
    )]
    flags[repeats.index.to_numpy()] |= BITS["duplicate_key"]
    flags[conflict_rows.to_numpy()] |= BITS["conflicting_key"]
    frame["flags"] = flags
    canonical = eligible.loc[~eligible.index.isin(conflict_rows)].drop_duplicates(KEY).index
    keep = frame.index.isin(canonical)
    overlay = pd.DataFrame({"source_record": np.arange(1, len(frame) + 1),
                            "flags": flags, "used_for_rollup": keep})
    observed = frame.loc[usable_key, KEY]
    return frame.loc[canonical], observed, overlay, {
        "source_rows": len(frame), "canonical_rows": len(canonical),
        "exact_duplicate_extras_removed": len(eligible) - len(conflict_rows) - len(canonical),
        "conflicting_keys": len(conflict_keys),
        "flags_source_rows": {name: int(np.count_nonzero(flags & bit)) for name, bit in BITS.items()},
        "meters": int(observed.meter.nunique()),
        "off_grid_or_invalid_key_rows": int((~usable_key).sum()),
    }


def daily_rollup(intervals, observed):
    intervals = intervals.sort_values(KEY).copy()
    intervals["date"] = intervals.timestamp.dt.normalize()
    for field in ("candidate_interruption", "zero_energy", "zero_energy_with_positive_voltage"):
        intervals[field] = (intervals["flags"] & BITS[field]).ne(0)
    intervals[CHANNELS] = intervals[CHANNELS].where(intervals[CHANNELS].ge(0))
    grouped = intervals.groupby(DAY_KEY, sort=True)
    daily = grouped.agg(
        observed_slots=("timestamp", "size"), valid_energy_slots=("energy_kwh", "count"),
        candidate_interruption_slots=("candidate_interruption", "sum"),
        zero_energy_slots=("zero_energy", "sum"),
        zero_energy_energized_slots=("zero_energy_with_positive_voltage", "sum"),
    )
    daily["observed_energy_kwh"] = grouped.energy_kwh.sum(min_count=1)
    for field in CHANNELS[1:]:
        stats = grouped[field].agg(["count", "mean", "min", "max", "std"])
        daily = daily.join(stats.add_prefix(f"{field}_"))
    bounds = observed.groupby("meter").timestamp.agg(["min", "max"])
    full = [(meter, day) for meter, row in bounds.iterrows()
            for day in pd.date_range(row["min"].normalize(), row["max"].normalize())]
    daily = daily.reindex(pd.MultiIndex.from_tuples(full, names=DAY_KEY))
    counts = [name for name in daily if name.endswith(("_slots", "_count"))]
    daily[counts] = daily[counts].fillna(0).astype(int)
    daily["source_slots"] = observed.drop_duplicates(KEY).assign(
        date=lambda frame: frame.timestamp.dt.normalize()
    ).groupby(DAY_KEY).size().reindex(daily.index, fill_value=0)
    daily["missing_telemetry_slots"] = SLOTS - daily.source_slots
    daily["conflict_slots"] = daily.source_slots - daily.observed_slots
    daily["energy_coverage"] = daily.valid_energy_slots / SLOTS
    daily["complete_energy_kwh"] = daily.observed_energy_kwh.where(daily.valid_energy_slots.eq(SLOTS))
    dates = intervals.groupby("meter").timestamp.diff().dt.total_seconds().dropna()
    cadence = {
        "consecutive_180s_pairs": int(dates.eq(180).sum()),
        "long_gap_pairs": int(dates.gt(180).sum()),
        "expected_slots": len(daily) * SLOTS,
        "missing_telemetry_slots": int(daily.missing_telemetry_slots.sum()),
        "conflict_slots": int(daily.conflict_slots.sum()),
        "candidate_interruption_slots": int(daily.candidate_interruption_slots.sum()),
        "days": len(daily), "complete_energy_days": int(daily.valid_energy_slots.eq(SLOTS).sum()),
        "fully_missing_days": int(daily.source_slots.eq(0).sum()),
        "first_day": daily.index.get_level_values("date").min().date().isoformat(),
        "last_day": daily.index.get_level_values("date").max().date().isoformat(),
    }
    return daily, cadence


def published_daily(path, district):
    frame = pd.read_csv(path, dtype={"meter": "string"})
    if set(frame.columns) != {"meter", "Date", "t_kWh"}:
        raise ValueError("Unexpected daily aggregate schema")
    frame["meter"] = frame.meter.str.strip()
    frame["date"] = pd.to_datetime(frame.Date, format="ISO8601", errors="coerce").dt.normalize()
    valid = meter_valid(frame.meter, district) & frame.date.notna()
    values = pd.to_numeric(frame.t_kWh, errors="coerce").astype(float)
    frame["published_energy_kwh"] = values.where(np.isfinite(values) & values.ge(0))
    selected = frame.loc[valid, DAY_KEY + ["published_energy_kwh"]]
    unique = selected.drop_duplicates()
    conflicts = unique.duplicated(DAY_KEY, keep=False)
    return unique.loc[~conflicts].set_index(DAY_KEY), {
        "source_rows": len(frame), "invalid_keys": int((~valid).sum()),
        "duplicate_extras": len(selected) - len(unique),
        "conflicting_keys": int(unique.loc[conflicts, DAY_KEY].drop_duplicates().shape[0]),
        "invalid_energy_rows": int(frame.published_energy_kwh.isna().sum()),
    }


def reconcile(daily, published):
    comparison = daily[["valid_energy_slots", "observed_energy_kwh", "complete_energy_kwh"]].join(
        published, how="outer"
    )
    comparison["absolute_difference_kwh"] = (comparison.observed_energy_kwh - comparison.published_energy_kwh).abs()
    complete = comparison.valid_energy_slots.eq(SLOTS)
    difference = comparison.absolute_difference_kwh
    matched = complete & difference.notna()
    partial = comparison.valid_energy_slots.between(1, SLOTS - 1) & difference.notna()
    agreement = difference.le(AGREEMENT_KWH)
    count = int(matched.sum())
    rate = float(agreement[matched].mean()) if count else None
    # Preregistered evidence gate for interval energy semantics in this district.
    gate = count >= 30 and rate is not None and rate >= .95
    return comparison, {
        "complete_paired_days": count, "complete_agree_days": int((matched & agreement).sum()),
        "complete_agreement_fraction": rate, "complete_mae_kwh": float(difference[matched].mean()) if count else None,
        "partial_paired_days": int(partial.sum()), "partial_agree_days": int((partial & agreement).sum()),
        "publication_keys_outside_interval_span": int(comparison.valid_energy_slots.isna().sum()),
        "tolerance_kwh": AGREEMENT_KWH, "power_semantics_gate_passed": gate,
    }


def plan_splits(daily, district):
    keys = daily.reset_index()[DAY_KEY].copy()
    calendar = pd.DatetimeIndex(keys.date.unique()).sort_values()
    if len(calendar) < 10:
        raise ValueError("Insufficient calendar span for chronological split")
    validation, test = calendar[int(len(calendar) * .60)], calendar[int(len(calendar) * .80)]
    keys["chronological"] = np.select(
        [keys.date.lt(validation), keys.date.lt(test)], ["train", "validation"], default="test"
    )
    meters = sorted(keys.meter.unique(),
                    key=lambda meter: hashlib.sha256(f"42:{district}:{meter}".encode()).hexdigest())
    group_size = max(1, len(meters) // 5)
    keys["household_grouped"] = "excluded"
    keys.loc[keys.meter.isin(meters[:group_size]) & keys.chronological.eq("test"), "household_grouped"] = "test"
    keys.loc[keys.meter.isin(meters[group_size:2 * group_size]) & keys.chronological.eq("validation"),
             "household_grouped"] = "validation"
    keys.loc[keys.meter.isin(meters[2 * group_size:]) & keys.chronological.eq("train"), "household_grouped"] = "train"
    return keys, {"validation_start": validation.date().isoformat(), "test_start": test.date().isoformat(),
                  "meter_groups": len(meters), "household_identity": "meter proxy; replacement mapping unavailable",
                  "chronological_counts": keys.chronological.value_counts().to_dict(),
                  "grouped_counts": keys.household_grouped.value_counts().to_dict()}


def run(source, destination):
    started = perf_counter()
    provenance = verify_sources(source)
    destination.mkdir(parents=True, exist_ok=False)
    write_json(destination / "provenance.json", {
        **provenance, "schema": SCHEMA, "pandas": pd.__version__, "numpy": np.__version__,
        "pipeline": checksums(Path(__file__)), "quality_bits": BITS,
        "timestamps": "offset-naive source calendar; Asia/Kolkata unconfirmed",
        "candidate_interruption": "observed zero energy, voltage, current and frequency; unconfirmed",
        "cadence_seconds": 180, "power_gate": ">=30 complete pairs and >=95% agree within 0.001 kWh",
    })
    results = {}
    for district in FILES:
        raw = pd.read_csv(source / f"{district}_interval.csv", dtype={"meter": "string"}, low_memory=False)
        canonical, observed, overlay, quality = normalize_intervals(raw, district)
        del raw
        daily, cadence = daily_rollup(canonical, observed)
        del canonical, observed
        publication, publication_audit = published_daily(source / f"{district}_daily.csv", district)
        comparisons, agreement = reconcile(daily, publication)
        if agreement["power_semantics_gate_passed"]:
            hours = daily.valid_energy_slots.replace(0, np.nan) * .05
            daily["observed_interval_average_kw"] = daily.observed_energy_kwh / hours
            daily["complete_day_average_kw"] = daily.complete_energy_kwh / 24
        else:
            daily["observed_interval_average_kw"] = np.nan
            daily["complete_day_average_kw"] = np.nan
        splits, split_audit = plan_splits(daily, district)
        daily.to_csv(destination / f"{district}_features.csv")
        overlay.loc[overlay["flags"].ne(0)].to_csv(
            destination / f"{district}_interval_quality.csv.gz", index=False
        )
        comparisons.to_csv(destination / f"{district}_reconciliation.csv")
        splits.to_csv(destination / f"{district}_splits.csv", index=False)
        results[district] = dict(interval_quality=quality, daily=cadence, publication=publication_audit,
                                 reconciliation=agreement, proposed_splits=split_audit)
        print(f"{district}: {quality['source_rows']} interval rows, {cadence['days']} meter-days", flush=True)
    write_json(destination / "results.json", {"districts": results, "seconds": perf_counter() - started})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default="phase-6-4b-preprocessing")
    args = parser.parse_args()
    if not re.fullmatch(r"phase-6-4b-[A-Za-z0-9_-]+", args.run_id) or args.run_id == "phase-6-4b-input":
        parser.error("Use a new phase-6-4b- run ID")
    research = ROOT / "artifacts" / "ml-research"
    run(research / "phase-6-4b-input", research / args.run_id)


if __name__ == "__main__":
    main()
