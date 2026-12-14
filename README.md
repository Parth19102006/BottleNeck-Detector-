# Bottleneck Doctor

**An explainable, data-driven manufacturing bottleneck diagnosis and decision-support platform.**

**Live Application (Streamlit):** https://ekg6hxyzrgc8nwqhffk7ag.streamlit.app/  
**GitHub Repository:** https://github.com/Parth19102006/BottleNeck-Detector-

## Live Deployment

- **Frontend Application:** https://bottleneck-doctor-web.onrender.com
- **Backend API:** https://bottleneck-doctor-api.onrender.com
- **API Documentation (Swagger):** https://bottleneck-doctor-api.onrender.com/docs
- **Backend Health Check:** https://bottleneck-doctor-api.onrender.com/api/health

Bottleneck Doctor helps production managers and manufacturing engineers turn shift-level production records into clear capacity diagnostics, root-cause breakdowns, ranked improvement options, and demand-aware what-if and financial impact estimates.

---

## Problem Statement

In multi-stage manufacturing lines, total output is governed by the most constrained workstation (the bottleneck). Manual spreadsheet checks and simplistic utilization averages often fail to:

- Distinguish the true system bottleneck from localized symptoms such as upstream starvation, downstream blocking, or victim stages.
- Separate equipment downtime, speed degradation, defect losses, and structural under-capacity.
- Quantify realistic capacity and financial impact before committing capital or shop-floor time.
- Anticipate where the next bottleneck will shift once the current constraint is relieved.

## Proposed Solution & System Architecture

Bottleneck Doctor provides a modular, deterministic pipeline with **zero black-box ML/LLM dependencies**:

```text
Production Data (Preloaded Scenarios or External CSV + Column Mapping)
  → Schema Validation & DataProfile (src/schema.py, src/importer.py)
  → Data Quality Assessment (src/quality.py)
  → Shift-Weighted Capacity & Loss Engine (src/capacity.py)
  → Rule-Based Bottleneck Detection (src/detection.py)
  → Root Cause Diagnosis (src/rootcause.py)
  → Context-Aware Fix Recommendations (src/fixes.py)
  → What-If Simulation Engine (src/simulator.py)
  → Demand-Gated Financial Impact & ROI (src/economics.py)
  → Interactive Streamlit Dashboard (app.py)
```

### Main Capabilities

1. **External CSV Import & Data Quality:** Automatic alias mapping, manual overrides, explicit date/unit normalization, and missing-signal tracking (`DataProfile` & `DataQualityReport`).
2. **Capacity & Loss Breakdown:** Shift-weighted `Rated`, `Available`, and `Effective` capacity alongside `Gross`/`Good` throughput and exact OEE loss reconciliation.
3. **Explainable Bottleneck Detection:** Combines capacity, utilization, WIP queue trends, upstream blocking, downstream starvation, victim-stage checks, and near-tie guards into `Confirmed`, `Likely`, or `Insufficient Evidence` tiers.
4. **Root Cause Diagnosis:** Ranks `Downtime`, `Slow Processing`, `Quality Loss`, and `Structural Under-Capacity` (when demand is provided) without fabricating totals when optional data is missing.
5. **Context-Aware Recommendations:** Surfaces and ranks actionable fixes with adjacent-stage and buffer targeting.
6. **What-If Simulation & Financial Impact:** Models explicit intervention assumptions, detects constraint shifts, and estimates `INR`/`USD` ROI and payback only when demand and full OEE data support quantification.

### Future Scope

- Machine-level and hourly-to-shift CSV aggregation.
- Multi-product mix and changeover-matrix support.
- Dynamic inter-stage buffer re-simulation and live factory pilot validation.

## Technology Stack

- **Language:** Python
- **Web Framework:** Streamlit
- **Data Processing:** Pandas, NumPy
- **Visualization:** Plotly
- **Testing:** pytest

## Current Development Status

**Phase 8 — Industrial Validation & Pilot Readiness (Complete)**

All core analytical modules (`schema`, `generator`, `importer`, `quality`, `capacity`, `detection`, `rootcause`, `fixes`, `simulator`, `economics`) are integrated into `app.py` with a single shared dataset and demand selector, plain-language operational guides, and comprehensive validation suites.

