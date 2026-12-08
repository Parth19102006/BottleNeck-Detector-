# Phase 8.4 — Recommendation, Simulation & Economics Validation Report

**Test Suite:** `tests/test_intervention_validation.py` (`8 passed`)

---

## 1. Intervention & Simulation Validation (Tests A–H)

| Test | Scenario / Intervention | Expected Outcome | Verified Result | Status |
|---|---|---|---|---|
| **A** | Downtime reduction (`dt_preventive_maint`) | Raises availability and line capacity | Line capacity `+7.71 u/hr` (`71.29 → 78.99`) | **PASS** |
| **B** | Cycle-time improvement (`sp_tooling_replace`) | Raises performance; shifts constraint downstream | Capacity constraint shifts `Welding → Assembly` | **PASS** |
| **C** | Quality improvement (`ql_defect_investigation`) | Raises quality-adjusted capacity (`<= rated`) | Painting effective capacity increases cleanly | **PASS** |
| **D** | Add machine (`uc_add_machine`) | Raises rated & line capacity up to next stage | Line capacity rises to Assembly (`83.91 u/hr`) | **PASS** |
| **E** | Starvation reduction (`st_upstream_avail`) | Adjusts `starved_min` only; no capacity/ROI gain | `capacity_gain = 0.0`, `is_quantifiable = False` | **PASS** |
| **F** | Blocking reduction (`bl_downstream_cap`) | Adjusts `blocked_min` only; no capacity/ROI gain | `capacity_gain = 0.0`, `is_quantifiable = False` | **PASS** |
| **G** | Combined downtime (`40%`) + quality (`50%`) interventions | Matches independent `R×A×P×Q` without double-counting | Matches independent formula (`<= rated`); rejects 2x application and naive gain sum | **PASS** |
| **H** | Demand constraint (`demand = 70 u/hr` < `83.91`) | Upper-bound throughput & ROI capped by demand | `estimated_upper_bound_throughput = 70.0 u/hr` | **PASS** |

---

## 2. Cross-Engine Consistency

- Every `fix_id` in `FIX_CATALOG` (`src/fixes.py`) has a matching, parameter-compatible entry in `DEFAULT_ASSUMPTIONS` (`src/simulator.py`).
- `estimate_financial_impact()` (`src/economics.py`) uses `SimulationResult.estimated_upper_bound_gain` (already demand-capped), applies `realization_factor`, separates one-time `implementation_cost` from `annual_operating_cost`, and marks missing-demand or flow-only simulations as `is_quantifiable = False`.
