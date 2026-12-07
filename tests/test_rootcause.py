"""Unit and integration tests for the Phase 4 root-cause analysis engine (src/rootcause.py)."""

import pandas as pd
import pytest

from src.capacity import LineCapacityResult, calculate_capacity
from src.detection import BottleneckResult, detect_bottleneck
from src.generator import SCENARIOS, generate_scenario
from src.rootcause import RootCauseResult, StageRootCause, analyze_root_cause
from src.schema import DataValidationError


def _make_row(
    shift_date: str,
    shift_id: str,
    stage: str,
    stage_order: int,
    *,
    machines: int = 2,
    rated_rate: float = 60.0,
    scheduled_min: float = 480.0,
    downtime_min: float = 0.0,
    starved_min: float = 0.0,
    blocked_min: float = 0.0,
    std_cycle_sec: float = 60.0,
    actual_cycle_sec: float = 60.0,
    units_processed: int = 750,
    defects: int = 0,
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


def _build_line_df(shifts: int, per_stage_fn) -> pd.DataFrame:
    stages = [("Cutting", 1), ("Welding", 2), ("Painting", 3), ("Assembly", 4)]
    rows = []
    for s_idx in range(shifts):
        day = 23 + (s_idx // 3)
        shift_id = f"S{(s_idx % 3) + 1}"
        shift_date = f"2026-11-{day:02d}"
        for name, order in stages:
            rows.append(_make_row(shift_date, shift_id, name, order, **per_stage_fn(s_idx, name)))
    return pd.DataFrame(rows)


@pytest.mark.parametrize(
    ("scenario_key", "expected_bottleneck", "expected_cause"),
    [
        ("breakdown", "Painting", "Downtime"),
        ("slow_tooling", "Welding", "Slow Processing"),
        ("under_capacity", "Painting", "Structural Under-Capacity"),
    ],
)
def test_scenarios_root_cause_integration(scenario_key, expected_bottleneck, expected_cause):
    df = generate_scenario(scenario_key, seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    demand = SCENARIOS[scenario_key].demand_per_hr

    rc = analyze_root_cause(df, cap, det, demand_per_hr=demand)

    assert isinstance(rc, RootCauseResult)
    assert rc.primary_bottleneck == expected_bottleneck
    assert rc.dominant_cause == expected_cause
    assert rc.demand_available is True
    assert rc.demand_per_hr == pytest.approx(demand)

    primary = rc.primary_analysis
    assert isinstance(primary, StageRootCause)
    pct_sum = primary.downtime_loss_pct + primary.speed_loss_pct + primary.quality_loss_pct
    assert pct_sum == pytest.approx(100.0, abs=1e-6)

    if scenario_key == "under_capacity":
        assert primary.structural_gap_units_hr is not None
        assert primary.structural_gap_units_hr > 0.0
        assert "Downtime" in rc.secondary_causes


def test_downtime_dominant_case():
    def fn(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 144.0,  # 30% downtime -> 18 u/hr loss
                "units_processed": 330,
                "defects": 3,
                "queue_end": 10 + s_idx * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 330}

    df = _build_line_df(6, fn)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=50.0)

    assert rc.dominant_cause == "Downtime"
    assert rc.primary_analysis.downtime_loss == pytest.approx(18.0)
    assert rc.primary_analysis.downtime_loss_pct > 90.0


def test_slow_processing_dominant_case():
    def fn(s_idx, name):
        if name == "Welding":
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "std_cycle_sec": 60.0,
                "actual_cycle_sec": 90.0,  # perf = 0.6667 -> 20 u/hr speed loss
                "units_processed": 310,
                "queue_end": 10 + s_idx * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 310}

    df = _build_line_df(6, fn)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=50.0)

    assert rc.dominant_cause == "Slow Processing"
    assert rc.primary_analysis.speed_loss == pytest.approx(20.0)
    assert rc.primary_analysis.avg_actual_cycle_sec == pytest.approx(90.0)


def test_quality_loss_dominant_case():
    def fn(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "units_processed": 440,
                "defects": 110,  # 25% defect rate -> 15 u/hr quality loss
                "queue_end": 10 + s_idx * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 330}

    df = _build_line_df(6, fn)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=50.0)

    assert rc.dominant_cause == "Quality Loss"
    assert rc.primary_analysis.quality_loss == pytest.approx(15.0)
    assert rc.primary_analysis.defect_rate_pct == pytest.approx(25.0)