- **Software tests passed:** Full automated `pytest` unit, integration, and end-to-end suite.
- **Independent benchmark validation completed:** 10 controlled benchmarks and 3 synthetic scenarios verified against independent reference formulas (`docs/P8_BENCHMARK_VALIDATION.md`).
- **Synthetic & advanced scenario validation completed:** 8 advanced scenarios (`docs/P8_ADVANCED_SCENARIOS.md`) and intervention/ROI validation (`docs/P8_INTERVENTION_VALIDATION.md`).
- **Real factory validation NOT yet completed:** All demonstration datasets and tests are synthetic or controlled fixtures; the application has not been validated on live production data from a real manufacturing facility.

See [Pilot User Guide](docs/P8_PILOT_USER_GUIDE.md) and [Release Readiness Report](docs/P8_RELEASE_READINESS.md) for pilot usage and limitations.

### Dashboard Workflow (`streamlit run app.py`)

1. **Active Data Source & Demand:** Select a preloaded synthetic scenario (`breakdown`, `slow_tooling`, `under_capacity`) or upload a custom CSV in the top control bar (with interactive column mapping, date format, and unit options), and optionally provide target demand (`units/hr`) for uploaded data.
2. **Data Tab:** Preview the canonical dataset, review the **Data Quality Report** (completeness %, missing optional signals, and suspicious findings), inspect validation errors/warnings, or download `data/template.csv`.
3. **Capacity Tab:** Review stage-level Availability, Performance, Quality, Effective Capacity, Gross/Good Throughput, Utilization, and loss breakdowns (missing optional signals are marked `Unavailable`).
4. **Bottleneck Detection Tab:** Inspect the primary bottleneck, finding tier (`Confirmed`, `Likely`, `Insufficient Evidence`), heuristic confidence score, selection reasons, secondary constraints, and possible victim stages.
5. **Root Cause Analysis Tab:** Review dominant and secondary causes alongside downtime, speed, quality, and structural demand gaps.
6. **Solution Recommendations Tab:** Review ranked interventions with target stage/buffer, supporting signals, and tentative flags.
7. **What-If Simulation & ROI Tab:** Customize intervention assumptions, inspect capacity constraint vs. diagnosed bottleneck shifts, and estimate financial impact (`INR` default or `USD`) when demand is available.

---

## Data Quality & Partial-Signal Reliability (`src/quality.py`)

- `assess_data_quality(validation_result)` produces a `DataQualityReport` grading completeness (`High`, `Moderate`, `Limited`), listing `available_signals` vs. `missing_signals`, and surfacing suspicious operational findings without replacing missing measurements with zeros.
- Downstream engines (`capacity.py`, `detection.py`, `rootcause.py`, `fixes.py`, `simulator.py`) degrade gracefully when optional columns are absent, marking dependent metrics unavailable and classifying bottleneck findings as **Confirmed**, **Likely**, or **Insufficient Evidence**.

---

## External CSV Import & Column Mapping (`src/importer.py`)

When uploading a custom CSV in `app.py`, the importer normalizes factory-specific exports into the canonical schema before running any analysis:

- **Automatic & Manual Column Mapping:** Recognizes common aliases (`Date`/`Work_Date` → `shift_date`, `Shift` → `shift_id`, `Workstation`/`Process` → `stage`, `Position` → `stage_order`, `Machine_Count` → `machines`, `Production_Rate` → `rated_rate`, `Planned_Time` → `scheduled_min`, `Breakdown_Time` → `downtime_min`, `Total_Production` → `units_processed`, `Good_Units` → derived `defects`, `Scrap`/`Rejected_Units` → `defects`, `Standard_Cycle` → `std_cycle_sec`, `Actual_Cycle` → `actual_cycle_sec`, `Queue` → `queue_end`). Users can inspect and override every mapping in the UI; ambiguous matches are flagged and never guessed.
- **Supported Date Formats:** `auto`, `YYYY-MM-DD`, `DD/MM/YYYY`, `MM/DD/YYYY`, and `timestamp`. Ambiguous slash-separated dates require explicit format selection.
- **Unit Conversions:** Explicit options for `downtime_min` and `scheduled_min` (`minutes` or `hours`) and cycle times (`seconds` or `minutes`).
- **Granularity Requirement:** Currently requires **one row per stage per shift**. Machine-level or hourly aggregation is not supported yet; duplicate `(shift_date, shift_id, stage)` rows are rejected clearly.

---

## Financial Impact & ROI Engine (`src/economics.py`)

`estimate_financial_impact(simulation_result, inputs)` translates quantified, demand-aware throughput gains into conservative annual financial estimates using user-supplied `FinancialInputs` (supporting `INR` by default or `USD` as display/input denominations without currency conversion):

