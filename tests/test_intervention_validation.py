"""Phase 8.4 intervention, simulation, and economics validation tests (Tests A-H)."""

import pytest

from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.economics import FinancialInputs, estimate_financial_impact
from src.fixes import FIX_CATALOG, Recommendation, recommend_fixes
from src.generator import SCENARIOS, generate_scenario
from src.rootcause import analyze_root_cause
from src.simulator import DEFAULT_ASSUMPTIONS, SimulationAssumption, simulate_fix


def _pipeline(scenario_key: str, demand_per_hr: float | None = None):
    df = generate_scenario(scenario_key, seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    d = SCENARIOS[scenario_key].demand_per_hr if demand_per_hr is None else demand_per_hr
    rc = analyze_root_cause(df, cap, det, demand_per_hr=d)
    fx = recommend_fixes(df, cap, det, rc)
    return df, cap, det, rc, fx


def test_a_downtime_reduction_improves_availability():
    df, cap, det, _, fx = _pipeline("breakdown")
    rec = next(r for r in fx.recommendations if r.fix_id == "dt_preventive_maint")
    sim = simulate_fix(df, cap, det, rec, demand_per_hr=80.0)

    assert sim.simulated_line_capacity > sim.original_line_capacity
    assert sim.estimated_upper_bound_gain is not None and sim.estimated_upper_bound_gain > 0.0


def test_b_cycle_time_improvement_shifts_constraint_downstream():
    df, cap, det, _, fx = _pipeline("slow_tooling")
    rec = next(r for r in fx.recommendations if r.fix_id == "sp_tooling_replace")
    sim = simulate_fix(df, cap, det, rec, demand_per_hr=80.0)

    assert sim.original_capacity_constraint == "Welding"
    assert sim.simulated_capacity_constraint == "Assembly"
    assert sim.capacity_constraint_shifted is True


def test_c_quality_improvement_increases_effective_capacity():
    df, cap, det, _, fx = _pipeline("breakdown")
    rec = next(r for r in fx.recommendations if r.fix_id == "ql_defect_investigation")
    sim = simulate_fix(df, cap, det, rec, demand_per_hr=80.0)

    painting = next(s for s in sim.stage_simulations if s.stage == "Painting")
    assert painting.simulated_effective_capacity > painting.original_effective_capacity
    assert painting.simulated_effective_capacity <= cap.get_stage("Painting").rated_capacity


def test_d_additional_machine_increases_rated_and_line_capacity():
    df, cap, det, _, fx = _pipeline("under_capacity")
    rec = next(r for r in fx.recommendations if r.fix_id == "uc_add_machine")
    sim = simulate_fix(df, cap, det, rec, demand_per_hr=80.0)

    assert sim.original_capacity_constraint == "Painting"
    assert sim.simulated_capacity_constraint == "Assembly"
    assert sim.simulated_line_capacity == pytest.approx(
        cap.get_stage("Assembly").effective_capacity, rel=1e-6
    )


def test_e_and_f_starvation_and_blocking_do_not_inflate_machine_capacity_or_roi():
    df, cap, det, _, _ = _pipeline("breakdown")
    for fix_id, cat, target in [
        ("st_upstream_avail", "Starvation", "Welding"),
        ("bl_downstream_cap", "Blocking", "Assembly"),
    ]:
        rec = Recommendation(
            rank=1,
            fix_id=fix_id,
            title=cat,
            category=cat,
            target_stage=target,
            relevance_tier="Material Flow",
            relevance_score=50,
            ranking_reason="test",
            why_suggested="test",
            supporting_signal="test",
            intended_issue="test",
            intended_benefit="test",
            evidence_strength="High",
            is_tentative=False,
        )
        sim = simulate_fix(df, cap, det, rec, demand_per_hr=80.0)
        fin = estimate_financial_impact(sim, FinancialInputs(25.0, 4000.0, 10000.0))
        assert sim.capacity_gain_units_hr == pytest.approx(0.0)
        assert sim.estimated_upper_bound_gain is None
        assert fin.is_quantifiable is False


def test_g_combined_interventions_do_not_double_count_or_exceed_physical_bounds():
    df, cap, det, _, fx = _pipeline("breakdown")
    dt_rec = next(r for r in fx.recommendations if r.fix_id == "dt_preventive_maint")
    sim1 = simulate_fix(df, cap, det, dt_rec, demand_per_hr=80.0)

    # Apply a 50% downtime reduction + 50% defect reduction sequentially on modified copy
    df2 = df.copy(deep=True)
    df2["downtime_min"] = df2["downtime_min"].astype(float)
    mask = df2["stage"] == "Painting"
    df2.loc[mask, "downtime_min"] = df2.loc[mask, "downtime_min"] * 0.60
    cap2 = calculate_capacity(df2)
    det2 = detect_bottleneck(df2, cap2)
    ql_rec = next(r for r in fx.recommendations if r.fix_id == "ql_defect_investigation")
    sim2 = simulate_fix(df2, cap2, det2, ql_rec, demand_per_hr=80.0)

    painting2 = next(s for s in sim2.stage_simulations if s.stage == "Painting")
    assert painting2.simulated_effective_capacity <= cap2.get_stage("Painting").rated_capacity
    assert sim2.simulated_line_capacity >= sim1.simulated_line_capacity


def test_h_demand_constraint_caps_throughput_and_financial_benefits():
    df, cap, det, _, fx = _pipeline("under_capacity", demand_per_hr=70.0)
    rec = next(r for r in fx.recommendations if r.fix_id == "uc_add_machine")
    sim = simulate_fix(df, cap, det, rec, demand_per_hr=70.0)

    # Simulated line cap rises to ~83.91 u/hr, but demand is 70.0 u/hr
    assert sim.simulated_line_capacity > 70.0
    assert sim.estimated_upper_bound_throughput == pytest.approx(70.0)
    assert sim.estimated_upper_bound_gain == pytest.approx(70.0 - sim.original_line_capacity)

    fin = estimate_financial_impact(
        sim, FinancialInputs(25.0, 4000.0, 40000.0, realization_factor=1.0)
    )
    assert fin.realized_gain_units_hr == pytest.approx(70.0 - sim.original_line_capacity)


def test_cross_engine_catalog_and_assumption_consistency():
    for fix in FIX_CATALOG:
        assert fix.fix_id in DEFAULT_ASSUMPTIONS
        assump = DEFAULT_ASSUMPTIONS[fix.fix_id]
        assert assump.fix_id == fix.fix_id
