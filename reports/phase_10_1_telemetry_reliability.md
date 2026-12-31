# Phase 10.1 · IoT architecture and telemetry reliability

31 December 2026 · [Phase 9.3](phase_9_3_diagnostic_validation.md) accepted · Phase 9 closed

A retry inside the configured deadline and a clock offset verified independently each recovered the clean rankings in all 96 paired household simulations. **A missing packet after the deadline or a remaining clock mismatch produced zero decisions.** The receiver preserves the gap for investigation. A missing current channel still allowed 40 independent voltage or frequency decisions in 96 watches.

## Existing stream audit

| Component | Behavior and consequence |
|---|---|
| [Daily generator](../src/simulator/stream_generator.py) | Provides deterministic consumer, feeder, calendar date, interval kWh, simulation marker and quality tags. Dates provide daily order only. |
| [Injector](../src/simulator/anomaly_injector.py) | Can duplicate deliveries. Its out-of-order scenario also assigns a different date to a value. A real transport replay must keep the original interval and delay delivery instead. |
| [Stream processor](../src/simulator/stream_processor.py) | Keeps 30 observations per consumer by default, replaces the same consumer-day, sorts and trims. Each call can still produce an assessment. Late arrivals can see later dates in the feature buffer. Consumer count and latency history can grow over a processor lifetime. |
| [Simulation API](../src/api/routers/streaming.py) | Creates generator, injector, processor and alerts per request. Response limits of 1,000 assessments and 100 alerts apply after processing. Sessions do not span requests. |
| [Settings](../config/settings.py) and [dependencies](../requirements.txt) | Broker configuration and Paho already exist. The virtual simulation has no live subscription or authenticated device registry. |

The [new package](../src/telemetry/) runs alongside that API. It consumes existing simulated inputs, provides a transport boundary and exposes finalized events for consumers. The operational API, scores, alerts, electrical code, frozen scenarios, offline ML and frontend are unchanged. No device or broker connection is required.

## Data path and wire contract

```text
virtual daily reading or simulated three-minute interval
                     ↓
v1 packet → MQTT-style topic + bytes → decoder and provisioned session
                                                ↓
gateway receipt clock + optional sync → bounded ordering and deadlines
                                                ↓
                           observation or explicit gap → local consumer
                           heartbeat and health        → connectivity monitor
```

The [schema](../src/telemetry/schema.py) accepts up to 4,096 UTF-8 bytes per packet. Example device reading on `gridguard/telemetry/meters/v1/Meter-01/reading`, using the configured default topic prefix, with an observed zero and unavailable current.

```json
{
  "schema": "gridguard.telemetry.v1",
  "device_id": "Meter-01",
  "session_id": "boot.1",
  "source": "device_meter",
  "origin": "rig",
  "kind": "reading",
  "sequence": 0,
  "timestamp_ms": 1800000,
  "interval_ms": 180000,
  "clock_error_ms": 100,
  "measurements": {
    "energy": {"value": 0, "unit": "kWh", "quality": "ok"},
    "current": {"value": null, "unit": "A", "quality": "ok"},
    "voltage": {"value": 230, "unit": "V", "quality": "ok"}
  }
}
```

- Identity binds device, session, source and origin. Device, session and origin are 1–64 ASCII characters starting with an alphanumeric, followed by alphanumerics, dots, underscores or hyphens. A session has a provisioned first interval end, cadence and expected channels. Reading and heartbeat each have a zero-based unsigned 32-bit counter. Start a fresh authorized session before wrap or reboot.
- `timestamp_ms` is the exclusive UTC Unix interval end in milliseconds, or the heartbeat instant. `interval_ms` is 1 through 86,400,000 for readings. A `heartbeat` uses its own topic suffix, zero interval and an empty measurements object. `clock_error_ms` is a nonnegative uncertainty bound or null for unknown. The gateway supplies receipt time separately.
- `simulated_daily_iot` carries only daily kWh. The [adapter](../src/telemetry/adapters.py) maps each virtual calendar day to the following UTC midnight by convention and derives sequence from the simulation start date. It retains consumer and feeder identity. `simulated_interval_meter` uses 180,000 ms. `device_meter` reserves a distinct path. CEEW and SGCC are excluded.
- The v1 channels are interval energy in kWh, voltage in V, current in A and frequency in Hz. Each included channel requires value, unit and quality. Zero is measured. Null gives `.missing`, omission gives `.absent` and negative values receive `.negative` in this consumption profile. `suspect` and `invalid` are retained with the sample. Only unflagged values are usable. Raw readings remain available even when withheld. There is no interpolation, zero fill or forward fill.
- Wrong units, unexpected fields, repeated JSON keys, unsupported versions, boolean values, nonfinite numbers and underflow to false zero are rejected. A sequence gap represents an absent delivery. A packet with all measurements unavailable can still establish contact.

## Receiver lifecycle

One writer owns one [receiver](../src/telemetry/receiver.py) per provisioned session. The host uses nondecreasing receipt times. This example processes the bytes of the example above. The timer must also run during silence.

