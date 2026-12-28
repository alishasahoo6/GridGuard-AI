"""Read only pinned research outputs. No model deserialization or evaluation imports."""
import csv
from functools import cached_property
import hashlib
import io
import json
from pathlib import Path
from typing import get_args

import numpy as np

from src.api import research_schemas as schema


ROOT = Path(__file__).resolve().parents[2]
BASE = "artifacts/ml-research"
DEV = f"{BASE}/phase-7-3b-masked"
DEV_BUDGETS = f"{BASE}/phase-7-4-errors/budgets.csv"
FINAL = f"{BASE}/phase-7-7-final"
REVIEW = f"{BASE}/phase-7-8-evaluation"
VERIFICATION = f"{REVIEW}/verification.json"
LOCK = "config/phase_7_7_frozen.json"

# The accepted 7.8 verification record pins the 7.7 lock, panels and final tables.
# The lock also pins 7.3B verification, row orders, intact and recent90 scores.
# Pin the other saved development stresses and budget table separately here.
PINS = {
    VERIFICATION: "f53179b1fe05687bdcfa599d66df5d968827bc116329c0f46d3db7ed5ab68a16",
    DEV_BUDGETS: "677b583d329cd0c43f251495b321e9ae88ce43481afeea76f9f6149c5155bcfe",
    f"{DEV}/year/predictions/recent7.npz": "1b6ee3dcdee2b7bac9ca29130fe32f5616cd44b553e424f9dd29f64925e8552f",
    f"{DEV}/year/predictions/recent30.npz": "b22671a1169600e1feb04f44c39954c45bc01babe2e38988011a5f68df00fc2b",
    f"{DEV}/year/predictions/recent60.npz": "36d1a7071f0afa4d7ed42b1f0996b6fcdf84ad145a214ebb0715810753823a6d",
    f"{DEV}/common/predictions/recent7.npz": "a2ad9f383a9d827e65def96dd78aa53f21da9150a6aace39349ccd0d285afd48",
    f"{DEV}/common/predictions/recent30.npz": "0f4a7c3dbc07f2a98c34131a03370bd2ec7d14bfdfae43177dcaaa38dddb1cbb",
    f"{DEV}/common/predictions/recent60.npz": "8255f7b42334dae7fdb940078c12cc977a7482a994fca03ada493b0585c1ac50",
    f"{DEV}/common/predictions/early90.npz": "27e879503f49ae0c2787c95548966cdf44f86312c160927a09c1ed4e1b0699c9",
}

COHORTS = {365: "year", 1035: "common"}
DEV_KEYS = {
    365: {"rocket": "rocket", "clean": "blend_clean", "robust": "blend_augmented"},
    1035: {"rocket": "rocket", "clean": "blend_stats", "robust": "blend_augmented"},
}
HELD_OUT = {"fold_0": "12", "fold_1": "02", "fold_2": "01"}


def panel(track: schema.Track) -> schema.Panel:
    cohort, days = track.split("_")
    external = cohort == "external"
    scenarios = [s for s in get_args(schema.Scenario) if s != "early90" or days == "1035"]
    return schema.Panel(
        track=track, history_days=int(days), scenarios=scenarios,
        stage="development" if cohort == "development" else "final",
        source="External B" if external else "SGCC", proxy="CHK_STATE" if external else "FLAG",
    )


