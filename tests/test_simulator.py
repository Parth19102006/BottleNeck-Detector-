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
    _apply_intervention,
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

    sim = simulate_fix(df, cap, det, rec, demand_per_hr=80.0)

    assert isinstance(sim, SimulationResult)
    assert sim.original_capacity_constraint == "Painting"
    assert sim.simulated_line_capacity > sim.original_line_capacity
    assert sim.capacity_gain_units_hr > 0.0
    assert sim.estimated_upper_bound_throughput is not None
    assert sim.estimated_upper_bound_gain is not None
    pd.testing.assert_frame_equal(df, df_copy)


def test_slow_tooling_shifts_both_constraint_and_diagnosed_bottleneck():
    df, cap, det, _, fx = _run_pipeline("slow_tooling")
    rec = fx.recommendations[0]  # sp_tooling_replace on Welding

    sim = simulate_fix(df, cap, det, rec, demand_per_hr=80.0)

    assert sim.original_capacity_constraint == "Welding"
    assert sim.simulated_capacity_constraint == "Assembly"
    assert sim.capacity_constraint_shifted is True
    assert sim.original_diagnosed_bottleneck == "Welding"
    assert sim.simulated_diagnosed_bottleneck == "Assembly"
    assert sim.diagnosed_bottleneck_shifted is True


def test_under_capacity_add_machine_shifts_capacity_constraint_to_assembly():
    df, cap, det, _, fx = _run_pipeline("under_capacity")
    rec = fx.recommendations[0]  # uc_add_machine on Painting

    sim = simulate_fix(df, cap, det, rec, demand_per_hr=80.0)

    painting = next(s for s in sim.stage_simulations if s.stage == "Painting")
    assembly = next(s for s in sim.stage_simulations if s.stage == "Assembly")
    assert painting.simulated_effective_capacity == pytest.approx(111.64, abs=0.2)
    assert assembly.simulated_effective_capacity == pytest.approx(83.91, abs=0.2)

    # Mathematical capacity constraint must shift to Assembly even if diagnosed bottleneck differs
    assert sim.original_capacity_constraint == "Painting"
    assert sim.simulated_capacity_constraint == "Assembly"
    assert sim.capacity_constraint_shifted is True
    assert sim.simulated_line_capacity == pytest.approx(assembly.simulated_effective_capacity)


def test_demand_limited_vs_capacity_limited_upper_bound():
    df, cap, det, _, fx = _run_pipeline("under_capacity")
    rec = fx.recommendations[0]  # uc_add_machine: line cap 55.82 -> 83.91 u/hr

    sim_demand_capped = simulate_fix(df, cap, det, rec, demand_per_hr=80.0)
    assert sim_demand_capped.simulated_line_capacity == pytest.approx(83.91, abs=0.2)
    assert sim_demand_capped.estimated_upper_bound_throughput == pytest.approx(80.0)
    assert sim_demand_capped.estimated_upper_bound_gain == pytest.approx(80.0 - 55.82, abs=0.2)
    assert any("capped by demand" in w for w in sim_demand_capped.warnings)

    sim_no_demand = simulate_fix(df, cap, det, rec, demand_per_hr=None)
    assert sim_no_demand.estimated_upper_bound_throughput == pytest.approx(83.91, abs=0.2)
    assert any("Demand was not supplied" in w for w in sim_no_demand.warnings)


def test_historical_throughput_preserved_and_not_labeled_simulated():
    df, cap, det, _, fx = _run_pipeline("breakdown")
    rec = fx.recommendations[0]
    sim = simulate_fix(df, cap, det, rec)

    assert not hasattr(sim, "simulated_good_throughput")
    for stage_sim in sim.stage_simulations:
        assert not hasattr(stage_sim, "simulated_good_throughput")
        orig = cap.get_stage(stage_sim.stage)
        assert orig is not None
        assert stage_sim.historical_good_throughput == pytest.approx(orig.good_throughput)


