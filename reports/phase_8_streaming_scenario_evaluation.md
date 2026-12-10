# GridGuard AI — Phase 8.2: Deterministic Streaming Scenario Evaluation Report

**Generated:** 2026-12-09 22:29:03 +0530

**Total Scenarios Tested:** 10 | **Passed Behavioral Checks:** 10/10 (100.0%)

**Evaluation Environment:** Deterministic Virtual Smart-Meter Simulator (`random_seed=42`)

> [!IMPORTANT]
> **Forensic Evaluation Scope:** Evaluates incremental streaming detection quality, detection delay (lag), 
> alert routing segregation (telecom vs theft), and sliding-window feature mechanics across ten canonical operating scenarios.

---

## 1. Summary of All 10 Deterministic Streaming Scenarios

| # | Scenario Name | Injected Fault | First Elevated Score | First Alert | Alert Delay | Final Score | Priority | Cause | Pass/Fail |
|---|---|---|---|---|---|---|---|---|:---:|
| 1 | **NORMAL** | Step 15 (Sev: 0%) | None | None | N/A | `0.0439` | `ROUTINE` | `NORMAL_BEHAVIOUR` | ✅ PASS |
| 2 | **SUSTAINED_DROP** | Step 15 (Sev: 70%) | Day 25 | Day 25 (ABNORMAL_CONSUMPTION) | 10 days | `0.3637` | `LOW` | `POSSIBLE_THEFT_OR_TAMPERING` | ✅ PASS |
| 3 | **PROLONGED_ZERO** | Step 15 (Sev: 100%) | Day 20 | Day 21 (ABNORMAL_CONSUMPTION) | 6 days | `0.6750` | `HIGH` | `POSSIBLE_THEFT_OR_TAMPERING` | ✅ PASS |
| 4 | **COMMUNICATION_BLACKOUT** | Step 15 (Sev: 100%) | None | Day 17 (COMMUNICATION_DROPOUT) | 2 days | `0.0922` | `ROUTINE` | `COMMUNICATION_FAILURE` | ✅ PASS |
| 5 | **TEMPORARY_REDUCTION** | Step 15 (Sev: 65%) | None | None | N/A | `0.2020` | `ROUTINE` | `REQUIRES_REVIEW` | ✅ PASS |
| 6 | **METER_MALFUNCTION** | Step 15 (Sev: 80%) | Day 18 | Day 16 (METER_MALFUNCTION) | 1 days | `0.6200` | `MEDIUM` | `METER_MALFUNCTION` | ✅ PASS |
| 7 | **NOISY_READINGS** | Step 15 (Sev: 75%) | None | None | N/A | `0.2000` | `ROUTINE` | `NORMAL_BEHAVIOUR` | ✅ PASS |
| 8 | **DUPLICATE_READINGS** | Step 15 (Sev: 0%) | None | None | N/A | `0.0439` | `ROUTINE` | `NORMAL_BEHAVIOUR` | ✅ PASS |
| 9 | **OUT_OF_ORDER_READINGS** | Step 15 (Sev: 0%) | None | None | N/A | `0.0442` | `ROUTINE` | `NORMAL_BEHAVIOUR` | ✅ PASS |
| 10 | **REVERSE_FLOW** | Step 15 (Sev: 100%) | Day 16 | Day 15 (METER_MALFUNCTION) | 0 days | `0.6500` | `HIGH` | `METER_MALFUNCTION` | ✅ PASS |

---

## 2. In-Depth Investigation: The 70% Sustained Consumption Drop

### A. Observed Behavior & Numerical Evolution
A 70% sustained load reduction was injected on `SIM_CONS_001` starting at **Step 15 (2026-01-16)**.
Below is the step-by-step mathematical progression of consumption, sliding window features, and scores:

