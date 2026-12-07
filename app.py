"""Bottleneck Doctor - Streamlit application (Phase 6: What-If Simulation & ROI)."""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.economics import SUPPORTED_CURRENCIES, FinancialInputs, estimate_financial_impact
from src.fixes import recommend_fixes
from src.generator import SCENARIOS
from src.rootcause import analyze_root_cause
from src.schema import load_csv
from src.simulator import SimulationAssumption, get_default_assumption, simulate_fix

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
        font-size: 0.72rem;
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
        color: #64748B;
        font-weight: 600;
        font-size: 0.95rem;
    }
    .footer-note {
        font-size: 0.84rem;
        color: #64748B;
        margin-top: 0.5rem;
    }
</style>
"""

FEATURES = [
    {
        "tag": "Module 01 · Planned",
        "title": "Bottleneck Detection",
        "description": (
            "Pinpoint the exact workstation or process stage constraining overall "
            "line throughput using cycle time, utilization, and queue behavior."
        ),
    },
    {
        "tag": "Module 02 · Planned",
        "title": "Root Cause Analysis",
        "description": (
            "Diagnose why a constraint is occurring—distinguishing between "
            "equipment downtime, changeover losses, scrap, and staffing gaps."
        ),
    },
    {
        "tag": "Module 03 · Planned",
        "title": "Smart Recommendations",
        "description": (
            "Surface targeted operational and engineering interventions ranked "
            "by expected throughput recovery and implementation feasibility."
        ),
    },
    {
        "tag": "Module 04 · Planned",
        "title": "What-if Simulation",
        "description": (
            "Model proposed changes before floor execution, estimate financial "
            "impact, and anticipate where the next bottleneck will shift."
        ),
    },
]


def render_hero() -> None:
    """Render the application header, development status indicator, and intro."""
    st.markdown(
        """
        <div class="status-badge">
            <span class="status-dot"></span>
            <span>Phase 6 Complete · End-to-End Bottleneck Analytics</span>
        </div>
        <h1 class="hero-title">Bottleneck Doctor</h1>
        <p class="hero-subtitle">Intelligent Production Bottleneck Detection &amp; Optimization</p>
        <p class="hero-intro">
            Bottleneck Doctor is a decision-support workspace built for production managers
            and manufacturing engineers. It is designed to turn operational line data into
            clear constraint diagnostics, actionable improvement options, and pre-deployment
            impact estimates.
        </p>
        """,
        unsafe_allow_html=True,
    )


def render_planned_capabilities() -> None:
    """Render the overview of planned application capabilities and feature cards."""
    st.markdown(
        '<div class="section-heading">Planned Capabilities</div>',
        unsafe_allow_html=True,
    )
    st.write(
        "Once complete, Bottleneck Doctor will guide teams through a structured "
        "continuous-improvement loop: identifying the primary line constraint, "
        "diagnosing its underlying causes, recommending targeted interventions, "
        "estimating their financial return, and predicting the next bottleneck "
        "that emerges after an improvement is made."
    )

    cols = st.columns(4, gap="medium")
    for col, feature in zip(cols, FEATURES):
        with col:
            st.markdown(
                f"""
                <div class="feature-card">
                    <div class="feature-tag">{feature["tag"]}</div>
                    <div class="feature-title">{feature["title"]}</div>
                    <p class="feature-desc">{feature["description"]}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_production_line_concept() -> None:
    """Render a concise explanation of how production-line constraints work."""
    st.markdown(
        '<div class="section-heading">Understanding the Production-Line Concept</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="concept-box">
            <p>
                A manufacturing production line operates as a sequence of interdependent
                stations—such as material preparation, machining, assembly, inspection,
                and packaging. Because each stage depends on the output of the preceding
                stage, total line output is governed by the single slowest or most
                constrained station: the <strong>bottleneck</strong>.
            </p>
            <p>
                Improving a non-bottleneck station rarely increases finished-goods output
                and can instead build excess work-in-process (WIP) inventory. Focusing
                improvements on the active bottleneck—and anticipating how the constraint
                shifts afterward—maximizes throughput and capital efficiency.
            </p>
            <div class="flow-strip" aria-label="Conceptual production line flow">
                <span class="flow-node">1. Receiving &amp; Prep</span>
                <span class="flow-arrow">&rarr;</span>
                <span class="flow-node">2. Processing</span>
                <span class="flow-arrow">&rarr;</span>
                <span class="flow-node">3. Assembly</span>
                <span class="flow-arrow">&rarr;</span>
                <span class="flow-node">4. Quality Check</span>
                <span class="flow-arrow">&rarr;</span>
                <span class="flow-node">5. Packaging</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_data_section() -> None:
    """Render the Phase 1 Data Explorer, template download, and CSV validation."""
    st.markdown(
        '<div class="section-heading">Production Data Explorer &amp; Validation</div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "All demonstration production datasets are synthetically generated. "
        "They are designed to simulate realistic manufacturing scenarios and are not actual factory production records."
    )

    col_left, col_right = st.columns([2, 1], gap="medium")
    with col_left:
        scenario_key = st.selectbox(
            "Select a preloaded scenario",
            options=list(SCENARIO_FILES.keys()),
            format_func=lambda k: SCENARIOS[k].title,
        )
    with col_right:
        template_path = DATA_DIR / "template.csv"
        if template_path.exists():
            st.write("")
            st.download_button(
                label="Download CSV Template",
                data=template_path.read_bytes(),
                file_name="template.csv",
                mime="text/csv",
                use_container_width=True,
            )

    scenario = SCENARIOS[scenario_key]
    st.info(f"**Scenario:** {scenario.description}")

    csv_path = SCENARIO_FILES[scenario_key]
    if csv_path.exists():
        df_preview = pd.read_csv(csv_path)
        st.write(f"Showing preview ({len(df_preview)} rows, {len(df_preview.columns)} columns):")
        st.dataframe(df_preview.head(20), use_container_width=True, hide_index=True)

    st.divider()
    st.markdown(
        '<div class="section-heading">Upload &amp; Validate Custom CSV</div>',
        unsafe_allow_html=True,
    )
    uploaded_file = st.file_uploader(
        "Upload a production CSV file matching the schema",
        type=["csv"],
        help="One row per production stage per shift. Download the template above for reference.",
    )
    if uploaded_file is not None:
        result = load_csv(uploaded_file)
        if result.ok:
            st.success(f"Validation passed! Loaded {len(result.data)} valid rows.")
            for warn in result.warnings:
                st.warning(warn)
            st.dataframe(result.data.head(20), use_container_width=True, hide_index=True)
        else:
            st.error("Validation failed. Please fix the following issues:")
            for err in result.errors:
                st.markdown(f"- {err}")


def render_capacity_section() -> None:
    """Render Phase 2 stage-level capacity metrics and loss breakdown."""
    st.markdown(
        '<div class="section-heading">Stage-Level Capacity &amp; Loss Analysis</div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Computes theoretical capacity, Availability, Performance, Quality, "
        "Effective Capacity, Actual Throughput, Utilization, and loss breakdown. "
        "Starvation and blocking are reported separately as capacity-equivalent lost minutes."
    )

    source_mode = st.radio(
        "Data source",
        options=["Preloaded Scenario", "Uploaded CSV"],
        horizontal=True,
        key="cap_source_mode",
    )

    df_input: pd.DataFrame | None = None
    if source_mode == "Preloaded Scenario":
        scenario_key = st.selectbox(
            "Select a preloaded scenario",
            options=list(SCENARIO_FILES.keys()),
            format_func=lambda k: SCENARIOS[k].title,
            key="cap_scenario_select",
        )
        csv_path = SCENARIO_FILES[scenario_key]
        if csv_path.exists():
            df_input = pd.read_csv(csv_path)
    else:
        uploaded = st.file_uploader(
            "Upload a validated production CSV",
            type=["csv"],
            key="cap_uploader",
        )
        if uploaded is not None:
            res = load_csv(uploaded)
            if res.ok:
                df_input = res.data
            else:
                st.error("Validation failed:")
                for err in res.errors:
                    st.markdown(f"- {err}")

    if df_input is None:
        return

    cap_result = calculate_capacity(df_input)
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
            "Performance (%)": (cap_df["performance"] * 100.0).round(1),
            "Quality (%)": (cap_df["quality"] * 100.0).round(1),
            "Effective Capacity (u/hr)": cap_df["effective_capacity"].round(2),
            "Gross Throughput (u/hr)": cap_df["gross_throughput"].round(2),
            "Good Throughput (u/hr)": cap_df["good_throughput"].round(2),
            "Utilization (%)": cap_df["utilization"].round(1),
            "Good Units": cap_df["good_units"],
            "Starvation Loss (Equivalent Minutes)": cap_df["starvation_loss_equiv_min"].round(1),
            "Blocking Loss (Equivalent Minutes)": cap_df["blocking_loss_equiv_min"].round(1),
        }
    )
    st.dataframe(display_df, use_container_width=True, hide_index=True)

    col_c1, col_c2 = st.columns(2, gap="medium")
    with col_c1:
        fig_cap = go.Figure(
            data=[
                go.Bar(name="Rated Capacity", x=cap_df["stage"], y=cap_df["rated_capacity"]),
                go.Bar(name="Effective Capacity", x=cap_df["stage"], y=cap_df["effective_capacity"]),
                go.Bar(name="Good Throughput", x=cap_df["stage"], y=cap_df["good_throughput"]),
                go.Bar(name="Gross Throughput", x=cap_df["stage"], y=cap_df["gross_throughput"]),
            ]
        )
        fig_cap.update_layout(
            title="Capacity vs. Throughput (units/hr)",
            barmode="group",
            height=360,
            margin=dict(l=20, r=20, t=45, b=20),
        )
        st.plotly_chart(fig_cap, use_container_width=True)

    with col_c2:
        fig_loss = go.Figure(
            data=[
                go.Bar(name="Downtime Loss", x=cap_df["stage"], y=cap_df["downtime_loss"]),
                go.Bar(name="Speed Loss", x=cap_df["stage"], y=cap_df["speed_loss"]),
                go.Bar(name="Quality Loss", x=cap_df["stage"], y=cap_df["quality_loss"]),
            ]
        )
        fig_loss.update_layout(
            title="Theoretical Production Loss Breakdown (units/hr)",
            barmode="stack",
            height=360,
            margin=dict(l=20, r=20, t=45, b=20),
        )
        st.plotly_chart(fig_loss, use_container_width=True)


