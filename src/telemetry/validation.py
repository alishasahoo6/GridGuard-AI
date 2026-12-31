"""Exercise a real loopback broker with isolated data. No operational inputs are opened."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from dataclasses import replace
from importlib.metadata import version
import json
from math import ceil
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
from time import monotonic, perf_counter_ns, process_time, sleep

import paho.mqtt.client as mqtt

from src.simulator.stream_generator import VirtualStreamGenerator

from .adapters import topic
from .broker import Broker, HOST, READER, ROOT
from .journal import Journal, history, overview, snapshot, utc_ms
from .live import measurement, plans
from .mqtt import Connection
from .schema import Packet, decode


DIRECTORY = Path(__file__).resolve().parents[2] / "artifacts/mqtt-local/phase-10-2"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def wait_for(predicate, timeout=15):
    deadline = monotonic() + timeout
    while not predicate():
        if monotonic() >= deadline:
            raise TimeoutError("Timed out waiting for the local telemetry condition")
        sleep(.02)


def _denied(broker, user=None):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if user:
        client.username_pw_set(user, secrets.token_urlsafe())
    result = []
    client.on_connect = lambda c, u, f, code, props: result.append(code.is_failure)
    try:
        client.connect(HOST, broker.port)
        for _ in range(10):
            client.loop(timeout=.2)
            if result:
                break
        require(result == [True], "Broker failed to reject invalid credentials")
    finally:
        client.disconnect()


def _clients(broker, stack):
    clients = {}
    for name in broker.devices:
        clients[name] = Connection(broker, name).start()
        stack.callback(clients[name].close)
    for client in clients.values():
        client.wait()
    return clients


def _publish(link, route, payload):
    info = link.client.publish(route, payload, qos=1, retain=False)
    info.wait_for_publish(timeout=5)
    require(info.is_published(), "Missing broker PUBACK")


def recovery(path):
    """Test durable subscription delivery, a new receiver object and an actual broker kill."""
    profiles = VirtualStreamGenerator(num_consumers=2).consumer_profiles
    first, second = profiles
    with Broker(profiles) as broker, ExitStack() as stack:
        _denied(broker)
        _denied(broker, first)
        clients = _clients(broker, stack)
        link = clients[first]
        start = utc_ms() - 2000
        saved = plans(profiles, start, 500, heartbeat_ms=500, lateness_ms=30_000)
        saved[second] = replace(saved[second], last_sequence=0, lateness_ms=300, max_age_ms=1500)
        plan = saved[first]
        packets = [measurement(plan, profiles[first], i) for i in range(3)]
        route = topic(ROOT, first, "reading")
        late = measurement(saved[second], profiles[second], 0)
        beat = Packet(plan.identity, "heartbeat", 0, utc_ms(), 0, 0)

        def counts(key):
            with snapshot(path) as db:
                return overview(db)["counts"].get(key, 0)

        with closing(Journal(path)) as db, ExitStack() as session:
            db.provision(saved)
            rx = Connection(broker, READER, db).start()
            session.callback(rx.close)
            rx.wait()
            require(db.stage(packets[0]) and db.stage(packets[1]), "Outbox staging failed")
            # A valid payload sent by a different authenticated meter must not reach the receiver.
            _publish(clients[second], route, packets[0].encode())
            require(clients[second].publish(late), "Late test publication failed")
            _publish(link, route, b"{")
            beat = replace(beat, timestamp_ms=utc_ms())
            require(link.publish(beat), "Heartbeat publication failed")
            _publish(link, route, packets[1].encode())
            _publish(link, route, packets[1].encode())
            wait_for(lambda: counts("duplicate") == 1 and counts("late") == 1)
            with snapshot(path) as snap:
                current = overview(snap)
                require(current["devices"][0]["buffered"] == 1 and current["queued"] == 1,
                        "ACL or delayed ordering failed")
                require(current["counts"].get("malformed") == 1 and counts("heartbeat") == 1,
                        "Bad message handling or heartbeat failed")

        # Subscriber and writer are closed. Mosquitto owns a persistent QoS 1 subscription.
        _publish(link, route, packets[0].encode())
        with closing(Journal(path)) as db, ExitStack() as session:
            require(db.provision(saved) == saved, "Device schedules changed on reopen")
            require(db.outstanding() == packets[:1], "Lost uncommitted transmitter data")
            rx = Connection(broker, READER, db).start()
            session.callback(rx.close)
            rx.wait()
            wait_for(lambda: counts("accepted") == 1)
            _publish(link, route, packets[1].encode())
            require(link.publish(beat), "Heartbeat retry failed")
            wait_for(lambda: counts("duplicate") == 3)
            broker.stop()
            wait_for(lambda: all(not c.ready.is_set() for c in [rx, *clients.values()]))
            require(db.stage(packets[2]) and not link.publish(packets[2]), "Offline retry failure")
            broker.start()
            for c in [rx, *clients.values()]:
                c.wait()
                require(c.connections >= 2, "Missing reconnect")
            pending = db.outstanding()
            require(pending == [packets[2]] and link.publish(pending[0]), "Retry unavailable")
            wait_for(lambda: counts("accepted") == 2)
            require(not db.outstanding(), "Uncommitted retry")
            sleep(1.55)
            db.advance()
            with snapshot(path) as snap:
                status = overview(snap)
                require(status["devices"][0]["state"] == "offline", "Inactivity missed")
                events = history(snap, first)["events"]
                numbers = [e["first_seq"] for e in events if e["kind"] == "reading"]
                require(numbers == [0, 1, 2], "Missing, duplicated or unordered events")
                gaps = history(snap, second)["events"]
                require(len(gaps) == 1 and gaps[0]["kind"] == "gap", "Late arrival overwrote a gap")
            require(link.publish(replace(beat, sequence=2, timestamp_ms=utc_ms())), "Reconnect failed")
            wait_for(lambda: counts("heartbeat") == 2)
            with snapshot(path) as snap:
                status = overview(snap)
                require(status["devices"][0]["state"] == "online", "Heartbeat recovery missed")
                require("heartbeat_gap" in history(snap, first)["events"][-1]["flags"],
                        "Missing heartbeat sequence undetected")
                require(snap.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "SQLite integrity")
            rx.check()
            return dict(counts=status["counts"], stored_sequences=numbers, missing=1,
                        denied_logins=2, forbidden_publications_delivered=0, queued=status["queued"],
                        receiver_restarts=1, broker_restarts=1, offline_recovered=True)


class _MeasuredJournal(Journal):
    def __init__(self, path):
        super().__init__(path)
        self.commits = {}

    def receive(self, route, payload, **kwargs):
        status = super().receive(route, payload, **kwargs)
        end = perf_counter_ns()
        if status == "accepted":
            packet = decode(payload)
            self.commits[packet.identity.device_id, packet.sequence] = end
        return status


def _usage(pid):
    """Use optional existing process instrumentation only in this benchmark."""
    try:
        import psutil
    except ImportError:
        return None

    processes = [psutil.Process(), psutil.Process(pid)]
    rss = [0, 0]
    cpu = [sum(p.cpu_times()[:2]) for p in processes]

    def sample():
        for i, proc in enumerate(processes):
            rss[i] = max(rss[i], proc.memory_info().rss)
        return {name: dict(peak_sampled_rss_mib=round(rss[i] / 2**20, 2),
                           cpu_seconds=round(sum(processes[i].cpu_times()[:2]) - cpu[i], 4))
                for i, name in enumerate(("python", "mosquitto"))}
    return sample


def _latency(samples):
    ordered = sorted(samples)
    return {key: round(ordered[ceil(q * len(samples)) - 1] / 1e6, 3)
            for key, q in [("p50_ms", .5), ("p95_ms", .95), ("p99_ms", .99), ("max_ms", 1)]}


def benchmark(path, devices=8, per_device=48, cadence_ms=0):
    """Concurrent QoS 1 sends, either paced in real time or an unpaced backlog."""
    profiles = VirtualStreamGenerator(num_consumers=devices).consumer_profiles
    expected = devices * per_device
    with Broker(profiles) as broker, closing(_MeasuredJournal(path)) as journal, ExitStack() as stack:
        rx = Connection(broker, READER, journal).start()
        stack.callback(rx.close)
        rx.wait()
        clients = _clients(broker, stack)
        epoch = utc_ms() if cadence_ms else utc_ms() - per_device * 100
        plans_by_name = journal.provision(plans(profiles, epoch, cadence_ms or 100,
                                                lateness_ms=60_000))
        batches = {name: [measurement(plan, profiles[name], n) for n in range(per_device)]
                   for name, plan in plans_by_name.items()}
        journal.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        baseline = path.stat().st_size
        issued = {}
        start_gate = Barrier(devices + 1, timeout=10)

        def producer(name):
            start_gate.wait()
            for p in batches[name]:
                if cadence_ms:
                    target = start + cadence_ms * p.sequence * 1_000_000
                    sleep(max(0, target - perf_counter_ns()) / 1e9)
                require(journal.stage(p), "Unable to stage test packet")
                issued[name, p.sequence] = perf_counter_ns()
                require(clients[name].publish(p), "Unable to publish test packet")

        sample = _usage(broker.process.pid)
        with ThreadPoolExecutor(max_workers=devices) as pool:
            writers = [pool.submit(producer, name) for name in profiles]
            start_cpu = process_time()
            start = perf_counter_ns()
            start_gate.wait()
            timeout = monotonic() + 45
            while len(journal.commits) < expected and monotonic() < timeout:
                rx.check()
                for w in writers:
                    if w.done():
                        w.result()
                if sample:
                    sample()
                sleep(.02)
            for w in writers:
                w.result()
        resources = sample() if sample else {"python_cpu_seconds": process_time() - start_cpu}
        with snapshot(path) as db:
            stored = {(device, seq): raw for device, seq, raw in db.execute(
                "SELECT device,first_seq,packet FROM events WHERE kind='reading'")}
            require(overview(db)["queued"] == 0, "Backlog after burst")
            require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "Invalid SQLite journal")
        require(stored.keys() == issued.keys() == journal.commits.keys(), "Packet loss in burst")
        require(all(stored[k, i] == batches[k][i].encode() for k, i in issued), "Measurement changed")
        elapsed = (max(journal.commits.values()) - start) / 1e9
        wal_bytes = Path(str(path) + "-wal").stat().st_size
        journal.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        growth = path.stat().st_size - baseline
        return dict(devices=devices, per_device=per_device, cadence_ms=cadence_ms,
                    issued=len(issued), stored=len(stored),
                    lost=len(issued) - len(stored), seconds=round(elapsed, 4),
                    committed_per_second=round(len(stored) / elapsed, 2),
                    publish_to_commit=_latency([journal.commits[k] - issued[k] for k in issued]),
                    baseline_bytes=baseline, growth_bytes=growth, bytes_per_reading=growth / len(stored),
                    wal_before_checkpoint_bytes=wal_bytes, resources=resources)


def main():
    with TemporaryDirectory() as folder:
        path = Path(folder)
        results = dict(paho=version("paho-mqtt"), sqlite=sqlite3.sqlite_version,
                       recovery=recovery(path / "restart.sqlite3"),
                       paced=benchmark(path / "paced.sqlite3", per_device=24, cadence_ms=250),
                       burst=benchmark(path / "burst.sqlite3"))
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    data = json.dumps(results, indent=2, sort_keys=True)
    (DIRECTORY / "summary.json").write_text(data + "\n", encoding="utf-8")
    print(data)


if __name__ == "__main__":
    main()
