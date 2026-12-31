"""Private DC/AC boundary checks, outage experiments and whole-process MQTT recovery."""
import argparse
from contextlib import closing, ExitStack
from dataclasses import replace
import json
from math import isclose
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import paho.mqtt.client as mqtt

from src.live_diagnostics.engine import CHANNELS, STEP
from src.live_diagnostics.processor import Worker, view
from src.live_diagnostics.stress import _connect, _schedule
from src.simulator.stream_generator import VirtualStreamGenerator
from src.telemetry.adapters import topic
from src.telemetry.broker import Broker, HIDDEN, HOST, ROOT
from src.telemetry.dc_validation import DEVICE as DC_DEVICE, TlsBroker, exercise, native
from src.telemetry.journal import Journal, QUEUE_LIMIT, overview, snapshot, utc_ms
from src.telemetry.live import Fleet, READING_CREDIT, measurement, plans
from src.telemetry.schema import Packet, Sample, UNITS
from src.telemetry.validation import _publish, recovery, require, wait_for

from .support import api, record


A, B = "SIM_CONS_001", "SIM_CONS_002"


def outage(path, seconds, grace):
    """Use actual broker downtime and the live fleet's normal retries and clock."""
    profiles = VirtualStreamGenerator(num_consumers=8).consumer_profiles
    with Broker(profiles) as broker, closing(Journal(path)) as db, ExitStack() as stack:
        rx, clients = _connect(broker, db, stack)
        schedules = db.provision(plans(profiles, utc_ms(), 1000, lateness_ms=grace))
        worker = stack.enter_context(Worker(path))
        fleet = Fleet(profiles, schedules, db, clients)

        def drive(duration):
            end = monotonic() + duration
            while monotonic() < end:
                fleet.step()
                rx.check()
                worker.check()
                sleep(.025)

        drive(1.5)
        broker.stop()
        start = monotonic()
        drive(seconds)
        require(all(not c.ready.is_set() for c in [rx, *clients.values()]), "Disconnect not observed")
        with snapshot(path) as src:
            silent = overview(src)
        broker.start()
        while not all(c.ready.is_set() for c in [rx, *clients.values()]):
            require(monotonic() < start + seconds + 25, "Broker reconnect timeout")
            drive(.1)
        disconnected = monotonic() - start
        drive(3)
        wait_for(lambda: not db.outstanding())
        with snapshot(path) as src:
            restored = overview(src)
            require(all(d["state"] == "online" for d in restored["devices"]), "Meter still offline")
            missing = sum(d["missing"] for d in restored["devices"])
            total = sum(d["next_sequence"] for d in restored["devices"])
        require(not any(d["buffered"] for d in restored["devices"]), "Unreleased packets")
    with view(path) as (db, _, progress):
        samples = [json.loads(row[0]) for row in db.execute("SELECT body FROM measurements")]
        omitted = sum(row.get("missing", 0) for row in samples)
        readings = sum(row["kind"] == "reading" for row in samples)
        require(omitted == missing and total == readings + missing, "Outage sequence conservation")
        require(not progress["pending_journal_events"] and not restored["queued"], "Unfinished outage recovery")
        require(not db.execute("SELECT 1 FROM alerts").fetchone(), "Outage caused electrical alarm")
    return dict(devices=len(profiles), broker_stop_s=seconds, until_reconnected_s=round(disconnected, 3),
                grace_ms=grace, observed=readings, missing=missing, scheduled=total, counts=restored["counts"],
                queued_at_stop_end=silent["queued"], offline_devices=sum(
                    d["state"] == "offline" for d in silent["devices"]), final_outbox=0, final_backlog=0)


def _negative_login(broker, username):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.tls_set(ca_certs=str(broker.folder / "server.pem"))
    if username:
        client.username_pw_set(username, secrets.token_urlsafe(24))
    result = []
    client.on_connect = lambda c, u, f, code, p: result.append(code.is_failure)
    try:
        client.connect(HOST, broker.port)
        for _ in range(20):
            client.loop(timeout=.2)
            if result:
                break
        require(result == [True], "Missing TLS authentication denial")
    finally:
        client.disconnect()