- **Demand Requirement:** If `simulation_result.demand_per_hr is None`, capacity gains are **not** monetized (`is_quantifiable=False`, financial outputs are `None`) because extra capacity alone does not guarantee sellable output.
- **Realized Gain (units/hr):** `estimated_upper_bound_gain × realization_factor` (default `0.85`).
- **Annual Additional Units:** `realized_gain_units_hr × operating_hours_per_year`.
- **Annual Contribution Benefit:** `annual_additional_units × contribution_margin_per_unit` (supports negative, zero, and positive margins).
- **Annual Net Benefit:** `annual_contribution_benefit - annual_operating_cost`.
- **1st-Year ROI (%):** `((annual_net_benefit - implementation_cost) / implementation_cost) × 100` (undefined when `implementation_cost == 0`).
- **Payback Period (months):** `implementation_cost / (annual_net_benefit / 12)` only when `annual_net_benefit > 0` (`None` otherwise; `0.0` when `implementation_cost == 0` and `annual_net_benefit > 0`).
- **Unquantifiable Interventions:** Interventions where `estimated_upper_bound_gain is None` (e.g., `uc_extra_shift`, `uc_redistribute`, starvation/blocking fixes) return `is_quantifiable=False` and `None` for financial benefit fields rather than fabricating ROI.

---

## What-If Simulation Engine (`src/simulator.py`)

`simulate_fix(df, capacity_result, detection_result, recommendation, assumption=None)` applies an explicit, configurable `SimulationAssumption` to a deep copy of the production DataFrame, recalculates capacities across the entire line via `calculate_capacity()`, and re-runs `detect_bottleneck()`.

### Intervention Assumption Methodology

- **Downtime (`downtime_reduction_pct`):** Reduces `downtime_min` at the target stage by an assumed percentage.
- **Slow Processing (`cycle_time_reduction_pct`):** Reduces `actual_cycle_sec` at the target stage (strictly `< 100%`).
- **Quality (`defect_reduction_pct` / `pre_inspection_defect_reduction_pct`):** Reduces `defects` without artificially inflating physical machine processing rate.
- **Structural Under-Capacity:**
  - `uc_add_machine` (`additional_machines`): Increases parallel machine count at the target stage.
  - `uc_extra_shift` (`extra_scheduled_min_pct`): Increases total available operating hours, not hourly capacity rate (`units/hr`); hourly line-wide output estimates are marked unavailable.
  - `uc_redistribute` (`workload_relief_pct`): Offloads volume externally rather than speeding up internal machines; marked as not quantitatively supported in the current internal-stage schema.
- **Starvation & Blocking (`starvation_reduction_pct`, `blocking_reduction_pct`):** Reduces `starved_min` or `blocked_min` only; never treated as availability or downtime improvements. While these interventions may improve material flow, their throughput benefit cannot be quantified in the current aggregate capacity model (`estimated_upper_bound_*` fields are `None`).

### Capacity, Throughput, Demand & Bottleneck-Shift Methodology

- **Capacity vs. Throughput:** `historical_line_good_throughput` preserves historical observed output. `simulated_line_capacity` is the minimum simulated `effective_capacity` across stages.
- **Upper-Bound Throughput Estimate:** `estimated_upper_bound_throughput` represents a capacity-based upper bound (not guaranteed actual production). When `demand_per_hr` is provided, it is capped by `demand_per_hr`; when omitted, no market demand limit is assumed.
- **Capacity Constraint vs. Diagnosed Bottleneck:** `simulated_capacity_constraint` always identifies the stage with the lowest simulated `effective_capacity`, whereas `simulated_diagnosed_bottleneck` reports `detect_bottleneck()` on the simulated table (which also weighs historical queue/flow signals).

### Limitations of Synthetic Assumptions

- Simulation assumptions are user-configurable what-if estimates, not experimentally proven shop-floor outcomes.
- Improving one stage in a static shift table does not dynamically re-simulate minute-by-minute inter-stage buffer queuing.

---

## Solution Recommendation Engine (`src/fixes.py`)

`recommend_fixes(df, capacity_result, detection_result, rootcause_result)` evaluates a structured catalog (`FIX_CATALOG`) against the diagnosed bottleneck and root causes using explainable rules.

### Cause-to-Recommendation Mapping