```python
from src.telemetry.adapters import deliver
from src.telemetry.receiver import Receiver, Schedule
from src.telemetry.schema import DEVICE, Identity, UNITS

identity = Identity("Meter-01", "boot.1", DEVICE, "rig")
receiver = Receiver(Schedule(identity, 1_800_000, 180_000, tuple(UNITS)))
root = "gridguard/telemetry/meters"
receipt = deliver(receiver, root, root + "/v1/Meter-01/reading", payload,
                  received_ms=1_801_000, retained=False)
events = receipt.events
timer_events = receiver.advance(2_190_001)
health = receiver.health(2_190_001)
```

1. The boundary rejects retained messages and wrong topics. Provisioned identity, interval and channels must match. A payload cannot set the receipt time or supply a trusted offset.
2. Sequence `n` is due at `first_end_ms + n × interval_ms`. The default window spans 16 sequences starting at the next expected one. Capacity is configurable from 1 to 4,096. A packet outside that window is rejected and can be retried. The receiver holds at most one window of pending observations, one window of recent finalized packets and the last heartbeat. There is no growing event history.
3. For a given identity, kind and sequence, an identical retry is a duplicate. A changed packet is a conflict and the first accepted content wins. Old sequences beyond the cache are late and cannot reopen a finalized slot. Neither outcome refreshes contact. Always consume events on **every** receipt, because elapsed time can finalize unrelated slots even on a duplicate or rejection.
4. The default lateness allowance is 210 seconds. Arrival exactly at the deadline is eligible. On the next tick after expiry, contiguous missing slots become one inclusive `Gap`. Buffered successors drain in order. A finite `last_sequence` stops tail gaps. `health` reads state and `advance` drives expiration. Stale buffered readings receive `stale_on_release` and cannot supply usable values.
5. The default clock budget is 1,000 ms. Residual schedule error plus uncertainty must fit. Reject future times outside tolerance and unknown or excessive uncertainty. The host may supply an independent, session-bound `ClockSync` whose offset is device time minus reference time. Subtract it only within its validity period, including receipt and corrected sample time. The limits are ±120 seconds and one hour per reference. Preserve raw time, effective time, reference and correction flag. Arrival delay alone never determines the offset.
6. Fresh readings and heartbeats refresh contact. With a 30-second heartbeat period, a previously seen device becomes late after 30 seconds and offline after 90. Before first contact the state is unseen until the offline threshold from the scheduled start. Missing heartbeat sequence numbers raise `heartbeat_gap`. Heartbeat age, last usable measurement age and missing slots are independent. The default data freshness limit is 300 seconds since any usable released measurement. Per-channel flags still matter.

### Future ESP32 and MQTT boundary

Use an authenticated publisher restricted to its provisioned topic and bind its identity to a gateway-owned session. Keep a unique boot ID and stable sequence and contents across retries. Synchronize the device clock and report uncertainty. If time is unknown, report null until a trusted reference exists. A future Paho callback can enqueue topic, bytes, retained bit and host receipt time for a bounded single-writer queue. Enforce per-device admission limits, record overload drops and process timer ticks in order. Reject old boot sessions even when a broker redelivers them.

The receiver is in memory. Idempotence covers one live session. A production restart would need a durable sequence checkpoint and coordinated downstream commits, or a new trusted session. The transport adapter assumes upstream authentication. Broker access controls, clock acquisition, persistent acknowledgements, hardware timing and fleet capacity remain untested. No live service, purchase, network subscription or private API was added.

## Diagnostic boundary and measurements

The [simulation bridge](../src/telemetry/diagnostics.py) requires a finalized synthetic household session and an exact three-minute grid. A watch is the sequence range under review. The full path uses 120 prior slots, the watch and a trailing guard with all four channels, then calls the frozen Phase 9.3 pipeline. If every watch slot aligns but a channel or context is incomplete, only complete voltage and frequency ranges can support independent checks. A gap or remaining clock error withholds the window diagnosis. A hash of the schedule and finalized events binds identity, clock evidence and quality to the replay. The ledger records accepted observations, exact alignments, complete slots and the case digest separately.

**Coverage** counts watches yielding hypotheses or a completed quiet screen divided by all watches. **Abstention** counts `insufficient_evidence` over the same denominator. **Conditional top-k** uses the original primary diagnosis on covered positive simulations only. A quiet miss scores zero. **Overall top-k** includes every positive, with zero credit for abstention. The [original ranking metric](../src/diagnostic_validation/protocol.py) gives fractional credit for ties crossing the cutoff. A dash denotes an undefined conditional score with zero covered positives.

### Frozen Phase 9.3 context

Read-only aggregation of the pinned 1,344 labelled simulations. Each condition has 336 cases and 228 positives across meters, networks and waveforms.

