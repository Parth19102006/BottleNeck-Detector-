"""Phase 8.3 validation tests for advanced production scenarios (Scenarios A-H)."""

import pytest

from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.rootcause import analyze_root_cause
from tests.benchmarks.advanced_scenarios import (
    scenario_a_simultaneous_bottlenecks,
    scenario_b_shifting_bottleneck,
    scenario_c_different_machine_speeds,
    scenario_d_unbalanced_line,
    scenario_e_demand_fluctuations,
    scenario_f_combined_operational_losses,
    scenario_g_high_downtime_low_production,
    scenario_h_excess_capacity,
)
from tests.benchmarks.reference_calculations import compute_reference_line


def test_scenario_a_simultaneous_bottlenecks_downgraded_from_confirmed():
    df = scenario_a_simultaneous_bottlenecks()
    ref = compute_reference_line(df)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)

    assert cap.get_stage("Welding").effective_capacity == pytest.approx(
        ref["Welding"].effective_capacity, rel=1e-6
    )
    assert cap.get_stage("Painting").effective_capacity == pytest.approx(
        ref["Painting"].effective_capacity, rel=1e-6
    )
    assert any(sc.stage in ("Welding", "Painting") for sc in det.secondary_constraints)
    # Near-tie capacity must not be falsely presented as Confirmed single bottleneck
    assert det.finding_tier == "Likely"
    assert any("Near-tie capacity" in w for w in det.warnings)


def test_scenario_b_shifting_bottleneck_identifies_period_constraint():
    df = scenario_b_shifting_bottleneck()
    ref = compute_reference_line(df)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)

    # Period-aggregate lowest capacity is Painting (50 u/hr rated vs Welding 60 u/hr)
    assert cap.get_stage("Painting").effective_capacity == pytest.approx(
        ref["Painting"].effective_capacity, rel=1e-6
    )
    assert det.primary_bottleneck is not None


def test_scenario_c_different_machine_speeds():
    df = scenario_c_different_machine_speeds()
    ref = compute_reference_line(df)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)

    assert cap.get_stage("Cutting").rated_capacity == pytest.approx(120.0)
    assert cap.get_stage("Welding").rated_capacity == pytest.approx(100.0)
    assert cap.get_stage("Painting").rated_capacity == pytest.approx(55.0)
    assert cap.get_stage("Assembly").rated_capacity == pytest.approx(90.0)
    assert cap.get_stage("Painting").effective_capacity == pytest.approx(
        ref["Painting"].effective_capacity, rel=1e-6
    )
    assert det.primary_bottleneck == "Painting"


def test_scenario_d_unbalanced_line_signals():
    df = scenario_d_unbalanced_line()
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)

    painting = det.get_stage("Painting")
    assert painting is not None
    assert det.primary_bottleneck == "Painting"
    assert painting.has_upstream_blocking is True
    assert painting.has_downstream_starvation is True
    assert det.finding_tier == "Confirmed"


def test_scenario_e_demand_fluctuations_uses_constant_demand_only():
    df = scenario_e_demand_fluctuations()
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=45.0)

    assert rc.demand_per_hr == pytest.approx(45.0)
    assert rc.primary_analysis.structural_gap_units_hr == pytest.approx(0.0)


def test_scenario_f_combined_operational_losses():
    df = scenario_f_combined_operational_losses()
    ref = compute_reference_line(df)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=50.0)

    assert det.primary_bottleneck == "Painting"
    assert rc.dominant_cause == "Downtime"
    assert "Quality Loss" in rc.secondary_causes
    assert cap.get_stage("Painting").quality_loss == pytest.approx(
        ref["Painting"].quality_loss, rel=1e-6
    )
    assert cap.get_stage("Welding").speed_loss == pytest.approx(
        ref["Welding"].speed_loss, rel=1e-6
    )


def test_scenario_g_high_downtime_low_production_remains_valid():
    df = scenario_g_high_downtime_low_production()
    ref = compute_reference_line(df)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)

    painting = cap.get_stage("Painting")
    assert painting is not None
    assert painting.availability == pytest.approx(ref["Painting"].availability, rel=1e-6)
    assert painting.effective_capacity == pytest.approx(ref["Painting"].effective_capacity, rel=1e-6)
    assert det.primary_bottleneck == "Painting"


def test_scenario_h_excess_capacity_not_confirmed_bottleneck():
    df = scenario_h_excess_capacity()
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=40.0)

    # All stages have >90 u/hr effective capacity vs 40 u/hr demand -> Insufficient Evidence
    assert det.finding_tier == "Insufficient Evidence"
    assert det.has_sufficient_evidence is False
    assert rc.primary_analysis.structural_gap_units_hr == pytest.approx(0.0)
