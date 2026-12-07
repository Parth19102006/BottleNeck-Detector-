"""Unit tests for the Phase 2 capacity calculation engine (src/capacity.py)."""

import pandas as pd
import pytest

from src.capacity import LineCapacityResult, StageCapacity, calculate_capacity
from src.generator import generate_scenario
from src.schema import DataValidationError


def _make_shift_row(
    shift_date: str,
    shift_id: str,
    stage: str,
    stage_order: int,
    *,
    machines: int = 2,
    rated_rate: float = 60.0,
    scheduled_min: float = 480.0,
    downtime_min: float = 48.0,
    starved_min: float = 0.0,
    blocked_min: float = 0.0,
    std_cycle_sec: float = 60.0,
    actual_cycle_sec: float = 60.0,
    units_processed: int = 800,
    defects: int = 16,
    queue_end: int = 10,
) -> dict:
    return {
        "shift_date": shift_date,
        "shift_id": shift_id,
        "stage": stage,
        "stage_order": stage_order,
        "machines": machines,
        "rated_rate": rated_rate,
        "scheduled_min": scheduled_min,
        "downtime_min": downtime_min,
        "starved_min": starved_min,
        "blocked_min": blocked_min,
        "std_cycle_sec": std_cycle_sec,
        "actual_cycle_sec": actual_cycle_sec,
        "units_processed": units_processed,
        "defects": defects,
        "queue_end": queue_end,
    }


def _two_stage_df(stage1_overrides=None, stage2_overrides=None) -> pd.DataFrame:
    """Build a minimal valid 3-shift, 2-stage DataFrame."""
    s1_ov = stage1_overrides or [{}, {}, {}]
    s2_ov = stage2_overrides or [{}, {}, {}]
    rows = []
    for idx, shift_id in enumerate(("S1", "S2", "S3")):
        rows.append(_make_shift_row("2026-11-23", shift_id, "Cutting", 1, **s1_ov[idx]))
        rows.append(_make_shift_row("2026-11-23", shift_id, "Welding", 2, **s2_ov[idx]))
    return pd.DataFrame(rows)


def test_exact_multi_shift_formulas_and_loss_reconciliation():
    # Stage 1: 3 shifts with different downtime, cycle time, units, defects, and starved/blocked
    s1_shifts = [
        {
            "machines": 2,
            "rated_rate": 60.0,
            "scheduled_min": 480.0,
            "downtime_min": 48.0,
            "starved_min": 20.0,
            "blocked_min": 10.0,
            "std_cycle_sec": 60.0,
            "actual_cycle_sec": 75.0,  # perf = 0.80
            "units_processed": 600,
            "defects": 30,
        },
        {
            "machines": 2,
            "rated_rate": 60.0,
            "scheduled_min": 240.0,
            "downtime_min": 24.0,
            "starved_min": 15.0,
            "blocked_min": 5.0,
            "std_cycle_sec": 60.0,
            "actual_cycle_sec": 50.0,  # raw 1.20 -> capped at 1.00
            "units_processed": 400,
            "defects": 10,
        },
        {
            "machines": 2,
            "rated_rate": 60.0,
            "scheduled_min": 480.0,
            "downtime_min": 48.0,
            "starved_min": 5.0,
            "blocked_min": 15.0,
            "std_cycle_sec": 60.0,
            "actual_cycle_sec": 60.0,  # perf = 1.00
            "units_processed": 800,
            "defects": 50,
        },
    ]
    df = _two_stage_df(stage1_overrides=s1_shifts)
    result = calculate_capacity(df)

    assert isinstance(result, LineCapacityResult)
    assert result.shift_count == 3
    assert len(result.stages) == 2

    cutting = result.get_stage("Cutting")
    assert isinstance(cutting, StageCapacity)
    assert cutting.stage_order == 1
    assert cutting.rated_capacity == pytest.approx(120.0)

    # Availability: (1200 - 120) / 1200 = 0.90 (starved_min & blocked_min NOT included)
    assert cutting.availability == pytest.approx(0.90)

    # Weighted Performance:
    # Shift theoretical capacities: 960, 480, 960 (sum = 2400)
    # Shift perfs: 0.80, 1.00 (capped), 1.00
    expected_perf = (960 * 0.80 + 480 * 1.00 + 960 * 1.00) / 2400.0
    assert cutting.performance == pytest.approx(expected_perf)

    # Quality: (1800 - 90) / 1800 = 0.95
    assert cutting.total_units_processed == 1800
    assert cutting.total_defects == 90
    assert cutting.good_units == 1710
    assert cutting.avg_production_per_shift == pytest.approx(600.0)
    assert cutting.quality == pytest.approx(0.95)

    # Effective capacity & Actual throughput
    expected_eff = 120.0 * 0.90 * expected_perf * 0.95
    assert cutting.effective_capacity == pytest.approx(expected_eff)
    assert cutting.total_scheduled_hours == pytest.approx(20.0)
    assert cutting.actual_throughput == pytest.approx(1800 / 20.0)
    assert cutting.utilization == pytest.approx((90.0 / expected_eff) * 100.0)

    # Loss reconciliation
    assert (
        cutting.downtime_loss + cutting.speed_loss + cutting.quality_loss
    ) == pytest.approx(cutting.total_loss)
    assert cutting.total_loss == pytest.approx(120.0 - expected_eff)

    # Starvation & blocking aggregated separately
    assert cutting.starvation_loss_equiv_min == pytest.approx(40.0)
    assert cutting.blocking_loss_equiv_min == pytest.approx(30.0)


