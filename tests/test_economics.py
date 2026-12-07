"""Unit and integration tests for the Phase 6.2 financial impact engine (src/economics.py)."""

import pytest

from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.economics import FinancialInputs, FinancialResult, estimate_financial_impact
from src.fixes import Recommendation, recommend_fixes
from src.generator import SCENARIOS, generate_scenario
from src.rootcause import analyze_root_cause
from src.simulator import SimulationAssumption, simulate_fix


def _simulate_top(scenario_key: str):
    df = generate_scenario(scenario_key, seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    demand = SCENARIOS[scenario_key].demand_per_hr
    rc = analyze_root_cause(df, cap, det, demand_per_hr=demand)
    fx = recommend_fixes(df, cap, det, rc)
    return simulate_fix(df, cap, det, fx.recommendations[0], demand_per_hr=demand)


def test_quantifiable_financial_impact_exact_math():
    sim = _simulate_top("breakdown")  # ub_gain ~ 7.71 u/hr
    inputs = FinancialInputs(
        contribution_margin_per_unit=25.0,
        operating_hours_per_year=4000.0,
        implementation_cost=50_000.0,
        annual_operating_cost=10_000.0,
        realization_factor=0.80,
    )
    fin = estimate_financial_impact(sim, inputs)

    assert isinstance(fin, FinancialResult)
    assert fin.is_quantifiable is True
    assert sim.estimated_upper_bound_gain is not None
    expected_realized = sim.estimated_upper_bound_gain * 0.80
    expected_units = expected_realized * 4000.0
    expected_gross = expected_units * 25.0
    expected_net = expected_gross - 10_000.0
    expected_roi = ((expected_net - 50_000.0) / 50_000.0) * 100.0
    expected_payback = 50_000.0 / (expected_net / 12.0)

    assert fin.realized_gain_units_hr == pytest.approx(expected_realized)
    assert fin.annual_additional_units == pytest.approx(expected_units)
    assert fin.annual_gross_benefit == pytest.approx(expected_gross)
    assert fin.annual_net_benefit == pytest.approx(expected_net)
    assert fin.roi_pct == pytest.approx(expected_roi)
    assert fin.payback_months == pytest.approx(expected_payback)


@pytest.mark.parametrize("scenario_key", ["breakdown", "slow_tooling", "under_capacity"])
def test_all_three_scenarios_produce_positive_financial_impact(scenario_key):
    sim = _simulate_top(scenario_key)
    inputs = FinancialInputs(
        contribution_margin_per_unit=20.0,
        operating_hours_per_year=4000.0,
        implementation_cost=40_000.0,
    )
    fin = estimate_financial_impact(sim, inputs)

    assert fin.is_quantifiable is True
    assert fin.annual_net_benefit is not None and fin.annual_net_benefit > 0.0
    assert fin.payback_months is not None and fin.payback_months > 0.0


def test_unquantifiable_interventions_return_none_financial_fields():
    df = generate_scenario("under_capacity", seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=80.0)
    fx = recommend_fixes(df, cap, det, rc)
    extra_shift_rec = next(r for r in fx.recommendations if r.fix_id == "uc_extra_shift")

    sim = simulate_fix(df, cap, det, extra_shift_rec, demand_per_hr=80.0)
    inputs = FinancialInputs(
        contribution_margin_per_unit=25.0,
        operating_hours_per_year=4000.0,
        implementation_cost=20_000.0,
    )
    fin = estimate_financial_impact(sim, inputs)

    assert fin.is_quantifiable is False
    assert fin.realized_gain_units_hr is None
    assert fin.annual_additional_units is None
    assert fin.annual_gross_benefit is None
    assert fin.annual_net_benefit is None
    assert fin.roi_pct is None
    assert fin.payback_months is None
    assert any("cannot be quantified" in w for w in fin.warnings)


def test_zero_gain_and_zero_implementation_cost_edge_cases():
    df = generate_scenario("breakdown", seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=80.0)
    fx = recommend_fixes(df, cap, det, rc)
    rec = fx.recommendations[0]

    noop = SimulationAssumption(
        fix_id=rec.fix_id,
        parameter_name="downtime_reduction_pct",
        value=0.0,
        unit="%",
        description="No-op",
    )
    sim_noop = simulate_fix(df, cap, det, rec, assumption=noop, demand_per_hr=80.0)
    fin_noop = estimate_financial_impact(
        sim_noop,
        FinancialInputs(25.0, 4000.0, implementation_cost=10_000.0, annual_operating_cost=500.0),
    )
    assert fin_noop.is_quantifiable is True
    assert fin_noop.annual_net_benefit == pytest.approx(-500.0)
    assert fin_noop.payback_months is None

    sim_pos = _simulate_top("breakdown")
    fin_free = estimate_financial_impact(
        sim_pos,
        FinancialInputs(25.0, 4000.0, implementation_cost=0.0),
    )
    assert fin_free.roi_pct is None
    assert fin_free.payback_months == pytest.approx(0.0)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"contribution_margin_per_unit": 0.0, "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0},
        {"contribution_margin_per_unit": -10.0, "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0},
        {"contribution_margin_per_unit": 20.0, "operating_hours_per_year": 0.0, "implementation_cost": 1000.0},
        {"contribution_margin_per_unit": 20.0, "operating_hours_per_year": 4000.0, "implementation_cost": -1.0},
        {"contribution_margin_per_unit": 20.0, "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0, "annual_operating_cost": -5.0},
        {"contribution_margin_per_unit": 20.0, "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0, "realization_factor": 0.0},
        {"contribution_margin_per_unit": 20.0, "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0, "realization_factor": 1.2},
        {"contribution_margin_per_unit": float("nan"), "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0},
    ],
)
def test_invalid_financial_inputs_raise_value_error(kwargs):
    with pytest.raises(ValueError):
        FinancialInputs(**kwargs)
