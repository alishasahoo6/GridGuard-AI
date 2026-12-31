"""Blind, paired AC meter trials with fresh seeds. Does not write earlier studies."""
from contextlib import closing, ExitStack
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from src.diagnostic_validation.pipeline import infer
from src.diagnostic_validation.protocol import HELD_OUT, PREVIEW, Trial
from src.diagnostic_validation.reporting import manifest, save_json, table
from src.diagnostic_validation.signals import generate
from src.diagnostic_validation.study import verify_lock
from src.live_diagnostics.engine import STEP
from src.live_diagnostics.processor import Worker, view
from src.live_diagnostics.stress import _connect
from src.live_diagnostics.validation import PROFILES, _inputs, _score, _utc, summarize
from src.telemetry.dc_validation import TlsBroker
from src.telemetry.journal import Journal
from src.telemetry.live import READING_CREDIT
from src.telemetry.validation import require

from .support import ROOT, api


CONFIGS = ((139, 2), (163, 3), (181, 5), (211, 7))
CONDITIONS = ("clean", "noise", "missing", "skew")


def inputs(seed, slots, condition):
    """Preserve the intended sequence even for packets with a one-minute timestamp error."""
    if condition != "skew":
        return _inputs(seed, slots, condition)
    plans, packets, truth = _inputs(seed, slots, "clean")
    for index, (device, plan) in enumerate(plans.items()):
        name, labels, end, _ = truth[device]
        identity = replace(plan.identity, session_id=f"mqtt_{seed}_{condition}_{index}")
        plans[device] = replace(plan, identity=identity)
        trial = Trial("meter", name, (seed, None, None, slots, None, None), condition)
        raw = generate(trial, identity.session_id)
        offline, _ = infer(raw)
        updated = []
        for p, (_, stamp, *values) in zip(packets[device], raw.payload["samples"], strict=True):
            require({s.name: s.value for s in p.samples} == dict(zip(plan.channels, values, strict=True)),
                    "Skew experiment changed measurements")
            updated.append(replace(p, identity=identity, timestamp_ms=_utc(stamp) + STEP))
        packets[device] = updated
        truth[device] = (name, labels, end, offline)
    return plans, packets, truth


def replay(path, seed, slots, condition):
    plans, packets, truth = inputs(seed, slots, condition)
    with TlsBroker(plans) as broker, closing(Journal(path)) as journal, ExitStack() as stack:
        journal.provision(plans)
        worker = stack.enter_context(Worker(path))
        rx, clients = _connect(broker, journal, stack)
        for start in range(0, max(map(len, packets.values())), READING_CREDIT):
            for index in range(start, start + READING_CREDIT):
                for device, series in packets.items():
                    if index < len(series):
                        packet = series[index]
                        require(journal.stage(packet), "Replay admission failed")
                        clients[device].publish(packet)
            retry, deadline = monotonic() + 1, monotonic() + 90
            while pending := journal.outstanding():
                rx.check()
                worker.check()
                if monotonic() >= retry:
                    for packet in pending:
                        clients[packet.identity.device_id].publish(packet)
                    retry = monotonic() + 1
                require(monotonic() < deadline, "Replay drain timeout")
                sleep(.02)
        # Only the replay watermark moves. Off-grid packets keep their original timestamps.
        journal.advance(max(p.due(p.last_sequence) + p.lateness_ms + 1 for p in plans.values()))
        rx.check()
        with journal.lock:
            counts = dict(journal.db.execute("SELECT status,total FROM counts"))
            stored = {(d, i) for d, i in journal.db.execute(
                "SELECT device,first_seq FROM events WHERE kind='reading'")}
            gaps = {(d, i) for d, first, last in journal.db.execute(
                "SELECT device,first_seq,last_seq FROM events WHERE kind='gap'") for i in range(first, last+1)}
        requested = {(d, i) for d, plan in plans.items() for i in range(plan.last_sequence+1)}
        aligned = {(d, p.sequence) for d, group in packets.items() for p in group
                   if p.timestamp_ms == plans[d].due(p.sequence)}
        require(stored == aligned and gaps == requested - aligned, "Unexpected packet or gap in replay")
        expected = sum(p.timestamp_ms != plans[d].due(p.sequence) for d, group in packets.items() for p in group)
        require(counts.get("timestamp_mismatch", 0) == expected, "Unexpected timestamp rejections")
    result = []
    with view(path) as (db, _, status), api(path) as get:
        require(not status["pending_journal_events"], "Incomplete diagnostic replay")
        for device, (name, labels, end, offline) in truth.items():
            # The post-window sample is reserved for the offline screen boundaries.
            report = db.execute("""SELECT id FROM investigations WHERE device=?
                                   ORDER BY id DESC LIMIT 1 OFFSET 1""", (device,)).fetchone()
            detail, _, _ = get(f"/{device}/investigations/{report[0]}")
            require(detail["slot"]["last_seq"] == end and detail["report"]
                    and detail["session_id"] == plans[device].identity.session_id, "Wrong case boundary")
            row = _score(detail["case"], offline, name, labels, seed, condition)
            row["control_alerts"] = 0
            if row["control"]:
                body, _, _ = get(f"/{device}/alerts")
                row["control_alerts"] = len(body["items"])
            result.append(row)
    return result, expected


def run():
    lock = verify_lock()
    reserved = {c[0] for c in (*PREVIEW, *HELD_OUT, *PROFILES)}
    require(not reserved.intersection(seed for seed, _ in CONFIGS), "Reused validation configuration")
    summary, ledger = [], []
    out = ROOT / "comparison"
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as folder:
        for condition in CONDITIONS:
            rows, rejected = [], 0
            for seed, slots in CONFIGS:
                sample, skew = replay(Path(folder) / f"{condition}-{seed}.db", seed, slots, condition)
                rows.extend(sample)
                rejected += skew
                print(condition, seed, "completed", flush=True)
            ledger.extend(rows)
            summary.append(dict(condition=condition, **summarize(rows), rejected_clock=rejected,
                                covered_controls=sum(r["control"] and r["covered"] for r in rows),
                                controls_with_alerts=sum(r["control_alerts"] > 0 for r in rows)))
            table(out / f"{condition}.csv", rows)
    require(verify_lock() == lock, "Validation lock changed")
    table(out / "metrics.csv", summary)
    save_json(out / "protocol.json", dict(configs=CONFIGS, conditions=CONDITIONS, lock=lock,
                                          paired_windows=len(ledger)))
    manifest(out)
    for item in summary:
        print(item, flush=True)


if __name__ == "__main__":
    run()
