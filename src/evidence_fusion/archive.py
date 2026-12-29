"""Read-only access to the ranking study and the exact reasoning snapshot it evaluated."""
from dataclasses import asdict, replace
from functools import lru_cache
from hashlib import sha256
import json

from src.electrical.archive import sha256 as file_hash
from src.fault_reasoning import archive as reasoning
from src.fault_reasoning.model import SOURCES_BY_GROUP

from .engine import rank_case
from .rubric import DEFAULT


DIRECTORY = reasoning.DIRECTORY.parent / "phase-9-2"
SCHEMA = "electrical-fusion-v1"
NOTICE = ("Evidence points order engineering checks within one case. Severity is separate. "
          "Ranks are neither probabilities nor confirmation of a fault or theft.")
VARIANTS = {
    "no_persistence": replace(DEFAULT, persistence_minutes=None),
    "one_hour": replace(DEFAULT, persistence_minutes=60),
    "no_contradiction_cost": replace(DEFAULT, contradiction_cost=0),
    "no_missing_cost": replace(DEFAULT, missing_cost=0),
    "fourfold_bound": replace(DEFAULT, residual_multiple=4),
}


def policies():
    return {name: asdict(policy) for name, policy in dict(default=DEFAULT, **VARIANTS).items()}


@lru_cache(maxsize=8)
def _verify(path, modified, size, expected):
    if file_hash(path) != expected:
        raise ValueError("Ranking ledger checksum mismatch")


def summary(directory=DIRECTORY):
    raw = (directory / "summary.json").read_bytes()
    if sha256(raw).hexdigest() != (directory / "summary.sha256").read_text(encoding="ascii"):
        raise ValueError("Ranking study checksum mismatch")
    study = json.loads(raw)
    prior = reasoning.summary(reasoning.DIRECTORY)
    if (study["schema"] != SCHEMA or study["policies"] != policies()
            or study["case_sha256"] != prior["case_sha256"] or study["sources"] != SOURCES_BY_GROUP
            or set(study["groups"]) != set(SOURCES_BY_GROUP)):
        raise ValueError("Incompatible evidence or policy")
    for group, data in study["groups"].items():
        if data["cases"] != prior["groups"][group]["cases"]:
            raise ValueError("Incomplete ranking study")
        path = directory / (group + ".csv.gz")
        stat = path.stat()
        _verify(path, stat.st_mtime_ns, stat.st_size, data["ledger_sha256"])
    return study


def ranked_page(group, **filters):
    """Project only an authorized, bounded page from the verified Phase 9.1 database."""
    result = reasoning.page(reasoning.DIRECTORY, group, **filters)
    result["cases"] = [rank_case(case) for case in result["cases"]]
    return result