def render_detection_section() -> None:
    """Render Phase 3 bottleneck detection results and operational evidence."""
    st.markdown(
        '<div class="section-heading">Bottleneck Detection &amp; Operational Evidence</div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Identifies the most likely constraint using explainable operational rules "
        "(effective capacity, utilization, WIP queue trend, upstream blocking, and "
        "downstream starvation) rather than a trained ML model."
    )

    source_mode = st.radio(
        "Data source",
        options=["Preloaded Scenario", "Uploaded CSV"],
        horizontal=True,
        key="det_source_mode",
    )

    df_input: pd.DataFrame | None = None
    if source_mode == "Preloaded Scenario":
        scenario_key = st.selectbox(
            "Select a preloaded scenario",
            options=list(SCENARIO_FILES.keys()),
            format_func=lambda k: SCENARIOS[k].title,
            key="det_scenario_select",
        )
        csv_path = SCENARIO_FILES[scenario_key]
        if csv_path.exists():
            df_input = pd.read_csv(csv_path)
    else:
        uploaded = st.file_uploader(
            "Upload a validated production CSV",
            type=["csv"],
            key="det_uploader",
        )
        if uploaded is not None:
            res = load_csv(uploaded)
            if res.ok:
                df_input = res.data
            else:
                st.error("Validation failed:")
                for err in res.errors:
                    st.markdown(f"- {err}")

    if df_input is None:
        return

    cap_result = calculate_capacity(df_input)
    det_result = detect_bottleneck(df_input, cap_result)

    for warn in det_result.warnings:
        st.warning(warn)

    m1, m2, m3, m4 = st.columns(4, gap="medium")
    m1.metric("Primary Bottleneck", det_result.primary_bottleneck or "Undetermined")
    m2.metric(
        "Effective Capacity",
        f"{det_result.effective_capacity:.2f} u/hr" if det_result.effective_capacity is not None else "—",
    )
    m3.metric(
        "Utilization",
        f"{det_result.utilization:.1f}%" if det_result.utilization is not None else "—",
    )
    m4.metric(
        "Heuristic Confidence",
        f"{det_result.confidence_score}/100 ({det_result.confidence_label})",
    )

    if not det_result.has_sufficient_evidence:
        st.info(
            "Operational evidence is limited or conflicting; treat the identified stage as tentative."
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
            "Effective Cap (u/hr)": det_df["effective_capacity"].round(2),
            "Utilization (%)": det_df["utilization"].round(1),
            "Queue Trend": det_df["queue_trend_direction"],
            "Queue Slope (u/shift)": det_df["queue_trend_slope"].round(2),
            "Upstream Blocking": det_df["has_upstream_blocking"],
            "Downstream Starvation": det_df["has_downstream_starvation"],
            "Victim Flag": det_df["is_possible_victim"],
            "Score": det_df["score"],
        }
    )
    st.dataframe(display_df, use_container_width=True, hide_index=True)


