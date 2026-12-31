"""Strict v1 wire contract. Times are integer UTC Unix milliseconds."""
from dataclasses import asdict, dataclass
import json
from math import isfinite
import re

from src.electrical.energy import Source


VERSION = "gridguard.telemetry.v1"
DAILY = Source.VIRTUAL_IOT.value
INTERVAL = Source.METER_DEMO.value
STREAM = "simulated_stream_meter"
DEVICE = "device_meter"
MOCK_DC = "esp32_mock_dc"
INA219_DC = "esp32_ina219_dc"
UNITS = {"energy": "kWh", "voltage": "V", "current": "A", "frequency": "Hz"}
DAY = 86_400_000
MAX_SEQ = 2**32 - 1
MAX_MS = 2**53 - 1
MAX_BYTES = 4096


def integer(value, low=0, high=MAX_MS):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("Integer outside the telemetry contract")


@dataclass(frozen=True)
class Identity:
    device_id: str
    session_id: str
    source: str
    origin: str

    @property
    def virtual_ac(self):
        """The v1 mock DC profile shares the simulator source, never the AC pipeline."""
        return self.source == STREAM and self.origin not in (MOCK_DC, INA219_DC)

    def __post_init__(self):
        if self.source not in (DAILY, INTERVAL, STREAM, DEVICE):
            raise ValueError("Unsupported telemetry source")
        for field in (self.device_id, self.session_id, self.origin):
            if not isinstance(field, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", field):
                raise ValueError("Invalid identity or provenance")


@dataclass(frozen=True)
class Sample:
    name: str
    value: float | int | None
    unit: str
    quality: str = "ok"

    def __post_init__(self):
        if not isinstance(self.name, str) or self.name not in UNITS or self.unit != UNITS[self.name]:
            raise ValueError("Unknown channel or incompatible units")
        if self.quality not in ("ok", "suspect", "invalid"):
            raise ValueError("Unknown measurement quality")
        value = self.value
        if value is not None:
            if type(value) not in (float, int) or abs(value) > MAX_MS or not isfinite(value):
                raise ValueError("A finite reading or null is required")

    @property
    def flags(self):
        flags = []
        if self.value is None:
            flags.append("missing")
        elif self.value < 0:
            flags.append("negative")
        if self.quality != "ok":
            flags.append(self.quality)
        return tuple(f"{self.name}.{f}" for f in flags)


@dataclass(frozen=True)
class Packet:
    identity: Identity
    kind: str
    sequence: int
    timestamp_ms: int
    interval_ms: int
    clock_error_ms: int | None
    samples: tuple[Sample, ...] = ()

    def __post_init__(self):
        if not isinstance(self.identity, Identity) or self.kind not in ("reading", "heartbeat"):
            raise ValueError("Unknown device or packet type")
        integer(self.sequence, high=MAX_SEQ)
        integer(self.timestamp_ms)
        if self.clock_error_ms is not None:
            integer(self.clock_error_ms)
        if type(self.samples) is not tuple or not all(isinstance(s, Sample) for s in self.samples):
            raise ValueError("Immutable samples required")
        names = {s.name for s in self.samples}
        if len(names) != len(self.samples):
            raise ValueError("Repeated channel")
        if self.kind == "heartbeat":
            integer(self.interval_ms, high=0)
            if names:
                raise ValueError("Heartbeat cannot carry measurements")
        else:
            integer(self.interval_ms, 1, DAY)
            if self.identity.source == DAILY and (self.interval_ms != DAY or names - {"energy"}):
                raise ValueError("Virtual daily inputs carry interval energy only")
            if self.identity.source == INTERVAL and self.interval_ms != 180_000:
                raise ValueError("Expected three-minute synthetic readings")
        object.__setattr__(self, "samples", tuple(sorted(self.samples, key=lambda s: s.name)))

    def encode(self) -> bytes:
        measurements = {s.name: dict(value=s.value, unit=s.unit, quality=s.quality) for s in self.samples}
        data = dict(schema=VERSION, **asdict(self.identity), kind=self.kind, sequence=self.sequence,
                    timestamp_ms=self.timestamp_ms, interval_ms=self.interval_ms,
                    clock_error_ms=self.clock_error_ms, measurements=measurements)
        return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def _number(token):
    value = float(token)
    # A nonzero decimal below binary64 range must never become an observed zero.
    if value == 0 and re.search("[1-9]", token.lower().split("e")[0]):
        raise ValueError("Measurement underflow")
    return value


def decode(payload: bytes) -> Packet:
    """Reject ambiguous messages without including supplied content in the error."""
    if not isinstance(payload, bytes) or not 0 < len(payload) <= MAX_BYTES:
        raise ValueError("Invalid payload size or type")
    try:
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique, parse_float=_number)
        if type(data) is not dict or data.pop("schema") != VERSION:
            raise ValueError
        identity = Identity(*(data.pop(name) for name in ("device_id", "session_id", "source", "origin")))
        channels = data.pop("measurements")
        if not isinstance(channels, dict) or len(channels) > len(UNITS):
            raise ValueError
        samples = []
        for name, fields in channels.items():
            if not isinstance(fields, dict) or set(fields) != {"unit", "value", "quality"}:
                raise ValueError
            samples.append(Sample(name, **fields))
        return Packet(identity=identity, samples=tuple(samples), **data)
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
        raise ValueError("Invalid v1 telemetry packet") from None
