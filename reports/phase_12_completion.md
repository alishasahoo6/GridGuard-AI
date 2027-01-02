# Phase 12 · Project completion and release-readiness audit

2 January 2027 · Baseline `e216824` · [Handoff](project_status_handoff.md) · [Runbook](../docs/setup.md) · [Demo](../docs/demo.md)

**Phase 11.1 is accepted and Phase 11 is closed. The software prototype is complete for local demonstration and research review.** The project has no production approval, physical hardware acceptance or release tag. Await explicit approval before tagging. A successful software run cannot establish field reliability, fault accuracy or theft.

## What changed

- Replaced the outdated project and frontend landing pages with a local-first walkthrough. Added [architecture and sequence diagrams](../docs/architecture.md), [evidence tables](../docs/evidence.md), [hardware instructions](../docs/hardware.md), [interview preparation](../docs/interview.md) and three reviewed screenshots. Updated the handoff and corrected a historical link to a local report.
- Made three API tests independent of private files. The raw fallback now uses a generated calendar, checks the 30-point limit and distinguishes a reported zero from a missing reading. Model curves and report preview use synthetic temporary inputs. When both raw datasets are absent, two source-only tests explicitly skip. A partial pair still fails integrity checks. When present, both sizes and frozen SHA-256 values must match.
- Added [read-only archive verification](../tools/verify_archives.py) and [.gitattributes](../.gitattributes) for byte-sensitive files. Updated only three transitive frontend development packages. No runtime dependencies, model settings, scoring, electrical logic, firmware, API behavior or dashboard design changed.

## Verification matrix