def security(path):
    """Positive and negative controls on a disposable TLS broker with test identities."""
    with (TemporaryDirectory() as temp, native(temp) as command,
          TlsBroker([A, B, DC_DEVICE]) as broker, closing(Journal(path)) as db, ExitStack() as stack):
        with socket.create_connection((HOST, broker.port), timeout=4) as connection:
            try:
                ssl.create_default_context().wrap_socket(connection, server_hostname=HOST)
            except ssl.SSLCertVerificationError:
                pass
            else:
                raise AssertionError("Untrusted server certificate accepted")
        _negative_login(broker, None)
        _negative_login(broker, A)
        scheduled = db.provision(plans([A, B], utc_ms()-2000, 1000, lateness_ms=30000))
        worker = stack.enter_context(Worker(path))
        rx, clients = _connect(broker, db, stack)
        sent = []
        subscribed = []
        peer = clients[B].client
        peer.on_message = lambda c, u, m: sent.append(m.topic)
        peer.on_subscribe = lambda c, u, mid, codes, props: subscribed.append(mid)
        route = topic(ROOT, A, "reading")
        peer.subscribe(route, qos=1)
        wait_for(lambda: bool(subscribed))
        profile = VirtualStreamGenerator(num_consumers=1).consumer_profiles[A]
        first = measurement(scheduled[A], profile, 0)
        # A second meter has no write permission on A. Even A cannot put
        # another device's payload under its own topic.
        _publish(clients[B], route, first.encode())
        _publish(clients[A], route, replace(first, identity=scheduled[B].identity).encode())
        command(f"begin 1 {utc_ms()//1000*1000}")
        command("sample 0")
        _publish(clients[DC_DEVICE], topic(ROOT, DC_DEVICE, "reading"), command("send 0"))
        _publish(clients[A], route, b"{")
        _publish(clients[A], route, first.encode())
        # A subsequent publisher and receiver barrier prevents an early negative assertion.
        _publish(clients[B], topic(ROOT, B, "reading"), replace(first, identity=scheduled[B].identity).encode())

        def counts():
            with snapshot(path) as src:
                return overview(src)["counts"]

        wait_for(lambda: counts().get("accepted", 0) == 2)
        rx.check()
        worker.check()
        status = counts()
        require(status == {"accepted": 2, "unprovisioned": 2, "malformed": 1} and not sent,
                "Cross-meter delivery or profile mismatch")
    with api(path) as get:
        get(auth=False, expected=401)
        get(Authorization="Bearer " + secrets.token_urlsafe(), expected=401)
        get(expected=403, **{"X-Forwarded-For": HOST})
        get(expected=403, Origin="https://example.invalid")
        get(expected=405, method="POST")
        get(f"/{A}/measurements?limit=101", expected=422)
        get(f"/{DC_DEVICE}/measurements", expected=404)
        get(f"/{DC_DEVICE}/investigations", expected=404)
        status_body, _, _ = get()
        require({d["device_id"] for d in status_body["devices"]} == {A, B}, "Wrong device snapshot")
    return dict(rejected_logins=2, untrusted_certificate_rejected=True, unauthorized_writes_delivered=0,
                forbidden_reads=len(sent), ingestion=status, rejected_http_requests=8)


def overflow(path):
    """Fill the AC retry queue. Lose one admission and deliberately skew another input."""
    profile = VirtualStreamGenerator(num_consumers=1).consumer_profiles[A]
    plan = _schedule(A, utc_ms()-72*5000, 5000, 72)
    packets = [measurement(plan, profile, i) for i in range(72)]
    packets[65] = replace(packets[65], timestamp_ms=packets[65].timestamp_ms + 100)
    with closing(Journal(path)) as db:
        db.provision({A: plan})
        require(all(db.stage(p) for p in packets[:QUEUE_LIMIT]), "Queue filled early")
        require(not db.stage(packets[64]), "Queue overflow escaped")
    with TlsBroker([A]) as broker, closing(Journal(path)) as db, ExitStack() as stack:
        require(db.outstanding() == packets[:64], "Incomplete retry recovery")
        worker = stack.enter_context(Worker(path))
        rx, clients = _connect(broker, db, stack)
        for i in range(0, 64, READING_CREDIT):
            for p in packets[i:i+READING_CREDIT]:
                require(clients[A].publish(p), "Retry send failed")
            wait_for(lambda: len(db.outstanding()) == 64-i-READING_CREDIT)
        for p in packets[65:]:
            require(db.stage(p) and clients[A].publish(p), "Post-overflow send failed")
        wait_for(lambda: not db.outstanding())
        db.advance(plan.due(71) + plan.lateness_ms + 1)
        rx.check()
        worker.check()
        with snapshot(path) as src:
            counters = dict(src.execute("SELECT status,total FROM counts"))
            missing = [tuple(r) for r in src.execute("SELECT first_seq,last_seq FROM events WHERE kind='gap'")]
            require(missing == [(64, 65)] and counters.get("timestamp_mismatch") == 1
                    and counters.get("outbox_full") == 1, "Expected overflow and mismatch")
    with api(path) as get:
        body, _, _ = get(f"/{A}/investigations")
        require([r["outcome"] for r in body["items"]] == ["no_rule_triggered", "insufficient_evidence"],
                "Missing input must withhold the affected diagnostic decision")
        events, _, _ = get(f"/{A}/measurements?limit=100")
        rows = events["items"]
        require(len(rows) == 71 and rows[64]["kind"] == "gap" and rows[64]["missing"] == 2 and
                "mean_active_kw" not in rows[64] and not get(f"/{A}/alerts")[0]["items"], "Fabricated evidence")
    return dict(counters=counters, observed=70, gap=missing, reports=2, withheld=1, alerts=0)