def render_root_cause_section() -> None:
    """Render Phase 4 root-cause diagnosis for the detected bottleneck."""
    st.markdown(
        '<div class="section-heading">Root Cause Analysis</div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Investigates why the detected bottleneck is constrained using operational "
        "loss breakdowns, cycle-time and defect signals, and optional demand."
    )

    source_mode = st.radio(
        "Data source",
        options=["Preloaded Scenario", "Uploaded CSV"],
        horizontal=True,
        key="rc_source_mode",
    )

    df_input: pd.DataFrame | None = None
    demand_per_hr: float | None = None

    if source_mode == "Preloaded Scenario":
        scenario_key = st.selectbox(
            "Select a preloaded scenario",
            options=list(SCENARIO_FILES.keys()),
            format_func=lambda k: SCENARIOS[k].title,
            key="rc_scenario_select",
        )
        csv_path = SCENARIO_FILES[scenario_key]
        if csv_path.exists():
            df_input = pd.read_csv(csv_path)
            demand_per_hr = SCENARIOS[scenario_key].demand_per_hr
    else:
        col_u, col_d = st.columns([2, 1], gap="medium")
        with col_u:
            uploaded = st.file_uploader(
                "Upload a validated production CSV",
                type=["csv"],
                key="rc_uploader",
            )
        with col_d:
            provide_demand = st.checkbox("Provide demand (units/hr)", value=False, key="rc_has_demand")
            if provide_demand:
                demand_per_hr = st.number_input(
                    "Target demand (units/hr)",
                    min_value=1.0,
                    value=80.0,
                    step=5.0,
                    key="rc_demand_input",
                )
        if uploaded is not None:
            res = load_csv(uploaded)
            if res.ok:
                df_input = res.data
            else:
                st.error("Validation failed:")
                for err in res.errors:
                    st.markdown(f"- {err}")

    if df_input is None:
        return

    cap_result = calculate_capacity(df_input)
    det_result = detect_bottleneck(df_input, cap_result)
    rc_result = analyze_root_cause(df_input, cap_result, det_result, demand_per_hr=demand_per_hr)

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
        loss_labels = ["Downtime Loss", "Speed Loss", "Quality Loss"]
        loss_values = [primary.downtime_loss, primary.speed_loss, primary.quality_loss]
        if primary.structural_gap_units_hr is not None and primary.structural_gap_units_hr > 0:
            loss_labels.append("Structural Gap")
            loss_values.append(primary.structural_gap_units_hr)

        fig_loss = go.Figure(data=[go.Bar(x=loss_labels, y=loss_values)])
        fig_loss.update_layout(
            title=f"{primary.stage}: Capacity Loss & Demand Gap (units/hr)",
            height=350,
            margin=dict(l=20, r=20, t=45, b=20),
        )
        st.plotly_chart(fig_loss, use_container_width=True)

    with col_c2:
        if rc_result.demand_available and rc_result.demand_per_hr is not None:
            rc_df = rc_result.to_dataframe()
            fig_dem = go.Figure(
                data=[
                    go.Bar(name="Rated Capacity", x=rc_df["stage"], y=rc_df["rated_capacity"]),
                    go.Bar(name="Effective Capacity", x=rc_df["stage"], y=rc_df["effective_capacity"]),
                ]
            )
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
        else:
            st.info(
                "Supply production demand (units/hr) to compare stage capacity against demand."
            )


