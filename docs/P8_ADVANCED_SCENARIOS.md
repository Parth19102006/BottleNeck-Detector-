# Phase 8.3 — Advanced Production Scenarios Report

**Modules:** `tests/benchmarks/advanced_scenarios.py`, `tests/test_advanced_scenarios.py`  
**Targeted Refinement Applied:** Near-tie capacity check (`NEAR_TIE_CAPACITY_PCT = 3.0%`) in `src/detection.py` so simultaneous/near-equal bottlenecks are downgraded from `Confirmed` to `Likely` with an explicit warning.

---

## Scenario Summary & Validation Results

| Scenario | Key Condition | Primary Bottleneck | Finding Tier | Root Cause / Key Behavior | Status |
|---|---|---|---|---|---|
| **A — Simultaneous Bottlenecks** | Welding & Painting both `50 u/hr` | Welding / Painting (`Painting` secondary) | **Likely** (downgraded via near-tie rule) | Near-tie warning emitted; avoids unjustified `Confirmed` | **PASS** |
| **B — Shifting Bottleneck** | Welding constrained S1–S3, Painting S4–S6 | Painting (period aggregate) | Likely / Confirmed | **Limitation:** evaluates period-aggregate capacity, not time-varying shift-by-shift bottlenecks | **PASS** |
| **C — Different Machine Speeds** | `3x40`, `4x25`, `1x55`, `2x45` | Painting (`55 u/hr` rated) | Confirmed / Likely | Correctly computes `machines × rated_rate` per stage | **PASS** |
| **D — Unbalanced Line** | Cutting `180 u/hr`, Painting `50 u/hr` | Painting | **Confirmed** | Detects upstream blocking (`Welding`) & downstream starvation (`Assembly`) | **PASS** |
| **E — Demand Fluctuations** | Low early output, high late output | Painting | — | **Limitation:** single constant `demand_per_hr` input cannot model time-varying demand | **PASS** |
| **F — Combined Operational Losses** | Painting: downtime + quality; Welding: slow | Painting | Confirmed | Dominant `Downtime`, secondary `Quality Loss`; Welding `speed_loss` matches reference | **PASS** |
| **G — High Downtime / Low Production** | 3 shifts at `0` units, 3 at `220` units | Painting | Confirmed / Likely | `availability`, `quality`, `effective_capacity` match independent reference | **PASS** |
| **H — Excess Capacity** | All stages `> 90 u/hr` vs `40 u/hr` demand | Painting / Cutting | **Insufficient Evidence** | Low utilization (`< 45%`) prevents false `Confirmed` demand-limiting claim | **PASS** |
