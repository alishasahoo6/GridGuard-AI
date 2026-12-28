# Phase 7.4 — Data quality and error intelligence

21 December 2026 · Retrospective development audit

**Keep both frozen [Phase 7.3B](phase_7_3b_robust_temporal.md) comparators.** The strongest evidence supports investigating within-consumer load changes and persistent misses. Duplicate conflicts explain none of the observed disagreements under the audited rule. Training remains paused. All positives, negatives and errors below refer to undated proxy flags. Actual inspection outcomes remain unknown.

## Where the errors persist

On the same 12,659 consumers with 1,035-day histories and 936 positives, the clean CNN plus statistics blended with MiniROCKET achieved AP .58117 and F1 .55049. The gap-trained blend achieved .56734 and .53207. Frozen out-of-fold decisions give the following counts.

| Decision scope | False positives | False negatives |
|---|---:|---:|
| Clean blend | 399 | 429 |
| Gap-trained blend | 609 | 376 |
| Both blends | 315 | 348 |
| All five systems | 105 | 246 |
| All seven systems | 60 | 225 |
| Both blends on clean and every recent gap test | 206 | 122 |

The five-system panel adds the same-cohort Phase 7.2A configuration from 7.3A, the MiniROCKET hybrid and standalone gap CNN. The seven-system check adds the clean summary CNN and 7.3C unweighted hybrid blend. Shared inputs and components make agreement correlated. The five-system misses were stable across folds (82, 81, 83), while shared false positives varied (38, 48, 19). Of the 246 misses, 196 had at least 350 observed last-year days and 71 had none of the five markers below.

**Cross-window check.** Among these same IDs, 69 of 105 unanimous false positives and 224 of 246 unanimous misses persisted in the broader one-year models. Those models also have different training pools. Across all 21,164 one-year consumers (1,855 positives), five systems shared 423 false positives and 891 misses. The one-year summary blend comes from Phase 7.3C. These overlapping cohorts are reported separately.

## What limits F1 and average precision

The clean comparator's 828 errors give an F1 deficit of 828 / 1,842 = .44951. The two blends share **80.1%** of those errors. The five-system misses alone account for **47.3% of the AP deficit** on the positive side. The two blends' shared false positives account for 40.4% on the negative side.

| Marker | Consumers | FP | FN | F1 deficit share | AP deficit by positive | AP deficit by negative |
|---|---:|---:|---:|---:|---:|---:|
| Abrupt change | 5,911 | 217 | 228 | 36.3% | 36.5% | 36.8% |
| None detected | 4,065 | 66 | 100 | 20.0% | 22.1% | 19.5% |
| High load | 1,265 | 142 | 65 | 16.3% | 12.5% | 17.8% |
| Long gap or low coverage | 1,709 | 78 | 77 | 11.7% | 12.0% | 9.9% |
| Repeating seasonal pattern | 2,526 | 67 | 71 | 8.6% | 9.0% | 10.3% |
| Sustained zeros | 1,807 | 49 | 63 | 6.9% | 8.0% | 5.7% |

Counts overlap. Each share column divides a consumer's contribution equally across their markers. The [exact combinations](../artifacts/ml-research/phase-7-4-errors/combinations.csv) preserve intersections. For each positive, charge (1 − precision at its score threshold) / 936. Equivalently, each negative at or above that score receives 1 / (936 × number at or above threshold). Tied scores enter together. Each allocation sums separately to 1 − AP = .41883. Never add the two AP columns. These are descriptive allocations, with no implied recoverable gain.

- **High load** means the top decile by final-year mean using each outer training fold pool. False-positive rates reached 14.52% versus 2.39% elsewhere. This group supplied 72 of 105 unanimous false positives and 59 of 134 negatives in the clean top 500. It also contained 222 clean true positives. Blanket suppression would lose substantial recall.
- **Changes and seasonality.** Weekly checks compare adjacent 28-day means with at least 21 readings each. A change requires a doubling or halving and an absolute difference of at least the larger of one reading unit and half the annual mean. Among 5,911 marked cases, 3,315 moved both ways. A seasonal marker requires monthly CV ≥ .30 and correlation ≥ .60 across at least nine comparable month pairs with 20 readings per month. For changes with this marker, FPR was 2.86%, versus 4.62% for changes with correlation below .60. Recurrence was unavailable for 1,417 consumers. One-year tables measure monthly variation only.
- **Zeros and missingness.** In the matched final year, 507,398 observed zeros and 160,949 missing slots remained distinct. At least 30 consecutive zeros yielded 44.2% recall. Two of three positives with only observed zeros were missed. Missingness means a 30-day gap or under 75% coverage. September 18, 2016 is absent from the source calendar. Only five matched histories record October 3, 2014. Synchronized gaps warrant a collection audit. In archived 90-day deletions, 3,055 previously correct negatives became clean-blend alerts versus 1,869 for the gap blend. Their respective top-500 yields fell to 245 and 316.

## Label consistency and review