def _reading(plan, index):
    values = (.01, 230, 1, 50)
    if plan.identity.device_id == A:
        if index <= 8 or index == 12:
            values = (.01, 190, 1, 50)
        elif index == 9:
            values = (.01, 190, 1, 58)
        elif index == 10:
            values = (.01, 190, 1, 0)
        elif index == 14:
            values = (0, 0, 0, 0)
    samples = tuple(Sample(k, v, UNITS[k]) for k, v in zip(CHANNELS, values, strict=True))
    # Accepted by transport (20 ms budget), unusable on the electrical grid.
    return Packet(plan.identity, "reading", index, plan.due(index) + (10 if index == 7 else 0),
                  plan.interval_ms, 0, samples)


def _child(path, resume):
    """Each leg owns every broker, client, SQLite handle and worker in its process."""
    if resume:
        with view(path) as (_, schedules, progress):
            require(progress["pending_journal_events"] == 1, "Missing diagnostic restart backlog")
    else:
        first = utc_ms() - 20 * STEP
        schedules = {d: _schedule(d, first, STEP, 16) for d in (A, B)}
    with TlsBroker(schedules) as broker, closing(Journal(path)) as db, ExitStack() as stack:
        db.provision(schedules)
        rx, clients = _connect(broker, db, stack)

        def emit(device, i):
            p = _reading(schedules[device], i)
            require(db.stage(p) and clients[device].publish(p), "Recovery publication failed")
            wait_for(lambda: p not in db.outstanding())
            rx.check()

        if not resume:
            with Worker(path):
                emit(B, 0)
                for i in range(4):
                    emit(A, i)
            # Exit normally with one committed measurement still awaiting projection,
            # one unsent reading and a later packet already buffered on the receiver.
            emit(A, 4)
            require(db.stage(_reading(schedules[A], 5)), "Could not stage restart packet")
            emit(A, 6)
            return
        with Worker(path):
            pending = db.outstanding()
            require(pending == [_reading(schedules[A], 5)] and clients[A].publish(pending[0]), "Retry lost")
            wait_for(lambda: not db.outstanding())
            require(clients[A].publish(_reading(schedules[A], 6)), "Duplicate send failed")
            for i in range(7, 16):
                emit(A, i)
            emit(B, 1)
            for d in (A, B):
                heartbeat = Packet(schedules[d].identity, "heartbeat", 0, utc_ms(), 0, 0)
                require(db.stage(heartbeat) and clients[d].publish(heartbeat), "Heartbeat failed")
            wait_for(lambda: not db.outstanding())
            rx.check()


def _pages(get, suffix):
    cursor, result = 0, []
    while True:
        batch, _, _ = get(f"/{A}/{suffix}?limit=3&after={cursor}")
        if not batch["items"]:
            require(batch["next_after"] == cursor, "Empty page lost cursor")
            return result
        require(batch["next_after"] > cursor, "Non-advancing cursor")
        cursor = batch["next_after"]
        result.extend(batch["items"])