| Step | Date | Raw kWh | Injected kWh | Window Valid Days | Drop Ratio | Anomaly Score | Probable Cause | Priority Score | Review Priority | Alert Status |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 2026-01-01 | 13.66 | 13.66 | 1 | 1.000 | `0.0000` | `REQUIRES_REVIEW` | `0.0990` | **ROUTINE** | None |
| 5 | 2026-01-06 | 17.75 | 17.75 | 6 | 1.438 | `0.0469` | `REQUIRES_REVIEW` | `0.0724` | **ROUTINE** | None |
| 10 | 2026-01-11 | 16.30 | 16.30 | 11 | 0.984 | `0.0432` | `REQUIRES_REVIEW` | `0.0718` | **ROUTINE** | None |
| 14 | 2026-01-15 | 15.13 | 15.13 | 15 | 1.075 | `0.0422` | `REQUIRES_REVIEW` | `0.0716` | **ROUTINE** | None |
| 15 | 2026-01-16 | 14.47 | 4.34 | 16 | 0.998 | `0.0557` | `REQUIRES_REVIEW` | `0.0740` | **ROUTINE** | None |
| 16 | 2026-01-17 | 21.05 | 6.32 | 17 | 0.937 | `0.0619` | `REQUIRES_REVIEW` | `0.0751` | **ROUTINE** | None |
| 18 | 2026-01-19 | 11.64 | 3.49 | 19 | 0.821 | `0.0789` | `REQUIRES_REVIEW` | `0.0782` | **ROUTINE** | None |
| 20 | 2026-01-21 | 16.87 | 5.06 | 21 | 0.706 | `0.2123` | `REQUIRES_REVIEW` | `0.1022` | **ROUTINE** | None |
| 24 | 2026-01-25 | 19.36 | 5.81 | 25 | 0.523 | `0.2278` | `REQUIRES_REVIEW` | `0.1050` | **ROUTINE** | None |
| 25 | 2026-01-26 | 9.07 | 2.72 | 26 | 0.411 | `0.3553` | `REQUIRES_REVIEW` | `0.1630` | **ROUTINE** | 🔴 ACTIVE ALERT |
| 29 | 2026-01-30 | 15.81 | 4.74 | 30 | 0.297 | `0.3637` | `POSSIBLE_THEFT_OR_TAMPERING` | `0.3512` | **LOW** | ⏳ COOLDOWN |

### B. Sustained Drop Score and Priority

The final anomaly score was **0.3637**, with **LOW** inspection priority (score 0.3512) and cause `POSSIBLE_THEFT_OR_TAMPERING`.
A pure load reduction contributes through the drop and volatility components. The drop component contributes at most 0.35. Cause assessment and inspection priority also depend on the available history and telemetry quality.

---

## 3. Operational Alert Routing Audit

- **Communication Blackout (PASS)**. Target alert categories during the blackout: COMMUNICATION_DROPOUT. First operational alert category **COMMUNICATION_DROPOUT**. Final cause **COMMUNICATION_FAILURE**.
- **Meter Malfunctions:** Verified that negative readings and frozen registers generate `DATA_QUALITY` / `METER_MALFUNCTION` alerts for bench meter recalibration.
- **Temporary Reductions:** Verified that a 7-day vacation drop does not trigger persistent theft alerts; normal consumption is restored after the vacation period.
- **Duplicate & Out-of-Order Readings:** Handled cleanly with zero crashes or duplicate incident inflation.
- **Alert Cooldown:** Verified that duplicate alarms during ongoing sustained anomalies are suppressed via the 7-day cooldown window (`is_suppressed=True`).

---

## 4. Recommendations for Phase 8.3

1. **Window-Aware Historical Baseline Adaptation:**
   - Evaluate how the streaming baseline requirements and inspection priority behave across different window sizes.
2. **Adaptive Anomaly Weighting for Pure Drop Patterns:**
   - When severe sustained drops ($>70\%$) are observed with zero data-quality defects, allow the drop score component to scale proportionally to reflect acute load collapse.
3. **Detection Delay Metric Formalization:**
   - Formally report detection delay (measured from the injection step to the first threshold crossing) in the evaluation dashboard.