def render_recommendations_section() -> None:
    """Render Phase 5 context-aware solution recommendations."""
    st.markdown(
        '<div class="section-heading">Context-Aware Solution Recommendations</div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Ranks practical manufacturing interventions based on the detected bottleneck, "
        "diagnosed root causes, and observed operational evidence."
    )

    source_mode = st.radio(
        "Data source",
        options=["Preloaded Scenario", "Uploaded CSV"],
        horizontal=True,
        key="fix_source_mode",
    )

    df_input: pd.DataFrame | None = None
    demand_per_hr: float | None = None

    if source_mode == "Preloaded Scenario":
        scenario_key = st.selectbox(
            "Select a preloaded scenario",
            options=list(SCENARIO_FILES.keys()),
            format_func=lambda k: SCENARIOS[k].title,
            key="fix_scenario_select",
        )
        csv_path = SCENARIO_FILES[scenario_key]
        if csv_path.exists():
            df_input = pd.read_csv(csv_path)
            demand_per_hr = SCENARIOS[scenario_key].demand_per_hr
    else:
        col_u, col_d = st.columns([2, 1], gap="medium")
        with col_u:
            uploaded = st.file_uploader(
                "Upload a validated production CSV",
                type=["csv"],
                key="fix_uploader",
            )
        with col_d:
            provide_demand = st.checkbox(
                "Provide demand (units/hr)", value=False, key="fix_has_demand"
            )
            if provide_demand:
                demand_per_hr = st.number_input(
                    "Target demand (units/hr)",
                    min_value=1.0,
                    value=80.0,
                    step=5.0,
                    key="fix_demand_input",
                )
        if uploaded is not None:
            res = load_csv(uploaded)
            if res.ok:
                df_input = res.data
            else:
                st.error("Validation failed:")
                for err in res.errors:
                    st.markdown(f"- {err}")

    if df_input is None:
        return

    cap_result = calculate_capacity(df_input)
    det_result = detect_bottleneck(df_input, cap_result)
    rc_result = analyze_root_cause(
        df_input, cap_result, det_result, demand_per_hr=demand_per_hr
    )
    fix_result = recommend_fixes(df_input, cap_result, det_result, rc_result)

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


