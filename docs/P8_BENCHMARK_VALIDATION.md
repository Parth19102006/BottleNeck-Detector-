# Phase 8.2 — Independent Benchmark Validation Report

**Project:** Bottleneck Doctor  
**Reference Module:** `tests/benchmarks/reference_calculations.py` (independent first-principles implementation with zero imports from `src/`)  
**Test Suite:** `tests/test_benchmark_validation.py` (`12 passed in 2.16s`)

---

## 1. Controlled Benchmark Cases (10 Cases)

| # | Benchmark Case | Bottleneck | Finding Tier | Root Cause | Max Abs Diff vs. Reference | Status |
|---|---|---|---|---|---|---|
| 1 | Healthy production line | Cutting / Painting | Insufficient Evidence | No Significant Loss | `< 1e-12` | **PASS** |
| 2 | Downtime-dominated stage | Painting | Confirmed | Downtime | `< 1e-12` | **PASS** |
| 3 | Slow-processing-dominated stage | Welding | Confirmed | Slow Processing | `< 1e-12` | **PASS** |
| 4 | Quality-dominated stage | Painting | Confirmed | Quality Loss | `< 1e-12` | **PASS** |
| 5 | Structural under-capacity (`80 u/hr` demand) | Painting | Confirmed | Structural Under-Capacity | `< 1e-12` | **PASS** |
| 6 | Two stages nearly equal (`50` vs `51 u/hr`) | Painting (`Assembly` secondary) | Confirmed / Likely | Downtime | `< 1e-12` | **PASS** |
| 7 | Zero downtime stage (`Cutting`) | N/A (`avail = 1.0`, `dt_loss = 0.0`) | — | — | `0.00e+00` | **PASS** |
| 8 | Zero defects stage (`Cutting`) | N/A (`qual = 1.0`, `ql_loss = 0.0`) | — | — | `0.00e+00` | **PASS** |
| 9 | Low-demand production line (`~22%` util) | Cutting / Painting | Insufficient Evidence | — | `< 1e-12` | **PASS** |
| 10 | Missing optional measurements (mandatory-only) | Painting (`Available Capacity (Partial)`) | Likely / Insufficient Evidence | Downtime (`effective_capacity = None`) | `< 1e-12` | **PASS** |

---

## 2. Synthetic Scenario Benchmarks (`seed=42`, `demand_per_hr=80.0`)

| Scenario | Stage | Metric | Independent Reference | Application Output | Abs Diff | Status |
|---|---|---|---|---|---|---|
| `breakdown` | Painting | Effective Capacity (`u/hr`) | `71.285789` | `71.285789` | `0.00e+00` | **PASS** |
| `breakdown` | Painting | Utilization (`%`) | `99.983195` | `99.983195` | `0.00e+00` | **PASS** |
| `breakdown` | Painting | Downtime Loss (`u/hr`) | `20.404762` | `20.404762` | `3.55e-15` | **PASS** |
| `breakdown` | Painting | Speed Loss (`u/hr`) | `2.511522` | `2.511522` | `0.00e+00` | **PASS** |
| `breakdown` | Painting | Quality Loss (`u/hr`) | `1.797927` | `1.797927` | `2.22e-16` | **PASS** |
| `slow_tooling` | Welding | Effective Capacity (`u/hr`) | `74.280592` | `74.280592` | `0.00e+00` | **PASS** |
| `slow_tooling` | Welding | Utilization (`%`) | `96.440945` | `96.440945` | `0.00e+00` | **PASS** |
| `slow_tooling` | Welding | Downtime Loss (`u/hr`) | `4.635417` | `4.635417` | `8.88e-16` | **PASS** |
| `slow_tooling` | Welding | Speed Loss (`u/hr`) | `23.999823` | `23.999823` | `3.55e-15` | **PASS** |
| `slow_tooling` | Welding | Quality Loss (`u/hr`) | `2.084168` | `2.084168` | `4.44e-16` | **PASS** |
| `under_capacity` | Painting | Effective Capacity (`u/hr`) | `55.823800` | `55.823800` | `7.11e-15` | **PASS** |
| `under_capacity` | Painting | Utilization (`%`) | `99.985088` | `99.985088` | `1.42e-14` | **PASS** |
| `under_capacity` | Painting | Downtime Loss (`u/hr`) | `3.330655` | `3.330655` | `0.00e+00` | **PASS** |
| `under_capacity` | Painting | Speed Loss (`u/hr`) | `1.568584` | `1.568584` | `4.44e-16` | **PASS** |
| `under_capacity` | Painting | Quality Loss (`u/hr`) | `1.276961` | `1.276961` | `2.22e-16` | **PASS** |

All three scenarios produced `Confirmed` bottlenecks (`Painting`, `Welding`, `Painting`) and expected dominant root causes (`Downtime`, `Slow Processing`, `Structural Under-Capacity`).

---

## 3. Known Limitations

- Benchmarks validate mathematical agreement against documented OEE/capacity formulas on controlled and synthetic datasets; they do **not** constitute live factory validation.
- All benchmark datasets assume a serial production line with one row per stage per shift.