def test_extra_shift_does_not_falsely_increase_hourly_capacity():
    df, cap, det, _, fx = _run_pipeline("under_capacity")
    extra_shift_rec = next(r for r in fx.recommendations if r.fix_id == "uc_extra_shift")

    sim = simulate_fix(df, cap, det, extra_shift_rec)

    assert sim.simulated_line_capacity == pytest.approx(sim.original_line_capacity)
    assert sim.capacity_gain_units_hr == pytest.approx(0.0)
    assert sim.estimated_upper_bound_throughput is None
    assert sim.estimated_upper_bound_gain is None
    assert sim.estimated_pct_improvement is None
    assert any("hourly capacity rate" in w for w in sim.warnings)


def test_outsourcing_does_not_speed_up_internal_machines():
    df, cap, det, _, fx = _run_pipeline("under_capacity")
    outsource_rec = next(r for r in fx.recommendations if r.fix_id == "uc_redistribute")

    sim = simulate_fix(df, cap, det, outsource_rec)

    assert sim.simulated_line_capacity == pytest.approx(sim.original_line_capacity)
    assert sim.capacity_gain_units_hr == pytest.approx(0.0)
    assert sim.estimated_upper_bound_throughput is None
    assert any("not quantitatively modeled" in w for w in sim.warnings)


def test_quality_improvement_and_pre_inspection_model():
    df, cap, det, _, fx = _run_pipeline("breakdown")
    pre_insp = next(r for r in fx.recommendations if r.fix_id == "ql_pre_inspection")
    sim = simulate_fix(df, cap, det, pre_insp)

    painting = next(s for s in sim.stage_simulations if s.stage == "Painting")
    assert painting.simulated_effective_capacity > painting.original_effective_capacity
    assert any("without increasing physical machine processing rate" in w for w in sim.warnings)


