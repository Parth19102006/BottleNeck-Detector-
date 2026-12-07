# Phase 8.1 — Manufacturing Domain Review

**Project:** Bottleneck Doctor  
**Scope:** Audit of `src/schema.py`, `src/importer.py`, `src/quality.py`, `src/capacity.py`, `src/detection.py`, `src/rootcause.py`, `src/fixes.py`, `src/simulator.py`, and `src/economics.py` against manufacturing operations principles.  
**Note:** This is an engineering domain audit of implemented code and formulas; it has **not** been reviewed by an external plant operations expert or validated on live factory data.

---

## 1. Current Assumptions & Reasonableness Assessment

| Area | Implemented Assumption | Assessment |
|---|---|---|
| **Rated Capacity** | `machines × rated_rate` (units/hr) | **Reasonable** for parallel identical machines within a stage. |
| **Availability** | `(scheduled_min − downtime_min) / scheduled_min`; excludes `starved_min` and `blocked_min` | **Reasonable & sound** — separates equipment reliability from line-flow starvation/blocking. |
| **Performance** | `min(std_cycle_sec / actual_cycle_sec, 1.0)` weighted by shift theoretical capacity | **Reasonable simplification** — standard OEE convention; capping at `1.0` can cause `utilization > 100%` if operators beat standard cycle time (handled with a warning, not capped). |
| **Quality** | `(units_processed − defects) / units_processed` | **Reasonable** — assumes rejected units are scrap (not reworked back into the same stage). |
| **Effective Capacity** | Shift-level `Rated × Avail × Perf × Qual` aggregated by `scheduled_hours` | **Mathematically sound** — avoids bias from multiplying independently averaged A/P/Q across shifts with varying machine counts or rates. |
| **Throughput & Utilization** | `good_throughput = good_units / scheduled_hours`; `utilization = good_throughput / effective_capacity × 100` | **Consistent** — numerator and denominator both exclude defects. |
| **Production Losses** | `Downtime + Speed + Quality = Rated − Effective` (all in units/hr) | **Exact reconciliation** — zero double-counting of starvation/blocking. |
| **Starvation & Blocking** | Tracked as capacity-equivalent lost minutes (`starved_min`, `blocked_min`) | **Needs clear user communication** — equivalent minutes are not literal stopwatch idle minutes. |
| **Partial-Data Handling** | Missing `cycle_times` or `defects` sets `effective_capacity = None`, `utilization = None`, `quality_loss = None`, `total_operational_loss = None` | **Sound** — prevents silent `1.0` or `0` fabrication. |
| **Line Topology** | Contiguous serial stages (`stage_order = 1..N`) | **Simplification** — valid for single-routing serial lines; excludes rework loops and parallel branches. |

---

## 2. Potential Analytical Weaknesses & Misleading Situations

1. **Near-Tie Stage Capacities (`High`):** If two stages have nearly identical effective capacities (e.g., `50.0` vs. `50.5` u/hr), `detect_bottleneck()` selects the marginally lower stage as `primary_bottleneck` and lists the other in `secondary_constraints`, but can still label the finding `Confirmed` if its score reaches `>= 75`. In practice, a `< 2%` capacity difference is within measurement noise.
2. **Finite-Buffer Saturation Flattens Queue Slope (`Medium`):** Once WIP before a bottleneck hits physical buffer capacity, `queue_end` plateaus and its linear regression slope shrinks, potentially understating queue evidence in long runs.
3. **Static Shift-Level Simulation (`Medium`):** `simulate_fix()` recalculates capacity on the modified shift table without re-simulating minute-by-minute inter-stage buffers, so `simulated_diagnosed_bottleneck` can still reflect historical starvation/blocking signals (`simulated_capacity_constraint` was separated in P6.1 to mitigate this).
4. **Starvation/Blocking Thresholds (`Medium`):** Fixed `5%` of scheduled time and `10%` victim-stage thresholds are heuristic rules rather than statistically calibrated limits; short-shift or high-variability lines may need tuning during a pilot.
5. **No Rework or Yield-Loss Cascading (`Low–Medium`):** `defects` at stage $i$ reduce stage $i$'s good output, but `src/simulator.py` does not cascade upstream scrap reductions into downstream stage input volumes.
6. **Single-Product / Single-Rate Assumption (`Medium`):** `rated_rate` and `std_cycle_sec` assume a single product or stable mix per shift; product-mix shifts within a shift appear as cycle-time variance.

---

## 3. Unsupported Production Configurations (Out of Scope for P8.1–P8.2)

- Parallel machines with **different** speeds within the same stage (only stage-level `machines × rated_rate` is modeled).
- Alternative / split production routes, assembly merge/split trees, or rework loops.
- Batch-processing ovens/autoclaves where cycle time is per batch rather than per unit.
- Multi-product changeover matrices and mix-dependent standard cycle times.
- Machine-level or hourly CSV rows (currently rejected by `src/importer.py` with a clear message).

---

## 4. Recommended Corrections & Priority Classification

| ID | Finding | Priority | Recommended Action |
|---|---|---|---|
| **R1** | Partial-OEE `effective_capacity` and `quality_loss` fabrication | **Critical** | *Already fixed in P7 (`cf13f0c`, `44409c1`, `cf433ab`).* Verified in P8.2 benchmarks. |
| **R2** | Independent mathematical verification of all capacity & loss formulas | **Critical** | Implement independent reference calculations and 10 controlled benchmarks in **P8.2**. |
| **R3** | Near-tie capacities (`< 2–5%` difference) receiving `Confirmed` tier | **High** | Evaluate in **P8.3–P8.4**; consider downgrading `Confirmed` to `Likely` when a secondary constraint is within `3%` of primary capacity. |
| **R4** | Machine-level / hourly factory export aggregation | **Medium** | Evaluate for future post-pilot phase; currently blocked safely with explicit error. |
| **R5** | Multi-product mix / batch-stage support | **Low** | Document as pilot scope boundary; restrict initial pilot to single-line serial workflows. |
