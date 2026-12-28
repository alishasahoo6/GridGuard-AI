"""Phase 7.7. Default mode only verifies artifacts and audits unlabeled histories."""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from src.detection import research_phase_7_7_audit as audit
from src.detection import research_phase_7_7_frozen as frozen
from src.detection import research_phase_7_7_metrics as metrics
from src.detection.research_phase_7_2a import STUDIES, digest, save
from src.detection.research_phase_7_2b import checkpoint

FINAL = STUDIES / "phase-7-7-final"
SCENARIOS = ("clean", "recent7", "recent30", "recent60", "recent90")


def protocol_id():
    # Bind any future sign-off to these four modules and the exact input lock.
    hashes = [digest(Path(module.__file__)) for module in (audit, frozen, metrics)]
    hashes.extend([digest(Path(__file__)), frozen.LOCK_DIGEST])
    return hashlib.sha256("".join(hashes).encode("ascii")).hexdigest()


def authorize(approval):
    if not approval or approval != protocol_id():
        raise PermissionError("Final evaluation needs explicit approval for this protocol ID")


def validate_tracks(tracks, info, lock):
    if info != lock["audit"] or set(info["tracks"]) != {t.name for t in tracks}:
        raise ValueError("Eligibility audit changed")
    if len(tracks) != len(info["tracks"]):
        raise ValueError("Duplicate cohort")
    for t in tracks:
        expected = info["tracks"][t.name]
        if (t.fingerprint() != expected["roster"] or len(t.ids) != expected["retained"]
                or len(t.ids) != len(set(t.ids)) or t.raw.shape != (len(t.ids), t.width)
                or not np.all(t.ids[:-1] < t.ids[1:])):
            raise ValueError("Roster or order drift")


def gap_fractions(track):
    fractions = []
    for consumer in track.ids:
        key = f"7308/{track.cohort}/{consumer}".encode("ascii")
        bits = int.from_bytes(hashlib.sha256(key).digest()[:8], "big")
        fractions.append((bits >> 11) / 2**53)
    return np.array(fractions)


def scenarios(width):
    if width not in frozen.TRACKS:
        raise ValueError("Unsupported input width")
    return SCENARIOS + (("early90",) if width == 1035 else ())


def perturb(raw, case, fractions):
    width = raw.shape[1]
    if case not in scenarios(width) or len(fractions) != len(raw):
        raise ValueError("Invalid stress case")
    if case == "clean":
        return raw, np.full(len(raw), -1)
    if not ((fractions >= 0) & (fractions < 1)).all():
        raise ValueError("Invalid start fraction")
    early = case == "early90"
    length = 90 if early else int(case[6:])
    offset, span = (0, width-365) if early else (width-365, 365)
    starts = offset + np.floor(fractions * (span-length+1)).astype(int)
    changed = raw.copy()
    changed[np.arange(len(raw))[:, None], starts[:, None] + np.arange(length)] = np.nan
    return changed, starts


def predict_panel(track, models, folder):
    """Freeze all inputs and decisions on original membership before revealing labels."""
    p90 = np.array([models[s][2]["p90"] for s in track.scopes])
    original = frozen.profiles(track.raw, track.calendar)
    masks = metrics.slices(original, p90)
    fractions = gap_fractions(track)
    support, predictions = {}, {}
    arrays = {"ids": track.ids.astype(str), "component": track.groups.astype(str),
              "scope": track.scopes, "train_p90": p90}
    arrays.update({"slice_" + k: v for k, v in masks.items()})
    observed = np.isfinite(track.raw).sum(axis=1)
    for case in scenarios(track.width):
        raw, start = perturb(track.raw, case, fractions)
        removed = observed - np.isfinite(raw).sum(axis=1)
        arrays[case + "_start"] = start
        arrays[case + "_removed"] = removed
        support[case] = dict(mean_removed=float(removed.mean()), unchanged=int((removed == 0).sum()),
                             mean_observed=float((observed - removed).mean()))
        stats = frozen.profiles(raw, track.calendar) if case.startswith("recent") else original
        for arm, (score, flags) in frozen.score(track, raw, stats.to_numpy(), models).items():
            key = f"{case}/{arm}"
            predictions[key] = (score, flags)
            arrays[key.replace("/", "_")] = score
            arrays[key.replace("/", "_") + "_flag"] = flags
    if set(predictions) != {f"{c}/{a}" for c in scenarios(track.width) for a in frozen.MODELS}:
        raise ValueError("Incomplete scenario matrix")
    path = folder / (track.name + ".npz")
    checkpoint(path, **arrays)
    return predictions, masks, support, digest(path)