def test_utilization_above_100_is_not_capped_and_emits_warning():
    s1_shifts = [
        {"units_processed": 1050, "defects": 0, "downtime_min": 0.0, "actual_cycle_sec": 60.0},
        {"units_processed": 1050, "defects": 0, "downtime_min": 0.0, "actual_cycle_sec": 60.0},
        {"units_processed": 1050, "defects": 0, "downtime_min": 0.0, "actual_cycle_sec": 60.0},
    ]
    df = _two_stage_df(stage1_overrides=s1_shifts)
    result = calculate_capacity(df)
    cutting = result.get_stage("Cutting")
    assert cutting is not None
    # Actual throughput = 3150 / 24 = 131.25; Effective capacity = 120.0 -> 109.375%
    assert cutting.utilization == pytest.approx(109.375)
    assert any(">100%" in w for w in result.warnings)


def test_zero_effective_capacity_handled_safely():
    s1_shifts = [
        {"downtime_min": 480.0, "units_processed": 0, "defects": 0},
        {"downtime_min": 480.0, "units_processed": 0, "defects": 0},
        {"downtime_min": 0.0, "units_processed": 100, "defects": 100},
    ]
    df = _two_stage_df(stage1_overrides=s1_shifts)
    result = calculate_capacity(df)
    cutting = result.get_stage("Cutting")
    assert cutting is not None
    assert cutting.quality == pytest.approx(0.0)
    assert cutting.effective_capacity == pytest.approx(0.0)
    assert cutting.utilization == pytest.approx(0.0)
    assert any("zero effective capacity" in w for w in result.warnings)


def test_varying_machines_uses_weighted_average_with_warning():
    s1_shifts = [
        {"machines": 2, "scheduled_min": 480.0},
        {"machines": 4, "scheduled_min": 480.0},
        {"machines": 3, "scheduled_min": 480.0},
    ]
    df = _two_stage_df(stage1_overrides=s1_shifts)
    result = calculate_capacity(df)
    cutting = result.get_stage("Cutting")
    assert cutting is not None
    assert cutting.machines == pytest.approx(3.0)
    assert cutting.rated_capacity == pytest.approx(180.0)
    assert any("varying machine counts" in w for w in result.warnings)


def test_invalid_dataframe_raises_validation_error():
    df = _two_stage_df().drop(columns=["downtime_min"])
    with pytest.raises(DataValidationError):
        calculate_capacity(df)


@pytest.mark.parametrize("scenario_key", ["breakdown", "slow_tooling", "under_capacity"])
def test_scenarios_capacity_and_loss_reconciliation(scenario_key):
    df = generate_scenario(scenario_key, seed=42)
    result = calculate_capacity(df)

    assert result.shift_count == 42
    assert [s.stage for s in result.stages] == ["Cutting", "Welding", "Painting", "Assembly"]

    cap_df = result.to_dataframe()
    assert len(cap_df) == 4

    for stage in result.stages:
        assert 0.0 <= stage.availability <= 1.0
        assert 0.0 <= stage.performance <= 1.0
        assert 0.0 <= stage.quality <= 1.0
        assert (
            stage.downtime_loss + stage.speed_loss + stage.quality_loss
        ) == pytest.approx(stage.total_loss, abs=1e-6)


def test_scenario_characteristics_are_distinct():
    res_bd = calculate_capacity(generate_scenario("breakdown", seed=42))
    res_st = calculate_capacity(generate_scenario("slow_tooling", seed=42))
    res_uc = calculate_capacity(generate_scenario("under_capacity", seed=42))

    # Breakdown: Painting has highest downtime_loss among stages
    bd_painting = res_bd.get_stage("Painting")
    assert bd_painting is not None
    assert bd_painting.downtime_loss == max(s.downtime_loss for s in res_bd.stages)

    # Slow tooling: Welding has lowest performance and highest speed_loss
    st_welding = res_st.get_stage("Welding")
    assert st_welding is not None
    assert st_welding.performance == min(s.performance for s in res_st.stages)
    assert st_welding.speed_loss == max(s.speed_loss for s in res_st.stages)

    # Under capacity: Painting has healthy availability (>0.9) and performance (>0.9),
    # yet lowest effective capacity in the line
    uc_painting = res_uc.get_stage("Painting")
    assert uc_painting is not None
    assert uc_painting.availability > 0.90
    assert uc_painting.performance > 0.90
    assert uc_painting.effective_capacity == min(s.effective_capacity for s in res_uc.stages)
