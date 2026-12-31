"""Host firmware core + Paho transport + private TLS Mosquitto + durable DC receiver."""
from contextlib import ExitStack, closing, contextmanager
import json
import os
from pathlib import Path
from queue import Queue
import shutil
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from time import sleep

import paho.mqtt.client as mqtt

from .adapters import topic
from .broker import Broker, HIDDEN, HOST, ROOT
from .dc import DcJournal
from .dc_mqtt import DcLink
from .journal import utc_ms
from .mqtt import Connection
from .schema import decode
from .validation import require, wait_for


DEVICE = "MOCK_DC_001"
FIRMWARE = Path(__file__).resolve().parents[2] / "firmware/esp32"


@contextmanager
def native(folder):
    """Compile and exercise the production C++ headers. The host supplies the transport."""
    exe = Path(folder) / ("exercise.exe" if os.name == "nt" else "exercise")
    subprocess.run(["g++", "-std=c++11", "-D__STDC_FORMAT_MACROS=1", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", str(FIRMWARE / "include"), str(FIRMWARE / "host/exercise.cpp"), "-o", str(exe)],
                   check=True, creationflags=HIDDEN)
    with subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=HIDDEN) as proc:
        def command(line):
            proc.stdin.write(line.encode("ascii") + b"\n")
            proc.stdin.flush()
            response = proc.stdout.readline().strip()
            require(response, "C++ exercise failed")
            return response

        try:
            require(proc.stdout.readline().strip() == b"ready", "C++ firmware assertions failed")
            yield command
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
            require(proc.returncode == 0, "C++ exercise terminated unexpectedly")


class TlsBroker(Broker):
    """Temporary loopback-only test listener, credentials and certificate."""

    host = HOST

    def _configure(self):
        super()._configure()
        # Portable OpenSSL builds need not have a global configuration file.
        (self.folder / "test.cnf").write_text("[req]\ndistinguished_name=dn\n[dn]\n", encoding="ascii")
        subprocess.run(["openssl", "req", "-config", "test.cnf", "-x509", "-newkey", "rsa:2048",
                        "-nodes", "-days", "1",
                        "-keyout", "server.key", "-out", "server.pem", "-subj", "/CN=localhost",
                        "-addext", f"subjectAltName=IP:{HOST}"], cwd=self.folder, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=HIDDEN)
        with (self.folder / "broker.conf").open("a", encoding="ascii") as file:
            file.write("certfile server.pem\nkeyfile server.key\ntls_version tlsv1.2\n")

    def authenticate(self, client, username):
        super().authenticate(client, username)
        client.tls_set(ca_certs=str(self.folder / "server.pem"))


class HostTransport(Connection):
    def __init__(self, broker):
        super().__init__(broker, DEVICE)
        self.receipts = Queue()
        self.route = topic(ROOT, DEVICE, "receipt")
        self.client.on_subscribe = self._subscribed
        self.client.on_message = self._message

    def _connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure or client.subscribe(self.route, qos=1)[0] != mqtt.MQTT_ERR_SUCCESS:
            self.error = "TLS host subscription failed"
        else:
            self.connections += 1

    def _subscribed(self, client, userdata, mid, reason_codes, properties):
        if len(reason_codes) == 1 and reason_codes[0].value == 1:
            self.ready.set()
        else:
            self.error = "Receipt topic unavailable"

    def _message(self, client, userdata, message):
        if message.topic == self.route and message.qos == 1 and not message.retain:
            self.receipts.put(message.payload)

    def send(self, raw):
        p = decode(raw)
        require(p.identity.device_id == DEVICE, "Wrong test publisher")
        info = self.client.publish(topic(ROOT, DEVICE, p.kind), raw, qos=1, retain=False)
        info.wait_for_publish(timeout=8)
        require(info.is_published(), "PUBACK missing")


def buffering(command, path):
    """A separate, accelerated 24-slot silence with exactly eight capacity evictions."""
    start = utc_ms() // 1000 * 1000 - 23000
    command(f"begin 1 {start}")
    for i in range(24):
        require(command(f"sample {i}") == b"1", "Sampling failed")
    require(command("state") == b"16 8", "Offline ring did not enforce its bound")
    with closing(DcJournal(path, DEVICE, mock=True)) as journal:
        for i in range(8, 24):
            raw = command(f"send {i}")
            require(decode(raw).sequence == i, "Wrong retry order")
            status, receipt = journal.receive(topic(ROOT, DEVICE, "reading"), raw, qos=1, retained=False,
                                              now=start + 23000)
            require(status == "buffered" and receipt, "Receiver did not persist pending data")
            require(command("ack " + receipt.decode()) == b"1", "Receipt was not accepted")
    with closing(DcJournal(path, DEVICE, mock=True)) as journal:
        journal.advance(start + 28000)
        counts = dict(journal.db.execute("SELECT kind,SUM(last_seq-first_seq+1) FROM events GROUP BY kind"))
        require(counts == {"gap": 8, "reading": 16}, "Missing slot or buffer conservation failed")
    require(command("state") == b"0 8", "Overflow count lost")
    return counts


