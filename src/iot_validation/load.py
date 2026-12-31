"""Reproducible scale runs. Each process runs one isolated, authenticated virtual fleet."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, ExitStack
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Semaphore
from time import monotonic, perf_counter_ns, sleep

from src.live_diagnostics.engine import STEP
from src.live_diagnostics.processor import diagnostics_path, Worker, view
from src.live_diagnostics.stress import _connect, _peak, _schedule
from src.simulator.stream_generator import VirtualStreamGenerator
from src.telemetry.broker import Broker
from src.telemetry.journal import Journal, snapshot, utc_ms
from src.telemetry.live import Fleet, measurement, plans, READING_CREDIT
from src.telemetry.schema import decode
from src.telemetry.validation import _latency, require

from .support import api, record, Usage


FLEETS = (8, 32, 64)
LIVE = 180
BURST = 24


class TimedJournal(Journal):
    """Same commit boundary as the receiver. Release publish credit only after durable receipt."""

    def __init__(self, path, devices, mode):
        super().__init__(path)
        self.use_cache = mode not in ("single", "grouped")
        self.commits = {}
        self.gates = {d: Semaphore(READING_CREDIT) for d in devices}

    def _remember(self, key, state, rx):
        if self.use_cache:
            super()._remember(key, state, rx)

    def stage_many(self, packets):
        """Experimental publisher grouping, restricted to this comparison."""
        with self.transaction() as db:
            return [self._stage(db, packet) for packet in packets]

    def receive(self, route, payload, **kwargs):
        result = super().receive(route, payload, **kwargs)
        at = perf_counter_ns()
        if result in ("accepted", "buffered"):
            p = decode(payload)
            key = p.identity.device_id, p.sequence
            self.commits[key] = at
            self.gates[key[0]].release()
        return result


class Publisher:
    def __init__(self, client, published):
        self.client, self.published = client, published

    def publish(self, p):
        start = perf_counter_ns()
        if not self.client.publish(p):
            return False
        if p.kind == "reading":
            self.published.setdefault((p.identity.device_id, p.sequence), start)
        return True


def _burst(db, devices, packets, clients, batched):
    # FIFO rounds with the same grouping and four uncommitted readings per meter
    # for both policies. Only the number of publisher-side transactions varies.
    for i in range(len(packets[devices[0]])):
        for offset in range(0, len(devices), 16):
            group = devices[offset:offset+16]
            for d in group:
                require(db.gates[d].acquire(timeout=45), "Receiver credit timeout")
            batch = [packets[d][i] for d in group]
            admitted = db.stage_many(batch) if batched else [db.stage(p) for p in batch]
            require(all(admitted), "Publisher admission failed")
            for d, p in zip(group, batch, strict=True):
                require(clients[d].publish(p), "Publisher not ready")


def _live(db, profiles, schedules, clients, worker, rx):
    fleet = Fleet(profiles, schedules, db, clients)
    last = next(iter(schedules.values())).due(LIVE-1)
    while True:
        now = utc_ms()
        if now >= last + 1000:
            break
        rx.check()
        worker.check()
        fleet.step()
        if now >= last:
            break
        sleep(.025)


def _wait(db, worker, rx, clients, schedules, live):
    deadline = monotonic() + 90
    retry = monotonic() + 1
    while True:
        rx.check()
        worker.check()
        pending = db.outstanding()
        if not pending:
            break
        require(monotonic() < deadline, "Outbox drain timeout")
        if monotonic() >= retry:
            for p in pending:
                clients[p.identity.device_id].publish(p)
            if live:
                db.advance()
            retry = monotonic() + 1
        sleep(.03)
    if live:
        # Finalize any skipped slots at their real deadlines. Never invent data.
        last = next(iter(schedules.values()))
        with db.lock:
            done = db.db.execute("SELECT COUNT(*) FROM events WHERE kind='reading'").fetchone()[0]
        if done < LIVE * len(schedules):
            sleep(max(0, (last.due(LIVE-1) + last.lateness_ms + 5 - utc_ms()) / 1000))
            db.advance()


def stats(ready, published, commits, measured, cases):
    """Report each latency on matched IDs. Backlog includes waiting at the publisher."""
    def times(a, b):
        keys = a.keys() & b.keys()
        if not keys:
            return None
        return dict(n=len(keys), **_latency([max(0, b[k]-a[k]) for k in keys]))

    def peak(a, b):
        return _peak(a, {k: b[k] for k in a.keys() & b.keys()})

    return dict(ready_to_publish=times(ready, published), publish_to_journal=times(published, commits),
                journal_to_measurement=times(commits, measured), publish_to_measurement=times(published, measured),
                ready_to_measurement=times(ready, measured), ready_to_report=times(ready, cases),
                publish_to_report=times(published, cases), waiting_publish_peak=peak(ready, published),
                waiting_commit_peak=peak(published, commits), waiting_diagnostics_peak=peak(commits, measured),
                published_backlog_peak=peak(published, measured))


def run(path, meters, mode, count=BURST):
    live = mode == "live"
    count = LIVE if live else count
    profiles = VirtualStreamGenerator(num_consumers=meters).consumer_profiles
    devices = list(profiles)
    expected = meters * count
    published, measured, cases, probes = {}, {}, {}, []
    with (Broker(profiles) as broker, closing(TimedJournal(path, devices, mode)) as db,
          api(path) as get, ExitStack() as clients_stack, ThreadPoolExecutor(max_workers=1) as pool):
        rx, links = _connect(broker, db, clients_stack)
        clients = {d: Publisher(link, published) for d, link in links.items()}
        if live:
            anchor = utc_ms() + 1000
            schedules = {k: replace(p, last_sequence=count-1)
                         for k, p in plans(profiles, anchor, 1000).items()}
        else:
            anchor = utc_ms() // STEP * STEP - count * STEP
            schedules = {d: _schedule(d, anchor, STEP, count) for d in devices}
            packets = {d: [measurement(schedules[d], profiles[d], i) for i in range(count)] for d in devices}
        db.provision(schedules)

        def observe(batch):
            end = perf_counter_ns()
            for event in batch:
                if event["kind"] != "reading":
                    continue
                key = event["device"], event["first_seq"]
                measured[key] = end
                if not live or key[1] == count - 1:
                    cases[key] = end
                    if key == (devices[0], count - 1):
                        route = f"/{key[0]}/investigations/{event['id']}"
                        probes.append(pool.submit(get, route))

        with Usage(broker.process.pid, path.parent) as usage, Worker(path, observe) as worker:
            now, boot = utc_ms(), perf_counter_ns()
            start = boot + (anchor - now) * 10**6 if live else boot
            ready = {(d, i): start + (i * 10**9 if live else 0) for d in devices for i in range(count)}
            if live:
                _live(db, profiles, schedules, clients, worker, rx)
            else:
                _burst(db, devices, packets, clients, mode == "grouped")
            _wait(db, worker, rx, clients, schedules, live)
        rx.check()
        worker.check()
        # The measured interval ends at the last durable measurement. Closed
        # investigations share the same atomic commit with their final reading.
        end = max(measured.values())
        seconds = (end - start) / 1e9
        timings = stats(ready, published, db.commits, measured, cases)
        probe = None
        if probes:
            detail, when, sent = probes[0].result()
            key = devices[0], count - 1
            require(detail["is_simulated"] and detail["slot"]["last_seq"] == count-1 and
                    detail["device_id"] == key[0] and detail["report"], "HTTP provenance mismatch")
            probe = dict(http_ms=round((sent - when)/1e6, 3), due_to_http_ms=round((sent-ready[key])/1e6, 3))
        with snapshot(path) as src, view(path) as (derived, _, progress):
            counts = dict(src.execute("SELECT status,total FROM counts"))
            gaps = src.execute("SELECT COALESCE(SUM(last_seq-first_seq+1),0) FROM events WHERE kind='gap'").fetchone()[0]
            reports = dict(derived.execute("SELECT outcome, COUNT(*) FROM investigations GROUP BY outcome"))
            alerts = derived.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
            rows = derived.execute("SELECT COUNT(*) FROM measurements WHERE first_seq=last_seq").fetchone()[0]
            require(src.execute("PRAGMA quick_check").fetchone()[0] == "ok" and
                    derived.execute("PRAGMA quick_check").fetchone()[0] == "ok", "Damaged workload store")
        require(len(measured) + gaps == expected and len(measured) == len(db.commits) and
                measured.keys() == db.commits.keys() and len(measured) <= rows, "Reading conservation failure")
        require(not db.outstanding() and not progress["pending_journal_events"], "Backlog remains")
        require(sum(reports.values()) == (meters if live else expected), "Report conservation failure")
        require(not alerts and (gaps or all(k == "no_rule_triggered" for k in reports)), "Normal operation alarm")
        require(gaps or probe is not None, "No report API sample")
    storage = dict(telemetry_bytes=path.stat().st_size, diagnostics_bytes=diagnostics_path(path).stat().st_size)
    return dict(meters=meters, mode=mode, per_meter=count, scheduled=expected, published=len(published),
                measurements=len(measured), missing=gaps, reports=reports, alerts=alerts,
                duration_s=round(seconds, 3), readings_per_s=round(len(measured)/seconds, 2),
                reports_per_s=round(sum(reports.values())/seconds, 2), counts=counts,
                final_outbox=0, final_diagnostic_queue=progress["pending_journal_events"],
                timings=timings, report_probe=probe, usage=usage.stats, **storage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("live", "single", "grouped", "cached"))
    parser.add_argument("meters", type=int, choices=FLEETS)
    parser.add_argument("--trial", type=int, default=1,
                        help="Save independent repetitions in numbered output folders")
    args = parser.parse_args()
    if args.trial < 1:
        parser.error("A positive trial number is required")
    with TemporaryDirectory() as root:
        result = run(Path(root) / "ac.db", args.meters, args.mode)
    suffix = f"-trial-{args.trial}" if args.trial != 1 else ""
    record(f"{args.mode}-{args.meters}{suffix}", result)


if __name__ == "__main__":
    main()
