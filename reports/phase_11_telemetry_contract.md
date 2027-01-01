# Phase 11 integration contract for local telemetry

31 December 2026 · Prepared in [Phase 10.5](phase_10_5_iot_validation.md). See [Phase 11.1 dashboard verification](phase_11_1_dashboard_verification.md) for the implemented views, startup procedure, test results and limitations.

The existing [telemetry](../src/api/routers/telemetry.py) and [diagnostic](../src/api/routers/live_diagnostics.py) routes expose **simulated AC measurements only**. Use a persistent “Simulated” label with the device, source, origin, session and interval. No DC measurement API is registered. Never merge mock DC, physical DC, CEEW, SGCC predictions or operational scores into this view. The stream contains engineering hypotheses with evidence and limitations. It cannot establish a confirmed fault or theft.

## Connection and access

Use direct HTTP GET to `http://127.0.0.1:8000/api/v1/telemetry/simulated/devices`. Let `D` denote this URL below. The server [access check](../src/api/routers/research.py) requires the operator's `GRIDGUARD_RESEARCH_TOKEN` in the API process and an `Authorization: Bearer <operator key>` request header. Supply the key interactively in memory. Keep it out of URLs, browser storage, client builds, logs, exports and error reports. Use `cache: "no-store"`. Successful responses carry `Cache-Control: private, no-store`.

Bind directly to loopback with proxy headers disabled. The [application](../src/api/app.py) permits browser CORS from `http://localhost:3000` and `http://127.0.0.1:3000`. The guard requires a loopback peer and host. It rejects forwarded headers, unexpected origins and proxy access. Native requests may omit Origin. A valid research key can read the whole simulated fleet. MQTT credentials and ACLs are separate. There is no per-user HTTP tenant boundary or browser access to the broker.

| GET target | Response | Cursor |
| --- | --- | --- |
| `D` | Fleet snapshot | None |
| `D/{device}/events` | Identity, `events` and `next_after` | Raw journal `id` |
| `D/{device}/measurements` | Diagnostic page of calculated readings and gaps | `source_id` |
| `D/{device}/diagnostic-events` | Diagnostic page of screen episodes | Episode `id` |
| `D/{device}/alerts` | Diagnostic page of alerts, optional `state=active`, `unverified` or `recovered` | Alert `id` |
| `D/{device}/alerts/{alert_id}/transitions` | Diagnostic page of state and severity changes | Journal `source_id` |
| `D/{device}/investigations` | Diagnostic page of window summaries | Report `id` |
| `D/{device}/investigations/{report_id}` | Diagnostic metadata, `id`, `slot`, `case` and `report` | None |

Use URL-encoded device IDs from the fleet snapshot. Pages support exclusive `after` (default 0) and `limit` (1–100, default 50 on raw events and 25 on diagnostic pages). Results ascend by cursor. Use the returned `next_after` verbatim. Empty pages preserve it. IDs are positive signed 64-bit integers and can skip across meters. Reject lossy JavaScript integer conversions. Scope cursors by route, device, session, filter and parent ID. Reset on session or store changes.

Refresh **alerts and diagnostic events from zero** and replace by ID because rows can change in place. Page through all matches before removing missing rows. Fetch transitions incrementally for each episode. Raw events, measurements and investigations can advance incrementally. A reasonable initial polling interval is the larger of one second and the device cadence, with one request in flight per resource. Back off on service errors. Responses are independent snapshots. Use the progress cursor to distinguish pipeline lag from an absent measurement. Do not clear an alert when a request fails, the stream goes silent or a filter hides it.

## Wire types and time

All success bodies are JSON objects. In the following schema, `?` after a type permits null, `?` after a key means optional, `[]` denotes an array and `+` combines fields at the same level. `int` and `num` are JSON integers and finite numbers. All `*_ms` timestamps are Unix milliseconds UTC. Durations, clock corrections and offsets are milliseconds. Sequences count from zero independently for readings and heartbeats. Sequence ranges are inclusive, and windows cover `[start_ms, end_ms)`.

