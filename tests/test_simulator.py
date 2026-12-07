"""Unit and integration tests for the Phase 6.1 simulation engine (src/simulator.py)."""

import pandas as pd
import pytest

from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.fixes import Recommendation, recommend_fixes
from src.generator import SCENARIOS, generate_scenario
from src.rootcause import analyze_root_cause
from src.schema import DataValidationError
from src.simulator import (
    SimulationAssumption,
    SimulationResult,
    get_default_assumption,
    simulate_fix,
)


def _run_pipeline(scenario_key: str, seed: int = 42):
    df = generate_scenario(scenario_key, seed=seed)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=SCENARIOS[scenario_key].demand_per_hr)
    fx = recommend_fixes(df, cap, det, rc)
    return df, cap, det, rc, fx


def test_downtime_reduction_in_breakdown_scenario():
    df, cap, det, _, fx = _run_pipeline("breakdown")
    df_copy = df.copy(deep=True)
    rec = fx.recommendations[0]  # dt_preventive_maint

    sim = simulate_fix(df, cap, det, rec)

    assert isinstance(sim, SimulationResult)
    assert sim.original_bottleneck == "Painting"
    assert sim.simulated_line_capacity > sim.original_line_capacity
    assert sim.estimated_throughput_gain > 0.0
    assert sim.estimated_pct_improvement > 0.0
    pd.testing.assert_frame_equal(df, df_copy)


def test_cycle_time_improvement_in_slow_tooling_scenario():
    df, cap, det, _, fx = _run_pipeline("slow_tooling")
    rec = fx.recommendations[0]  # sp_tooling_replace

    sim = simulate_fix(df, cap, det, rec)

    assert sim.original_bottleneck == "Welding"
    assert sim.simulated_line_capacity > sim.original_line_capacity
    assert sim.estimated_throughput_gain > 0.0
    welding_sim = next(s for s in sim.stage_simulations if s.stage == "Welding")
    assert welding_sim.simulated_effective_capacity > welding_sim.original_effective_capacity


def test_slow_tooling_shifts_bottleneck_to_assembly():
    df, cap, det, _, fx = _run_pipeline("slow_tooling")
    rec = fx.recommendations[0]  # sp_tooling_replace on Welding

    sim = simulate_fix(df, cap, det, rec)

    assert sim.original_bottleneck == "Welding"
    assert sim.simulated_bottleneck == "Assembly"
    assert sim.bottleneck_shifted is True
    assert sim.simulated_line_capacity > sim.original_line_capacity


def test_add_machine_in_under_capacity_relieves_painting():
    df, cap, det, _, fx = _run_pipeline("under_capacity")
    rec = fx.recommendations[0]  # uc_add_machine on Painting

    sim = simulate_fix(df, cap, det, rec)

    assert sim.original_bottleneck == "Painting"
    painting = next(s for s in sim.stage_simulations if s.stage == "Painting")
    assembly = next(s for s in sim.stage_simulations if s.stage == "Assembly")
    assert painting.simulated_effective_capacity > assembly.simulated_effective_capacity
    assert sim.simulated_line_capacity == pytest.approx(assembly.simulated_effective_capacity)


def test_quality_improvement_and_pre_inspection_model():
    df, cap, det, _, fx = _run_pipeline("breakdown")
    pre_insp = next(r for r in fx.recommendations if r.fix_id == "ql_pre_inspection")
    assumption = SimulationAssumption(
        fix_id="ql_pre_inspection",
        parameter_name="pre_inspection_defect_reduction_pct",
        value=50.0,
        unit="%",
        description="50% defect reduction before Painting.",
    )
    sim = simulate_fix(df, cap, det, pre_insp, assumption=assumption)

    painting = next(s for s in sim.stage_simulations if s.stage == "Painting")
    assert painting.simulated_effective_capacity > painting.original_effective_capacity
    assert any("without increasing physical machine processing rate" in w for w in sim.warnings)


