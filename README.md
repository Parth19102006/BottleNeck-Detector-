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

**Phase 0 — Project Setup & Initial Deployment (Under Development)**

This repository currently contains the initial project structure, configuration, and landing page. Core analytical modules, datasets, bottleneck calculations, and simulation workflows are planned for subsequent phases and are not yet implemented.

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