```text
Identity = {device_id:str, session_id:str, source:str, origin:str, interval_ms:int}
Envelope = Identity + {is_simulated:true}
Fleet = {source:"simulated_stream_meter", is_simulated:true, as_of_ms:int,
         devices:Device[], queued:int, counts:map<str,int>}
Device = Identity + {state:str, last_contact_ms:int?, last_heartbeat_ms:int?,
         last_usable_ms:int?, heartbeat_overdue:bool, data_stale:bool,
         next_sequence:int, buffered:int, missing:int}
Progress = {cursor:int, pending_journal_events:int, as_of_ms:int}
Meta = Envelope + {progress:Progress}
Page<T> = Meta + {items:T[], next_after:int}
RawPage = Envelope + {events:JournalEvent[], next_after:int}
JournalEvent = {id:int, device:str, kind:str, first_seq:int, last_seq:int,
                received_ms:int?, effective_ms:int, finalized_ms:int, flags:str[],
                timestamp_ms?:int, clock_error_ms?:int?, measurements?:map<str,Sample>}
Sample = {value:num?, unit:str, quality:str}
```

The [live fleet](../src/telemetry/live.py) sends `gridguard.telemetry.v1` with source `simulated_stream_meter` and origin `virtual_fleet`. Keep the returned origin even for replays. The wire schema name is not a field in these read responses. `counts` holds fleet-wide ingestion counters by status and `queued` counts all outbox rows including heartbeats. `buffered` counts pending out-of-order readings, `missing` counts finalized absent slots. `progress` is fleet-wide, includes heartbeats and differs from the retry queue.

[Device health](../src/telemetry/receiver.py) reports `unseen`, `online`, `late` after one heartbeat interval without contact or `offline` after three. The standard heartbeat is 2 s. Show `heartbeat_overdue` and `data_stale` independently. `last_usable_ms` describes measurement time. A recent heartbeat alone cannot certify fresh data.

Raw kinds are `reading`, `heartbeat` and `gap`. A heartbeat has an empty measurements object. A gap omits packet-specific fields and has null receipt time. Keep the original `timestamp_ms`, clock error bound, effective time and receipt/finalization times distinct. Quality is `ok`, `suspect` or `invalid`. Preserve flags and unrecognized statuses. A missing channel, null or gap must remain unavailable. Zero is a numeric observation.

## Calculations, episodes and reports

```text
Range = {first_seq:int, last_seq:int, start_ms:int, end_ms:int}
Base = Range + {source_id:int, flags:str[]}
Gap = Base + {kind:"gap", missing:int}
Reading = Base + {kind:"reading", timestamp_ms:int, effective_ms:int,
          received_ms:int, packet_sha256:str, values:map<str,num?>, units:map<str,str>,
          mean_active_kw:num?, voltage:Deviation, frequency:Deviation}
Deviation = {delta:num?, percent:num?, status:str}
Event = {id:int, device:str, kind:str, hypothesis:str?, start_ms:int, end_ms:int,
         status:str, severity:str, first_report:int, last_report:int, closed_by:int?}
Alert = {id:int, device:str, hypothesis:str, state:str, severity:str, opened_ms:int,
         active_since_ms:int, last_seen_ms:int, hits:int, first_report:int,
         last_report:int, recovered_ms:int?, recovery_report:int?}
Transition = {alert_id:int, source_id:int, at_ms:int, state:str, severity:str}
Summary = {id:int, start_ms:int, end_ms:int, quality:str, outcome:str}
Detail = Meta + {id:int, slot:Slot, case:Case, report:str}
Slot = Range + {slots:int, model_offset_ms:int, expected:int, usable_times:int,
       quality:str, issues:str[], values:map<str,num>, trace:str, screens:str[],
       current_profile?:{samples:int, q1_a:num?, q3_a:num?, upper_a:num?},
       evidence_start_ms:int}
Case = {scope:Scope, outcome:str, limitations:str[], measurements:map<str,Quantity>,
        hypotheses:Hypothesis[], verification:Check[]}
Scope = {source:str, run:str, equipment:str, provenance:str, start:str,
         end_exclusive:str, is_simulated:true}
Quantity = {value:num or bool or null, unit:str}
Hypothesis = {hypothesis:str, rank:int?, severity:str, supporting_evidence:str[],
              contradictory_evidence:str[], missing_measurements:str[],
              alternative_explanations:str[], engineering_verification:str, strength:Strength}
Strength = {family:str, inputs:str[], basis:str, persistence_minutes:num?,
            counterevidence:str, uncertainty:str, missing_context:str[], blockers:str[],
            shared_with:str[], terms:map<str,num>, points:num, band:str}
Check = {priority:int, action:str, hypotheses:str[]}
```

