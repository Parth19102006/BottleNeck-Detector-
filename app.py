"""Bottleneck Doctor - Integrated Streamlit Application (Phases 0-6 + P7.2 Import)."""

import hashlib
import io
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.capacity import LineCapacityResult, calculate_capacity
from src.detection import BottleneckResult, detect_bottleneck
from src.economics import SUPPORTED_CURRENCIES, FinancialInputs, estimate_financial_impact
from src.fixes import Recommendation, RecommendationResult, recommend_fixes
from src.generator import SCENARIOS
from src.importer import (
    MAX_COLUMNS,
    MAX_UPLOAD_BYTES,
    SUPPORTED_CYCLE_UNITS,
    SUPPORTED_DATE_FORMATS,
    SUPPORTED_TIME_UNITS,
    VALID_MAPPING_TARGETS,
    ImportOptions,
    ImportResult,
    import_production_data,
    suggest_column_mapping,
)
from src.quality import DataQualityReport, assess_data_quality
from src.rootcause import RootCauseResult, StageRootCause, analyze_root_cause
from src.schema import MAX_ROWS, ValidationResult, validate
from src.simulator import (
    SimulationAssumption,
    SimulationResult,
    get_default_assumption,
    simulate_fix,
)

DATA_DIR = Path(__file__).resolve().parent / "data"
SCENARIO_FILES = {
    "breakdown": DATA_DIR / "sample_breakdown.csv",
    "slow_tooling": DATA_DIR / "sample_slow_tooling.csv",
    "under_capacity": DATA_DIR / "sample_under_capacity.csv",
}

st.set_page_config(
    page_title="Bottleneck Doctor",
    page_icon="🏭",
    layout="wide",
    initial_sidebar_state="collapsed",
)

CUSTOM_CSS = """
<style>
    .block-container {
        max-width: 1120px;
        padding-top: 2.25rem;
        padding-bottom: 3rem;
    }
    .status-badge {
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
        padding: 0.3rem 0.75rem;
        border-radius: 999px;
        background-color: #FEF3C7;
        color: #92400E;
        border: 1px solid #FDE68A;
        font-size: 0.82rem;
        font-weight: 600;
        letter-spacing: 0.01em;
        margin-bottom: 0.9rem;
    }
    .status-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background-color: #D97706;
        display: inline-block;
    }
    .hero-title {
        font-size: 2.35rem;
        font-weight: 700;
        color: #0F172A;
        margin: 0 0 0.35rem 0;
        line-height: 1.15;
        letter-spacing: -0.02em;
    }
    .hero-subtitle {
        font-size: 1.12rem;
        font-weight: 500;
        color: #1D4ED8;
        margin: 0 0 1rem 0;
    }
    .hero-intro {
        font-size: 1rem;
        line-height: 1.65;
        color: #334155;
        max-width: 780px;
        margin-bottom: 0;
    }
    .section-heading {
        font-size: 1.25rem;
        font-weight: 650;
        color: #0F172A;
        margin-top: 0.25rem;
        margin-bottom: 0.75rem;
    }
    .feature-card {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 3px solid #1D4ED8;
        border-radius: 10px;
        padding: 1.25rem 1.15rem;
        height: 100%;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .feature-tag {
        font-size: 0.8rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #475569;
        margin-bottom: 0.45rem;
    }
    .feature-title {
        font-size: 1.05rem;
        font-weight: 650;
        color: #0F172A;
        margin-top: 0;
        margin-bottom: 0.5rem;
    }
    .feature-desc {
        font-size: 0.92rem;
        line-height: 1.55;
        color: #475569;
        margin: 0;
    }
    .concept-box {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 1.35rem 1.4rem;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .concept-box p {
        font-size: 0.95rem;
        line-height: 1.65;
        color: #334155;
        margin-bottom: 0.75rem;
    }
    .concept-box p:last-child {
        margin-bottom: 0;
    }
    .flow-strip {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 0.5rem;
        margin-top: 0.9rem;
        padding-top: 0.9rem;
        border-top: 1px solid #E2E8F0;
    }
    .flow-node {
        background-color: #F1F5F9;
        border: 1px solid #CBD5E1;
        color: #1E293B;
        border-radius: 6px;
        padding: 0.35rem 0.7rem;
        font-size: 0.84rem;
        font-weight: 600;
    }
    .flow-arrow {
        color: #475569;
        font-weight: 600;
        font-size: 0.95rem;
    }
    .footer-note {
        font-size: 0.9rem;
        color: #475569;
        margin-top: 0.5rem;
    }
    button:focus-visible,
    a:focus-visible,
    input:focus-visible,
    select:focus-visible,
    textarea:focus-visible,
    [tabindex]:focus-visible,
    [role="tab"]:focus-visible,
    [role="button"]:focus-visible,
    [data-baseweb="select"] *:focus-visible {
        outline: 2px solid #1D4ED8 !important;
        outline-offset: 2px !important;
        box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.2) !important;
    }
    @media (max-width: 768px) {
        .block-container {
            padding-top: 1.25rem;
            padding-bottom: 2rem;
            padding-left: 1rem;
            padding-right: 1rem;
        }
        .hero-title {
            font-size: 1.75rem;
        }
        .hero-subtitle {
            font-size: 1rem;
        }
        .hero-intro {
            font-size: 0.95rem;
        }
        .feature-card {
            height: auto;
            margin-bottom: 0.75rem;
        }
        .concept-box {
            padding: 1rem;
        }
        .flow-strip {
            gap: 0.35rem;
        }
        .flow-node {
            font-size: 0.8rem;
            padding: 0.3rem 0.55rem;
            max-width: 100%;
            word-break: break-word;
        }
        .section-heading {
            font-size: 1.15rem;
            word-break: break-word;
        }
    }
</style>
"""

FEATURES = [
    {
        "tag": "Step 02 · Detection",
        "title": "Bottleneck Detection",
        "description": (
            "Pinpoint the exact workstation or process stage constraining overall "
            "line throughput using effective capacity, utilization, and queue trends."
        ),
    },
    {
        "tag": "Step 03 · Diagnosis",
        "title": "Root Cause Analysis",
        "description": (
            "Diagnose why a constraint is occurring—distinguishing between "
            "downtime, slow processing, quality loss, and structural under-capacity."
        ),
    },
    {
        "tag": "Step 04 · Actions",
        "title": "Smart Recommendations",
        "description": (
            "Surface targeted operational and engineering interventions ranked "
            "by diagnostic relevance and supporting operational signals."
        ),
    },
    {
        "tag": "Step 05 · Simulation",
        "title": "What-if Simulation",
        "description": (
            "Model proposed changes before floor execution, estimate demand-aware "
            "financial impact, and anticipate constraint shifts."
        ),
    },
]


def render_hero() -> None:
    """Render the application header, status indicator, and intro."""
    st.markdown(
        """
        <div class="status-badge">
            <span class="status-dot" aria-hidden="true"></span>
            <span>Manufacturing Intelligence · Hackathon Prototype</span>
        </div>
        <h1 class="hero-title">Bottleneck Doctor</h1>
        <p class="hero-subtitle">Intelligent Production Bottleneck Detection &amp; Optimization</p>
        <p class="hero-intro">
            Bottleneck Doctor is a decision-support workspace built for production managers
            and manufacturing engineers. It turns shift-level operational data into
            clear constraint diagnostics, ranked improvement options, and pre-deployment
            what-if and financial impact estimates.
        </p>
        """,
        unsafe_allow_html=True,
    )