@pytest.mark.parametrize(
    ("fix_id", "category", "target_stage"),
    [
        ("st_upstream_avail", "Starvation", "Welding"),
        ("bl_downstream_cap", "Blocking", "Assembly"),
    ],
)
def test_starvation_and_blocking_reductions_do_not_quantify_throughput(
    fix_id, category, target_stage
):
    df, cap, det, _, _ = _run_pipeline("breakdown")
    rec = Recommendation(
        rank=1,
        fix_id=fix_id,
        title=f"Test {category}",
        category=category,
        target_stage=target_stage,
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

    assert sim.capacity_gain_units_hr == pytest.approx(0.0)
    assert sim.simulated_line_capacity == pytest.approx(sim.original_line_capacity)
    assert sim.estimated_upper_bound_throughput is None
    assert sim.estimated_upper_bound_gain is None
    assert sim.estimated_pct_improvement is None
    for s in sim.stage_simulations:
        assert s.simulated_effective_capacity == pytest.approx(s.original_effective_capacity)
    assert any("cannot be quantified" in w for w in sim.warnings)


def test_noop_and_non_bottleneck_produce_zero_line_gain():
    df, cap, det, _, fx = _run_pipeline("breakdown")
    rec = fx.recommendations[0]
    noop = SimulationAssumption(
        fix_id=rec.fix_id,
        parameter_name="downtime_reduction_pct",
        value=0.0,
        unit="%",
        description="Zero change.",
    )
    sim_noop = simulate_fix(df, cap, det, rec, assumption=noop)
    assert sim_noop.capacity_gain_units_hr == pytest.approx(0.0)
    assert sim_noop.capacity_constraint_shifted is False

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
    sim_non_bn = simulate_fix(df, cap, det, non_bn_rec)
    cutting = next(s for s in sim_non_bn.stage_simulations if s.stage == "Cutting")
    assert cutting.simulated_effective_capacity > cutting.original_effective_capacity
    assert sim_non_bn.capacity_gain_units_hr == pytest.approx(0.0)


def test_mismatched_and_incompatible_assumptions_rejected():
    df, cap, det, _, fx = _run_pipeline("breakdown")
    rec = fx.recommendations[0]  # dt_preventive_maint

    mismatched_id = SimulationAssumption(
        fix_id="sp_tooling_replace",
        parameter_name="downtime_reduction_pct",
        value=20.0,
        unit="%",
        description="wrong id",
    )
    with pytest.raises(ValueError, match="does not match"):
        simulate_fix(df, cap, det, rec, assumption=mismatched_id)

    incompatible_param = SimulationAssumption(
        fix_id=rec.fix_id,
        parameter_name="cycle_time_reduction_pct",
        value=20.0,
        unit="%",
        description="wrong param",
    )
    with pytest.raises(ValueError, match="incompatible"):
        simulate_fix(df, cap, det, rec, assumption=incompatible_param)


@pytest.mark.parametrize(
    ("param", "bad_val"),
    [
        ("downtime_reduction_pct", -5.0),
        ("downtime_reduction_pct", 110.0),
        ("downtime_reduction_pct", float("nan")),
        ("downtime_reduction_pct", float("inf")),
    ],
)
def test_out_of_bounds_assumption_values_rejected(param, bad_val):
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

    sim1 = simulate_fix(df, cap, det, rec, demand_per_hr=80.0)
    sim2 = simulate_fix(df, cap, det, rec, demand_per_hr=80.0)
    assert sim1.simulated_line_capacity == pytest.approx(sim2.simulated_line_capacity)
    assert sim1.estimated_upper_bound_gain == pytest.approx(sim2.estimated_upper_bound_gain)
    assert sim1.simulated_capacity_constraint == sim2.simulated_capacity_constraint

    assert get_default_assumption("dt_preventive_maint").value == 40.0
    with pytest.raises(DataValidationError):
        simulate_fix(df.drop(columns=["units_processed"]), cap, det, rec)


def test_apply_intervention_starvation_modifies_only_starved_min():
    df = pd.DataFrame(
        [
            {"stage": "Welding", "starved_min": 50.0, "blocked_min": 30.0, "downtime_min": 20.0},
            {"stage": "Painting", "starved_min": 100.0, "blocked_min": 80.0, "downtime_min": 40.0},
        ]
    )
    assumption = SimulationAssumption(
        fix_id="st_upstream_avail",
        parameter_name="starvation_reduction_pct",
        value=40.0,
        unit="%",
        description="40% starvation reduction.",
    )
    warnings: list[str] = []
    supported = _apply_intervention(
        df,
        stage_name="Welding",
        bottleneck_stage="Painting",
        assumption=assumption,
        warnings=warnings,
    )

    assert supported is False
    painting = df.loc[df["stage"] == "Painting"].iloc[0]
    assert painting["starved_min"] == pytest.approx(60.0)
    assert painting["blocked_min"] == pytest.approx(80.0)
    assert painting["downtime_min"] == pytest.approx(40.0)
    welding = df.loc[df["stage"] == "Welding"].iloc[0]
    assert welding["starved_min"] == pytest.approx(50.0)


def test_apply_intervention_blocking_modifies_only_blocked_min():
    df = pd.DataFrame(
        [
            {"stage": "Painting", "starved_min": 100.0, "blocked_min": 80.0, "downtime_min": 40.0},
            {"stage": "Assembly", "starved_min": 60.0, "blocked_min": 10.0, "downtime_min": 15.0},
        ]
    )
    assumption = SimulationAssumption(
        fix_id="bl_downstream_cap",
        parameter_name="blocking_reduction_pct",
        value=25.0,
        unit="%",
        description="25% blocking reduction.",
    )
    warnings: list[str] = []
    supported = _apply_intervention(
        df,
        stage_name="Assembly",
        bottleneck_stage="Painting",
        assumption=assumption,
        warnings=warnings,
    )

    assert supported is False
    painting = df.loc[df["stage"] == "Painting"].iloc[0]
    assert painting["blocked_min"] == pytest.approx(60.0)
    assert painting["starved_min"] == pytest.approx(100.0)
    assert painting["downtime_min"] == pytest.approx(40.0)
    assembly = df.loc[df["stage"] == "Assembly"].iloc[0]
    assert assembly["blocked_min"] == pytest.approx(10.0)