def read_targets(path, ids):
    """Post-approval only. Filter by the first field before interpreting any proxy."""
    wanted = {k.encode("ascii") for k in ids}
    found = {}
    with path.open("rb") as stream:
        columns = stream.readline().strip().split(b",")
        if columns[:3] != [b"consumer_id", b"history_group", b"target_label"]:
            raise ValueError("Wrong label source")
        for line in stream:
            key, _, rest = line.partition(b",")
            if key not in wanted:
                continue
            value = rest.split(b",", 2)[1]
            if key in found or value not in (b"0", b"1", b"0.0", b"1.0"):
                raise ValueError("Repeated or invalid proxy")
            found[key] = int(value[:1])
    if len(wanted) != len(ids) or found.keys() != wanted:
        raise ValueError("Outcome roster mismatch")
    return np.array([found[k.encode("ascii")] for k in ids], dtype=np.int64)


def run_final(approval, include_external):
    authorize(approval)
    if FINAL.exists():
        raise FileExistsError("Final run already started. Inspect its state before any recovery.")
    start = perf_counter()
    lock = frozen.verify()
    tracks, info = audit.build()
    validate_tracks(tracks, info, lock)
    if not include_external:
        tracks = [t for t in tracks if t.cohort != "external"]
    replay = frozen.benchmark(lock)
    FINAL.mkdir(exist_ok=False)
    record = dict(protocol=approval, inputs=frozen.LOCK_DIGEST, development_replay=replay,
                  include_external=include_external, audit=info, panels={})
    save(FINAL / "preflight.json", record)
    outputs = {}
    for width in frozen.TRACKS:
        models = {s: frozen.load_models(lock, width, s) for s in audit.SCOPES}
        for t in (item for item in tracks if item.width == width):
            predictions, masks, support, fingerprint = predict_panel(t, models, FINAL)
            record["panels"][t.name] = fingerprint
            outputs[t.name] = (predictions, masks, support)
    # Recheck inputs and protocol after all panels have been persisted.
    authorize(approval)
    frozen.verify()
    for t in tracks:
        if digest(FINAL / (t.name + ".npz")) != record["panels"][t.name]:
            raise ValueError("Changed panel")
    save(FINAL / "sealed_predictions.json", record)
    results = {}
    for t in tracks:
        source = (audit.BASE / "external_manifest.csv" if t.cohort == "external" else audit.SPLIT)
        y = read_targets(source, t.ids)
        results[t.name] = metrics.evaluate(t, y, *outputs[t.name])
    record["elapsed_seconds"] = perf_counter() - start
    record["results"] = results
    save(FINAL / "results.json", record)
    print("Completed private retrospective report", FINAL / "results.json")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", default="audit", choices=("audit", "benchmark", "evaluate"))
    parser.add_argument("--approve-final", metavar="PROTOCOL_ID",
                        help="Only supply after explicit approval of the frozen protocol")
    parser.add_argument("--include-external", action="store_true",
                        help="Only after separate authorization for descriptive transfer")
    args = parser.parse_args(argv)
    if args.action == "evaluate":
        run_final(args.approve_final, args.include_external)
        return
    if args.approve_final is not None or args.include_external:
        parser.error("Final options require the evaluate action")
    start = perf_counter()
    lock = frozen.verify()
    if args.action == "audit":
        tracks, info = audit.build()
        validate_tracks(tracks, info, lock)
    else:
        info = frozen.benchmark(lock)
    print(json.dumps(dict(protocol=protocol_id(), action=args.action, report=info,
                          seconds=perf_counter() - start), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
