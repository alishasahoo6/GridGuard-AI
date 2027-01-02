# Interview preparation

[Demo](demo.md) · [Architecture](architecture.md) · [Results](evidence.md) · [Bench checklist](hardware.md) · [Verification](../reports/phase_12_completion.md)

## A 30-second introduction

“GridGuard helps investigate abnormal electricity readings. I can demonstrate how a measured zero differs from a communication gap, follow a simulated MQTT reading into a SQLite investigation report, and explain the limits of a model ranking. Real Indian meter observations support energy and quality analysis. Separate SGCC research uses historical flags. Neither model track passed its acceptance criteria, and the ESP32 still needs physical validation.”

Use the questions below to rehearse the design. Describe your own contribution accurately. If asked for a result, give the population, comparison and limitation together.

## Machine learning

**Why report AP, P@100 and recall together?** AP summarizes how well positives rank across thresholds. P@100 describes one review budget. Recall measures what a fixed policy recovers. At 1,035 days the clean blend found 75 proxy positives in the first 100 confirmation positions but recalled only 44.95% at its frozen cutoffs. High yield at the top of the list can coexist with many misses.

**Why were development results higher?** Grouped out-of-fold results guided development and selection. Confirmation used locked artifacts on another roster. The long clean blend achieved .58117 development AP and .50007 confirmation AP. Composition, prior exposure and selection all matter. The difference alone cannot identify its cause.

**How did you control leakage?** Keep histories together, propagate exact and near links through connected components, quarantine overlapping groups, use training-only transformations and freeze fold policies before outcome access. The long cohort is nested. Earlier studies saw the confirmation data, so an independent test still needs new observations and independently sampled outcomes.

**Why use both a temporal transform and a CNN?** MiniROCKET supplies fixed temporal features for a tree model. The CNN learns masked patterns. Equal averaging limits extra fitting. The gap-trained CNN helps relative ranking under missingness, yet 90 removed days pushed robust long-confirmation false positives from 199 to 810. There is no automatic fallback or deployment.

**What would change the decision?** Collect dated service-linked checks, including cleared cases and a known sampling process. Define a feasible review budget and evaluate later, disjoint service points. Keep the failed 70% at 500 requirement visible. Only 307 long confirmation positives were available.

## Electrical engineering

**What distinguishes energy from power?** kWh accumulates over time. Divide 0.025 kWh by 0.05 h for 0.5 kW average power. Missing time invalidates an unqualified daily total. Multiplying separately averaged V and A cannot recover true AC power or PF.

**How could one winding overload at modest total kVA?** Uneven phase loading can raise one phase above rated current. The synthetic example reached 110% on a phase at 65% total kVA. Check phase measurements, wiring, current ratings and thermal conditions before inferring equipment stress.

**How would you investigate a large residual?** Verify synchronized boundaries, mapped services, missing channels and scaling. Estimate conductor and transformer losses with uncertainty. Check distributed generation and unmetered legitimate loads. A signed difference outside the allowance prioritizes checks. It cannot identify intent.

**What do the real data establish?** CEEW supplies measured interval energy and channel summaries. Positive energy with zero reported current warrants checking resolution and timing. The 724 unresolved gaps lack independent supply evidence. Only generated cases have diagnostic labels.

## Embedded systems and IoT

**How is DC energy calculated?** Measure load voltage and shunt drop, divide by the verified shunt resistance for current, multiply for watts and trapezoidally integrate adjacent valid samples. A reset or invalid sample breaks the interval. No AC frequency or PF is invented.

**What did you prove about the board?** Both images compile. Portable C++ measurement and queue logic ran on a host using Paho over TLS. The physical radio, INA219, calibration, NVS persistence and power interruption have yet to be tested. Show the [bench plan](hardware.md) if pressed.

**Does QoS 1 guarantee exactly one database row?** QoS 1 allows duplicates. The receiver checks session, sequence and identity and commits before subscriber acknowledgement. The virtual devices share a local outbox. DC retirement requires a scoped receipt. A volatile queue can overflow or lose data on power loss.

**Why use an ordering deadline?** Waiting absorbs some reordering and retries but delays a decision when evidence never arrives. In the Phase 12 eight-meter test, a ten-second outage left 55 missing slots with the five-second allowance. Twenty seconds retained all 128 readings in that trial. Longer waiting has a latency cost.

## Backend and frontend

**Why two SQLite files for AC?** Ingestion can durably accept a reading before diagnosis. The worker consumes ordered journal IDs, then commits its output and cursor together. After a crash it resumes from committed state. A mismatched fleet invalidates the projection. Local single-writer results say little about distributed workloads.

**How do reviews handle concurrent updates?** A server transaction compares the expected revision and appends a full snapshot. A stale revision gets 409. Reload and reconcile before submitting again. A name and attestation are self-reports. Deployment needs identity, authorization and independent evidence management.

**Why poll instead of maintaining a socket?** The interface reads bounded snapshots and can retry after disconnection using explicit cursors. It incurs requests and stale intervals. The frontend checks the device and session, presents a stale warning, and clears details on selection changes. Polling a healthy API cannot verify a broker connection.

**What does the operator key protect?** Research, electrical and virtual telemetry reads require direct loopback and the bearer key. It lives in React memory. Legacy consumers, evidence, reports and reviews remain local trust assumptions. CORS and a shared key cannot supply user-level access control.

**How would you defend the verification?** Show the source-linked tables, both failed tracks, deterministic scenario outcomes and the three-way distinction between covered accuracy, abstention and false alarms. Explain that 192 matched software comparisons include noisy mistakes. Finish with the pending physical tests and a concrete next measurement.
