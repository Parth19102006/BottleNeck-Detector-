"""Unit and integration tests for the Phase 6.2 financial impact engine (src/economics.py)."""

import pytest

from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.economics import FinancialInputs, FinancialResult, estimate_financial_impact
from src.fixes import recommend_fixes
from src.generator import SCENARIOS, generate_scenario
from src.rootcause import analyze_root_cause
from src.simulator import SimulationAssumption, simulate_fix


def _simulate_top(scenario_key: str, demand_per_hr: float | None = None):
    df = generate_scenario(scenario_key, seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc_demand = SCENARIOS[scenario_key].demand_per_hr if demand_per_hr is None else demand_per_hr
    rc = analyze_root_cause(df, cap, det, demand_per_hr=rc_demand)
    fx = recommend_fixes(df, cap, det, rc)
    return simulate_fix(df, cap, det, fx.recommendations[0], demand_per_hr=demand_per_hr)


def test_quantifiable_financial_impact_exact_math():
    sim = _simulate_top("breakdown", demand_per_hr=SCENARIOS["breakdown"].demand_per_hr)
    inputs = FinancialInputs(
        contribution_margin_per_unit=25.0,
        operating_hours_per_year=4000.0,
        implementation_cost=50_000.0,
        annual_operating_cost=10_000.0,
        realization_factor=0.80,
        currency="USD",
    )
    fin = estimate_financial_impact(sim, inputs)

    assert isinstance(fin, FinancialResult)
    assert fin.currency == "USD"
    assert fin.is_quantifiable is True
    assert sim.estimated_upper_bound_gain is not None
    expected_realized = sim.estimated_upper_bound_gain * 0.80
    expected_units = expected_realized * 4000.0
    expected_contrib = expected_units * 25.0
    expected_net = expected_contrib - 10_000.0
    expected_roi = ((expected_net - 50_000.0) / 50_000.0) * 100.0
    expected_payback = 50_000.0 / (expected_net / 12.0)

    assert fin.realized_gain_units_hr == pytest.approx(expected_realized)
    assert fin.annual_additional_units == pytest.approx(expected_units)
    assert fin.annual_contribution_benefit == pytest.approx(expected_contrib)
    assert fin.annual_net_benefit == pytest.approx(expected_net)
    assert fin.roi_pct == pytest.approx(expected_roi)
    assert fin.payback_months == pytest.approx(expected_payback)


@pytest.mark.parametrize("scenario_key", ["breakdown", "slow_tooling", "under_capacity"])
def test_all_three_scenarios_produce_positive_financial_impact(scenario_key):
    sim = _simulate_top(scenario_key, demand_per_hr=SCENARIOS[scenario_key].demand_per_hr)
    inputs = FinancialInputs(
        contribution_margin_per_unit=20.0,
        operating_hours_per_year=4000.0,
        implementation_cost=40_000.0,
    )
    fin = estimate_financial_impact(sim, inputs)

    assert fin.currency == "INR"
    assert fin.is_quantifiable is True
    assert fin.annual_net_benefit is not None and fin.annual_net_benefit > 0.0
    assert fin.payback_months is not None and fin.payback_months > 0.0


def test_missing_demand_marks_financial_impact_unquantifiable():
    # Simulator produces capacity gain, but demand_per_hr is None -> do not monetize
    sim = _simulate_top("breakdown", demand_per_hr=None)
    assert sim.capacity_gain_units_hr > 0.0

    fin = estimate_financial_impact(
        sim,
        FinancialInputs(
            contribution_margin_per_unit=25.0,
            operating_hours_per_year=4000.0,
            implementation_cost=40_000.0,
        ),
    )
    assert fin.is_quantifiable is False
    assert fin.realized_gain_units_hr is None
    assert fin.annual_additional_units is None
    assert fin.annual_contribution_benefit is None
    assert fin.annual_net_benefit is None
    assert fin.roi_pct is None
    assert fin.payback_months is None
    assert any("Demand information is required" in w for w in fin.warnings)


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
    assert fin.annual_contribution_benefit is None
    assert fin.annual_net_benefit is None
    assert fin.roi_pct is None
    assert fin.payback_months is None
    assert any("cannot be quantified" in w for w in fin.warnings)


def test_zero_and_negative_contribution_margins():
    sim = _simulate_top("breakdown", demand_per_hr=80.0)

    # Zero contribution margin (break-even unit margin) with recurring cost = 0
    fin_zero = estimate_financial_impact(
        sim,
        FinancialInputs(
            contribution_margin_per_unit=0.0,
            operating_hours_per_year=4000.0,
            implementation_cost=10_000.0,
            annual_operating_cost=0.0,
        ),
    )
    assert fin_zero.is_quantifiable is True
    assert fin_zero.annual_contribution_benefit == pytest.approx(0.0)
    assert fin_zero.annual_net_benefit == pytest.approx(0.0)
    assert fin_zero.roi_pct == pytest.approx(-100.0)
    assert fin_zero.payback_months is None

    # Negative contribution margin (loss-making unit)
    fin_neg = estimate_financial_impact(
        sim,
        FinancialInputs(
            contribution_margin_per_unit=-10.0,
            operating_hours_per_year=4000.0,
            implementation_cost=10_000.0,
        ),
    )
    assert fin_neg.annual_contribution_benefit is not None and fin_neg.annual_contribution_benefit < 0.0
    assert fin_neg.annual_net_benefit is not None and fin_neg.annual_net_benefit < 0.0
    assert fin_neg.roi_pct is not None and fin_neg.roi_pct < -100.0
    assert fin_neg.payback_months is None


def test_recurring_cost_exceeding_contribution_benefit():
    sim = _simulate_top("breakdown", demand_per_hr=80.0)
    fin = estimate_financial_impact(
        sim,
        FinancialInputs(
            contribution_margin_per_unit=1.0,
            operating_hours_per_year=4000.0,
            implementation_cost=10_000.0,
            annual_operating_cost=50_000.0,
        ),
    )
    assert fin.annual_contribution_benefit is not None and fin.annual_contribution_benefit > 0.0
    assert fin.annual_net_benefit is not None and fin.annual_net_benefit < 0.0
    assert fin.payback_months is None
    assert fin.roi_pct is not None and fin.roi_pct < -100.0


def test_zero_implementation_cost_with_zero_or_negative_net_benefit():
    sim = _simulate_top("breakdown", demand_per_hr=80.0)

    fin_zero_net = estimate_financial_impact(
        sim,
        FinancialInputs(
            contribution_margin_per_unit=0.0,
            operating_hours_per_year=4000.0,
            implementation_cost=0.0,
            annual_operating_cost=0.0,
        ),
    )
    assert fin_zero_net.roi_pct is None
    assert fin_zero_net.payback_months is None

    fin_neg_net = estimate_financial_impact(
        sim,
        FinancialInputs(
            contribution_margin_per_unit=-5.0,
            operating_hours_per_year=4000.0,
            implementation_cost=0.0,
        ),
    )
    assert fin_neg_net.roi_pct is None
    assert fin_neg_net.payback_months is None

    # Positive net benefit with zero implementation cost -> 0.0 mo payback
    fin_pos_free = estimate_financial_impact(
        sim,
        FinancialInputs(25.0, 4000.0, implementation_cost=0.0),
    )
    assert fin_pos_free.roi_pct is None
    assert fin_pos_free.payback_months == pytest.approx(0.0)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"contribution_margin_per_unit": float("nan"), "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0},
        {"contribution_margin_per_unit": float("inf"), "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0},
        {"contribution_margin_per_unit": 20.0, "operating_hours_per_year": 0.0, "implementation_cost": 1000.0},
        {"contribution_margin_per_unit": 20.0, "operating_hours_per_year": 4000.0, "implementation_cost": -1.0},
        {"contribution_margin_per_unit": 20.0, "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0, "annual_operating_cost": -5.0},
        {"contribution_margin_per_unit": 20.0, "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0, "realization_factor": 0.0},
        {"contribution_margin_per_unit": 20.0, "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0, "realization_factor": 1.2},
        {"contribution_margin_per_unit": 20.0, "operating_hours_per_year": 4000.0, "implementation_cost": 1000.0, "currency": "EUR"},
    ],
)
def test_invalid_financial_inputs_raise_value_error(kwargs):
    with pytest.raises(ValueError):
        FinancialInputs(**kwargs)