def test_starvation_and_blocking_reductions_do_not_alter_availability():
    df, cap, det, _, fx = _run_pipeline("breakdown")
    # Build a synthetic recommendation targeting starvation/blocking on Painting
    st_rec = Recommendation(
        rank=1,
        fix_id="st_upstream_avail",
        title="Improve Upstream Material Availability",
        category="Starvation",
        target_stage="Welding",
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
    sim = simulate_fix(df, cap, det, st_rec)

    assert sim.estimated_throughput_gain == pytest.approx(0.0)
    assert sim.simulated_line_capacity == pytest.approx(sim.original_line_capacity)
    assert any("does not alter machine availability" in w for w in sim.warnings)


def test_noop_intervention_produces_zero_gain():
    df, cap, det, _, fx = _run_pipeline("breakdown")
    rec = fx.recommendations[0]
    noop = SimulationAssumption(
        fix_id=rec.fix_id,
        parameter_name="downtime_reduction_pct",
        value=0.0,
        unit="%",
        description="Zero change.",
    )
    sim = simulate_fix(df, cap, det, rec, assumption=noop)

    assert sim.estimated_throughput_gain == pytest.approx(0.0)
    assert sim.estimated_pct_improvement == pytest.approx(0.0)
    assert sim.bottleneck_shifted is False
    assert sim.simulated_bottleneck == sim.original_bottleneck


def test_improving_non_bottleneck_stage_produces_no_artificial_gain():
    df, cap, det, _, fx = _run_pipeline("under_capacity")
    # Target Cutting (already >100 u/hr, not the bottleneck)
    non_bn_rec = Recommendation(
        rank=1,
        fix_id="uc_add_machine",
        title="Add Machine",
        category="Structural Under-Capacity",
        target_stage="Cutting",
        relevance_tier="Dominant Cause",
        relevance_score=90,
        ranking_reason="test",
        why_suggested="test",
        supporting_signal="test",
        intended_issue="test",
        intended_benefit="test",
        evidence_strength="High",
        is_tentative=False,
    )
    sim = simulate_fix(df, cap, det, non_bn_rec)

    cutting = next(s for s in sim.stage_simulations if s.stage == "Cutting")
    assert cutting.simulated_effective_capacity > cutting.original_effective_capacity
    assert sim.estimated_throughput_gain == pytest.approx(0.0)
    assert sim.simulated_line_capacity == pytest.approx(sim.original_line_capacity)
    assert sim.bottleneck_shifted is False


@pytest.mark.parametrize(
    ("param", "bad_val"),
    [
        ("downtime_reduction_pct", -5.0),
        ("downtime_reduction_pct", 110.0),
        ("cycle_time_reduction_pct", 100.0),
        ("additional_machines", 1.5),
        ("additional_machines", -1.0),
        ("downtime_reduction_pct", float("nan")),
        ("downtime_reduction_pct", float("inf")),
    ],
)
def test_invalid_assumptions_raise_value_error(param, bad_val):
    df, cap, det, _, fx = _run_pipeline("breakdown")
    rec = fx.recommendations[0]
    bad = SimulationAssumption(
        fix_id=rec.fix_id,
        parameter_name=param,
        value=bad_val,
        unit="%",
        description="invalid",
    )
    with pytest.raises(ValueError):
        simulate_fix(df, cap, det, rec, assumption=bad)


def test_simulation_is_deterministic_and_validates_inputs():
    df, cap, det, _, fx = _run_pipeline("slow_tooling")
    rec = fx.recommendations[0]

    sim1 = simulate_fix(df, cap, det, rec)
    sim2 = simulate_fix(df, cap, det, rec)
    assert sim1.simulated_line_capacity == pytest.approx(sim2.simulated_line_capacity)
    assert sim1.estimated_throughput_gain == pytest.approx(sim2.estimated_throughput_gain)
    assert sim1.simulated_bottleneck == sim2.simulated_bottleneck

    assert get_default_assumption("dt_preventive_maint").value == 40.0
    with pytest.raises(DataValidationError):
        simulate_fix(df.drop(columns=["defects"]), cap, det, rec)