* A measurements page contains `Reading` or `Gap`. Link `source_id` to the raw journal ID. Show `energy` as interval import in kWh, `voltage` in V, `current` in A and `frequency` in Hz. `mean_active_kw` is interval energy divided by duration in hours, in kW. Deviation delta uses V or Hz, percent is relative to nominal. Status can be `within`, `low`, `high`, `zero` or `missing`. Use the server calculations and nulls. A time flag such as `off_grid` or `stale_on_release` can make a received sample unusable.
* [Screen episodes and alerts](../src/live_diagnostics/lifecycle.py) have separate ID spaces. Screen status is `active`, `ended` or `interrupted`. Alert states are `active`, `unverified` and `recovered`. Show severity (`info`, `review`, `elevated`, `high`) separately. `hits` counts supporting windows. Recovery requires clearing evidence. A new episode after recovery has a new ID. Open report links using `first_report`, `last_report`, `closed_by` or `recovery_report` where present. A transition can arise from disrupted evidence before a report exists. Its `source_id` identifies a journal event.
* The [engine](../src/live_diagnostics/engine.py) seals 180 s slots. A long gap can span several slots in one record. Report IDs reference the closing journal event. Use `slot.start_ms` and `slot.end_ms` for the latest window and `evidence_start_ms` for the full ranking interval. Summed energy and mean channels retain the reading units. Quality is `complete`, `partial` or `insufficient`. Show issues and usable versus expected counts. The scope source is `simulated_interval_meter`. Its ISO strings use the model grid. Use the UTC slot bounds for display, never parse model times as browser-local time.
* Outcomes include `hypotheses`, `no_rule_triggered` and `insufficient_evidence`. Distinguish withheld evidence from a quiet screen. Preserve ties, unranked alternatives, limitations and contradictions. Evidence points are ordinal, with no probability interpretation. Keep `packet_sha256`, `slot.trace` and `scope.provenance` for traceability within the session. Render the report as text or sanitized Markdown with raw HTML and remote loads disabled.

## Failure and acceptance checks

HTTP errors use a `detail` field, usually a string, or validation details for 422. A browser may hide a rejected cross-origin response. Handle 401 by discarding invalid credentials, 403 by showing disabled or nonlocal access, 404 by refreshing device/session membership, 405 as a method error and 422 as invalid pagination, filter or ID. Treat 503, timeouts and other server errors as unavailable. Keep previous readings visibly stale and never substitute zeros.

The [focused tests](../tests/test_iot_validation.py) and [recovery runner](../src/iot_validation/recovery.py) cover transport and API behavior. Check an empty page, multiple pages, invalid auth, wrong-device detail, observed zero versus gap, off-grid withholding, alert escalation and recovery, recurrence and a restart with queued work. The [frontend tests](../frontend/tests/telemetry.test.cjs) cover private request routing, pagination, session changes, missing values and unsafe integers. The browser checklist is in the Phase 11.1 report.
