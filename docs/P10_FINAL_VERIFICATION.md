# Bottleneck Doctor — P10.4 Final Verification & Release Audit

**Date:** 2026-12-08  
**Baseline Reviewed:** `07aada7aa159eee319c40d80dd0d44793bd98caa` (`main`)  
**Verdict:** **Ready with Minor Limitations**

> **Important Scope Distinction:** All automated software tests, independent benchmark validations, and scenario checks in this repository verify **software correctness and synthetic/controlled mathematical benchmarks**. The application has **not** been validated against live production records from a real manufacturing facility, and browser-based assistive-technology audits (Lighthouse, axe-core, screen readers) have **not** been executed.

---

## 1. Verification Scope

This audit covers the complete Bottleneck Doctor codebase across:
1. Functional correctness & full regression testing (`src/*` and `app.py`)
2. Efficiency & safe Streamlit caching (P10.2)
3. Accessibility & semantic UI markup (P10.3)
4. Security & CSV upload boundary protections
5. End-to-end integration workflow & live/local deployment health
6. Documentation & repository consistency (`README.md`, `requirements.txt`, `.gitignore`, `.streamlit/config.toml`, `docs/*`)

---

## 2. Test & Compilation Results

- **Python Bytecode Compilation:**
  `python -m py_compile app.py src/schema.py src/capacity.py src/detection.py src/rootcause.py src/fixes.py src/simulator.py src/economics.py src/importer.py src/quality.py src/generator.py` → **Passed (exit code `0`)**.
- **Full Automated Test Suite:**
  `python -m pytest -q` → **`239 passed in 29.49s`** (`0` failed, `0` skipped).
  - Covers schema & unit normalization, partial-OEE graceful degradation (`Unavailable` vs `0`), capacity & A/P/Q reconciliation, bottleneck detection & near-tie/victim-stage rules, root-cause ranking, context-aware recommendations, what-if simulation & constraint shifts, demand-gated financial ROI (`INR`/`USD`), P8 benchmark & advanced/intervention validation, P10.2 validation fast-path & cache isolation (`9` tests in `tests/test_p10_efficiency.py`), and P10.3 semantic UI/accessibility helpers (`6` tests in `tests/test_p10_accessibility.py`).

---

## 3. Efficiency & Caching Verification (P10.2)

### Architecture & Isolation Checks
- Public functions (`calculate_capacity`, `detect_bottleneck`, `analyze_root_cause`, `recommend_fixes`, `simulate_fix`) default to `validated=False`, preserving full `validate(df)` enforcement for direct callers.
- Internal `validated=True` fast paths are only used after `validate(df)` or `_import_uploaded_cached` / `_load_scenario_cached` has produced a canonical DataFrame; `detect_bottleneck` validates `capacity_result` before accessing `capacity_result.profile`.
- Cache keys in `app.py` are content-sensitive:
  - `_load_scenario_cached(scenario_key)`
  - `_import_uploaded_cached(raw_bytes, filename, mapping_items, date_format, downtime_unit, scheduled_unit, cycle_time_unit)`
  - `_run_baseline_pipeline_cached(dataset_id, _df_input, demand_per_hr)` (where `dataset_id` is `"scenario:<key>"` or `"upload:<sha256_12>"`)
  - `_run_simulation_cached(dataset_id, _df_input, _cap_result, _det_result, recommendation, assumption, demand_per_hr)`
- `estimate_financial_impact()` remains uncached so margin, cost, and currency edits update immediately without invalidating upstream caches.
- Cached DataFrames are never mutated in place.

### Reproducible Benchmark Results (Without `tracemalloc` Overhead)
Measured with `time.perf_counter()` on the scaled `"breakdown"` dataset (`168`, `5,040`, `16,800`, `50,400` rows) using identical timing boundaries:

| Dataset Size | Cold CSV Import + Validate | Uncached Baseline (`validated=False`, `cap+det+rc+fx`) | Uncached Baseline (`validated=True`, `cap+det+rc+fx`) | Cold Streamlit Cache (`_run_baseline_pipeline_cached`) | Warm Streamlit Cache (`_run_baseline_pipeline_cached`) | `simulate_fix` (`validated=True`) |
|---|---:|---:|---:|---:|---:|---:|
| `168` rows | `50.0ms` | `97.1ms` | `18.9ms` | `21.0ms` | `0.53ms` | `16.5ms` |
| `5,040` rows | `91.4ms` | `137.2ms` | `28.5ms` | `31.2ms` | `0.45ms` | `29.4ms` |
| `16,800` rows | `228.7ms` | `292.6ms` | `60.0ms` | `64.3ms` | `0.57ms` | `66.5ms` |
| `50,400` rows | `664.6ms` | `602.9ms` | `155.8ms` | `143.1ms` | `0.45ms` | `159.8ms` |

