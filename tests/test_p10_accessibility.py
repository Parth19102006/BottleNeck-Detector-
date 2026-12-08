"""P10.3 accessibility, semantic markup, focus visibility, and chart-alternative tests."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import app
from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.fixes import recommend_fixes
from src.generator import generate_scenario
from src.rootcause import analyze_root_cause
from src.simulator import DEFAULT_ASSUMPTIONS, simulate_fix

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def _app_source() -> str:
    return APP_PATH.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. Semantic HTML headings & decorative aria-hidden checks
# ---------------------------------------------------------------------------


def test_semantic_headings_hierarchy_and_no_div_section_headings():
    """All 8 major sections use <h2>, hero uses <h1>, feature cards use <h3>."""
    src = _app_source()
    assert '<div class="section-heading">' not in src
    assert '<div class="feature-title">' not in src

    h1_matches = re.findall(r'<h1\b[^>]*class="hero-title"[^>]*>', src)
    h2_matches = re.findall(r'<h2\b[^>]*class="section-heading"[^>]*>', src)
    h3_matches = re.findall(r'<h3\b[^>]*class="feature-title"[^>]*>', src)

    assert len(h1_matches) == 1
    assert len(h2_matches) == 8
    assert len(h3_matches) >= 1


def test_decorative_status_dot_and_flow_arrows_are_aria_hidden():
    """Purely visual status dot and flow arrows carry aria-hidden='true'."""
    src = _app_source()
    dots = re.findall(r'<span\b[^>]*class="status-dot"[^>]*>', src)
    arrows = re.findall(r'<span\b[^>]*class="flow-arrow"[^>]*>', src)

    assert len(dots) == 1
    assert all('aria-hidden="true"' in tag for tag in dots)
    assert len(arrows) == 8
    assert all('aria-hidden="true"' in tag for tag in arrows)


# ---------------------------------------------------------------------------
# 2. Focus visibility, typography size, contrast, and responsive CSS
# ---------------------------------------------------------------------------


def test_custom_css_focus_visible_typography_contrast_and_responsive():
    """CUSTOM_CSS defines :focus-visible, readable tag/footer sizes, and mobile rules."""
    css = app.CUSTOM_CSS
    assert ":focus-visible" in css
    assert "outline: 2px solid #1D4ED8" in css

    tag_match = re.search(r"\.feature-tag\s*\{[^}]*font-size:\s*([0-9.]+)rem", css)
    assert tag_match is not None and float(tag_match.group(1)) >= 0.8

    footer_block = re.search(r"\.footer-note\s*\{([^}]*)\}", css)
    assert footer_block is not None
    footer_size = re.search(r"font-size:\s*([0-9.]+)rem", footer_block.group(1))
    footer_color = re.search(r"color:\s*(#[0-9A-Fa-f]{6})", footer_block.group(1))
    assert footer_size is not None and float(footer_size.group(1)) >= 0.88
    assert footer_color is not None and footer_color.group(1).upper() == "#475569"

    assert "@media (max-width: 768px)" in css


# ---------------------------------------------------------------------------
# 3. Accessible chart alternatives (complete & partial OEE datasets)
# ---------------------------------------------------------------------------


def test_root_cause_chart_summaries_complete_vs_unavailable():
    """Root-cause loss & demand summaries include units and never show Unavailable as 0."""
    full_df = generate_scenario("breakdown", seed=42)
    cap_full = calculate_capacity(full_df)
    det_full = detect_bottleneck(full_df, cap_full)
    rc_full = analyze_root_cause(full_df, cap_full, det_full, demand_per_hr=100.0)

    full_rows = app.build_root_cause_loss_summary_rows(rc_full.primary_analysis)
    full_map = {r["Loss Category"]: r["Rate"] for r in full_rows}
    assert "u/hr" in full_map["Downtime Loss"]
    assert "u/hr" in full_map["Speed Loss"]
    assert "u/hr" in full_map["Quality Loss"]
    assert "u/hr" in full_map["Total Operational Loss"]

    full_text = app.format_root_cause_loss_summary(rc_full.primary_analysis)
    assert rc_full.primary_analysis.stage in full_text
    assert "u/hr" in full_text

    dem_rows = app.build_demand_comparison_summary_rows(rc_full)
    assert len(dem_rows) == len(rc_full.stage_analyses)
    assert all(r["Target Demand"] == "100.00 u/hr" for r in dem_rows)

    # Partial OEE dataset: speed_loss, quality_loss, total_operational_loss are None
    partial_df = full_df.drop(
        columns=["std_cycle_sec", "actual_cycle_sec", "defects"], errors="ignore"
    )
    cap_part = calculate_capacity(partial_df)
    det_part = detect_bottleneck(partial_df, cap_part)
    rc_part = analyze_root_cause(partial_df, cap_part, det_part, demand_per_hr=None)

    part_rows = app.build_root_cause_loss_summary_rows(rc_part.primary_analysis)
    part_map = {r["Loss Category"]: r["Rate"] for r in part_rows}
    assert part_map["Speed Loss"] == "Unavailable"
    assert part_map["Quality Loss"] == "Unavailable"
    assert "Unavailable" in part_map["Total Operational Loss"]
    assert part_map["Speed Loss"] != "0.00 u/hr"

    part_text = app.format_root_cause_loss_summary(rc_part.primary_analysis)
    assert "Speed Loss Unavailable" in part_text
    assert "Quality Loss Unavailable" in part_text
    assert "Total Operational Loss Unavailable" in part_text
    assert app.build_demand_comparison_summary_rows(rc_part) == []


def test_simulation_chart_summaries_complete_vs_unavailable():
    """Simulation table and text summary distinguish effective vs partial/unavailable."""
    full_df = generate_scenario("breakdown", seed=42)
    cap_full = calculate_capacity(full_df)
    det_full = detect_bottleneck(full_df, cap_full)
    rc_full = analyze_root_cause(full_df, cap_full, det_full, demand_per_hr=100.0)
    fx_full = recommend_fixes(full_df, cap_full, det_full, rc_full)
    rec = fx_full.recommendations[0]
    sim_full = simulate_fix(
        full_df, cap_full, det_full, rec, DEFAULT_ASSUMPTIONS[rec.fix_id], demand_per_hr=100.0
    )

    basis_full, rows_full = app.build_simulation_comparison_rows(sim_full)
    assert basis_full == "Effective Capacity"
    assert len(rows_full) == len(sim_full.to_dataframe())
    assert all("u/hr" in r["Original Effective Capacity"] for r in rows_full)
    summary_full = app.format_simulation_summary(sim_full)
    assert "Line effective capacity changes" in summary_full
    assert "upper-bound throughput is" in summary_full

    partial_df = full_df.drop(
        columns=["std_cycle_sec", "actual_cycle_sec", "defects"], errors="ignore"
    )
    cap_part = calculate_capacity(partial_df)
    det_part = detect_bottleneck(partial_df, cap_part)
    rc_part = analyze_root_cause(partial_df, cap_part, det_part)
    fx_part = recommend_fixes(partial_df, cap_part, det_part, rc_part)
    rec_part = fx_part.recommendations[0]
    sim_part = simulate_fix(
        partial_df, cap_part, det_part, rec_part, DEFAULT_ASSUMPTIONS[rec_part.fix_id]
    )

    basis_part, rows_part = app.build_simulation_comparison_rows(sim_part)
    assert "Partial" in basis_part and "Unavailable" in basis_part
    assert len(rows_part) == len(sim_part.to_dataframe())
    summary_part = app.format_simulation_summary(sim_part)
    assert "effective capacity is Unavailable" in summary_part
    assert "upper-bound throughput estimate is Unavailable" in summary_part


# ---------------------------------------------------------------------------
# 4. Neutral metric delta_color="off" verification
# ---------------------------------------------------------------------------


def test_neutral_shift_metrics_use_delta_color_off():
    """Capacity Constraint and Diagnosed Bottleneck metrics set delta_color='off'."""
    tree = ast.parse(_app_source())
    neutral_labels = {"Capacity Constraint", "Diagnosed Bottleneck"}
    found: dict[str, str | None] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "metric" and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and first.value in neutral_labels:
                    delta_color = None
                    for kw in node.keywords:
                        if kw.arg == "delta_color" and isinstance(kw.value, ast.Constant):
                            delta_color = kw.value.value
                    found[str(first.value)] = delta_color

    assert found == {
        "Capacity Constraint": "off",
        "Diagnosed Bottleneck": "off",
    }
