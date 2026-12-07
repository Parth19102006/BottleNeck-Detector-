# Bottleneck Doctor — Pilot User Guide

## 1. Getting Started
Launch the application locally with `streamlit run app.py` or open the deployed Streamlit app. Use the **Active Data Source** bar at the top to either explore a preloaded synthetic scenario (`Breakdown`, `Slow Tooling`, `Under-Capacity`) or upload your own CSV file.

## 2. Required & Optional CSV Columns
Each row represents **one production stage during one shift**.

- **Mandatory Columns:** `shift_date`, `shift_id`, `stage`, `stage_order`, `machines`, `rated_rate`, `scheduled_min`, `downtime_min`, `units_processed`.
- **Optional Columns:** `defects` (or `good_units`), `std_cycle_sec`, `actual_cycle_sec`, `starved_min`, `blocked_min`, `queue_end`.
- **Supported Units:** `downtime_min` & `scheduled_min` (`minutes` or `hours`), cycle times (`seconds` or `minutes`), and `rated_rate` (`units/hour` per machine).

## 3. Interpreting Results
- **Data Quality Report (Data Tab):** Shows completeness (`%`) and lists any missing optional signals. Missing signals are never filled with zero.
- **Bottleneck Detection:**
  - **Confirmed:** Lowest capacity plus strong utilization, queue, and/or flow evidence.
  - **Likely:** Supported by capacity or partial signals, or two stages are within `3%` of each other.
  - **Insufficient Evidence:** Low utilization, missing optional data, or conflicting signals.
- **Root Causes:**
  - **Downtime:** Time lost to breakdowns or maintenance.
  - **Slow Processing:** Actual cycle time slower than standard cycle time.
  - **Quality Loss:** Good capacity lost to scrap/rejected units.
  - **Structural Under-Capacity:** Installed rated capacity is below target demand.
- **Recommendations & What-If Simulation:** Select a ranked fix, adjust the assumed improvement, and inspect whether the capacity constraint shifts to another stage.
- **Financial Estimates:** Requires target demand (`units/hr`) and user-supplied `Contribution Margin`, `Operating Hours/Year`, `One-Time Implementation Cost`, `Annual Recurring Operating Cost`, and `Realization Factor`. Results are scenario estimates, not guaranteed savings.

## 4. Example Workflow (`Breakdown` Scenario)
1. Select **Scenario: Breakdown** (`80.0 units/hr` configured demand).
2. In **Capacity**, observe `Painting` has `71.29 u/hr` Effective Capacity and `20.40 u/hr` Downtime Loss.
3. In **Bottleneck Detection**, confirm `Painting` is **Confirmed (100/100 High)**.
4. In **Root Cause Analysis**, confirm **Downtime** accounts for `82.6%` of operational loss.
5. In **Solution Recommendations**, review `#1 Preventive Maintenance Scheduling (Painting)`.
6. In **What-If Simulation & ROI**, simulate a `40%` downtime reduction to see line capacity rise from `71.29 → 78.99 u/hr` and review estimated ROI and payback.

## 5. Known Limitations
- Assumes a serial production line (`stage_order = 1..N`) with one row per stage per shift.
- Machine-level and hourly CSV aggregation is not yet supported.
- Not yet validated on live factory production exports.
