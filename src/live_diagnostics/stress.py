"""Real QoS 1 load, restart, quality and outage experiments for the diagnostic projection."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Semaphore
from time import monotonic, perf_counter_ns, sleep

from src.diagnostic_validation.reporting import manifest, save_json
from src.simulator.stream_generator import VirtualStreamGenerator
from src.telemetry.broker import Broker, READER
from src.telemetry.journal import Journal, overview, snapshot, utc_ms
from src.telemetry.live import Fleet, READING_CREDIT, measurement, plans
from src.telemetry.mqtt import Connection
from src.telemetry.receiver import Schedule
from src.telemetry.schema import STREAM, UNITS, Identity, Packet, Sample, decode
from src.telemetry.validation import _clients, _latency, require, wait_for

from .engine import CHANNELS, STEP
from .processor import Worker, view
from .validation import DIRECTORY


def _schedule(device, first_end, interval, count):
    budget = utc_ms() - first_end + 600_000
    return Schedule(Identity(device, "mqtt_exercise", STREAM, "diagnostic_replay"),
                    first_end, interval, CHANNELS, last_sequence=count - 1,
                    capacity=8, lateness_ms=budget, max_age_ms=budget + STEP,
                    clock_tolerance_ms=20)


def _connect(broker, db, stack):
    rx = Connection(broker, READER, db).start()
    stack.callback(rx.close)
    rx.wait()
    return rx, _clients(broker, stack)


def _peak(start, finish):
    depth = peak = 0
    for _, delta in sorted([(t, 1) for t in start.values()] + [(t, -1) for t in finish.values()]):
        depth += delta
        peak = max(peak, depth)
    return peak


def throughput(path, count, pace_ms, credit):
    """Each historical message carries a complete three-minute observation."""
    profiles = VirtualStreamGenerator(num_consumers=8).consumer_profiles
    ready, published, committed, diagnosed = {}, {}, {}, {}
    gates = {key: Semaphore(credit or count) for key in profiles}
    total = len(profiles) * count

    class TimedJournal(Journal):
        def receive(self, route, payload, **kwargs):
            status = super().receive(route, payload, **kwargs)
            stamp = perf_counter_ns()
            require(status == "accepted", "Unexpected benchmark delivery")
            packet = decode(payload)
            key = packet.identity.device_id
            committed[key, packet.sequence] = stamp
            gates[key].release()
            return status

    def recorded(batch):
        stamp = perf_counter_ns()
        for r in batch:
            diagnosed[r["device"], r["first_seq"]] = stamp

    with Broker(profiles) as broker, closing(TimedJournal(path)) as db, ExitStack() as stack:
        epoch = utc_ms() // STEP * STEP - count * STEP
        fleet = db.provision({k: _schedule(k, epoch, STEP, count) for k in profiles})
        packets = {k: [measurement(fleet[k], v, i) for i in range(count)] for k, v in profiles.items()}
        worker = stack.enter_context(Worker(path, recorded))
        rx, clients = _connect(broker, db, stack)
        gate = Barrier(len(profiles) + 1, timeout=20)

        def producer(device):
            gate.wait()
            for p in packets[device]:
                idx = (device, p.sequence)
                ready[idx] = start + p.sequence * pace_ms * 1_000_000
                if pace_ms:
                    sleep(max(0, ready[idx] - perf_counter_ns()) / 1e9)
                require(db.stage(p), "Outbox staging failed")
                require(gates[device].acquire(timeout=20), "No commit credit")
                published[idx] = perf_counter_ns()
                require(clients[device].publish(p), "Publication failed")

        with ThreadPoolExecutor(max_workers=len(profiles)) as pool:
            jobs = [pool.submit(producer, device) for device in profiles]
            start = perf_counter_ns()
            gate.wait()
            for job in jobs:
                job.result()
            end = monotonic() + 45
            while len(diagnosed) < total and monotonic() < end:
                worker.check()
                rx.check()
                sleep(.01)
        require(not db.outstanding(), "Benchmark outbox did not drain")
    require(diagnosed.keys() == committed.keys() == published.keys() == ready.keys(), "Missing reports")
    with view(path) as (db, _, status):
        reports = db.execute("SELECT COUNT(*) FROM investigations").fetchone()[0]
        require(reports == total and not status["pending_journal_events"], "Diagnostic backlog remains")

    def latency(first, last):
        return _latency([max(0, last[k] - first[k]) for k in first])

    seconds = (max(diagnosed.values()) - start) / 1e9
    return dict(meters=len(profiles), readings=total, reports=reports, pace_ms=pace_ms,
                credit=credit, seconds=round(seconds, 4), reports_per_second=round(total / seconds, 2),
                publish_to_telemetry=latency(published, committed),
                telemetry_to_report=latency(committed, diagnosed),
                publish_to_report=latency(published, diagnosed), ready_to_report=latency(ready, diagnosed),
                published_pending_peak=_peak(published, committed),
                diagnostic_pending_peak=_peak(committed, diagnosed),
                end_to_end_pending_peak=_peak(published, diagnosed),
                final_backlog=status["pending_journal_events"])


def outage(path):
    """Keep production sampling and timers running through a prolonged real broker interruption."""
    profiles = VirtualStreamGenerator(num_consumers=2).consumer_profiles
    with Broker(profiles) as broker, closing(Journal(path)) as db, ExitStack() as stack:
        rx, clients = _connect(broker, db, stack)
        schedules = db.provision(plans(profiles, utc_ms(), 1000))
        worker = stack.enter_context(Worker(path))
        fleet = Fleet(profiles, schedules, db, clients)

        def drive(seconds):
            end = monotonic() + seconds
            while monotonic() < end:
                fleet.step()
                worker.check()
                rx.check()
                sleep(.03)

        drive(1.5)
        broker.stop()
        drive(10)
        with snapshot(path) as src:
            silent = overview(src)
            require(all(d["state"] == "offline" for d in silent["devices"]), "Expected offline meters")
        broker.start()
        end = monotonic() + 20
        while not all(c.ready.is_set() for c in [rx, *clients.values()]):
            require(monotonic() < end, "Reconnect timeout")
            drive(.1)
        drive(2.5)
        wait_for(lambda: not db.outstanding())
        with snapshot(path) as src:
            restored = overview(src)
            require(all(d["state"] == "online" for d in restored["devices"]), "Meters did not recover")
            missing = sum(d["missing"] for d in restored["devices"])
            require(missing > 0, "Expired slots were not detected")
    with view(path) as (db, _, progress):
        samples = [json.loads(r[0]) for r in db.execute("SELECT body FROM measurements")]
        omitted = sum(r.get("missing", 0) for r in samples)
        require(omitted == missing, "Replay filled or lost a missing interval")
        readings = sum(r["kind"] == "reading" for r in samples)
        require(readings + missing == sum(d["next_sequence"] for d in restored["devices"]),
                "Sequence conservation failure")
        return dict(broker_down_seconds=10, expired_slots=missing, observations=readings,
                    pending_while_offline=silent["queued"], final_outbox=restored["queued"],
                    counts=restored["counts"], final_backlog=progress["pending_journal_events"])


def lifecycle(path):
    """Restart the diagnostic consumer during a persistent sag. The Paho clients remain live."""
    device = "SIM_CONS_001"
    normal = (.01, 230, 1, 50)
    sag = (.01, 190, 1, 50)
    slots = [normal, *([sag] * 5), (.01, 190, None, 50), normal, (.01, 190, 1, 58),
             (.01, 190, 1, 0), normal, (.01, 265, 1, 50), (0, 0, 0, 0), normal, normal, normal]
    n = 3 * len(slots)
    width = STEP // 3
    plan = _schedule(device, utc_ms() - n * width, width, n)
    with Broker([device]) as broker, closing(Journal(path)) as db, ExitStack() as stack:
        db.provision({device: plan})
        rx, clients = _connect(broker, db, stack)
        link = clients[device]
        sent = []
        seal = plan.due(n - 1) + plan.lateness_ms + 1
        for first, stop in [(0, 12), (12, n)]:
            with Worker(path) as worker:
                if sent:
                    require(link.publish(sent[-1]), "Duplicate replay failed")
                for seq in range(first, stop):
                    slot = seq // 3
                    if seq == 43:
                        continue
                    samples = tuple(Sample(k, value, UNITS[k], "suspect" if slot == 7 and k == "voltage" else "ok")
                                    for k, value in zip(CHANNELS, slots[slot], strict=True))
                    stamp = plan.due(seq) - (10 if seq == 31 else 0)
                    packet = Packet(plan.identity, "reading", seq, stamp, width, 0, samples)
                    require(db.stage(packet) and link.publish(packet), "Unable to publish lifecycle sample")
                    sent.append(packet)
                wait_for(lambda: not db.outstanding())
                if stop == n:
                    db.advance(seal)
                worker.check()
                rx.check()
        with snapshot(path) as src:
            require(overview(src, now=seal)["counts"]["duplicate"] == 1, "Duplicate replay was not suppressed")
    with view(path) as (db, _, status):
        rows = db.execute("SELECT * FROM investigations ORDER BY id").fetchall()
        require(len(rows) == len(slots) and status["pending_journal_events"] == 0, "Report coverage error")
        require(all(rows[i]["outcome"] == "insufficient_evidence" for i in (7, 10, 14)),
                "Unsupported quality assertion")
        names = [[h["hypothesis"] for h in json.loads(r["reasoning"])["hypotheses"]
                  if h["rank"] is not None] for r in rows]
        require(names[6] == ["undervoltage"] and names[12] == ["supply_interruption"]
                and names[13] == ["supply_recovery"], "Independent screen or recovery mismatch")
        require(set(names[8]) == {"undervoltage", "frequency_deviation"}
                and set(names[9]) == {"meter_inconsistency", "undervoltage"}, "Lost joint evidence")
        states = [tuple(r) for r in db.execute(
            """SELECT t.state,t.severity FROM transitions t JOIN alerts a ON t.alert_id=a.id
               WHERE a.hypothesis='undervoltage' ORDER BY t.source_id""")]
        require(states[0] == ("active", "review") and ("active", "elevated") in states
                and any(s[0] == "unverified" for s in states) and states[-1][0] == "recovered",
                "Diagnostic transitions are inconsistent")
        require(db.execute("SELECT COUNT(*) FROM alerts WHERE hypothesis='undervoltage'").fetchone()[0] == 1,
                "Duplicate alert across restart")
        return dict(samples=len(sent), reports=len(rows), abstained=sum(
            r["outcome"] == "insufficient_evidence" for r in rows),
            sag_transitions=states, duplicated_deliveries=1, diagnostic_restarts=1)


def main():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        result = dict(lifecycle=lifecycle(root / "lifecycle.sqlite3"), outage=outage(root / "outage.sqlite3"))
        for name, count, pace, credit in (("paced", 24, 250, READING_CREDIT), ("unbounded_burst", 48, 0, 0),
                                         ("bounded_burst", 48, 0, READING_CREDIT)):
            result[name] = throughput(root / (name + ".sqlite3"), count, pace, credit)
            print(name, "completed", flush=True)
    out = DIRECTORY / "load"
    out.mkdir(parents=True, exist_ok=True)
    save_json(out / "summary.json", result)
    manifest(out)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
