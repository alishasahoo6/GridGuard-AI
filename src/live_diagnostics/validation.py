"""Labelled meter replay over real MQTT, with an independent frozen offline comparison."""
from contextlib import ExitStack, closing
from datetime import timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from src.diagnostic_validation.pipeline import infer
from src.diagnostic_validation.protocol import CATALOG, HELD_OUT, PREVIEW, Trial, credit
from src.diagnostic_validation.reporting import manifest, save_json, table
from src.diagnostic_validation.signals import generate
from src.diagnostic_validation.study import verify_lock
from src.fault_reasoning.model import METER_DEMO
from src.telemetry.adapters import unix_ms
from src.telemetry.broker import Broker, READER
from src.telemetry.journal import Journal, utc_ms
from src.telemetry.live import READING_CREDIT
from src.telemetry.mqtt import Connection
from src.telemetry.receiver import Schedule
from src.telemetry.schema import STREAM, UNITS, Identity, Packet, Sample
from src.telemetry.validation import _clients, require

from .engine import CHANNELS, STEP
from .processor import Worker, view


DIRECTORY = Path(__file__).resolve().parents[2] / "artifacts/mqtt-local/phase-10-3"
PROFILES = ((127, 2), (157, 3), (173, 5), (197, 7))


def _utc(t):
    return unix_ms(t.replace(tzinfo=timezone.utc))


def _inputs(seed, slots, condition):
    plans, packets, truth = {}, {}, {}
    for i, (name, labels) in enumerate(CATALOG["meter"].items()):
        device = f"SIM_CONS_{i+1:03d}"
        run = f"mqtt_{seed}_{condition}_{i}"
        trial = Trial("meter", name, (seed, None, None, slots, None, None), condition)
        block = generate(trial, run)
        offline, _ = infer(block)
        raw = block.payload
        first = _utc(raw["samples"][0][1])
        identity = Identity(device, run, STREAM, "historical_replay")
        # Reproduce the original simulation clock. The live gateway clock and
        # all MQTT/network measurements remain on the present host.
        grace = utc_ms() - first + 3_600_000
        last = (_utc(raw["end"]) - first) // STEP
        plans[device] = Schedule(identity, first + STEP, STEP, CHANNELS, last_sequence=last,
                                 capacity=8, lateness_ms=grace, max_age_ms=grace + STEP)
        packets[device] = []
        for point, stamp, *values in raw["samples"]:
            seq, offset = divmod(_utc(stamp) - first, STEP)
            require(not offset and point == "sim/" + run, "Unexpected source interval")
            samples = tuple(Sample(k, v, UNITS[k]) for k, v in zip(CHANNELS, values, strict=True))
            packets[device].append(Packet(identity, "reading", seq, _utc(stamp) + STEP, STEP, 0, samples))
        truth[device] = (name, labels, last - 1, offline)
    return plans, packets, truth


def _signature(case):
    return [(r["rank"], r["hypothesis"], r["severity"], r["strength"]["points"])
            for r in case["hypotheses"]]


def _score(case, offline, name, labels, seed, condition):
    for result in (case, offline):
        require(result["scope"]["is_simulated"] and result["scope"]["source"] == METER_DEMO,
                "Simulation labels required")
    rankings = [r for r in case["hypotheses"] if r["rank"] is not None]
    primary = labels[0] if labels else None
    control = not labels and name != "blackout_of_data"
    return dict(condition=condition, seed=seed, scenario=name, primary=primary,
                outcome=case["outcome"], offline_outcome=offline["outcome"],
                covered=case["outcome"] != "insufficient_evidence",
                control=control, false_alarm=control and bool(rankings),
                ranked=json.dumps(_signature(case)), offline_ranked=json.dumps(_signature(offline)),
                same_ranks=_signature(case) == _signature(offline),
                same_outcome=case["outcome"] == offline["outcome"],
                top1=credit(rankings, primary, 1) if primary else None,
                top3=credit(rankings, primary, 3) if primary else None)