def render_simulation_section() -> None:
    """Render Phase 6.1 & 6.2 what-if simulation and ROI estimation."""
    st.markdown(
        '<div class="section-heading">What-If Simulation &amp; Financial Impact</div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Simulate applying a recommended intervention with explicit operational and "
        "financial assumptions. Throughput estimates are capacity-based upper bounds, "
        "not guaranteed shop-floor output."
    )

    source_mode = st.radio(
        "Data source",
        options=["Preloaded Scenario", "Uploaded CSV"],
        horizontal=True,
        key="sim_source_mode",
    )

    df_input: pd.DataFrame | None = None
    demand_per_hr: float | None = None

    if source_mode == "Preloaded Scenario":
        scenario_key = st.selectbox(
            "Select a preloaded scenario",
            options=list(SCENARIO_FILES.keys()),
            format_func=lambda k: SCENARIOS[k].title,
            key="sim_scenario_select",
        )
        csv_path = SCENARIO_FILES[scenario_key]
        if csv_path.exists():
            df_input = pd.read_csv(csv_path)
            demand_per_hr = SCENARIOS[scenario_key].demand_per_hr
    else:
        col_u, col_d = st.columns([2, 1], gap="medium")
        with col_u:
            uploaded = st.file_uploader(
                "Upload a validated production CSV",
                type=["csv"],
                key="sim_uploader",
            )
        with col_d:
            provide_demand = st.checkbox(
                "Provide demand (units/hr)", value=False, key="sim_has_demand"
            )
            if provide_demand:
                demand_per_hr = st.number_input(
                    "Target demand (units/hr)",
                    min_value=1.0,
                    value=80.0,
                    step=5.0,
                    key="sim_demand_input",
                )
        if uploaded is not None:
            res = load_csv(uploaded)
            if res.ok:
                df_input = res.data
            else:
                st.error("Validation failed:")
                for err in res.errors:
                    st.markdown(f"- {err}")

    if df_input is None:
        return

    cap_result = calculate_capacity(df_input)
    det_result = detect_bottleneck(df_input, cap_result)
    rc_result = analyze_root_cause(
        df_input, cap_result, det_result, demand_per_hr=demand_per_hr
    )
    fix_result = recommend_fixes(df_input, cap_result, det_result, rc_result)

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
        key="sim_rec_select",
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
                    key=f"sim_val_{selected_rec.fix_id}",
                )
            )
        elif default_assump.parameter_name in ("cycle_time_reduction_pct", "workload_relief_pct"):
            assump_val = st.number_input(
                f"{default_assump.parameter_name} (%)",
                min_value=0.0,
                max_value=95.0,
                value=float(default_assump.value),
                step=5.0,
                key=f"sim_val_{selected_rec.fix_id}",
            )
        else:
            assump_val = st.number_input(
                f"{default_assump.parameter_name} ({default_assump.unit})",
                min_value=0.0,
                max_value=100.0,
                value=float(default_assump.value),
                step=5.0,
                key=f"sim_val_{selected_rec.fix_id}",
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
    sim_res = simulate_fix(
        df_input,
        cap_result,
        det_result,
        selected_rec,
        assumption=custom_assump,
        demand_per_hr=demand_per_hr,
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
    c1.metric(
        "Line Capacity",
        f"{sim_res.simulated_line_capacity:.2f} u/hr",
        delta=f"{sim_res.capacity_gain_units_hr:+.2f} u/hr",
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
    )
    c4.metric(
        "Diagnosed Bottleneck",
        f"{sim_res.original_diagnosed_bottleneck} → {sim_res.simulated_diagnosed_bottleneck}",
        delta="Shifted" if sim_res.diagnosed_bottleneck_shifted else "Unchanged",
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
    fig_sim = go.Figure(
        data=[
            go.Bar(
                name="Original Effective Capacity",
                x=sim_df["stage"],
                y=sim_df["original_effective_capacity"],
            ),
            go.Bar(
                name="Simulated Effective Capacity",
                x=sim_df["stage"],
                y=sim_df["simulated_effective_capacity"],
            ),
        ]
    )
    fig_sim.update_layout(
        title="Stage Effective Capacity: Original vs. Simulated (units/hr)",
        barmode="group",
        height=360,
        margin=dict(l=20, r=20, t=45, b=20),
    )
    st.plotly_chart(fig_sim, use_container_width=True)


def main() -> None:
    """Entry point for the Bottleneck Doctor Streamlit application."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    render_hero()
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
        render_data_section()

    with tab_capacity:
        render_capacity_section()

    with tab_detection:
        render_detection_section()

    with tab_rc:
        render_root_cause_section()

    with tab_fixes:
        render_recommendations_section()

    with tab_sim:
        render_simulation_section()

    st.divider()
    st.markdown(
        '<p class="footer-note">'
        "Bottleneck Doctor · Phases 0–6 Complete · Decision-support workspace for manufacturing bottleneck analysis."
        "</p>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
