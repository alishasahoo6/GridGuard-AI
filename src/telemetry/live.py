"""Local virtual meters, a loopback Mosquitto process and a durable Paho receiver."""
import argparse
from contextlib import ExitStack, closing
from math import sin
from time import monotonic, sleep
from uuid import uuid4

from src.live_diagnostics.processor import Worker
from src.simulator.stream_generator import VirtualStreamGenerator

from .broker import Broker, READER
from .journal import DATABASE, Journal, utc_ms
from .mqtt import Connection
from .receiver import Schedule
from .schema import STREAM, UNITS, Identity, Packet, Sample


READING_CREDIT = 4


def plans(devices, first_end_ms, interval_ms, heartbeat_ms=2000, lateness_ms=5000):
    if not 100 <= interval_ms <= 60_000:
        raise ValueError("Select a reporting interval from 100 to 60000 ms")
    return {device: Schedule(Identity(device, uuid4().hex, STREAM, "virtual_fleet"),
                             first_end_ms, interval_ms, tuple(UNITS), capacity=8,
                             clock_tolerance_ms=20, lateness_ms=lateness_ms,
                             max_age_ms=max(3 * interval_ms, lateness_ms + 1000),
                             heartbeat_ms=heartbeat_ms)
            for device in devices}


def measurement(plan, profile, sequence):
    """Generate a new interval from a synthetic load profile without resampling daily records."""
    seconds = plan.interval_ms / 1000
    phase = (sequence + profile["seed"]) / 10
    voltage = round(230 + 3 * sin(phase), 3)
    power_kw = profile["base_mean"] / 24 * (1 + .25 * sin(phase))
    channels = dict(energy=round(power_kw * seconds / 3600, 10), voltage=voltage,
                    current=round(1000 * power_kw / (.95 * voltage), 5), frequency=50)
    samples = tuple(Sample(k, v, UNITS[k]) for k, v in channels.items())
    return Packet(plan.identity, "reading", sequence, plan.due(sequence), plan.interval_ms, 0, samples)


class Fleet:
    """Bounded transmitter. Time skipped while shut down remains unobserved."""

    def __init__(self, profiles, schedules, journal, clients):
        self.profiles = profiles
        self.schedules = schedules
        self.journal = journal
        self.clients = clients
        self.last = journal.cursors()
        self.retry_at = {}
        self.tick_at = 0

    def step(self):
        now = utc_ms()
        if now >= self.tick_at:
            self.journal.advance()
            self.tick_at = now + 200
        for device, plan in self.schedules.items():
            elapsed = now - plan.first_end_ms
            if elapsed < 0:
                continue
            last, beat = self.last[device]
            seq, hb = elapsed // plan.interval_ms, elapsed // plan.heartbeat_ms
            if seq > last:
                packet = measurement(plan, self.profiles[device], seq)
                if self.journal.stage(packet):
                    last = seq
            if hb > beat:
                if self.journal.stage(Packet(plan.identity, "heartbeat", hb, now, 0, 0)):
                    beat = hb
            self.last[device] = last, beat
        pending, admitted = {}, {}
        for packet in self.journal.outstanding():
            device = packet.identity.device_id
            if packet.kind == "reading":
                admitted[device] = admitted.get(device, 0) + 1
                if admitted[device] > READING_CREDIT:
                    continue
            key = (device, packet.kind, packet.sequence)
            due = self.retry_at.get(key, 0)
            if now >= due and self.clients[device].publish(packet):
                due = now + 1000
            pending[key] = due
        self.retry_at = pending


def run(devices=4, interval_ms=1000, port=18883, duration=0):
    if not 1 <= devices <= 32 or not 1024 <= port <= 65535 or duration < 0:
        raise ValueError("Invalid fleet size, local port or duration")
    profiles = VirtualStreamGenerator(num_consumers=devices).consumer_profiles
    with (Broker(profiles, port) as broker, closing(Journal(DATABASE)) as db,
          ExitStack() as diagnostics, ExitStack() as stack):
        rx = Connection(broker, READER, db).start()
        stack.callback(rx.close)
        rx.wait()
        clients = {}
        for name in profiles:
            clients[name] = Connection(broker, name).start()
            stack.callback(clients[name].close)
        for link in clients.values():
            link.wait()
        schedules = db.provision(plans(profiles, utc_ms(), interval_ms))
        worker = diagnostics.enter_context(Worker(DATABASE))
        fleet = Fleet(profiles, schedules, db, clients)
        print(f"Running {devices} virtual meters on 127.0.0.1:{broker.port} with QoS 1", flush=True)
        start = monotonic()
        while not duration or monotonic() - start < duration:
            if broker.process.poll() is not None:
                broker.start()
            rx.check()
            worker.check()
            for link in clients.values():
                link.check()
            fleet.step()
            sleep(.025)
        # Give in-flight commits a chance to finish. Outstanding rows survive a stop.
        end = monotonic() + 2
        while db.outstanding() and monotonic() < end:
            rx.check()
            sleep(.02)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--devices", type=int, default=4)
    parser.add_argument("--interval-ms", type=int, default=1000)
    parser.add_argument("--port", type=int, default=18883)
    parser.add_argument("--duration", type=int, default=0, help="Seconds, or 0 for continuous service")
    try:
        run(**vars(parser.parse_args()))
    except KeyboardInterrupt:
        pass