| Condition | Coverage | Abstention | Covered positives | Conditional top-1 / top-3 | Overall top-1 / top-3 |
|---|---:|---:|---:|---:|---:|
| Clean | 312 (92.86%) | 24 (7.14%) | 228 | 80.70% / 92.98% | 80.70% / 92.98% |
| Noise | 312 (92.86%) | 24 (7.14%) | 228 | 78.51% / 90.35% | 78.51% / 90.35% |
| Missing | 120 (35.71%) | 216 (64.29%) | 96 | 25.00% / 37.50% | 10.53% / 15.79% |
| Clock mismatch | 36 (10.71%) | 300 (89.29%) | 36 | 33.33% / 66.67% | 5.26% / 10.53% |

Only network cases yielded decisions in those two degraded conditions. Even among covered positives, the remaining evidence did not always identify the original primary diagnosis. Both affected meter subsets had 0/144 decisions. This historical comparison and the new household experiment have different populations and perturbations. Their percentages cannot establish a fleet-wide improvement.

### New household transport simulations

The [replay](../src/telemetry/simulation.py) crosses 12 existing meter scenarios with eight new seed and duration pairs and ten conditions. Seeds are distinct from the validation and preview panels. Each row covers 96 watches with 64 positive labels, 24 controls and eight deliberate telemetry blackouts. These are deterministic engineering simulations. No thresholds or frozen inputs were tuned.

| Condition | Coverage | Abstention | Covered positives | Conditional top-1 / top-3 | Overall top-1 / top-3 |
|---|---:|---:|---:|---:|---:|
| Clean | 88 (91.67%) | 8 (8.33%) | 64 | 93.75% / 100% | 93.75% / 100% |
| Sensor noise | 88 (91.67%) | 8 (8.33%) | 64 | 89.84% / 95.31% | 89.84% / 95.31% |
| Reordered with retries | 88 (91.67%) | 8 (8.33%) | 64 | 93.75% / 100% | 93.75% / 100% |
| First packet lost | 0 | 96 (100%) | 0 | — | 0% / 0% |
| First arrival after deadline | 0 | 96 (100%) | 0 | — | 0% / 0% |
| First current null | 40 (41.67%) | 56 (58.33%) | 40 | 70% / 80% | 43.75% / 50% |
| Clock 60 s slow | 0 | 96 (100%) | 0 | — | 0% / 0% |
| Clock 500 ms slow | 0 | 96 (100%) | 0 | — | 0% / 0% |
| Verified 60 s correction | 88 (91.67%) | 8 (8.33%) | 64 | 93.75% / 100% | 93.75% / 100% |
| Mixed delivery | 66 (68.75%) | 30 (31.25%) | 48 | 93.75% / 100% | 70.31% / 75% |

- Each condition scheduled 580 watch slots, including 52 intentionally absent. An initial arrival 185 seconds after the interval ended still preceded the 210-second deadline. All 528 repeated readings were suppressed. At 215 seconds, all 88 delayed first arrivals were late.
- Without independent correction, 528 packets missed the time check by a large margin in the 60-second test. All 528 passed transport with a 500 ms offset but failed exact diagnostic alignment. A simulated trusted reference corrected 528 times in the verified test. Both recoverable conditions matched clean outcomes and ranks case by case.
- A null current left 440 complete slots. Voltage and frequency screens still found 40 leads. In eight conflict cases they identified undervoltage while withholding the primary meter inconsistency. The only control alert came from a noisy near-threshold voltage case. All 80 intentional no-data watches abstained.
- Mixed delivery splits profiles evenly among clean, reordered, lost and verified-offset conditions. Its 75% positive coverage explains the difference between conditional and overall top-3. The split is a stress test with no assumed field prevalence.
- Across all conditions there were 418 full, 88 partial and 454 gap reviews. The separate daily replay reversed pairs from five consumers over 30 days, emitting 150 original values exactly once and suppressing 150 duplicates. Heartbeat checks at 0, 31, 91 and 220 seconds progressed through online, late, offline and online. Reconnection exposed a missed heartbeat and one expired reading. Data stayed stale throughout.

## Reproduction and checks

From the repository root with existing dependencies, run the [tests](../tests/test_telemetry.py) and the [study](../src/telemetry/study.py).

```powershell
.\venv\python.exe -B -m unittest -v tests.test_telemetry
python -B -m src.telemetry.study
```

For the historical table use `python -B -m src.telemetry.study --baseline` with the original local `phase-9-3/held_out/trials.csv`. The study verifies the frozen code and design and checks the baseline file hash before use. The default run needs no private data. Python 3.13.9 with NumPy 2.3.5 produced the local tables. Keep `artifacts/electrical-diagnostics/phase-10-1/` private. Inspect `replay/trials.csv`, `replay/metrics.csv`, `replay/transport.json` and optional `baseline/metrics.csv`. Each directory includes a SHA-256 manifest. Two runs with the baseline reproduced all six files byte for byte.

All 22 focused tests and 285 existing regression checks passed. Coverage includes schema rejection, all four-packet permutations with retries, deadline boundaries, a million-slot silence, conflict protection, liveness, clock reference scope, source separation and scoring denominators. Rechecks matched the frozen design and code, all 100 saved Phase 9.3 files, prior electrical archives and research pins. CEEW remains unlabelled. SGCC stays offline. No real fault accuracy is inferred.

**Await approval before Phase 10.2.**
