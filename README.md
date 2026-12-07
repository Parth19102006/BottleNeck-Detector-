# Bottleneck Doctor

**Intelligent Production Bottleneck Detection & Optimization**

Bottleneck Doctor is a web application designed for production managers and manufacturing engineers to analyze production lines, resolve throughput constraints, and evaluate operational improvements before deploying them on the shop floor.

---

## Problem Statement

In multi-stage manufacturing lines, total output is limited by the most constrained workstation (the bottleneck). Production teams often struggle to:

- Distinguish the true system bottleneck from localized symptoms such as upstream starvation or downstream blocking.
- Identify the root causes behind lost capacity (downtime, slow cycle times, changeovers, or quality rework).
- Quantify the financial and operational impact of an intervention before committing budget or floor time.
- Anticipate where the next bottleneck will shift once the current constraint is relieved.

## Proposed Solution

Bottleneck Doctor will provide an interactive, data-driven dashboard that:

1. **Identifies bottlenecks** across manufacturing production-line stages.
2. **Diagnoses root causes** of production inefficiencies.
3. **Recommends targeted solutions** to recover lost capacity.
4. **Simulates interventions** and estimates their financial impact.
5. **Predicts the next bottleneck** that will emerge after an intervention.

## Technology Stack

- **Language:** Python
- **Web Framework:** Streamlit
- **Data Processing:** Pandas, NumPy
- **Visualization:** Plotly
- **Testing:** pytest

## Current Development Status

**Phase 2 — Capacity Calculation Engine (Under Development)**

Phase 2 adds `src/capacity.py`, a reusable capacity calculation engine, unit tests (`tests/test_capacity.py`), and a **Capacity** tab in `app.py`. Bottleneck identification, root-cause diagnosis, recommendations, and what-if simulations are planned for subsequent phases.

> **Disclaimer:** All demonstration production datasets are synthetically generated. They are designed to simulate realistic manufacturing scenarios and are not actual factory production records.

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

The application consumes a single CSV table with **one row per production stage per shift** (`Cutting -> Welding -> Painting -> Assembly` by default).

| Column | Type | Description |
|---|---|---|
| `shift_date` | Date (`YYYY-MM-DD`) | Production date |
| `shift_id` | String | Shift identifier (e.g., `S1`, `S2`, `S3`) |
| `stage` | String | Production stage name |
| `stage_order` | Integer | Contiguous position in the production line (`1` = first stage) |
| `machines` | Integer | Number of operating machines assigned to the stage (`>= 1`) |
| `rated_rate` | Float | Rated production speed in units/hour per machine (`> 0`) |
| `scheduled_min` | Float | Total planned production minutes (`> 0`, `<= 1440`) |
| `downtime_min` | Float | Breakdown and maintenance minutes (`>= 0`) |
| `starved_min` | Float | Idle minutes waiting for upstream input (`>= 0`) |
| `blocked_min` | Float | Idle minutes waiting because downstream buffer is full (`>= 0`) |
| `std_cycle_sec` | Float | Standard cycle time in seconds per unit (`> 0`) |
| `actual_cycle_sec` | Float | Actual observed cycle time in seconds per unit (`> 0`) |
| `units_processed` | Integer | Total units processed (good + defective, `>= 0`) |
| `defects` | Integer | Rejected units (`>= 0`, `<= units_processed`) |
| `queue_end` | Integer | Work-in-process (WIP) units waiting before the stage at shift end (`>= 0`) |

Key time-accounting constraint: `downtime_min + starved_min + blocked_min <= scheduled_min`.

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
