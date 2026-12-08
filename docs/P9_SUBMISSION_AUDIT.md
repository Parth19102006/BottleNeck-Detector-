# Phase 9 — Hackathon Submission Readiness Audit

**Project:** Bottleneck Doctor  
**Repository:** `https://github.com/Parth19102006/BottleNeck-Detector-`  
**Live URL:** `https://ekg6hxyzrgc8nwqhffk7ag.streamlit.app/`

---

## 1. Judging Criteria Assessment

| Criterion | Weight | Rating | Justification |
|---|---|---|---|
| **Code quality** | High | **Strong** | Clean modular separation (`src/*.py` business logic vs. `app.py` UI), type hints, docstrings, zero circular imports, zero `eval`/`pickle`/secrets. |
| **Problem statement alignment & impact** | High | **Strong** | Directly solves manufacturing bottleneck diagnosis end-to-end (`Data → Validation → Capacity → Detection → Root Cause → Fixes → Simulation → ROI`) without exaggerated AI/guarantee claims. |
| **Security** | Medium | **Strong** | Added `MAX_UPLOAD_BYTES = 10 MB` and `MAX_COLUMNS = 60` guards alongside `MAX_ROWS = 100,000`; `unsafe_allow_html=True` is restricted to static UI constants; no user files are persisted. |
| **Efficiency** | Medium | **Strong** | Full pipeline benchmarked at `306.0 ms` (168 rows), `386.9 ms` (5,040 rows), and `554.0 ms` (16,800 rows); single shared dataset pipeline per rerun avoids cross-tab recomputation. |
| **Accessibility** | Low | **Strong** | Plain-language expanders, consistent `INR`/`USD` and `u/hr` units, explicit `Unavailable` labels, and `Confirmed`/`Likely`/`Insufficient Evidence` tiers. |
| **Testing** | Low | **Strong** | `223` automated tests passing across unit, schema, importer, quality, benchmark, advanced scenarios, intervention/economics, and 6-dataset end-to-end workflows. |

---

## 2. Security & Reliability Fixes Applied in P9
- **Upload Size & Column-Count Guards:** Enforced `MAX_UPLOAD_BYTES = 10 MB` in `app.py` and `MAX_COLUMNS = 60` in `src/importer.py` and `app.py` to prevent memory or widget-count exhaustion from malformed CSVs.
- **README Positioning & Architecture:** Updated `README.md` to present-tense capabilities, added the live URL, system architecture diagram, and future scope, and positioned the project as *"An explainable, data-driven manufacturing bottleneck diagnosis and decision-support platform."*

---

## 3. Live Deployment Verification Note
- Local `streamlit run app.py` HTTP smoke tests (`/_stcore/health` -> `200 ok`, `/` -> `200`) and `requirements.txt` / `.streamlit/config.toml` checks passed.
- The live Streamlit Community Cloud URL (`https://ekg6hxyzrgc8nwqhffk7ag.streamlit.app/`) was **not** directly probed from this environment; after pushing to `main`, Streamlit Community Cloud automatically redeploys from `main`.