def _counts(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return dict(db.execute("SELECT status,total FROM counts"))


def _wait_until(target):
    sleep(max(0, (target - utc_ms()) / 1000))


def transport(command, path):
    """Disconnect both MQTT clients and deliberately lose one post-commit receipt."""
    with TlsBroker([DEVICE], receipts=True) as broker, ExitStack() as stack:
        tx = stack.enter_context(closing(HostTransport(broker).start()))
        tx.wait()
        with closing(DcJournal(path, DEVICE, mock=True)) as initial, closing(DcLink(broker, initial).start()) as rx:
            rx.wait()
            start = utc_ms() // 1000 * 1000
            command(f"begin 2 {start}")
            command("sample 0")
            first = command("send 0")
            tx.send(first)
            lost = tx.receipts.get(timeout=8)
            tx.send(command("beat 0"))
            wait_for(lambda: _counts(path).get("heartbeat") == 1)
        journal = stack.enter_context(closing(DcJournal(path, DEVICE, mock=True)))
        rx = stack.enter_context(closing(DcLink(broker, journal).start()))
        rx.wait()
        broker.stop()
        wait_for(lambda: not tx.ready.is_set() and not rx.ready.is_set())
        # Real one-second waits for the next three scheduled samples.
        for i in (1, 2, 3):
            _wait_until(start + i * 1000)
            command(f"sample {i}")
        require(command("state") == b"4 8", "Lost the unacknowledged head during outage")
        broker.start()
        rx.wait()
        tx.wait()
        require(min(rx.connections, tx.connections) >= 2, "Reconnect did not complete")
        command("reconnect")
        retry = command("send 1")
        require(retry == first, "Retry mutated the original packet")
        tx.send(retry)
        receipt = tx.receipts.get(timeout=8)
        require(receipt == lost and command("ack " + receipt.decode()) == b"1", "Duplicate receipt failed")
        for i in range(1, 8):
            if i >= 4:
                _wait_until(start + i * 1000)
                command(f"sample {i}")
            raw = command(f"send {i + 1}")
            require(decode(raw).sequence == i, "Wrong transmission order")
            tx.send(raw)
            require(command("ack " + tx.receipts.get(timeout=8).decode()) == b"1", "Wrong receipt")
        require(command("state") == b"0 8", "Live backlog remains")
        # Simulate a new boot and a delayed copy of the preceding generation.
        anchor = utc_ms() // 1000 * 1000 + 1000
        _wait_until(anchor)
        command(f"begin 3 {anchor}")
        command("sample 0")
        require(command("ack " + lost.decode()) == b"0", "Old receipt retired a new sample")
        tx.send(command("send 0"))
        require(command("ack " + tx.receipts.get(timeout=8).decode()) == b"1", "New boot rejected")
        tx.send(first)
        wait_for(lambda: _counts(path).get("retired_session") == 1)
        tx.check()
        rx.check()
        counts = _counts(path)
        require(counts == dict(accepted=9, heartbeat=1, duplicate=1, retired_session=1), "Unexpected MQTT counts")
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute("""SELECT voltage_v,current_a,power_w,energy_kwh,flags FROM events
                             WHERE kind='reading' ORDER BY id""").fetchall()
        require(len(rows) == 9 and rows[0][:4] == (5, .1, .5, None), "DC unit conversion failed")
        require(abs(rows[1][3] - .5 / 3_600_000) < 1e-16, "kWh integration failed")
        require(rows[2][:3] == (5, 0, 0) and rows[6][:3] == (0, 0, 0), "Lost observed zero")
        require(all(row[:4] == (None,) * 4 for row in rows[3:6]), "Faults appeared as measurements")
        require(all(row[3] is None for row in rows[3:7] + rows[8:]), "Energy gap filled")
        require(all("frequency.missing" in json.loads(row[4]) for row in rows), "Fabricated frequency")
        return dict(counts=counts, readings=len(rows), valid_dc=sum(row[2] is not None for row in rows),
                    intervals_with_energy=sum(row[3] is not None for row in rows),
                    publisher_connections=tx.connections, receiver_connections=rx.connections,
                    subscriber_restarts=1, simulated_boot_changes=1, final_depth=0)


def exercise():
    if not all(shutil.which(tool) for tool in ("openssl", "g++")):
        raise FileNotFoundError("Host verification requires OpenSSL and g++")
    with TemporaryDirectory() as tmp, native(tmp) as command:
        folder = Path(tmp).resolve()
        return dict(offline=buffering(command, folder / "offline.db"),
                    tls_mqtt=transport(command, folder / "tls.db"))


if __name__ == "__main__":
    print(json.dumps(exercise(), indent=2))
