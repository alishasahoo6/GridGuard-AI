"""Checksummed, separate field and synthetic power quality snapshots. No simulation imports."""
import hashlib
import json
from pathlib import Path

from .archive import SOURCES


DIRECTORY = Path(__file__).resolve().parents[2] / "artifacts/electrical-diagnostics/phase-8-4"
FIELD = "ceew_pilots"
SYNTHETIC = "simulated_power_quality"
SCHEMA = "power-quality-v1"


def save_snapshot(path, report):
    payload = json.dumps(report, indent=2, allow_nan=False, sort_keys=True).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(payload)
    temp.replace(path)
    path.with_suffix(".sha256").write_text(digest, encoding="ascii")
    return digest


def read_snapshot(source: str, directory: Path = DIRECTORY) -> dict:
    path = directory / {FIELD: "field.json", SYNTHETIC: "simulations.json"}[source]
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != path.with_suffix(".sha256").read_text(encoding="ascii"):
        raise ValueError("Power quality checksum mismatch")
    result = json.loads(raw)
    if (result["schema"] != SCHEMA or result["source"] != source
            or result["is_simulated"] is not (source == SYNTHETIC)):
        raise ValueError("Unexpected evidence source")
    if source == FIELD:
        districts = result["districts"]
        if (set(districts) != set(SOURCES) or "scenarios" in result
                or any(districts[k]["source"] != v.value for k, v in SOURCES.items())):
            raise ValueError("Expected CEEW field evidence")
    else:
        if ("districts" in result or not result["scenarios"] or
                any(row["source"] != SYNTHETIC or row["validated"] is not True
                    for row in result["scenarios"].values())):
            raise ValueError("Expected validated simulations")
    return result