def summarize(rows):
    covered = [r for r in rows if r["covered"]]
    positives = [r for r in rows if r["primary"]]
    decided = [r for r in positives if r["covered"]]

    def mean(subset, key):
        return sum(r[key] if r["covered"] else 0 for r in subset) / len(subset) if subset else None

    return dict(cases=len(rows), decisions=len(covered), abstentions=len(rows)-len(covered),
                coverage=len(covered)/len(rows), positives=len(positives), covered_positives=len(decided),
                conditional_top1=mean(decided, "top1"), conditional_top3=mean(decided, "top3"),
                overall_top1=mean(positives, "top1"), overall_top3=mean(positives, "top3"),
                controls=sum(r["control"] for r in rows), false_alarms=sum(r["false_alarm"] for r in rows),
                outcomes_matched=sum(r["same_outcome"] for r in rows),
                rankings_matched=sum(r["same_ranks"] for r in rows))


def replay(path, seed, slots, condition):
    plans, packets, truth = _inputs(seed, slots, condition)
    with Broker(plans) as broker, closing(Journal(path)) as db, ExitStack() as stack:
        db.provision(plans)
        worker = stack.enter_context(Worker(path))
        rx = Connection(broker, READER, db).start()
        stack.callback(rx.close)
        rx.wait()
        clients = _clients(broker, stack)
        # Interleave meters. The journal retires outbox rows only on MQTT receipt.
        # Keep the offered load bounded without serializing each individual PUBACK.
        for start in range(0, max(map(len, packets.values())), READING_CREDIT):
            for j in range(start, start + READING_CREDIT):
                for device, batch in packets.items():
                    if j < len(batch):
                        p = batch[j]
                        require(db.stage(p), f"Replay staging failed at {device} sequence {p.sequence}")
                        clients[device].publish(p)
            retry, deadline = monotonic() + 1, monotonic() + 90
            while pending := db.outstanding():
                if broker.process.poll() is not None:
                    broker.start()
                rx.check()
                worker.check()
                if monotonic() >= retry:
                    for p in pending:
                        clients[p.identity.device_id].publish(p)
                    retry = monotonic() + 1
                require(monotonic() < deadline, f"Uncommitted packets after batch {start}")
                sleep(.02)
            rx.check()
            worker.check()
        # Seal silent target intervals, including any buffered guard after the gap.
        db.advance(max(plan.due(plan.last_sequence) + plan.lateness_ms + 1 for plan in plans.values()))
    rows = []
    with view(path) as (conn, _, progress):
        require(not progress["pending_journal_events"], "Unprocessed replay")
        for device, (name, labels, last, offline) in truth.items():
            row = conn.execute("""SELECT slot,reasoning FROM investigations WHERE device=?
                                  ORDER BY id DESC LIMIT 1 OFFSET 1""", (device,)).fetchone()
            require(row and json.loads(row[0])["last_seq"] == last, "Wrong focal boundary")
            case = json.loads(row[1])
            rows.append(_score(case, offline, name, labels, seed, condition))
    return rows


def panel():
    lock = verify_lock()
    require({p[0] for p in PROFILES}.isdisjoint(c[0] for c in (*HELD_OUT, *PREVIEW)), "Reserved seed")
    ledger, summary = [], []
    with TemporaryDirectory() as tmp:
        for condition in ("clean", "noise"):
            cases = []
            for seed, slots in PROFILES:
                path = Path(tmp) / f"{condition}_{seed}.db"
                cases.extend(replay(path, seed, slots, condition))
                print(condition, seed, "completed", flush=True)
            ledger.extend(cases)
            summary.append(dict(condition=condition, **summarize(cases)))
    require(verify_lock() == lock, "Frozen code or design changed")
    out = DIRECTORY / "comparison"
    out.mkdir(parents=True, exist_ok=True)
    table(out / "trials.csv", ledger)
    table(out / "metrics.csv", summary)
    save_json(out / "protocol.json", dict(lock=lock, profiles=PROFILES))
    manifest(out)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    panel()