---

## 4. Accessibility Findings (P10.3)

- **Verified in code & unit tests:**
  - Strict heading hierarchy: `<h1>` hero title, `<h2>` for all 8 major sections, `<h3>` for feature cards (zero `<div class="section-heading">` remaining).
  - Visible `:focus-visible` indicator (`2px solid #1D4ED8`) across buttons, links, inputs, tabs, and selects.
  - Improved readability and contrast (`.feature-tag` at `0.8rem`, `.footer-note` at `0.9rem` in `#475569`, `.flow-arrow` in `#475569`).
  - Accessible text summaries and expandable `st.dataframe` tables for Root Cause loss/demand charts and What-If Simulation charts, explicitly distinguishing `Unavailable` from `0`.
  - Neutral `delta_color="off"` on `"Capacity Constraint"` and `"Diagnosed Bottleneck"` shift metrics.
  - `aria-hidden="true"` on decorative `.status-dot` and `.flow-arrow` spans.
- **Limitation:** Automated browser accessibility tools (Lighthouse, axe-core) and screen-reader testing (NVDA/JAWS/VoiceOver) were **not** performed in this CLI environment; full WCAG compliance is not claimed without live browser/assistive-technology testing.

---

## 5. Security & Upload Boundary Findings

- **Upload Size Enforcement:** `app.py` checks `uploaded_file.size > MAX_UPLOAD_BYTES` (`10 MB`) before calling `uploaded_file.getvalue()`, and `.streamlit/config.toml` enforces `maxUploadSize = 10`.
- **Row & Column Limits:** `MAX_ROWS = 100_000` (`src/schema.py`) and `MAX_COLUMNS = 60` (`src/importer.py`) are enforced during CSV preview and import.
- **Safe Parsing & Execution:** No `pickle`, `eval()`, or `exec()` calls exist in `app.py` or `src/*.py`. Invalid encodings, malformed CSVs, and duplicate/ambiguous column mappings fail safely with user-facing messages.
- **HTML Safety:** All `unsafe_allow_html=True` blocks in `app.py` render static HTML/CSS only; no user-provided values or CSV strings are interpolated into `unsafe_allow_html=True` calls.
- **Secrets & Persistence:** `.gitignore` excludes `.env` and `.streamlit/secrets.toml`; no credentials are committed, and uploaded CSVs remain in session memory only.

---

## 6. Integration & Deployment Verification

- **Integration Workflow:** All 3 synthetic scenarios (`breakdown`, `slow_tooling`, `under_capacity`), custom CSV upload/mapping, partial-signal handling, dataset switching, demand updates, and financial parameter updates are verified via `tests/test_integration_workflow.py`, `tests/test_p10_efficiency.py`, and `tests/test_p10_accessibility.py`.
- **Deployment Health:**
  - Live Streamlit Cloud URL (`https://ekg6hxyzrgc8nwqhffk7ag.streamlit.app/`) responded with **`HTTP 200` (`9782` bytes)**.
  - Local headless Streamlit smoke test (`streamlit run app.py`) also responded with **`HTTP 200`**.
  - Note: HTTP 200 confirms the app endpoint is reachable and serving; interactive end-to-end clicking inside the hosted Streamlit Cloud UI was not automated.

---

## 7. Remaining Limitations

1. **No Live Factory Validation:** Validated on synthetic scenarios and mathematical benchmarks only; not yet tested against live factory ERP/MES exports.
2. **No Browser-Based Accessibility Audit:** Lighthouse, axe-core, and screen-reader verification were not executed.
3. **CSV Granularity:** Requires one row per stage per shift; machine-level or sub-shift hourly aggregation is out of scope.
4. **Cold Large-CSV Import Time:** Parsing and validating a `50,400`-row CSV on a cold cache takes ~`665ms` (subsequent reruns hit cache).