class Archive:
    """One request's verification chain. Hash exactly the bytes parsed and returned."""

    def __init__(self):
        self.used = {}

    # Resolve pins lazily so invalid selections never touch the private archive.
    @cached_property
    def review(self):
        return json.loads(self._checked(VERIFICATION, PINS[VERIFICATION]))

    @cached_property
    def lock(self):
        return json.loads(self._checked(LOCK, self.review["lock"]))

    @cached_property
    def expected(self):
        return {**PINS, **self.review["sha256"], **self.lock["files"]}

    def _checked(self, name: str, expected: str) -> bytes:
        data = (ROOT / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Archive checksum mismatch")
        self.used[name] = expected
        return data

    def read(self, name: str) -> bytes:
        return self._checked(name, self.expected[name])

    def provenance(self):
        return {"protocol_id": self.review["protocol"], "artifacts": self.used}

    def rows(self, name: str):
        if name.startswith(DEV + "/") and name not in self.expected:
            verification = json.loads(self.read(f"{DEV}/verification.json"))
            self.expected.update({f"{DEV}/{k}": v for k, v in verification["tables"].items()})
        stream = io.StringIO(self.read(name).decode("utf-8-sig"))
        for row in csv.DictReader(stream):
            yield {k: v if v != "" else None for k, v in row.items()}

    def final_rows(self, name, track, scenario=None):
        return [r for r in self.rows(f"{REVIEW}/{name}.csv")
                if r["track"] == track and (scenario is None or r["scenario"] == scenario)]

    def development_rows(self, name, days, scenario=None):
        """Keep only the two frozen blends and reference, including paired contrasts."""
        models = {key: arm for arm, key in DEV_KEYS[days].items()}
        for row in self.rows(f"{DEV}/{name}.csv"):
            if row["cohort"] != COHORTS[days] or row["model"] not in models:
                continue
            if scenario is not None and row["scenario"] != scenario:
                continue
            row["model"] = models[row["model"]]
            if name == "intervals":
                if row["reference"]:
                    case, key = row["reference"].split("/")
                    if key not in models:
                        continue
                    row["reference"] = f"{case}/{models[key]}"
                else:
                    row["reference"] = "absolute"
                row["valid_draws"] = 300  # Fixed paired draws in 7.3B, with no skipped draws.
            yield row

    def fit_metadata(self, days, scope, model) -> schema.FrozenFit:
        policy = self.lock["policies"][f"{days}_{scope}"]
        cohort = COHORTS[days]
        tree = f"{BASE}/phase-7-3a-sequences/fits/{cohort}_{days}/{scope}/tree.joblib"
        cnn = policy[model] if model != "rocket" else None
        cnn_file = f"{DEV}/{cohort}/{cnn['arm']}/{scope}/model.pt" if cnn else None
        return schema.FrozenFit(
            model=model, phase="7.3B" if cnn else "7.3A", role="comparator" if cnn else "reference",
            history_days=days, training_folds=scope, training_rows=policy["train"],
            high_load_p90=policy["p90"], threshold=cnn["threshold"] if cnn else policy["rocket"],
            rocket_weight=0.5 if cnn else 1, tree_sha256=self.lock["files"][tree],
            cnn_arm=cnn["arm"] if cnn else None, cnn_weight=0.5 if cnn else 0,
            cnn_sha256=self.lock["files"][cnn_file] if cnn else None,
            cnn_epochs=cnn["epochs"] if cnn else None,
        )

    def _development_position(self, folder, consumer_id):
        # Project just the ID and held-out partition. Never join individual outcomes.
        stream = io.StringIO(self.read(f"{folder}/order.csv").decode("utf-8-sig"))
        rows = csv.reader(stream)
        header = next(rows)
        key, fold = header.index("consumer_id"), header.index("phase_7_partition")
        for i, row in enumerate(rows):
            if row[key] == consumer_id:
                return i, HELD_OUT[row[fold]]
        return None

    def lookup(self, selection: schema.Panel, scenario: schema.Scenario, consumer_id: str):
        days = selection.history_days
        if selection.stage == "development":
            folder = f"{DEV}/{COHORTS[days]}/predictions"
            position = self._development_position(folder, consumer_id)
            if position is None:
                return None
            index, scope = position
            keys = DEV_KEYS[days]
            data = self.read(f"{folder}/{scenario}.npz")
            removed = "removed" if scenario != "clean" else None
        else:
            seal = json.loads(self.read(f"{FINAL}/sealed_predictions.json"))
            name = f"{FINAL}/{selection.track}.npz"
            if (seal["protocol"] != self.review["protocol"] or seal["inputs"] != self.review["lock"]
                    or seal["panels"][selection.track] != self.expected[name]):
                raise ValueError("Inconsistent prediction seal")
            data = self.read(name)
            keys = {model: f"{scenario}_{model}" for model in get_args(schema.Model)}
            removed = f"{scenario}_removed"

        with np.load(io.BytesIO(data), allow_pickle=False) as saved:
            if selection.stage == "final":
                matches = np.flatnonzero(saved["ids"] == consumer_id)
                if not matches.size:
                    return None
                index = matches.item()
                scope = str(saved["scope"][index])
            items = []
            for model, key in keys.items():
                fit = self.fit_metadata(days, scope, model)
                score, flag = float(saved[key][index]), bool(saved[key + "_flag"][index])
                if flag != (score >= fit.threshold):
                    raise ValueError("Saved flag disagrees with frozen policy")
                items.append(schema.SavedScore(fit=fit, score=score, saved_flag=flag, score_key=key))
            return schema.Predictions(
                panel=selection, scenario=scenario, consumer_id=consumer_id, items=items,
                readings_removed=int(saved[removed][index]) if removed else 0, **self.provenance(),
            )