Roster, labels, folds and calendar counts matched the pinned development artifacts. No retained audit component mixed labels. An exhaustive raw comparison kept missingness explicit and allowed up to three differing days. There were no exact or near pairs over 1,035 days. The same consumers had three near pairs in their final year. The broader 365-day cohort had five exact and nine near pairs. None crossed folds or disagreed on labels. This test cannot detect arbitrary timing offsets or meter replacements.

The private [matched review list](../artifacts/ml-research/phase-7-4-errors/common_review.csv) contains 86 unique cases. Among five-system disagreements with the proxy, 71 negatives ranked in both blends' top 5% and one positive in both bottom 5%. A stricter score check found one negative scoring ≥ .80 on both blends and 15 positives scoring ≤ .01. These sets overlap. Scores are model outputs with uncertain calibration. Another 654 consumers split the five votes 2–3 or 3–2. Treat the lists as review leads only. Preserve labels and request evidence on event timing, account transitions and inspection status.

## Inspection capacity

Illustrative monthly scenarios assume five visits per crew-day and 20 working days. One, five and ten crews correspond to 100, 500 and 1,000 visits. Actual staffing, routing and revisit costs are unknown. This is a single ranked snapshot.

| Visits | Clean hits / FP | Precision | Recall | Precision in added slots | Gap-blend hits |
|---:|---:|---:|---:|---:|---:|
| 50 | 48 / 2 | 96.0% | 5.1% | 96.0% | 47 |
| 100 | 90 / 10 | 90.0% | 9.6% | 84.0% | 92 |
| 250 | 212 / 38 | 84.8% | 22.6% | 81.3% | 213 |
| 500 | 366 / 134 | 73.2% | 39.1% | 61.6% | 354 |
| 1,000 | 537 / 463 | 53.7% | 57.4% | 34.2% | 516 |
| 2,000 | 698 / 1,302 | 34.9% | 74.6% | 16.1% | 691 |

At 500 visits the lists share 386 consumers. The clean blend's precision advantage was 2.4 percentage points, paired 95% interval [−0.1, +5.8] from 300 history-component resamples with scores fixed. It leaves 570 proxy positives outside the list. The broader one-year summary blend found 313 positives in 500 visits (16.9% recall). [Precision–recall chart](../artifacts/ml-research/phase-7-4-errors/inspection_tradeoffs.png)

## Next three experiments, pending approval

Ranked by expected benefit given current data access and cost. Benefits are hypotheses.

| Rank | Controlled experiment | Expected benefit | Feasibility and compute |
|---|---|---|---|
| 1 | Add within-meter seasonal deviations, change duration and recovery to the frozen baseline comparison. Keep absolute load. | Highest immediate opportunity given the change group's 36.3% F1 share. Track AP, missed positives and P@500. | High feasibility on current histories. Low CPU for one regularized model using nested scores. |
| 2 | Compare a load-aware peer model with and without customer class, contracted capacity and meter-change events available before scoring. | Target high-load false alarms while preserving true positives. Compare false positives at matched recall and subgroup recall. | Medium feasibility. Load bands are available now. Metadata requires a utility partner. Low CPU. |
| 3 | On a separately approved utility cohort, compare energy alone with aligned voltage, current, power factor, outage and meter-event channels against dated inspection outcomes. | Highest potential to distinguish supply events, faulty meters and verified irregularities. Direct comparability with undated proxies is limited. | Low present feasibility. High acquisition cost, moderate compute for grouped forward-time evaluation. |

Start planning outcome collection early. Record inspection selection probabilities, scoring and visit dates, confirmed, ruled-out and inconclusive results, and randomly sampled cases across score bands including unflagged consumers. Keep uninspected cases unknown. [Glauner et al.](https://arxiv.org/abs/1702.03767) document inspection-selection bias in utility data. [CEEW](https://www.ceew.in/publications/what-smart-meters-can-tell-us) illustrates why meter-level outages and voltage matter. [UCI household measurements](https://archive.ics.uci.edu/dataset/235/individual%2Bhousehold%2Belectric%2Bpower%2Bconsumption) could test electrical feature calculations. Neither supplies linked inspection outcomes for these consumers. Only documentation was consulted.

## Reproduction and boundaries

Use the existing Phase 7.3B research environment. Run `python -B -m src.detection.research_phase_7_4`, then `python -B -m src.detection.research_phase_7_4_plot` and `python -B -m unittest tests.test_research_phase_7_4`. Eight tests passed. The [audit script](../src/detection/research_phase_7_4.py) reads the verified Phase 7.3A raw-history snapshot and archived development scores through Phase 7.3C. The [private tables](../artifacts/ml-research/phase-7-4-errors/) include case flags, [persistence](../artifacts/ml-research/phase-7-4-errors/persistence.csv), [loss attribution](../artifacts/ml-research/phase-7-4-errors/attribution.csv), [budgets](../artifacts/ml-research/phase-7-4-errors/budgets.csv), [gap transitions](../artifacts/ml-research/phase-7-4-errors/stress.csv) and a checksum manifest. All consumers retained their original labels, eligibility and grouped partitions. No fitting, threshold selection, external samples, confirmation, historical holdouts or quarantined cases entered the analysis.