def render_planned_capabilities() -> None:
    """Render the overview of application capabilities and primary workflow."""
    st.markdown(
        '<h2 class="section-heading">How Bottleneck Doctor Works</h2>',
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="flow-strip" style="border-top: none; margin-top: 0; padding-top: 0; margin-bottom: 1rem;" aria-label="Primary analysis workflow">
            <span class="flow-node">1. Import or Select Data</span>
            <span class="flow-arrow" aria-hidden="true">&rarr;</span>
            <span class="flow-node">2. Identify Bottleneck</span>
            <span class="flow-arrow" aria-hidden="true">&rarr;</span>
            <span class="flow-node">3. Understand Root Cause</span>
            <span class="flow-arrow" aria-hidden="true">&rarr;</span>
            <span class="flow-node">4. Review Recommendations</span>
            <span class="flow-arrow" aria-hidden="true">&rarr;</span>
            <span class="flow-node">5. Simulate Impact</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cols = st.columns(4, gap="medium")
    for col, feature in zip(cols, FEATURES):
        with col:
            st.markdown(
                f"""
                <div class="feature-card">
                    <div class="feature-tag">{feature["tag"]}</div>
                    <h3 class="feature-title">{feature["title"]}</h3>
                    <p class="feature-desc">{feature["description"]}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_production_line_concept() -> None:
    """Render a concise explanation of how production-line constraints work."""
    st.markdown(
        '<h2 class="section-heading">Understanding the Production-Line Concept</h2>',
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="concept-box">
            <p>
                A production line is a sequence of interdependent stages where total
                throughput is governed by the single most constrained stage (the
                <strong>bottleneck</strong>). Improving an unconstrained stage rarely raises
                finished output, whereas relieving the active bottleneck increases line
                capacity—and may shift the constraint to another stage.
            </p>
            <div class="flow-strip" aria-label="Conceptual production line flow">
                <span class="flow-node">1. Receiving &amp; Prep</span>
                <span class="flow-arrow" aria-hidden="true">&rarr;</span>
                <span class="flow-node">2. Processing</span>
                <span class="flow-arrow" aria-hidden="true">&rarr;</span>
                <span class="flow-node">3. Assembly</span>
                <span class="flow-arrow" aria-hidden="true">&rarr;</span>
                <span class="flow-node">4. Quality Check</span>
                <span class="flow-arrow" aria-hidden="true">&rarr;</span>
                <span class="flow-node">5. Packaging</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _build_uploaded_dataset_id(filename: str, df: pd.DataFrame) -> str:
    """Build a deterministic content-based dataset ID for an uploaded DataFrame."""
    h = hashlib.sha256()
    h.update("|".join(df.columns).encode("utf-8"))
    h.update(pd.util.hash_pandas_object(df, index=True).to_numpy().tobytes())
    digest = h.hexdigest()[:12]
    return f"upload_{filename}_{digest}"


def read_uploaded_csv_bytes(uploaded_file) -> tuple[bytes | None, ImportResult | None]:
    """Check uploaded file size before copying bytes into memory."""
    file_size = getattr(uploaded_file, "size", None)
    if file_size is not None and file_size > MAX_UPLOAD_BYTES:
        return None, ImportResult(
            ok=False,
            errors=[
                f"File size ({file_size / (1024 * 1024):.1f} MB) exceeds "
                f"the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit."
            ],
        )
    raw_bytes = uploaded_file.getvalue()
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        return None, ImportResult(
            ok=False,
            errors=[
                f"File size ({len(raw_bytes) / (1024 * 1024):.1f} MB) exceeds "
                f"the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit."
            ],
        )
    return raw_bytes, None


@st.cache_data(show_spinner=False)
def _load_scenario_cached(scenario_key: str) -> tuple[pd.DataFrame, ValidationResult] | None:
    """Load and validate a preloaded synthetic scenario once per scenario key."""
    csv_path = SCENARIO_FILES[scenario_key]
    if not csv_path.exists():
        return None
    df = pd.read_csv(csv_path)
    val_res = validate(df)
    if val_res.ok and val_res.data is not None:
        return val_res.data, val_res
    return df, val_res


@st.cache_data(show_spinner=False)
def _import_uploaded_cached(
    raw_bytes: bytes,
    filename: str,
    mapping_items: tuple[tuple[str, str], ...],
    date_format: str,
    downtime_unit: str,
    scheduled_unit: str,
    cycle_time_unit: str,
) -> tuple[ImportResult, str]:
    """Parse, map, normalize, and validate uploaded CSV bytes once per unique inputs."""
    try:
        raw_df = pd.read_csv(
            io.BytesIO(raw_bytes),
            dtype=str,
            skipinitialspace=True,
            encoding="utf-8-sig",
            nrows=MAX_ROWS + 1,
        )
    except pd.errors.EmptyDataError:
        return ImportResult(ok=False, errors=["The file is empty."]), f"invalid_{filename}"
    except UnicodeDecodeError:
        return (
            ImportResult(
                ok=False,
                errors=["The file is not valid UTF-8 text. Save it as 'CSV UTF-8'."],
            ),
            f"invalid_{filename}",
        )
    except (pd.errors.ParserError, ValueError, OSError) as exc:
        return (
            ImportResult(ok=False, errors=[f"Could not read the file as CSV: {exc}"]),
            f"invalid_{filename}",
        )

    if len(raw_df.columns) > MAX_COLUMNS:
        return (
            ImportResult(
                ok=False,
                errors=[
                    f"Too many columns ({len(raw_df.columns)}). "
                    f"Maximum supported is {MAX_COLUMNS} columns."
                ],
            ),
            f"invalid_{filename}",
        )

    options = ImportOptions(
        date_format=date_format,
        downtime_unit=downtime_unit,
        scheduled_unit=scheduled_unit,
        cycle_time_unit=cycle_time_unit,
    )
    return import_uploaded_dataframe(
        raw_df,
        filename,
        column_mapping=dict(mapping_items),
        options=options,
    )


@st.cache_data(show_spinner=False)
def _run_baseline_pipeline_cached(
    dataset_id: str,
    _df_input: pd.DataFrame,
    demand_per_hr: float | None,
) -> tuple[LineCapacityResult, BottleneckResult, RootCauseResult, RecommendationResult]:
    """Run capacity, detection, root-cause, and fix ranking once per (dataset_id, demand)."""
    _ = dataset_id
    cap_res = calculate_capacity(_df_input, validated=True)
    det_res = detect_bottleneck(_df_input, cap_res, validated=True)
    rc_res = analyze_root_cause(
        _df_input, cap_res, det_res, demand_per_hr=demand_per_hr, validated=True
    )
    fix_res = recommend_fixes(_df_input, cap_res, det_res, rc_res, validated=True)
    return cap_res, det_res, rc_res, fix_res


@st.cache_data(show_spinner=False)
def _run_simulation_cached(
    dataset_id: str,
    _df_input: pd.DataFrame,
    _cap_result: LineCapacityResult,
    _det_result: BottleneckResult,
    recommendation: Recommendation,
    assumption: SimulationAssumption,
    demand_per_hr: float | None,
) -> SimulationResult:
    """Run what-if simulation once per (dataset_id, recommendation, assumption, demand)."""
    _ = dataset_id
    return simulate_fix(
        _df_input,
        _cap_result,
        _det_result,
        recommendation,
        assumption=assumption,
        demand_per_hr=demand_per_hr,
        validated=True,
    )


def import_uploaded_dataframe(
    raw_df: pd.DataFrame,
    filename: str,
    column_mapping: dict[str, str] | None = None,
    options: ImportOptions | None = None,
) -> tuple[ImportResult, str]:
    """Run the P7.2 importer on an uploaded DataFrame and build a content-based dataset ID."""
    import_res = import_production_data(
        raw_df,
        column_mapping=column_mapping,
        options=options,
    )
    if import_res.ok and import_res.data is not None:
        return import_res, _build_uploaded_dataset_id(filename, import_res.data)
    return import_res, f"invalid_{filename}"


def render_dataset_controls() -> tuple[
    pd.DataFrame | None,
    float | None,
    str,
    str | None,
    ImportResult | None,
    ValidationResult | None,
]:
    """Single shared dataset and demand selector so all tabs stay synchronized."""
    df_input: pd.DataFrame | None = None
    demand_per_hr: float | None = None
    scenario_key: str | None = None
    import_res: ImportResult | None = None
    scenario_val_res: ValidationResult | None = None
    dataset_id = "none"

    with st.container(border=True):
        st.caption("Active Production Dataset & Target Demand (synchronized across all tabs)")
        col_src, col_pick, col_dem = st.columns([1.2, 2.0, 1.5], gap="medium")
        with col_src:
            source_mode = st.radio(
                "Choose Data Source",
                options=["Preloaded Scenario", "Uploaded CSV"],
                horizontal=True,
                key="global_source_mode",
                help="Explore a built-in demonstration scenario or upload your own factory CSV.",
            )

        if source_mode == "Preloaded Scenario":
            with col_pick:
                scenario_key = st.selectbox(
                    "Select Demonstration Scenario",
                    options=list(SCENARIO_FILES.keys()),
                    format_func=lambda k: SCENARIOS[k].title,
                    key="global_scenario_select",
                    help="Synthetic scenarios with preconfigured line demand.",
                )
            with col_dem:
                demand_per_hr = SCENARIOS[scenario_key].demand_per_hr
                st.metric("Target Demand (Scenario)", f"{demand_per_hr:.1f} units/hr")

            loaded = _load_scenario_cached(scenario_key)
            if loaded is not None:
                df_input, scenario_val_res = loaded
                dataset_id = f"scenario_{scenario_key}"
        else:
            with col_pick:
                uploaded_file = st.file_uploader(
                    "Upload Your Own Factory CSV",
                    type=["csv"],
                    key="global_csv_uploader",
                    help="Upload shift-level production records (max 10 MB). Configure mapping below if needed.",
                )
            with col_dem:
                provide_demand = st.checkbox(
                    "Provide target demand (units/hr)",
                    value=False,
                    key="global_has_demand",
                )
                if provide_demand:
                    demand_per_hr = st.number_input(
                        "Target demand (units/hr)",
                        min_value=1.0,
                        value=80.0,
                        step=5.0,
                        key="global_demand_input",
                    )
            if uploaded_file is not None:
                raw_bytes, size_err = read_uploaded_csv_bytes(uploaded_file)
                raw_df: pd.DataFrame | None = None
                file_hash = ""
                if size_err is not None:
                    import_res = size_err
                elif raw_bytes is not None:
                    file_hash = hashlib.sha256(raw_bytes).hexdigest()[:12]
                    try:
                        raw_df = pd.read_csv(
                            io.BytesIO(raw_bytes),
                            dtype=str,
                            skipinitialspace=True,
                            encoding="utf-8-sig",
                            nrows=MAX_ROWS + 1,
                        )
                    except pd.errors.EmptyDataError:
                        import_res = ImportResult(ok=False, errors=["The file is empty."])
                    except UnicodeDecodeError:
                        import_res = ImportResult(
                            ok=False,
                            errors=["The file is not valid UTF-8 text. Save it as 'CSV UTF-8'."],
                        )
                    except (pd.errors.ParserError, ValueError, OSError) as exc:
                        import_res = ImportResult(
                            ok=False,
                            errors=[f"Could not read the file as CSV: {exc}"],
                        )

                if raw_df is not None and len(raw_df.columns) > MAX_COLUMNS:
                    import_res = ImportResult(
                        ok=False,
                        errors=[
                            f"Too many columns ({len(raw_df.columns)}). "
                            f"Maximum supported is {MAX_COLUMNS} columns."
                        ],
                    )
                    raw_df = None

                if raw_df is not None:
                    suggestion = suggest_column_mapping(raw_df.columns)
                    has_ambiguity = bool(suggestion.ambiguous_targets)
                    with st.expander(
                        "Column Mapping, Date Format & Unit Options",
                        expanded=has_ambiguity,
                    ):
                        if has_ambiguity:
                            for tgt, srcs in suggestion.ambiguous_targets.items():
                                st.warning(
                                    f"Ambiguous columns for '{tgt}': {srcs}. "
                                    "Select which source column to map below."
                                )

                        c_dt, c_dw, c_sc, c_cy = st.columns(4, gap="small")
                        with c_dt:
                            date_fmt = st.selectbox(
                                "Date Format",
                                options=list(SUPPORTED_DATE_FORMATS),
                                index=0,
                                key=f"imp_date_{file_hash}",
                            )
                        with c_dw:
                            down_unit = st.selectbox(
                                "Downtime Unit",
                                options=list(SUPPORTED_TIME_UNITS),
                                index=0,
                                key=f"imp_down_{file_hash}",
                            )
                        with c_sc:
                            sched_unit = st.selectbox(
                                "Scheduled Time Unit",
                                options=list(SUPPORTED_TIME_UNITS),
                                index=0,
                                key=f"imp_sched_{file_hash}",
                            )
                        with c_cy:
                            cyc_unit = st.selectbox(
                                "Cycle Time Unit",
                                options=list(SUPPORTED_CYCLE_UNITS),
                                index=0,
                                key=f"imp_cyc_{file_hash}",
                            )

                        target_options = ["(Ignore)"] + sorted(VALID_MAPPING_TARGETS)
                        explicit_mapping: dict[str, str] = {}
                        map_cols = st.columns(3, gap="small")
                        for idx, src_col in enumerate(raw_df.columns):
                            default_tgt = suggestion.suggested_mapping.get(str(src_col), "(Ignore)")
                            default_idx = (
                                target_options.index(default_tgt)
                                if default_tgt in target_options
                                else 0
                            )
                            with map_cols[idx % 3]:
                                chosen = st.selectbox(
                                    f"{src_col}",
                                    options=target_options,
                                    index=default_idx,
                                    key=f"imp_map_{file_hash}_{idx}",
                                )
                            if chosen != "(Ignore)":
                                explicit_mapping[str(src_col)] = chosen

                    import_res, dataset_id = _import_uploaded_cached(
                        raw_bytes,
                        uploaded_file.name,
                        tuple(sorted(explicit_mapping.items())),
                        date_fmt,
                        down_unit,
                        sched_unit,
                        cyc_unit,
                    )
                    if import_res.ok and import_res.data is not None:
                        df_input = import_res.data

    return df_input, demand_per_hr, dataset_id, scenario_key, import_res, scenario_val_res


def render_data_section(
    df_input: pd.DataFrame | None,
    scenario_key: str | None,
    import_res: ImportResult | None,
    scenario_val_res: ValidationResult | None = None,
) -> None:
    """Render the Data Explorer, template download, and import/validation status."""
    st.markdown(
        '<h2 class="section-heading">Production Data Explorer &amp; Validation</h2>',
        unsafe_allow_html=True,
    )
    st.caption(
        "All demonstration production datasets are synthetically generated. "
        "They are designed to simulate realistic manufacturing scenarios and are not actual factory production records."
    )

    col_info, col_dl = st.columns([2.5, 1], gap="medium")
    with col_dl:
        template_path = DATA_DIR / "template.csv"
        if template_path.exists():
            st.download_button(
                label="Download CSV Template",
                data=template_path.read_bytes(),
                file_name="template.csv",
                mime="text/csv",
                use_container_width=True,
            )

    with col_info:
        if scenario_key is not None:
            st.info(f"**Scenario:** {SCENARIOS[scenario_key].description}")
        elif import_res is not None:
            if import_res.ok:
                st.success(f"Import & validation passed! Loaded {len(import_res.data)} canonical rows.")
                if import_res.conversions_applied:
                    st.markdown("**Conversions applied:** " + "; ".join(import_res.conversions_applied))
                for warn in import_res.warnings:
                    st.warning(warn)
            else:
                st.error("Import / validation failed. Please fix the following issues:")
                for err in import_res.errors:
                    st.markdown(f"- {err}")
        else:
            st.info("Upload a production CSV file in the data bar above, or switch to a preloaded scenario.")

    if import_res is not None and import_res.applied_mapping:
        with st.expander("Applied Column Mapping", expanded=False):
            map_df = pd.DataFrame(
                [
                    {"Source Column": k, "Canonical Target": v}
                    for k, v in import_res.applied_mapping.items()
                ]
            )
            st.dataframe(map_df, use_container_width=True, hide_index=True)

    if df_input is not None:
        val_for_dq = (
            import_res.validation_result
            if (import_res is not None and import_res.validation_result is not None)
            else scenario_val_res
            if scenario_val_res is not None
            else validate(df_input)
        )
        if val_for_dq.ok:
            dq: DataQualityReport = assess_data_quality(val_for_dq)
            with st.container(border=True):
                q1, q2, q3, q4 = st.columns(4, gap="small")
                q1.metric("Data Quality Grade", dq.quality_grade)
                q2.metric("Schema Completeness", f"{dq.completeness_pct:.0f}%")
                q3.metric("Shifts / Stages", f"{dq.shift_count} / {dq.stage_count}")
                q4.metric(
                    "Missing Optional Signals",
                    ", ".join(dq.missing_signals) if dq.missing_signals else "None",
                )
                st.caption(dq.summary)
                for finding in dq.suspicious_findings:
                    st.warning(finding)

        st.write(f"Showing canonical preview ({len(df_input)} rows, {len(df_input.columns)} columns):")
        st.dataframe(df_input.head(20), use_container_width=True, hide_index=True)


def render_capacity_section(cap_result: LineCapacityResult) -> None:
    """Render Phase 2 stage-level capacity metrics and loss breakdown."""
    st.markdown(
        '<h2 class="section-heading">Stage-Level Capacity &amp; Loss Analysis</h2>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Computes rated capacity, Availability, Performance, Quality, "
        "Effective Capacity, Gross & Good Throughput, Utilization, and loss breakdown. "
        "Starvation and blocking are reported separately as capacity-equivalent lost minutes."
    )
    with st.expander("How to read these capacity metrics", expanded=False):
        st.markdown(
            "- **Rated Capacity:** Maximum theoretical output (`Machines × Rated Rate`) with zero stops or slowdowns.\n"
            "- **Available Capacity:** Rated capacity adjusted for machine downtime (`Rated × Availability`).\n"
            "- **Effective Capacity:** Net good-unit capacity after downtime, speed, and defect losses (marked `Unavailable` if cycle times or defects are missing).\n"
            "- **Good Throughput & Utilization:** Actual good units produced per scheduled hour, and how much of Effective Capacity is being used."
        )

    for warn in cap_result.warnings:
        st.warning(warn)

    cap_df = cap_result.to_dataframe()
    display_df = pd.DataFrame(
        {
            "Order": cap_df["stage_order"],
            "Stage": cap_df["stage"],
            "Machines": cap_df["machines"].round(2),
            "Rated Capacity (u/hr)": cap_df["rated_capacity"].round(2),
            "Availability (%)": (cap_df["availability"] * 100.0).round(1),
            "Performance (%)": [
                round(v * 100.0, 1) if pd.notna(v) else "Unavailable"
                for v in cap_df["performance"]
            ],
            "Quality (%)": [
                round(v * 100.0, 1) if pd.notna(v) else "Unavailable"
                for v in cap_df["quality"]
            ],
            "Effective Capacity (u/hr)": [
                round(v, 2) if pd.notna(v) else "Unavailable"
                for v in cap_df["effective_capacity"]
            ],
            "Available Capacity (u/hr)": cap_df["available_capacity"].round(2),
            "Gross Throughput (u/hr)": cap_df["gross_throughput"].round(2),
            "Good Throughput (u/hr)": [
                round(v, 2) if pd.notna(v) else "Unavailable"
                for v in cap_df["good_throughput"]
            ],
            "Utilization (%)": [
                round(v, 1) if pd.notna(v) else "Unavailable"
                for v in cap_df["utilization"]
            ],
            "Good Units": [
                int(v) if pd.notna(v) else "Unavailable"
                for v in cap_df["good_units"]
            ],
            "Starvation Loss (Equivalent Minutes)": [
                round(v, 1) if pd.notna(v) else "Unavailable"
                for v in cap_df["starvation_loss_equiv_min"]
            ],
            "Blocking Loss (Equivalent Minutes)": [
                round(v, 1) if pd.notna(v) else "Unavailable"
                for v in cap_df["blocking_loss_equiv_min"]
            ],
        }
    )
    st.dataframe(display_df, use_container_width=True, hide_index=True)

    col_c1, col_c2 = st.columns(2, gap="medium")
    with col_c1:
        cap_bars = [
            go.Bar(name="Rated Capacity", x=cap_df["stage"], y=cap_df["rated_capacity"]),
            go.Bar(name="Available Capacity", x=cap_df["stage"], y=cap_df["available_capacity"]),
            go.Bar(name="Gross Throughput", x=cap_df["stage"], y=cap_df["gross_throughput"]),
        ]
        if cap_df["effective_capacity"].notna().all():
            cap_bars.insert(
                2,
                go.Bar(name="Effective Capacity", x=cap_df["stage"], y=cap_df["effective_capacity"]),
            )
        if cap_df["good_throughput"].notna().all():
            cap_bars.append(
                go.Bar(name="Good Throughput", x=cap_df["stage"], y=cap_df["good_throughput"]),
            )
        fig_cap = go.Figure(data=cap_bars)
        fig_cap.update_layout(
            title="Capacity vs. Throughput (units/hr)",
            barmode="group",
            height=360,
            margin=dict(l=20, r=20, t=45, b=20),
        )
        st.plotly_chart(fig_cap, use_container_width=True)

    with col_c2:
        loss_bars = [
            go.Bar(name="Downtime Loss", x=cap_df["stage"], y=cap_df["downtime_loss"]),
        ]
        if cap_df["speed_loss"].notna().all():
            loss_bars.append(go.Bar(name="Speed Loss", x=cap_df["stage"], y=cap_df["speed_loss"]))
        if cap_df["quality_loss"].notna().all():
            loss_bars.append(go.Bar(name="Quality Loss", x=cap_df["stage"], y=cap_df["quality_loss"]))
        fig_loss = go.Figure(data=loss_bars)
        fig_loss.update_layout(
            title="Theoretical Production Loss Breakdown (units/hr)",
            barmode="stack",
            height=360,
            margin=dict(l=20, r=20, t=45, b=20),
        )
        st.plotly_chart(fig_loss, use_container_width=True)


def render_detection_section(det_result: BottleneckResult) -> None:
    """Render Phase 3 bottleneck detection results and operational evidence."""
    st.markdown(
        '<h2 class="section-heading">Bottleneck Detection &amp; Operational Evidence</h2>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Identifies the most likely constraint using explainable operational rules "
        "(effective capacity, utilization, WIP queue trend, upstream blocking, and "
        "downstream starvation) rather than a trained ML model."
    )

    for warn in det_result.warnings:
        st.warning(warn)

    m1, m2, m3, m4 = st.columns(4, gap="medium")
    m1.metric("Primary Bottleneck", det_result.primary_bottleneck or "Undetermined")
    m2.metric(
        det_result.capacity_basis,
        f"{det_result.effective_capacity:.2f} u/hr"
        if det_result.effective_capacity is not None
        else f"{det_result.get_stage(det_result.primary_bottleneck).available_capacity:.2f} u/hr"
        if det_result.primary_bottleneck and det_result.get_stage(det_result.primary_bottleneck)
        else "—",
    )
    m3.metric(
        "Utilization",
        f"{det_result.utilization:.1f}%" if det_result.utilization is not None else "Unavailable",
    )
    m4.metric(
        "Finding / Confidence",
        f"{det_result.finding_tier} · {det_result.confidence_score}/100 ({det_result.confidence_label})",
    )

    if det_result.finding_tier == "Confirmed":
        st.caption("Finding Tier: **Confirmed** — Strong capacity and operational evidence support this constraint.")
    elif det_result.finding_tier == "Likely":
        st.caption("Finding Tier: **Likely** — Capacity or supporting signals point here, but some evidence is partial or near-tied.")
    else:
        st.info(
            "Finding Tier: **Insufficient Evidence** — Operational evidence is limited or conflicting; treat the identified stage as tentative."
        )

    col_e1, col_e2 = st.columns(2, gap="medium")
    with col_e1:
        st.markdown("**Selection Reasons**")
        for reason in det_result.selection_reasons:
            st.markdown(f"- {reason}")
    with col_e2:
        st.markdown("**Secondary Constraints & Victim Stages**")
        if det_result.secondary_constraints:
            for sc in det_result.secondary_constraints:
                st.markdown(
                    f"- Secondary constraint: **{sc.stage}** "
                    f"({sc.effective_capacity:.2f} u/hr, +{sc.pct_above_primary:.1f}% vs. primary)"
                )
        else:
            st.markdown("- No secondary constraints within 10% of primary effective capacity.")

        if det_result.possible_victim_stages:
            for vs in det_result.possible_victim_stages:
                st.markdown(f"- Possible victim stage: **{vs.stage}** — {vs.victim_reason}")

    det_df = det_result.to_dataframe()
    display_df = pd.DataFrame(
        {
            "Order": det_df["stage_order"],
            "Stage": det_df["stage"],
            "Effective Cap (u/hr)": [
                round(v, 2) if pd.notna(v) else "Unavailable"
                for v in det_df["effective_capacity"]
            ],
            "Available Cap (u/hr)": det_df["available_capacity"].round(2),
            "Utilization (%)": [
                round(v, 1) if pd.notna(v) else "Unavailable"
                for v in det_df["utilization"]
            ],
            "Queue Trend": det_df["queue_trend_direction"],
            "Queue Slope (u/shift)": [
                round(v, 2) if pd.notna(v) else "Unavailable"
                for v in det_df["queue_trend_slope"]
            ],
            "Upstream Blocking": det_df["has_upstream_blocking"],
            "Downstream Starvation": det_df["has_downstream_starvation"],
            "Victim Flag": det_df["is_possible_victim"],
            "Score": det_df["score"],
        }
    )
    st.dataframe(display_df, use_container_width=True, hide_index=True)


def build_root_cause_loss_summary_rows(primary: StageRootCause) -> list[dict[str, str]]:
    """Build accessible table rows for root-cause loss and gap values."""
    rows: list[dict[str, str]] = [
        {"Loss Category": "Downtime Loss", "Rate": f"{primary.downtime_loss:.2f} u/hr"},
        {
            "Loss Category": "Speed Loss",
            "Rate": f"{primary.speed_loss:.2f} u/hr"
            if primary.speed_loss is not None
            else "Unavailable",
        },
        {
            "Loss Category": "Quality Loss",
            "Rate": f"{primary.quality_loss:.2f} u/hr"
            if primary.quality_loss is not None
            else "Unavailable",
        },
        {
            "Loss Category": "Total Operational Loss",
            "Rate": f"{primary.total_operational_loss:.2f} u/hr"
            if primary.total_operational_loss is not None
            else "Unavailable (missing speed or quality data)",
        },
    ]
    if primary.structural_gap_units_hr is not None and primary.structural_gap_units_hr > 0:
        rows.append(
            {
                "Loss Category": "Structural Demand Gap",
                "Rate": f"{primary.structural_gap_units_hr:.2f} u/hr",
            }
        )
    return rows


def format_root_cause_loss_summary(primary: StageRootCause) -> str:
    """Return a concise text summary of measurable and unavailable root-cause losses."""
    speed_txt = f"{primary.speed_loss:.2f} u/hr" if primary.speed_loss is not None else "Unavailable"
    qual_txt = f"{primary.quality_loss:.2f} u/hr" if primary.quality_loss is not None else "Unavailable"
    tot_txt = (
        f"{primary.total_operational_loss:.2f} u/hr"
        if primary.total_operational_loss is not None
        else "Unavailable"
    )
    parts = [
        f"Downtime Loss {primary.downtime_loss:.2f} u/hr",
        f"Speed Loss {speed_txt}",
        f"Quality Loss {qual_txt}",
        f"Total Operational Loss {tot_txt}",
    ]
    if primary.structural_gap_units_hr is not None and primary.structural_gap_units_hr > 0:
        parts.append(f"Structural Demand Gap {primary.structural_gap_units_hr:.2f} u/hr")
    return f"Loss summary for {primary.stage}: " + "; ".join(parts) + "."


def build_demand_comparison_summary_rows(rc_result: RootCauseResult) -> list[dict[str, str]]:
    """Build accessible table rows comparing stage capacities against target demand."""
    if not rc_result.demand_available or rc_result.demand_per_hr is None:
        return []
    demand_str = f"{rc_result.demand_per_hr:.2f} u/hr"
    rows: list[dict[str, str]] = []
    for stg in sorted(rc_result.stage_analyses, key=lambda s: s.stage_order):
        rows.append(
            {
                "Stage": stg.stage,
                "Rated Cap": f"{stg.rated_capacity:.2f} u/hr",
                "Available Cap": f"{stg.available_capacity:.2f} u/hr",
                "Effective Cap": f"{stg.effective_capacity:.2f} u/hr"
                if stg.effective_capacity is not None
                else "Unavailable",
                "Target Demand": demand_str,
            }
        )
    return rows


def render_root_cause_section(rc_result: RootCauseResult) -> None:
    """Render Phase 4 root-cause diagnosis for the detected bottleneck."""
    st.markdown(
        '<h2 class="section-heading">Root Cause Analysis</h2>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Investigates why the detected bottleneck is constrained using operational "
        "loss breakdowns, cycle-time and defect signals, and optional demand."
    )
    with st.expander("What each root cause means operationally", expanded=False):
        st.markdown(
            "- **Downtime:** Scheduled production time lost to breakdowns, repairs, or maintenance.\n"
            "- **Slow Processing:** Machines are running, but actual cycle times are slower than standard.\n"
            "- **Quality Loss:** Capacity consumed producing rejected/defective units instead of good output.\n"
            "- **Structural Under-Capacity:** Even at 100% health, installed machine capacity is below target demand."
        )

    for warn in rc_result.warnings:
        st.warning(warn)

    primary = rc_result.primary_analysis
    m1, m2, m3, m4 = st.columns(4, gap="medium")
    m1.metric("Detected Bottleneck", rc_result.primary_bottleneck)
    m2.metric("Dominant Root Cause", rc_result.dominant_cause)
    m3.metric("Evidence Strength", rc_result.evidence_strength)
    if rc_result.demand_available and primary.structural_gap_units_hr is not None:
        m4.metric(
            "Structural Demand Gap",
            f"{primary.structural_gap_units_hr:.2f} u/hr ({primary.structural_gap_pct:.1f}%)",
        )
    else:
        m4.metric("Structural Demand Gap", "Unavailable")

    col_ev, col_sec = st.columns(2, gap="medium")
    with col_ev:
        st.markdown("**Supporting Evidence**")
        for ev in rc_result.supporting_evidence:
            st.markdown(f"- {ev}")
        for note in primary.flow_evidence_notes:
            st.markdown(f"- {note}")
    with col_sec:
        st.markdown("**Secondary Contributing Causes**")
        if rc_result.secondary_causes:
            for cause in rc_result.secondary_causes:
                st.markdown(f"- {cause}")
        else:
            st.markdown("- No significant secondary causes.")

    col_c1, col_c2 = st.columns(2, gap="medium")
    with col_c1:
        loss_labels = ["Downtime Loss"]
        loss_values = [primary.downtime_loss]
        if primary.speed_loss is not None:
            loss_labels.append("Speed Loss")
            loss_values.append(primary.speed_loss)
        if primary.quality_loss is not None:
            loss_labels.append("Quality Loss")
            loss_values.append(primary.quality_loss)
        if primary.structural_gap_units_hr is not None and primary.structural_gap_units_hr > 0:
            loss_labels.append("Structural Gap")
            loss_values.append(primary.structural_gap_units_hr)

        chart_title_loss = (
            f"{primary.stage}: Capacity Loss & Demand Gap (units/hr)"
            if primary.total_operational_loss is not None
            else f"{primary.stage}: Measurable Capacity Losses (Total Unavailable)"
        )
        fig_loss = go.Figure(data=[go.Bar(x=loss_labels, y=loss_values)])
        fig_loss.update_layout(
            title=chart_title_loss,
            height=350,
            margin=dict(l=20, r=20, t=45, b=20),
        )
        st.plotly_chart(fig_loss, use_container_width=True)
        st.caption(format_root_cause_loss_summary(primary))
        with st.expander("Accessible table: Capacity loss breakdown", expanded=False):
            st.dataframe(
                pd.DataFrame(build_root_cause_loss_summary_rows(primary)),
                use_container_width=True,
                hide_index=True,
            )
        if primary.total_operational_loss is None:
            st.caption(
                "Total operational loss and percentage shares are unavailable because "
                "speed loss and/or quality loss cannot be measured from this dataset."
            )

    with col_c2:
        if rc_result.demand_available and rc_result.demand_per_hr is not None:
            rc_df = rc_result.to_dataframe()
            dem_bars = [
                go.Bar(name="Rated Capacity", x=rc_df["stage"], y=rc_df["rated_capacity"]),
                go.Bar(name="Available Capacity", x=rc_df["stage"], y=rc_df["available_capacity"]),
            ]
            if rc_df["effective_capacity"].notna().all():
                dem_bars.append(
                    go.Bar(name="Effective Capacity", x=rc_df["stage"], y=rc_df["effective_capacity"])
                )
            fig_dem = go.Figure(data=dem_bars)
            fig_dem.add_hline(
                y=rc_result.demand_per_hr,
                line_dash="dash",
                annotation_text=f"Demand ({rc_result.demand_per_hr:.1f} u/hr)",
            )
            fig_dem.update_layout(
                title="Demand vs. Rated & Effective Capacity (units/hr)",
                barmode="group",
                height=350,
                margin=dict(l=20, r=20, t=45, b=20),
            )
            st.plotly_chart(fig_dem, use_container_width=True)
            with st.expander("Accessible table: Demand vs. stage capacity", expanded=False):
                st.dataframe(
                    pd.DataFrame(build_demand_comparison_summary_rows(rc_result)),
                    use_container_width=True,
                    hide_index=True,
                )
        else:
            st.info(
                "Supply production demand (units/hr) in the data bar above to compare stage capacity against demand."
            )


def render_recommendations_section(fix_result: RecommendationResult) -> None:
    """Render Phase 5 context-aware solution recommendations."""
    st.markdown(
        '<h2 class="section-heading">Context-Aware Solution Recommendations</h2>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Ranks practical manufacturing interventions based on the detected bottleneck, "
        "diagnosed root causes, and observed operational evidence."
    )

    for warn in fix_result.warnings:
        st.warning(warn)

    m1, m2, m3 = st.columns(3, gap="medium")
    m1.metric("Detected Bottleneck", fix_result.primary_bottleneck)
    m2.metric("Dominant Root Cause", fix_result.dominant_cause)
    m3.metric(
        "Recommendations",
        f"{len(fix_result.recommendations)}"
        + (" (Tentative)" if fix_result.is_tentative else ""),
    )

    if not fix_result.recommendations:
        st.info("No actionable recommendations were generated for this dataset.")
        return

    for rec in fix_result.recommendations:
        status_tag = "Tentative" if rec.is_tentative else f"{rec.evidence_strength} evidence"
        with st.container(border=True):
            st.markdown(
                f"**#{rec.rank} · {rec.title}** &nbsp;|&nbsp; "
                f"`{rec.target_stage}` &nbsp;|&nbsp; `{rec.relevance_tier}` &nbsp;|&nbsp; *{status_tag}*"
            )
            st.markdown(f"- **Why suggested:** {rec.why_suggested}")
            st.markdown(f"- **Supporting signal:** {rec.supporting_signal}")
            st.markdown(f"- **Intended operational benefit:** {rec.intended_benefit}")
            st.caption(f"Ranking rationale: {rec.ranking_reason}")


def build_simulation_comparison_rows(sim_res: SimulationResult) -> tuple[str, list[dict[str, str]]]:
    """Build accessible stage comparison rows for original vs. simulated capacity."""
    sim_df = sim_res.to_dataframe()
    use_effective = bool(
        sim_df["original_effective_capacity"].notna().all()
        and sim_df["simulated_effective_capacity"].notna().all()
    )
    basis_label = (
        "Effective Capacity"
        if use_effective
        else "Available Capacity (Partial; Effective Capacity Unavailable)"
    )
    rows: list[dict[str, str]] = []
    for _, row in sim_df.iterrows():
        if use_effective:
            orig_val = float(row["original_effective_capacity"])
            sim_val = float(row["simulated_effective_capacity"])
        else:
            orig_val = float(row["original_available_capacity"])
            sim_val = float(row["simulated_available_capacity"])
        diff = sim_val - orig_val
        rows.append(
            {
                "Stage": str(row["stage"]),
                f"Original {basis_label.split(' (')[0]}": f"{orig_val:.2f} u/hr",
                f"Simulated {basis_label.split(' (')[0]}": f"{sim_val:.2f} u/hr",
                "Change": f"{diff:+.2f} u/hr",
            }
        )
    return basis_label, rows


def format_simulation_summary(sim_res: SimulationResult) -> str:
    """Return a concise text summary of baseline vs. simulated capacity and throughput."""
    if sim_res.simulated_line_capacity is not None and sim_res.original_line_capacity is not None:
        cap_part = (
            f"Line effective capacity changes from {sim_res.original_line_capacity:.2f} u/hr "
            f"to {sim_res.simulated_line_capacity:.2f} u/hr "
            f"({sim_res.capacity_gain_units_hr:+.2f} u/hr)"
        )
    else:
        avail_delta = sim_res.simulated_available_capacity - sim_res.original_available_capacity
        cap_part = (
            f"Line available capacity (partial) changes from "
            f"{sim_res.original_available_capacity:.2f} u/hr to "
            f"{sim_res.simulated_available_capacity:.2f} u/hr ({avail_delta:+.2f} u/hr); "
            "effective capacity is Unavailable"
        )
    if sim_res.estimated_upper_bound_throughput is not None:
        tp_part = (
            f"upper-bound throughput is {sim_res.estimated_upper_bound_throughput:.2f} u/hr "
            f"({sim_res.estimated_upper_bound_gain:+.2f} u/hr)"
        )
    else:
        tp_part = "upper-bound throughput estimate is Unavailable"
    return f"Simulation summary: {cap_part}; {tp_part}."


def render_simulation_section(
    df_input: pd.DataFrame,
    cap_result: LineCapacityResult,
    det_result: BottleneckResult,
    fix_result: RecommendationResult,
    demand_per_hr: float | None,
    dataset_id: str,
) -> None:
    """Render Phase 6.1 & 6.2 what-if simulation and ROI estimation."""
    st.markdown(
        '<h2 class="section-heading">What-If Simulation &amp; Financial Impact</h2>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Simulate applying a recommended intervention with explicit operational and "
        "financial assumptions. Throughput estimates are capacity-based upper bounds, "
        "not guaranteed shop-floor output."
    )

    if not fix_result.recommendations:
        st.info("No actionable recommendations are available to simulate for this dataset.")
        return

    rec_idx = st.selectbox(
        "Select a recommended intervention to simulate",
        options=list(range(len(fix_result.recommendations))),
        format_func=lambda i: (
            f"#{fix_result.recommendations[i].rank} · "
            f"{fix_result.recommendations[i].title} "
            f"({fix_result.recommendations[i].target_stage})"
        ),
        key=f"sim_rec_select_{dataset_id}",
    )
    selected_rec = fix_result.recommendations[rec_idx]
    default_assump = get_default_assumption(selected_rec.fix_id)

    st.markdown("**Intervention & Financial Assumptions**")
    col_a, col_cur, col_f1, col_f2 = st.columns(4, gap="small")
    with col_a:
        if default_assump.parameter_name == "additional_machines":
            assump_val = float(
                st.number_input(
                    "Additional machines",
                    min_value=0,
                    max_value=10,
                    value=int(default_assump.value),
                    step=1,
                    key=f"sim_val_{dataset_id}_{selected_rec.fix_id}",
                )
            )
        elif default_assump.parameter_name in ("cycle_time_reduction_pct", "workload_relief_pct"):
            assump_val = st.number_input(
                f"{default_assump.parameter_name} (%)",
                min_value=0.0,
                max_value=95.0,
                value=float(default_assump.value),
                step=5.0,
                key=f"sim_val_{dataset_id}_{selected_rec.fix_id}",
            )
        else:
            assump_val = st.number_input(
                f"{default_assump.parameter_name} ({default_assump.unit})",
                min_value=0.0,
                max_value=100.0,
                value=float(default_assump.value),
                step=5.0,
                key=f"sim_val_{dataset_id}_{selected_rec.fix_id}",
            )
    with col_cur:
        currency = st.selectbox(
            "Currency",
            options=list(SUPPORTED_CURRENCIES.keys()),
            index=0,
            key="fin_currency",
        )
        sym = SUPPORTED_CURRENCIES[currency]
    with col_f1:
        margin = st.number_input(
            f"Contribution Margin ({sym}/unit)",
            value=25.0,
            step=5.0,
            key="fin_margin",
        )
    with col_f2:
        op_hours = st.number_input(
            "Operating Hours / Year",
            min_value=100.0,
            value=4000.0,
            step=250.0,
            key="fin_hours",
        )

    col_c1_in, col_c2_in, col_c3_in = st.columns(3, gap="small")
    with col_c1_in:
        impl_cost = st.number_input(
            f"One-Time Implementation Cost ({sym})",
            min_value=0.0,
            value=40000.0,
            step=5000.0,
            key="fin_cost",
        )
    with col_c2_in:
        annual_op_cost = st.number_input(
            f"Annual Recurring Operating Cost ({sym}/yr)",
            min_value=0.0,
            value=0.0,
            step=1000.0,
            key="fin_annual_op_cost",
        )
    with col_c3_in:
        realization = st.number_input(
            "Realization Factor (0-1)",
            min_value=0.1,
            max_value=1.0,
            value=0.85,
            step=0.05,
            key="fin_realization",
        )

    custom_assump = SimulationAssumption(
        fix_id=selected_rec.fix_id,
        parameter_name=default_assump.parameter_name,
        value=assump_val,
        unit=default_assump.unit,
        description=default_assump.description,
    )
    sim_res = _run_simulation_cached(
        dataset_id,
        df_input,
        cap_result,
        det_result,
        selected_rec,
        custom_assump,
        demand_per_hr,
    )
    fin_res = estimate_financial_impact(
        sim_res,
        FinancialInputs(
            contribution_margin_per_unit=margin,
            operating_hours_per_year=op_hours,
            implementation_cost=impl_cost,
            annual_operating_cost=annual_op_cost,
            realization_factor=realization,
            currency=currency,
        ),
    )

    for warn in fin_res.warnings:
        st.warning(warn)

    c1, c2, c3, c4 = st.columns(4, gap="medium")
    if sim_res.simulated_line_capacity is not None and sim_res.capacity_gain_units_hr is not None:
        c1.metric(
            "Line Effective Capacity",
            f"{sim_res.simulated_line_capacity:.2f} u/hr",
            delta=f"{sim_res.capacity_gain_units_hr:+.2f} u/hr",
        )
    else:
        avail_delta = sim_res.simulated_available_capacity - sim_res.original_available_capacity
        c1.metric(
            "Line Available Capacity (Partial)",
            f"{sim_res.simulated_available_capacity:.2f} u/hr",
            delta=f"{avail_delta:+.2f} u/hr",
        )
    if sim_res.estimated_upper_bound_throughput is not None:
        c2.metric(
            "Upper-Bound Throughput",
            f"{sim_res.estimated_upper_bound_throughput:.2f} u/hr",
            delta=f"{sim_res.estimated_upper_bound_gain:+.2f} u/hr ({sim_res.estimated_pct_improvement:+.1f}%)",
        )
    else:
        c2.metric("Upper-Bound Throughput", "Unavailable")
    c3.metric(
        "Capacity Constraint",
        f"{sim_res.original_capacity_constraint} → {sim_res.simulated_capacity_constraint}",
        delta="Shifted" if sim_res.capacity_constraint_shifted else "Unchanged",
        delta_color="off",
    )
    c4.metric(
        "Diagnosed Bottleneck",
        f"{sim_res.original_diagnosed_bottleneck} → {sim_res.simulated_diagnosed_bottleneck}",
        delta="Shifted" if sim_res.diagnosed_bottleneck_shifted else "Unchanged",
        delta_color="off",
    )

    if fin_res.is_quantifiable:
        f1, f2, f3, f4, f5 = st.columns(5, gap="small")
        f1.metric("Annual Additional Units", f"{fin_res.annual_additional_units:,.0f}")
        f2.metric(
            f"Annual Contribution Benefit ({currency})",
            f"{sym}{fin_res.annual_contribution_benefit:,.0f}",
        )
        f3.metric(
            f"Annual Net Benefit ({currency})",
            f"{sym}{fin_res.annual_net_benefit:,.0f}",
        )
        f4.metric(
            "Estimated 1st-Year ROI",
            f"{fin_res.roi_pct:.1f}%" if fin_res.roi_pct is not None else f"N/A ({sym}0 cost)",
        )
        f5.metric(
            "Payback Period",
            f"{fin_res.payback_months:.1f} mo"
            if fin_res.payback_months is not None
            else "Not achievable",
        )

    sim_df = sim_res.to_dataframe()
    if sim_df["simulated_effective_capacity"].notna().all():
        orig_y = sim_df["original_effective_capacity"]
        sim_y = sim_df["simulated_effective_capacity"]
        chart_title = "Stage Effective Capacity: Original vs. Simulated (units/hr)"
    else:
        orig_y = sim_df["original_available_capacity"]
        sim_y = sim_df["simulated_available_capacity"]
        chart_title = "Stage Available Capacity (Partial): Original vs. Simulated (units/hr)"

    fig_sim = go.Figure(
        data=[
            go.Bar(name="Original Capacity", x=sim_df["stage"], y=orig_y),
            go.Bar(name="Simulated Capacity", x=sim_df["stage"], y=sim_y),
        ]
    )
    fig_sim.update_layout(
        title=chart_title,
        barmode="group",
        height=360,
        margin=dict(l=20, r=20, t=45, b=20),
    )
    st.plotly_chart(fig_sim, use_container_width=True)
    st.caption(format_simulation_summary(sim_res))
    basis_label, sim_rows = build_simulation_comparison_rows(sim_res)
    with st.expander(f"Accessible table: Original vs. simulated {basis_label}", expanded=False):
        st.dataframe(pd.DataFrame(sim_rows), use_container_width=True, hide_index=True)


def main() -> None:
    """Entry point for the Bottleneck Doctor Streamlit application."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    render_hero()
    (
        df_input,
        demand_per_hr,
        dataset_id,
        scenario_key,
        import_res,
        scenario_val_res,
    ) = render_dataset_controls()

    cap_result: LineCapacityResult | None = None
    det_result: BottleneckResult | None = None
    rc_result: RootCauseResult | None = None
    fix_result: RecommendationResult | None = None

    if df_input is not None:
        cap_result, det_result, rc_result, fix_result = _run_baseline_pipeline_cached(
            dataset_id,
            df_input,
            demand_per_hr,
        )

    (
        tab_overview,
        tab_data,
        tab_capacity,
        tab_detection,
        tab_rc,
        tab_fixes,
        tab_sim,
    ) = st.tabs(
        [
            "Overview",
            "Data",
            "Capacity",
            "Bottleneck Detection",
            "Root Cause Analysis",
            "Solution Recommendations",
            "What-If Simulation & ROI",
        ]
    )

    with tab_overview:
        render_planned_capabilities()
        st.divider()
        render_production_line_concept()

    with tab_data:
        render_data_section(df_input, scenario_key, import_res, scenario_val_res)

    with tab_capacity:
        if cap_result is not None:
            render_capacity_section(cap_result)
        else:
            st.info("Select a preloaded scenario or upload a valid CSV above to view capacity metrics.")

    with tab_detection:
        if det_result is not None:
            render_detection_section(det_result)
        else:
            st.info("Select a preloaded scenario or upload a valid CSV above to run bottleneck detection.")

    with tab_rc:
        if rc_result is not None:
            render_root_cause_section(rc_result)
        else:
            st.info("Select a preloaded scenario or upload a valid CSV above to run root-cause analysis.")

    with tab_fixes:
        if fix_result is not None:
            render_recommendations_section(fix_result)
        else:
            st.info("Select a preloaded scenario or upload a valid CSV above to view recommendations.")

    with tab_sim:
        if (
            df_input is not None
            and cap_result is not None
            and det_result is not None
            and fix_result is not None
        ):
            render_simulation_section(
                df_input,
                cap_result,
                det_result,
                fix_result,
                demand_per_hr,
                dataset_id,
            )
        else:
            st.info("Select a preloaded scenario or upload a valid CSV above to run what-if simulation.")

    st.divider()
    st.markdown(
        '<p class="footer-note">'
        "Bottleneck Doctor · Explainable, data-driven manufacturing bottleneck diagnosis and decision-support prototype."
        "</p>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