def test_structural_shortage_and_missing_demand_behavior():
    def fn(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 50.0,
                "downtime_min": 12.0,  # small downtime (1.25 u/hr)
                "units_processed": 380,
                "defects": 4,
                "queue_end": 10 + s_idx * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 380}

    df = _build_line_df(6, fn)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)

    # With demand = 80 u/hr -> structural gap = 30 u/hr -> dominant
    rc_with_demand = analyze_root_cause(df, cap, det, demand_per_hr=80.0)
    assert rc_with_demand.demand_available is True
    assert rc_with_demand.dominant_cause == "Structural Under-Capacity"
    assert rc_with_demand.primary_analysis.structural_gap_units_hr == pytest.approx(30.0)
    assert rc_with_demand.primary_analysis.structural_gap_pct == pytest.approx(37.5)

    # Without demand -> structural analysis marked unavailable, not guessed
    rc_no_demand = analyze_root_cause(df, cap, det, demand_per_hr=None)
    assert rc_no_demand.demand_available is False
    assert rc_no_demand.primary_analysis.structural_gap_units_hr is None
    assert rc_no_demand.dominant_cause != "Structural Under-Capacity"
    assert any("unavailable" in w.lower() for w in rc_no_demand.warnings)


def test_starvation_and_blocking_not_counted_as_downtime():
    def fn(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 0.0,
                "starved_min": 120.0,
                "blocked_min": 60.0,
                "units_processed": 240,
                "defects": 12,
                "queue_end": 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 240}

    df = _build_line_df(6, fn)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det)

    painting = rc.get_stage("Painting")
    assert painting is not None
    assert painting.downtime_loss == pytest.approx(0.0)
    assert painting.starvation_equiv_min == pytest.approx(720.0)
    assert painting.blocking_equiv_min == pytest.approx(360.0)
    assert any("Starvation signal" in n for n in painting.flow_evidence_notes)
    assert any("Blocking signal" in n for n in painting.flow_evidence_notes)


def test_negligible_losses_and_multiple_causes():
    def fn(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 50.0,
                "downtime_min": 0.0,
                "units_processed": 300,
                "defects": 0,
                "queue_end": 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 300}

    df = _build_line_df(6, fn)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=None)
    assert rc.dominant_cause == "No Significant Loss"
    assert rc.secondary_causes == []


def test_invalid_inputs_raise_errors():
    df = generate_scenario("breakdown", seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)

    with pytest.raises(DataValidationError):
        analyze_root_cause(df.drop(columns=["units_processed"]), cap, det)

    with pytest.raises(ValueError):
        analyze_root_cause(df, cap, det, demand_per_hr=-10.0)

    empty_cap = LineCapacityResult(stages=[], shift_count=0, total_scheduled_hours=0.0)
    with pytest.raises(ValueError):
        analyze_root_cause(df, empty_cap, det)

    bad_det = BottleneckResult(
        primary_bottleneck=None,
        effective_capacity=None,
        utilization=None,
        confidence_score=0,
        confidence_label="Low",
        has_sufficient_evidence=False,
        supporting_evidence=[],
        selection_reasons=[],
        possible_victim_stages=[],
        secondary_constraints=[],
        stage_results=[],
    )
    with pytest.raises(ValueError):
        analyze_root_cause(df, cap, bad_det)


def test_tiny_nonzero_downtime_loss_not_classified_as_dominant():
    """A tiny downtime loss (100% of a <0.5 u/hr total) must return No Significant Loss."""
    def fn(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 50.0,
                "downtime_min": 1.0,  # ~0.104 u/hr loss (< 0.5 u/hr)
                "units_processed": 300,
                "defects": 0,
                "queue_end": 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 300}

    df = _build_line_df(6, fn)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=None)

    assert rc.primary_analysis.downtime_loss > 0.0
    assert rc.primary_analysis.downtime_loss < 0.5
    assert rc.dominant_cause == "No Significant Loss"
    assert rc.secondary_causes == []


def test_tiny_speed_and_quality_losses_below_threshold():
    """Tiny speed and quality losses (<0.5 u/hr each) must not activate root causes."""
    def fn(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 50.0,
                "downtime_min": 1.0,       # ~0.10 u/hr
                "std_cycle_sec": 60.0,
                "actual_cycle_sec": 60.3,  # ~0.25 u/hr
                "units_processed": 300,
                "defects": 1,              # ~0.17 u/hr
                "queue_end": 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 300}

    df = _build_line_df(6, fn)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=None)

    assert rc.primary_analysis.speed_loss > 0.0
    assert rc.primary_analysis.quality_loss > 0.0
    assert rc.dominant_cause == "No Significant Loss"


def test_meaningful_loss_still_classified_when_above_threshold():
    def fn(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 24.0,  # 3.0 u/hr (>= 0.5 u/hr)
                "units_processed": 400,
                "defects": 0,
                "queue_end": 10 + s_idx * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 400}

    df = _build_line_df(6, fn)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=None)

    assert rc.dominant_cause == "Downtime"


@pytest.mark.parametrize("bad_demand", [0.0, -5.0, float("nan"), float("inf"), float("-inf")])
def test_invalid_demand_values_raise_value_error(bad_demand):
    df = generate_scenario("breakdown", seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)

    with pytest.raises(ValueError, match="finite positive"):
        analyze_root_cause(df, cap, det, demand_per_hr=bad_demand)

