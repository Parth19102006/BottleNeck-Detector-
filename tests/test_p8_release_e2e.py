"""Phase 8.6 end-to-end validation across Datasets 1-6."""

import pytest

from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.economics import FinancialInputs, estimate_financial_impact
from src.fixes import recommend_fixes
from src.generator import SCENARIOS, generate_scenario
from src.importer import import_production_data
from src.quality import assess_data_quality
from src.rootcause import analyze_root_cause
from src.schema import MANDATORY_COLUMNS
from src.simulator import simulate_fix
from tests.benchmarks.advanced_scenarios import (
    scenario_a_simultaneous_bottlenecks,
    scenario_b_shifting_bottleneck,
)


def _datasets():
    return [
        ("breakdown", generate_scenario("breakdown", seed=42), SCENARIOS["breakdown"].demand_per_hr, True),
        ("slow_tooling", generate_scenario("slow_tooling", seed=42), SCENARIOS["slow_tooling"].demand_per_hr, True),
        ("under_capacity", generate_scenario("under_capacity", seed=42), SCENARIOS["under_capacity"].demand_per_hr, True),
        ("mandatory_only", generate_scenario("breakdown", seed=42)[MANDATORY_COLUMNS].copy(), 80.0, False),
        ("simultaneous_bottlenecks", scenario_a_simultaneous_bottlenecks(), 50.0, True),
        ("shifting_bottleneck", scenario_b_shifting_bottleneck(), 50.0, True),
    ]


@pytest.mark.parametrize(("name", "raw_df", "demand", "expect_quantifiable"), _datasets())
def test_p8_release_end_to_end_six_datasets(name, raw_df, demand, expect_quantifiable):
    imp = import_production_data(raw_df)
    assert imp.ok is True and imp.data is not None and imp.validation_result is not None

    dq = assess_data_quality(imp.validation_result)
    assert dq.quality_grade in ("High", "Moderate", "Limited")

    cap = calculate_capacity(imp.data)
    det = detect_bottleneck(imp.data, cap)
    rc = analyze_root_cause(imp.data, cap, det, demand_per_hr=demand)
    fx = recommend_fixes(imp.data, cap, det, rc)

    assert det.primary_bottleneck is not None
    if name == "simultaneous_bottlenecks":
        assert det.finding_tier == "Likely"
    if not expect_quantifiable:
        assert all(s.effective_capacity is None for s in cap.stages)

    if fx.recommendations:
        sim = simulate_fix(imp.data, cap, det, fx.recommendations[0], demand_per_hr=demand)
        fin = estimate_financial_impact(
            sim,
            FinancialInputs(
                contribution_margin_per_unit=25.0,
                operating_hours_per_year=4000.0,
                implementation_cost=40_000.0,
                annual_operating_cost=2_000.0,
                currency="INR",
            ),
        )
        assert fin.is_quantifiable is expect_quantifiable