- **Downtime:** Preventive maintenance scheduling, critical spare-parts planning, maintenance during planned breaks.
- **Slow Processing:** Tooling inspection/replacement, tooling recalibration, process parameter optimization, operator training.
- **Quality Loss:** Defect-source investigation, process parameter adjustment, pre-bottleneck quality inspection.
- **Structural Under-Capacity:** Add machine/parallel workstation, increase operating hours/add shift, outsource or redistribute workload.
- **Starvation & Blocking (Material Flow):** Upstream material availability, upstream scheduling, and incoming buffer policy reviews (targeting the preceding stage or `Preceding → Bottleneck Buffer`); downstream capacity, downstream buffer capacity, and upstream release pacing (targeting the following stage, `Bottleneck → Following Buffer`, or preceding release stage). Boundary stages without a required adjacent stage exclude those inapplicable fixes.

### Applicability Rules & Ranking Methodology

- Recommendations are filtered by actual observed signals: structural capacity fixes require available demand with `rated_capacity < demand_per_hr`; starvation/blocking fixes require `>= 5%` of scheduled time in equivalent lost minutes; negligible-loss diagnoses (`No Significant Loss`) produce no fabricated recommendations.
- Weak detection or root-cause evidence marks all recommendations as **tentative**.
- Ranking is deterministic and additive:
  - **Diagnosis Role:** Dominant Cause (`+60`), Secondary Cause (`+35`), Material Flow (`+20`).
  - **Evidence Strength:** High (`+25`), Medium (`+15`), Low (`+5`).
  - **Catalog Priority:** `10 - base_priority` (`+6` to `+9`).

### Limitations & Assumptions

- Phase 5 evaluates diagnostic relevance and explains *why* each action applies; it does **not** quantify throughput gains, financial cost, or ROI (reserved for Phase 6).

---

## Root Cause Analysis Engine (`src/rootcause.py`)

`analyze_root_cause(df, capacity_result, detection_result, demand_per_hr=None)` investigates why the detected bottleneck is constrained using explainable rules:

### Categories & Loss Calculations

- **Downtime:** Uses `downtime_loss` (units/hr) and its share of `total_operational_loss` alongside scheduled downtime percentage.
- **Slow Processing:** Uses `speed_loss` (units/hr) and compares `avg_actual_cycle_sec` against `avg_std_cycle_sec`.
- **Quality Loss:** Uses `quality_loss` (units/hr) and `defect_rate_pct`.
- **Structural Under-Capacity:** When `demand_per_hr` is supplied and `demand_per_hr > rated_capacity`, computes `structural_gap_units_hr = demand_per_hr - rated_capacity` and `structural_gap_pct`. Active structural and operational causes are ranked by capacity impact (units/hr) without forcing mutual exclusivity—retaining secondary contributors.
- **Starvation & Blocking:** Reported strictly as supporting material-flow evidence (`flow_evidence_notes`), never classified as equipment downtime.

### Demand Handling

- Demand is not stored in the CSV schema.
- For preloaded scenarios, `demand_per_hr` is read from `SCENARIOS[key].demand_per_hr`.
- For uploaded CSV files, users may optionally enter `demand_per_hr`; when omitted (`None`), structural under-capacity analysis is marked unavailable rather than guessed.

### Assumptions & Limitations

- Cause ranking compares structural demand gap against operational losses in units/hour; if no demand is provided, structural shortages cannot be detected.
- Evidence strength (`High`, `Medium`, `Low`) reflects how clearly the dominant cause leads secondary causes, not a statistical probability.

---

## Bottleneck Detection Engine (`src/detection.py`)

`detect_bottleneck(df, capacity_result)` identifies the most likely production-line constraint using **explainable operational rules**, not a trained machine learning model.

### Detection Methodology

1. **Initial Candidate:** Uses the stage with the lowest `effective_capacity` as the starting candidate.
2. **Operational Evidence:** Evaluates four corroborating signals per stage:
   - **Utilization:** `>= 90%` (strong), `80–90%` (moderate), `< 80%` (weak).
   - **Queue Trend:** Chronological linear regression on `queue_end` (WIP waiting *before* the stage at shift end), ordered by `shift_date` and natural `shift_id` ordering (supporting `S1/S2/S3`, `Shift 1/Shift 2/Shift 10`, etc.). Trends are classified as `increasing`, `decreasing`, or `stable` only when slope (`|slope| >= 0.5` units/shift), total change (`>= 5` units), and Pearson correlation (`|r| >= 0.30`) exceed noise thresholds.
   - **Upstream Blocking:** Immediately preceding stage exhibits `>= 5%` of scheduled time in blocking-equivalent minutes.
   - **Downstream Starvation:** Immediately following stage exhibits `>= 5%` of scheduled time in starvation-equivalent minutes.