Run [the documented split](../docs/setup.md#regression-checks) from the root. The application used Python 3.12.16, SQLite 3.54.1, Paho 2.2.0, FastAPI 0.166.0 and Uvicorn 0.56.0. The isolated research environment used Python 3.13.9 and the frozen CPU stack. Frontend verification used Node 24.18.0, npm 11.16.0, Next.js 16.5.1 and TypeScript 5.9.3.

| Check | Observed result | Scope |
|---|---|---|
| Provisioned Python | **468 application + 119 research = 587 passed**, zero skipped | 50 application modules and nine isolated research modules. Fixtures exercise fitting code without training or replacing project models |
| Fresh checkout | New application environment installed from requirements, `pip check` clean. **447 passed, 21 skipped**, 468 discovered | Skips require private inputs or precomputed studies. No downloaded datasets. Streamlit landing page smoke test had no exception |
| Frontend | **10 passed**, no ESLint warnings or errors, `tsc --noEmit` passed, production build passed | Fresh `npm ci` and repeat checks on the patched lockfile. All 11 dashboard routes generated |
| Browser | **66/66** route, theme and viewport combinations passed, also on the updated build | Isolated Chrome 159 at 1440 × 960, 820 × 1180 and 390 × 844, dark and light. 114 charts in the first matrix. No console exceptions or page overflow in the matrices |
| API | 52 operations on 51 paths, 33 guarded reads. **132 negative authorization checks passed** | Missing and wrong keys produced 401. Forwarded and foreign-origin requests produced 403 on every protected path. Authenticated reads used private no-store responses |
| Daily simulation | 10/10 deterministic behaviors passed | Blackout routed to communication dropout after two days. The sustained reduction first alerted after ten. The older 9/10 narrative in the historical handoff is superseded |
| Storage | SQLite integrity and foreign key checks passed on ten files | Existing and isolated operational, review, virtual journal and projection stores plus field events and reasoning cases |
| Firmware | Both `esp32dev` images built and linked. Host C++ and TLS checks passed | PlatformIO Core 6.1.18, Espressif32 6.10.0. No board identified, purchased, powered or flashed |

The first sandbox run could not create private temporary fixtures. Retrying with normal Windows permissions resolved the file and SQLite errors. A timed TLS test expired during an unusually long elapsed-time interruption. Complete sequential reruns passed with unchanged timeouts. Existing pandas and Starlette test-client deprecations and ESLint plugin peer-range warnings remain maintenance items.

### Browser and API evidence

The [route checklist](../docs/demo.md#dashboard-checklist) covers the command center, live diagnostics, dossier, transformer accounting, CEEW, daily streaming, false positives, benchmark, research lab, data health and exports. Private checks used a temporary API key, local archives, disposable AC and review databases and a scratch report directory. The full browser records remain local.

Both lab histories, all 36 acceptance rows, CEEW gaps, zero versus blackout, meter switching, report order, stale and first-load recovery, rejected credentials, reload and lock were exercised. Rendered text matched the API for quiet and insufficient windows. Auto-refresh advanced with a running producer. Stopped journals remained readable without new rows. The fresh installation also rendered daily simulation, fallback accounting and virtual telemetry without private datasets.

Authenticated checks covered all nine research reads, 16 electrical reads and eight telemetry reads. The quiet fleet correctly returned 404 for an absent alert's transitions. A separate injected recovery exercise checked successful transition history, wrong-device rejection and recurrence. Source-scoped cases for both districts and both synthetic groups were checked in reasoning and fusion. Exact saved lookup, unknown ID and invalid scenario or pagination were tested without preserving IDs in the report. Health alone cannot establish private access or live ingestion.

[Startup and shutdown](../docs/setup.md) were exercised with direct loopback API and web processes, bounded fleet runs, restart, browser teardown and listener checks. Only one process owned the test journal at a time. Timed exits exercised the producer shutdown path. Browser automation used programmatic server shutdown and process cleanup. It did not simulate every terminal's Ctrl+C behavior.

## Reproducibility and evidence integrity

- The isolated `verify()` check matched interpreter, package versions, feature schema and 67 frozen inputs. The API verification chain matched the 7.7 lock and all 98 expected entries, plus seven development tables and 4,880 rows in nine final tables. These counts overlap. No evaluation or threshold search was repeated.
- Ordinary Windows checkout conversion changed the byte representation of pinned sources. The original 7.2A file has one CRLF at its end and LF elsewhere. Git now stores that exact accepted file. Its working bytes and Python text are unchanged. Temporary checkouts with `core.autocrlf=true` and `false` each matched all 16 tracked file hashes, including both locks.
- Four original CEEW CSV hashes, field and case stores, 11 simulated feeder studies, eight quality scenarios and four ranking groups checked out. The diagnostic code and study lock and 97 files in three Phase 9.3 manifests matched. Phase 10.1, 10.3 and 10.5 manifests verified another 4, 11 and 24 files. Local checksums detect drift relative to the supplied records. They do not independently authenticate their origin.
- [Development and confirmation tables](../docs/evidence.md) match the seven saved panels. Clean AP changed from .36236 in development to .31203 in short confirmation, and from .58117 to .50007 in long confirmation. **Both failed** with 4/16 and 6/20 checks unmet. Long P@500 was 38.4% with a theoretical 61.4% ceiling. The 70% target stands. Undated proxy flags, prior exposure and nested panels rule out claims of prospective theft accuracy.
- CEEW remains unlabelled for fault diagnosis. The earlier [diagnostic study](phase_9_3_diagnostic_validation.md) reconciled 3,469,875 observations and preserved 724 unresolved gaps. Its 80.70% top-1 and 92.98% top-3 results apply to 228 clean synthetic positives only. The locked study was hash-checked, not rerun.

## MQTT, SQLite and firmware results

Run the following **only in a separate checkout** with the application dependencies, Mosquitto, OpenSSL and `g++`. The validation runners write to fixed local output directories. Keep the accepted research and diagnostic directories untouched.

```powershell
.\.venv\Scripts\python.exe -B -m src.telemetry.validation
.\.venv\Scripts\python.exe -B -m src.telemetry.dc_validation
.\.venv\Scripts\python.exe -B -m src.iot_validation.recovery
.\.venv\Scripts\python.exe -B -m src.iot_validation.panel
```

A 205-second four-meter run closed four quiet reports. Restarting the same journal for 650 seconds left **392 missed slots**, 3,428 readings, 1,716 heartbeats and 20 compact gap records across the two runs. The worker cursor equaled the final journal ID of 5,164, the outbox was empty and 16 complete quiet reports coexisted with four insufficient reports. These figures precede the later browser refresh run. An empty queue can coexist with lost evidence.

Eight virtual meters stored all 192 paced and 384 burst readings in the transport check. A 10-second broker outage with default 5-second grace lost **55/128** slots. The separate 20-second grace run retained 128/128. Longer grace delays recognition of gaps. The [earlier load study](phase_10_5_iot_validation.md) lost 1,248 scheduled readings before publication in one 32-meter run even though its repeat succeeded. The 64-meter experiment was a bounded benchmark. Normal startup caps the fleet at 32.

The recovery run rejected unauthorized writes and an untrusted certificate, replayed a pending publication, a buffered successor and a pending projection across processes, and preserved an alert through escalation, loss of verification, recovery and recurrence.

| Paired synthetic input | Decisions | Covered positive top-1 / top-3 | False alarms in covered controls | Outcome and ordering matches |
|---|---:|---:|---:|---:|
| Clean | 44/48 | 93.75% / 100% | 0/12 | 48/48 |
| Noise | 44/48 | 84.38% / 87.50% | 3/12 | 48/48 |
| Missing focal window | 0/48 | Undefined | Undefined | 48/48 |
| Focal clock +60 s | 0/48 | Undefined | Undefined | 48/48 |

Each of the first two rows has 32 covered primary positives. All 192 online and offline comparisons agreed, including incorrect and withheld outcomes. Clock checks rejected 174 packets. These are implementation and synthetic performance checks only.

The DC host delivered nine distinct readings through authenticated TLS, handled a duplicate, a receiver restart and a simulated boot change, and drained the queue. The overflow check retained 16 slots and marked eight missing. Neither profile validates actual sensor accuracy, volatile queue survival or ESP32 radio operation. Complete the [physical checklist](../docs/hardware.md#physical-acceptance-checklist) before making any board-level claims.

## Security and dependencies

- Use direct loopback and disable proxy and access logs. Private clients keep the bearer key in memory. The AC broker is authenticated but unencrypted on loopback. DC uses a separate TLS broker. Earlier evidence, consumers, exports and reviews have no shared-key guard. Identifiers can appear in exception paths. There is no individual identity, tenant isolation, tamper-resistant evidence store or remote service approval.
- Both Python environments passed dependency consistency checks. A fresh pip installation resolved newer application packages. The disposable installer was upgraded from 25.0.1 to 26.3.1 and rechecked. Application minimums are not a reproducible dependency lock.
- A live npm audit found two moderate development dependency findings that the initial cached result missed. The production-only audit was clear. The [minimatch advisories](https://github.com/advisories/GHSA-69rp-mmxg-f33g) concerned pattern processing. Only the locked development versions of `minimatch` (11.0.33), `@isaacs/nonrecursive-glob-match` (1.1.15) and `brace-expansion` (5.1.6) changed. A fresh install, full and runtime live audits returned zero reported findings. Reinstall with `npm.cmd ci` to use the updated lock.
- The [PyPI release metadata](https://docs.pypi.org/api/json/) check covered 99 unique public package/version pairs across application direct dependencies, fresh install, research pins and PlatformIO Core. The 45 research requirements matched the provisioned versions. The remaining flags include [LightGBM 4.6.0](https://github.com/advisories/GHSA-fhjh-xqqj-cjf5), [Pillow 13.0.0](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) and [PyTorch 2.9.1](https://github.com/advisories/GHSA-63cw-57p8-fm3p), including untrusted checkpoint handling. PyTorch was checked by base release for the CPU build. The API reads saved data without loading these research models. Isolate the historical environment, accept only trusted verified inputs and evaluate patched versions separately. The user approved publication with these existing research limitations disclosed. Neither that approval nor a clean registry response certifies security.
- The audit covered code paths, ignore rules, repository contents and dependency metadata. It was not a penetration test or a full audit of operating system, broker, compiler and firmware component advisories. No public-network exposure was tested.

## Publication and maintenance

Only reviewed simulation and aggregate screenshots belong in [the public gallery](../docs/screenshots/). The operator key and populated lookup are absent. Never publish field cases, raw histories, training artifacts, broker credentials, certificates, private exports or firmware images. The [source and rights review](../docs/evidence.md#sources-and-publication) confirms CEEW v2.0 CC0 metadata. SGCC and external B redistribution remain unresolved. The repository has no project-wide licence grant.

The publication review found examples matching local consumer identifiers in the earlier README, a report generator and tests. The current files omit those examples or use synthetic values. Earlier commits retain them because history was preserved. No active credential was identified.

The old README's 67-test count, Phase 5 roadmap, automatic field-benefit claims and the frontend starter instructions were obsolete. The earlier sequence report linked to an ignored dataset inspection file. It now describes the file as private. Historical engineering reports intentionally contain local-only evidence links under `artifacts/`. They require the matching workstation and are unavailable on GitHub. External link checks are best effort. Some publishers reject automated requests, redirect or time out.

Static import checks identified `RouteFoundation.tsx`, `InvestigationDrawer.tsx` and five starter SVGs under `frontend/public/` as removal candidates. The older UI and historical study runners still have documented uses. No speculative code removal was made.

**Next decisions.** Validate the isolated DC bench, review dependency remediation in a separate environment, add identity and authorization across legacy endpoints before any broader access, and assess durable remote delivery under realistic fault and load conditions. Independent ML validation requires new adjudicated outcomes and feasible inspection budgets. Production deployment, a new study and release tagging require separate decisions.
