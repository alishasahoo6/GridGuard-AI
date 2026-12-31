"""Boundary adapters. The caller supplies the session, receipt clock and broker binding."""
from datetime import date, datetime, timedelta, timezone
from typing import TYPE_CHECKING

from .receiver import ClockSync, Receiver, Receipt
from .schema import DAILY, DAY, Identity, Packet, Sample, decode

if TYPE_CHECKING:
    from src.simulator.stream_generator import StreamReading


EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def unix_ms(stamp: datetime) -> int:
    if stamp.utcoffset() is None or stamp.microsecond % 1000:
        raise ValueError("Require an offset-aware time with millisecond precision")
    return (stamp - EPOCH) // timedelta(milliseconds=1)


def virtual_packet(reading: "StreamReading", session_id: str, first_day: date) -> Packet:
    """Preserve simulator consumer, feeder, daily energy and original date ordering."""
    if reading.is_simulated is not True or type(first_day) is not date:
        raise ValueError("Require a virtual stream and its starting day")
    day = date.fromisoformat(reading.timestamp)
    if day.isoformat() != reading.timestamp:
        raise ValueError("Expected a canonical simulator date")
    identity = Identity(reading.consumer_id, session_id, DAILY, reading.feeder_id)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), timezone.utc)
    # Delivery annotations are not changes in sensor quality.
    quality = "ok"
    flags = set(reading.data_quality_flags.split(","))
    if "NEGATIVE_READING" in flags:
        quality = "invalid"
    elif (flags - {"VALID", "ZERO_READING", "MISSING_VALUE", "DUPLICATE_READING"}
          or "MISSING_VALUE" in flags and reading.consumption_value is not None
          or "ZERO_READING" in flags and reading.consumption_value != 0):
        quality = "suspect"
    return Packet(identity, "reading", (day - first_day).days, unix_ms(end), DAY, 0,
                  (Sample("energy", reading.consumption_value, "kWh", quality),))


def topic(root: str, device_id: str, kind: str) -> str:
    if not root or root.endswith("/") or any(c in root for c in ("+", "#", "\x00")):
        raise ValueError("Use a literal MQTT topic prefix")
    return f"{root}/v1/{device_id}/{kind}"


def deliver(receiver: Receiver, root: str, message_topic: str, payload: bytes, *,
            received_ms: int, retained: bool, sync: ClockSync | None = None) -> Receipt:
    """Accept MQTT-style topic and bytes only after transport authentication upstream."""
    if retained is not False:
        raise ValueError("Retained messages cannot establish current telemetry")
    packet = decode(payload)
    if message_topic != topic(root, receiver.schedule.identity.device_id, packet.kind):
        raise ValueError("Unexpected topic for device or packet kind")
    return receiver.ingest(packet, received_ms, sync=sync)
