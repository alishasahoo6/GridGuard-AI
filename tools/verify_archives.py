"""Read-only checks for a fully provisioned GridGuard research workstation.

From the repository root use the application interpreter with
`python -B -m tools.verify_archives`. No model loading, predictions,
study runners, database writes or case-level output.
"""

import csv
from hashlib import file_digest
import json
from pathlib import Path

from src.api.research_artifacts import Archive, DEV, REVIEW, ROOT
from src.diagnostic_validation.study import verify_lock
from src.electrical import archive, quality_snapshot
from src.energy_accounting.feeder_snapshot import read_study
from src.evidence_fusion import archive as fusion

ELECTRICAL = ROOT / "artifacts/electrical-diagnostics"
MQTT = ROOT / "artifacts/mqtt-local"


def check(directory: Path, files: dict[str, str]) -> None:
    """Stream each file. Reject paths outside the manifest directory."""
    base = directory.resolve(strict=True)
    for name, expected in files.items():
        path = (base / name).resolve(strict=True)
        if not path.is_relative_to(base):
            raise ValueError("Unexpected manifest path")
        with path.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Checksum mismatch in {directory.name} at entry {name}")


def verify_research() -> None:
    store = Archive()
    check(ROOT, store.expected)  # Also verifies the pinned 7.8 record and 7.7 lock.
    tables = json.loads(store.read(f"{DEV}/verification.json"))["tables"]
    check(ROOT / DEV, tables)
    counts = store.review["row_counts"]
    for table, expected in counts.items():
        with (ROOT / REVIEW / f"{table}.csv").open(encoding="utf-8-sig", newline="") as stream:
            if sum(1 for _ in csv.DictReader(stream)) != expected:
                raise ValueError(f"Final table count mismatch in {table}")
    print(f"Research lock, {len(store.expected)} pins, {len(tables)} development tables, "
          f"{sum(counts.values())} rows in {len(counts)} final tables")


def verify_electrical() -> None:
    field = archive.read_summary()
    manifest = json.loads((archive.ARCHIVE / "manifest.json").read_bytes())
    check(archive.ARCHIVE, {"representative_cases.json": manifest["cases_sha256"]})
    check(ROOT / "artifacts/ml-research/phase-6-4b-input",
          {f"{name}.csv": digest for name, digest in field["input_sha256"].items()})
    feeder = read_study()
    measured = quality_snapshot.read_snapshot(quality_snapshot.FIELD)
    synthetic = quality_snapshot.read_snapshot(quality_snapshot.SYNTHETIC)
    if measured["input_sha256"] != field["input_sha256"]:
        raise ValueError("CEEW source hashes disagree")
    check(quality_snapshot.DIRECTORY, {
        "deviation_events.csv.gz": measured["events_sha256"],
        "synthetic_waveforms.csv": synthetic["waveform_sha256"],
    })
    ranked = fusion.summary()  # Checks the 9.1 source database and all 9.2 ledgers.
    lock = verify_lock()
    replay = ELECTRICAL / "phase-10-1/replay/transport.json"
    if json.loads(replay.read_bytes())["validation_lock"] != lock:
        raise ValueError("Telemetry replay refers to another diagnostic lock")
    print(f"CEEW inputs, events and cases, {len(feeder['scenarios'])} feeder and "
          f"{len(synthetic['scenarios'])} power quality simulations, "
          f"{len(ranked['groups'])} ranked groups, diagnostic lock")


def verify_manifests(directory: Path, expected_count: int) -> None:
    manifests = sorted(directory.glob("*/manifest.json"))
    if len(manifests) != expected_count:
        raise ValueError(f"Expected {expected_count} archived manifests in {directory.name}")
    count = 0
    for path in manifests:
        files = json.loads(path.read_bytes())
        if not files:
            raise ValueError("Empty manifest")
        check(path.parent, files)
        count += len(files)
    print(f"{directory.name} verified {count} files against {len(manifests)} local manifests")


if __name__ == "__main__":
    verify_research()
    verify_electrical()
    verify_manifests(ELECTRICAL / "phase-9-3", 3)
    verify_manifests(ELECTRICAL / "phase-10-1", 2)
    verify_manifests(MQTT / "phase-10-3", 3)
    verify_manifests(MQTT / "phase-10-5", 19)