def _verify_api(get):
    fleet, _, _ = get()
    require(fleet["queued"] == 0 and fleet["counts"]["duplicate"] == 1 and
            fleet["counts"]["buffered"] == 1, "Incomplete or duplicate replay")
    require(all(d["state"] == "online" and d["last_heartbeat_ms"] and d["missing"] == 0
                for d in fleet["devices"]), "Wrong device status")
    history = get(f"/{A}/events")[0]["events"]
    samples = _pages(get, "measurements")
    reports = _pages(get, "investigations")
    events = _pages(get, "diagnostic-events")
    alerts = _pages(get, "alerts")
    require(len(samples) == len(reports) == 16 and len(history) == 17 and
            [m["first_seq"] for m in samples] == list(range(16)), "Replay coverage or pagination error")
    for m, source, report in zip(samples, history[:-1], reports, strict=True):
        require(m["source_id"] == source["id"] == report["id"] and
                m["timestamp_ms"] == source["timestamp_ms"] and m["units"] == UNITS, "Broken provenance")
    require("off_grid" in samples[7]["flags"] and samples[7]["mean_active_kw"] is None and
            reports[7]["outcome"] == "insufficient_evidence", "Off-grid evidence accepted")
    require(samples[14]["mean_active_kw"] == 0 and isclose(samples[0]["mean_active_kw"], .2), "Power mismatch")
    sags = [a for a in alerts if a["hypothesis"] == "undervoltage"]
    require(len(sags) == 2 and sags[0]["hits"] == 10 and sags[1]["hits"] == 1, "Incorrect sag recurrence")
    require(all(a["state"] == "recovered" and a["recovery_report"] for a in alerts) and
            not get(f"/{A}/alerts?state=active")[0]["items"], "Unclosed alarm")
    require(len([e for e in events if e["kind"] == "undervoltage"]) == 3, "Duplicate screen episode")
    first = sags[0]
    transitions = _pages(get, f"alerts/{first['id']}/transitions")
    states = [(t["state"], t["severity"]) for t in transitions]
    require(states == [("active", "review"), ("active", "elevated"), ("unverified", "elevated"),
                       ("active", "review"), ("recovered", "review")], "Invalid episode transitions")
    expected = {9: {"undervoltage", "frequency_deviation"}, 10: {"meter_inconsistency", "undervoltage"},
                14: {"supply_interruption"}, 15: {"supply_recovery"}}
    for i, names in expected.items():
        details = get(f"/{A}/investigations/{reports[i]['id']}")[0]
        ranked = {r["hypothesis"] for r in details["case"]["hypotheses"] if r["rank"] is not None}
        require(ranked == names and details["slot"]["trace"] and details["report"]
                and details["progress"]["pending_journal_events"] == 0, "Unexpected investigation")
    get(f"/{B}/investigations/{reports[0]['id']}", expected=404)
    get(f"/{B}/alerts/{first['id']}/transitions", expected=404)
    return dict(meters=2, processes=2, replayed_pending=1, projection_backlog_recovered=1,
                buffered_recovered=1, duplicate=1, focal_reports=len(reports), alerts=len(alerts),
                sag_episodes=len(sags), sag_history=states, off_grid_withheld=1, final_active=0)


def process_restart(path):
    for leg in ("before", "after"):
        subprocess.run([sys.executable, "-B", "-m", "src.iot_validation.recovery", "--leg", leg,
                        "--store", str(path)], check=True, creationflags=HIDDEN, timeout=120)
    with view(path) as (db, _, _), snapshot(path) as src:
        require(all(conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok" for conn in (db, src)),
                "Restart integrity failure")
    with api(path) as get:
        return _verify_api(get)


def run():
    with TemporaryDirectory() as root:
        folder = Path(root).resolve()
        checks = (("short", lambda: outage(folder/"short.db", .6, 5000)),
                  ("prolonged", lambda: outage(folder/"long.db", 10, 5000)),
                  ("extended_grace", lambda: outage(folder/"extended.db", 10, 20000)),
                  ("overflow", lambda: overflow(folder/"full.db")),
                  ("tls", lambda: security(folder/"tls.db")),
                  ("subscriber", lambda: recovery(folder/"receiver.db")),
                  ("whole_process", lambda: process_restart(folder/"restart.db")),
                  ("dc_mock", exercise))
        results = {}
        for name, check in checks:
            results[name] = check()
            print(name, json.dumps(results[name]), flush=True)
        record("recovery", results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--leg", choices=("before", "after"))
    parser.add_argument("--store", type=Path)
    args = parser.parse_args()
    if args.leg and args.store:
        _child(args.store, args.leg == "after")
    elif args.leg or args.store:
        parser.error("Supply both child arguments or neither")
    else:
        run()