3. **Victim-Stage Handling:** If the lowest-capacity stage has high own starvation (`>= 10%` of scheduled time), weak utilization (`< 80%`), and no growing upstream queue, it is flagged as a *possible victim stage* (constrained by upstream supply rather than internal capacity) and downgraded in favor of a strongly constrained non-victim stage if one exists.
4. **Secondary Constraints:** Non-victim stages whose `effective_capacity` is within `10%` of the primary bottleneck's effective capacity are reported as secondary constraints.

### Confidence Scoring (0–100)

The confidence score is a transparent **heuristic indicator** (not a calibrated statistical probability):

| Evidence | Points |
|---|---:|
| Lowest effective capacity | 40 |
| Utilization `>= 90%` (`80–90%` = 10) | 20 |
| Significantly growing queue before stage | 20 |
| Upstream blocking evidence | 10 |
| Downstream starvation evidence | 10 |

Labels: **High** (`>= 75`), **Medium** (`50–74`), **Low** (`< 50`). When evidence is weak or conflicting, `has_sufficient_evidence` is set to `False` and a warning is emitted.

### Limitations

- Thresholds are rule-based heuristics and assume a serial production line where `stage_order` defines material flow.
- Finite-buffer saturation can flatten `queue_end` growth once a buffer reaches capacity, even when a constraint remains active.

---

## Capacity Calculation Engine (`src/capacity.py`)

`calculate_capacity(df)` validates input data via `src/schema.py` and computes stage-level metrics without hardcoding demand:

- **Rated Capacity (units/hr):** Scheduled-hours-weighted average of `Machines × Rated Rate` across shifts.
- **Availability:** `(Σ Scheduled Minutes - Σ Downtime Minutes) / Σ Scheduled Minutes`.
- **Performance:** Theoretical-capacity-weighted average of `min(std_cycle_sec / actual_cycle_sec, 1.0)`.
- **Quality:** `(Total Units Processed - Total Defects) / Total Units Processed`.
- **Effective Capacity (units/hr):** Calculated per shift (`Shift Rated Capacity × Shift Availability × Shift Performance × Shift Quality`) and aggregated across shifts using a scheduled-hours-weighted average.
- **Gross Throughput (units/hr):** `Total Units Processed / Total Scheduled Hours`.
- **Good Throughput (units/hr):** `Good Units / Total Scheduled Hours`.
- **Utilization (%):** `Good Throughput / Effective Capacity × 100` (preserved even when `> 100%`, with a warning).
- **Production Loss Breakdown (units/hr):** Computed per shift (`Downtime Loss`, `Speed Loss`, `Quality Loss`) and aggregated using scheduled-hours-weighted averages so that `Downtime Loss + Speed Loss + Quality Loss = Rated Capacity - Effective Capacity = Total Loss`.

### Starvation and Blocking Semantics

In the Phase 1 simulator, `starved_min` and `blocked_min` are computed as capacity-equivalent lost minutes (`1 - done / potential`) rather than elapsed wall-clock idle minutes. Therefore, `src/capacity.py` does **not** include them in Availability or Downtime Loss, and instead aggregates them separately as **Starvation Loss (Equivalent Minutes)** and **Blocking Loss (Equivalent Minutes)**.

---

## Production Data Schema

The application consumes a single CSV table with **one row per production stage per shift** (`Cutting -> Welding -> Painting -> Assembly` by default). Columns are partitioned into **mandatory core columns** and **optional operational columns**:

