"""Read-only Phase 7.3A inputs, fixed comparator scores and calendar deletions."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re

import numpy as np
import pandas as pd

from src.detection import research_phase_7_3a as accepted
from src.detection import research_phase_7_3a_bank as bank
from src.detection import research_phase_7_3a_data as source
from src.detection import research_phase_7_3a_gaps as gaps
from src.detection.research_phase_7_2a import FOLDS, STUDIES, digest, read
from src.detection.research_phase_7_2b_evaluation import cutoff
from src.detection.research_phase_7_3a_metrics import measure

FROZEN = STUDIES / "phase-7-3a-sequences"
INPUT_HASH = "23d6bd5b36da54376c69fca1af737c2e633536cbd9911b3bc18ca64e3c45b9f9"
RESULT_HASH = "7cbca56a0f165e24c52c781bb3c344f8c1527c6fd2a0101990967468324d367a"
FIT_HASHES = {"common":"5973bfaa1d2aa1d2ac41fe41c6fb66293e67094c20567b3b16854500f4bffb82",
              "year":"e9e32d3e917a1d115fc3c88295acc718d38e41b3c8d8b1b05d5b9bc189aa7220"}
WINDOWS = {"common":1035,"year":365}
EXPECTED = {"common":(12659,936,0.5191147987056157), "year":(21164,1855,0.35783139341181663)}
LENGTHS = (7,30,60,90)
AUG_SEED = 73202
DEFAULT_RUN = "phase-7-3b-masked"


def run_path(name):
    if not re.fullmatch(r"phase-7-3b-[a-zA-Z0-9_-]+",name):
        raise ValueError("Use a new phase-7-3b- run ID")
    return STUDIES / name


def inputs():
    if digest(FROZEN/"audit.json") != INPUT_HASH or digest(FROZEN/"results.json") != RESULT_HASH:
        raise ValueError("Frozen inputs or score manifest changed")
    if digest(source.ROOT/"src/features/consumer_profiles.py") != (
            "43fb51f49902198809a460657a137bdbc4fdb224af467995e3738f585970c2a2"):
        raise ValueError("Statistical extractor changed")
    membership, profiles, _, matrix = source.load(FROZEN)
    return membership, profiles, matrix


@dataclass
class Cohort:
    name: str
    frame: pd.DataFrame
    profiles: pd.DataFrame
    readings: np.ndarray
    scores: dict
    decisions: dict
    directory: Path

    @property
    def y(self):
        return self.frame.target_label.to_numpy(dtype=np.int64)

    @property
    def ids(self):
        return self.frame.index.to_numpy()

    def split(self, scope):
        return bank.split(self.frame,scope)


def cohort(name, loaded):
    membership, profiles, matrix = loaded
    frame = bank.cohort(membership,name)
    n, positives, ap = EXPECTED[name]
    if len(frame)!=n or frame.target_label.sum()!=positives or frame.quarantine.any():
        raise ValueError("Cohort changed")
    width = WINDOWS[name]
    file = FROZEN/f"{name}_predictions.csv"
    if digest(file) != read(FROZEN/"results.json")["outputs"][file.name]:
        raise ValueError("Archived predictions changed")
    archived = pd.read_csv(file,dtype={"consumer_id":str},float_precision="round_trip")
    pd.testing.assert_frame_equal(frame.reset_index(drop=True),archived[frame.columns])
    columns = f"{width}_tree"
    expected = archived[columns].to_numpy()
    labels = frame.target_label.to_numpy()
    if abs(measure(labels,expected,archived[columns+"_flag"].to_numpy())["ap"] - ap)>1e-12:
        raise ValueError("Comparator parity failed")
    folder = FROZEN/f"fits/{name}_{width}"
    fingerprint = hashlib.sha256()
    scores, decisions = {}, {}
    for scope in bank.SCOPES:
        path = folder/scope/"tree"
        accepted.verify_fit(path,scope in accepted.ROLLS)
        fingerprint.update(digest(path.with_suffix(".json")).encode())
        train, valid = bank.split(frame,scope)
        if set(frame.audit_group.iloc[train]) & set(frame.audit_group.iloc[valid]):
            raise ValueError("Component leakage")
        with np.load(path.with_suffix(".npz"),allow_pickle=False) as z:
            np.testing.assert_array_equal(z["train"],train)
            np.testing.assert_array_equal(z["valid"],valid)
            scores[scope] = np.full(n,np.nan)
            scores[scope][valid] = z["scores"][:,0]
        if scope in accepted.ROLLS:
            policy = folder/scope/"policy.json"
            fingerprint.update(digest(policy).encode())
            decisions[scope] = read(policy)["tree"]["threshold"]
            np.testing.assert_array_equal(expected[valid],scores[scope][valid])
            np.testing.assert_array_equal(archived[columns+"_flag"].to_numpy()[valid],
                                          expected[valid]>=decisions[scope])
            inner = inner_scores(frame,scope,scores)
            np.testing.assert_allclose(cutoff(labels[train],inner),decisions[scope],rtol=0,atol=1e-12)
    if fingerprint.hexdigest()!=FIT_HASHES[name]:
        raise ValueError("Changed frozen MiniROCKET fits or inner predictions")
    return Cohort(name,frame,profiles.loc[frame.index],matrix[frame.index,-width:],scores,decisions,folder)


def inner_scores(frame, scope, paths):
    """Map two cross-fitted paths into ascending cohort order within the outer training pool."""
    if scope not in accepted.ROLLS:
        raise ValueError("Two training folds needed")
    train,_ = bank.split(frame,scope)
    result = np.full(len(frame),np.nan)
    for source_fold, target_fold in (scope,scope[::-1]):
        target = frame.phase_7_partition.eq(FOLDS[int(target_fold)]).to_numpy()
        result[target] = paths[source_fold][target]
    if not np.isfinite(result[train]).all():
        raise ValueError("Incomplete inner scores")
    return result[train]


def artificial(raw, ids, days, location, fractions):
    if days not in LENGTHS or location not in ("recent","early"):
        raise ValueError("Unknown stress test")
    if location == "early" and raw.shape[1] != 1035:
        raise ValueError("No earlier block")
    window = slice(-365,None) if location=="recent" else slice(0,-365)
    block, starts = gaps.perturb(raw[:,window],fractions[ids],days)
    result = raw.copy()
    result[:,window] = block
    return result, starts + (raw.shape[1]-365 if location=="recent" else 0)


def training_variants(raw, ids, columns):
    """Called on one training fold at a time. A different start per consumer and length."""
    rng = np.random.default_rng(AUG_SEED)
    offsets = rng.random((21445,len(LENGTHS)))[ids]
    starts = np.empty((len(ids),len(LENGTHS)),dtype=np.int64)
    summaries = []
    for j, days in enumerate(LENGTHS):
        changed, starts[:,j] = gaps.perturb(raw[:,-365:],offsets[:,j],days)
        summaries.append(gaps.compute_profiles(changed,ids,columns))
    return starts, np.stack(summaries,axis=1)
