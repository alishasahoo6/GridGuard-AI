"""Local snapshot reader. Never import the generator or evaluate simulations from the API."""
from hashlib import sha256
import json
from pathlib import Path

from src.electrical.energy import Source


DIRECTORY = Path(__file__).resolve().parents[2] / "artifacts/electrical-diagnostics/phase-8-3"
SCHEMA = "gridguard-feeder-study-v1"
SOURCE = Source.TRANSFORMER_DEMO.value


def read_study(directory: Path = DIRECTORY) -> dict:
    manifest = json.loads((directory / "validation.json").read_bytes())
    raw = (directory / "study.json").read_bytes()
    if sha256(raw).hexdigest() != manifest["sha256"]:
        raise ValueError("Feeder study checksum mismatch")
    result = json.loads(raw)
    if (result["schema"] != SCHEMA or manifest["schema"] != SCHEMA or result["source"] != SOURCE
            or manifest["source"] != SOURCE or result["is_simulated"] is not True
            or not result["scenarios"] or set(result["scenarios"]) != set(manifest["validation"])):
        raise ValueError("Unexpected feeder snapshot")
    for name, record in result["scenarios"].items():
        if (record["network"]["transformer"]["source"] != SOURCE
                or record["validation"] != manifest["validation"][name]
                or record["validation"]["passed"] is not True
                or record["summary"]["intervals"] != len(record["intervals"])
                or any(event["source"] != SOURCE for event in record["events"])):
            raise ValueError("Expected validated simulation evidence")
        for row in record["intervals"]:
            meters = [row["inlet"], *row["consumers"]]
            balance = row["accounting"]["balance"]
            if (row["secondary"]["output"]["source"] != SOURCE
                    or (balance is not None and balance["source"] != SOURCE)
                    or any(meter["window"]["source"] != SOURCE for meter in meters)):
                raise ValueError("Mixed meter evidence")
    return result