| Column | Requirement | Type | Description & Enabled Analysis |
|---|---|---|---|
| `shift_date` | Mandatory | Date (`YYYY-MM-DD`) | Production date |
| `shift_id` | Mandatory | String | Shift identifier (e.g., `S1`, `S2`, `S3`) |
| `stage` | Mandatory | String | Production stage name |
| `stage_order` | Mandatory | Integer | Contiguous position in the production line (`1` = first stage) |
| `machines` | Mandatory | Integer | Number of operating machines assigned to the stage (`>= 1`) |
| `rated_rate` | Mandatory | Float | Rated production speed in units/hour per machine (`> 0`) |
| `scheduled_min` | Mandatory | Float | Total planned production minutes (`> 0`, `<= 1440`) |
| `downtime_min` | Mandatory | Float | Breakdown and maintenance minutes (`>= 0`) |
| `units_processed` | Mandatory | Integer | Total units processed (gross output, `>= 0`) |
| `defects` | Optional | Integer | Rejected units (`>= 0`, `<= units_processed`). Enables Quality, Good Throughput, and Quality Loss. |
| `std_cycle_sec` | Optional | Float | Standard cycle time in seconds/unit (`> 0`). Required with `actual_cycle_sec` for Performance and Speed Loss. |
| `actual_cycle_sec` | Optional | Float | Observed cycle time in seconds/unit (`> 0`). Required with `std_cycle_sec` for Performance and Speed Loss. |
| `starved_min` | Optional | Float | Capacity-equivalent lost minutes due to upstream starvation (`>= 0`, not literal idle minutes). Enables starvation signals and victim-stage checks. |
| `blocked_min` | Optional | Float | Capacity-equivalent lost minutes due to downstream blocking (`>= 0`, not literal idle minutes). Enables blocking signals. |
| `queue_end` | Optional | Integer | WIP units waiting before the stage at shift end (`>= 0`). Enables WIP queue-trend detection. |

### Missing Measurements vs. Observed Zeros (`DataProfile`)

- When an optional column is absent from an uploaded CSV, `src/schema.py` preserves its values as `NaN` (never silently filling with `0`) and records its unavailability in `ValidationResult.profile` (`DataProfile`).
- An observed `0` (e.g., `defects = 0` or `starved_min = 0`) means the metric was measured and equaled zero; a missing column means the measurement was not recorded and its dependent analyses (Quality, Performance, Starvation/Blocking, or Queue Trend) are marked unavailable.
- Key time-accounting constraint: `downtime_min + starved_min + blocked_min <= scheduled_min` (evaluated over present columns).

---

## Synthetic Data Generation & Scenarios

`src/generator.py` runs a deterministic, minute-by-minute serial flow simulation across **14 consecutive days × 3 shifts/day = 42 shifts** (**42 shifts × 4 stages = 168 rows** per scenario), with finite inter-stage buffers so downtime, cycle-time degradation, starvation, blocking, and WIP accumulation remain physically consistent.

### Preloaded Scenarios

1. **`breakdown`** (`data/sample_breakdown.csv`): **Painting** experiences frequent, long machine breakdowns, making downtime the dominant loss while upstream WIP accumulates and downstream Assembly experiences starvation.
2. **`slow_tooling`** (`data/sample_slow_tooling.csv`): **Welding** starts healthy, but its `actual_cycle_sec` gradually creeps up over the 14-day period while `std_cycle_sec` and downtime remain normal.
3. **`under_capacity`** (`data/sample_under_capacity.csv`): **Painting** has insufficient machine capacity relative to line demand despite low downtime, normal cycle times, and healthy quality.

### Reproducibility & Generating Datasets

Generation is deterministic for a given random seed (default `SEED = 42`). To regenerate all three scenario CSVs and `data/template.csv`:

```bash
python -m src.generator
```

### Uploading Custom CSV Data

Open the **Data** tab in the Streamlit app to preview any preloaded scenario, download `data/template.csv`, or upload your own CSV file for automated schema and consistency validation.

### Assumptions & Limitations

- The generator models a simplified serial line with finite buffers and mutually exclusive downtime, starvation, and blocking minutes.
- The application has not been validated on real industrial production data.

## Running Locally

### Prerequisites

- Python 3.10+ recommended
- `pip`

### Setup & Launch

1. Clone the repository:

   ```bash
   git clone https://github.com/Parth19102006/BottleNeck-Detector-.git
   cd BottleNeck-Detector-
   ```

2. (Optional) Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # macOS / Linux
   source .venv/bin/activate
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Run the Streamlit application:

   ```bash
   streamlit run app.py
   ```

5. Run the test suite:

   ```bash
   pytest -q
   ```

---

## Validation Scope & Limitations

- **Testing vs. Real-Factory Validation:** All automated tests (`pytest`) and demonstrations use synthetically generated scenarios and factory-style test fixtures. The application has **not** been validated using live production data from a real manufacturing facility.
- **Missing Optional Measurements:** When optional columns (`defects`, `std_cycle_sec`, `actual_cycle_sec`, `starved_min`, `blocked_min`, `queue_end`) are absent, dependent metrics (`effective_capacity`, `utilization`, `quality_loss`, `total_operational_loss`, `queue_trend`, and quantified ROI) are marked **Unavailable** rather than silently approximated.
- **Granularity:** The current importer requires one row per production stage per shift; machine-level or hourly aggregation is not yet supported.
