"""Unit tests for the Phase 3 bottleneck detection engine (src/detection.py)."""

import numpy as np
import pandas as pd
import pytest

from src.capacity import LineCapacityResult, calculate_capacity
from src.detection import (
    BottleneckResult,
    _analyze_queue_trend,
    _confidence_label,
    detect_bottleneck,
)
from src.generator import generate_scenario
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
    downtime_min: float = 24.0,
    starved_min: float = 0.0,
    blocked_min: float = 0.0,
    std_cycle_sec: float = 60.0,
    actual_cycle_sec: float = 60.0,
    units_processed: int = 750,
    defects: int = 10,
    queue_end: int = 20,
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
    """Build a valid multi-shift 4-stage DataFrame using per_stage_fn(shift_idx, stage_name)."""
    stages = [("Cutting", 1), ("Welding", 2), ("Painting", 3), ("Assembly", 4)]
    rows = []
    for s_idx in range(shifts):
        day = 23 + (s_idx // 3)
        shift_id = f"S{(s_idx % 3) + 1}"
        shift_date = f"2026-11-{day:02d}"
        for name, order in stages:
            overrides = per_stage_fn(s_idx, name)
            rows.append(_make_row(shift_date, shift_id, name, order, **overrides))
    return pd.DataFrame(rows)


def test_breakdown_scenario_identifies_painting():
    df = generate_scenario("breakdown", seed=42)
    cap = calculate_capacity(df)
    res = detect_bottleneck(df, cap)

    assert isinstance(res, BottleneckResult)
    assert res.primary_bottleneck == "Painting"
    assert res.has_sufficient_evidence is True
    assert res.confidence_score >= 75
    assert res.confidence_label == "High"


def test_slow_tooling_scenario_identifies_welding():
    df = generate_scenario("slow_tooling", seed=42)
    cap = calculate_capacity(df)
    res = detect_bottleneck(df, cap)

    assert res.primary_bottleneck == "Welding"
    assert res.has_sufficient_evidence is True
    assert res.confidence_score >= 75
    assert res.confidence_label == "High"


def test_under_capacity_scenario_identifies_painting():
    df = generate_scenario("under_capacity", seed=42)
    cap = calculate_capacity(df)
    res = detect_bottleneck(df, cap)

    assert res.primary_bottleneck == "Painting"
    assert res.has_sufficient_evidence is True
    assert res.confidence_score >= 75
    assert res.confidence_label == "High"


def test_queue_trend_increasing_stable_and_decreasing():
    inc = _analyze_queue_trend(np.array([10, 15, 22, 28, 35, 42], dtype=float))
    assert inc.direction == "increasing"
    assert inc.is_significant is True
    assert inc.slope > 0

    # Small random fluctuations around 20 should be classified as stable
    stable = _analyze_queue_trend(np.array([20, 21, 19, 20, 21, 20], dtype=float))
    assert stable.direction == "stable"
    assert stable.is_significant is False

    dec = _analyze_queue_trend(np.array([50, 42, 35, 28, 20, 12], dtype=float))
    assert dec.direction == "decreasing"
    assert dec.is_significant is True
    assert dec.slope < 0


def test_utilization_upstream_blocking_and_downstream_starvation_evidence():
    def stage_fn(s_idx, name):
        if name == "Cutting":
            return {"machines": 2, "rated_rate": 60.0, "units_processed": 700, "queue_end": 10}
        if name == "Welding":
            # Preceding stage to Painting: high blocking
            return {
                "machines": 2,
                "rated_rate": 60.0,
                "blocked_min": 80.0,
                "units_processed": 650,
                "queue_end": 15,
            }
        if name == "Painting":
            # Bottleneck: 1 machine, high utilization >= 90%, growing queue
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 24.0,
                "units_processed": 440,
                "defects": 4,
                "queue_end": 20 + s_idx * 15,
            }
        # Assembly: downstream of Painting, high starvation
        return {
            "machines": 2,
            "rated_rate": 60.0,
            "starved_min": 90.0,
            "units_processed": 430,
            "queue_end": 5,
        }

    df = _build_line_df(6, stage_fn)
    cap = calculate_capacity(df)
    res = detect_bottleneck(df, cap)

    painting = res.get_stage("Painting")
    assert painting is not None
    assert painting.utilization_evidence == "strong"
    assert painting.queue_trend_direction == "increasing"
    assert painting.queue_trend_significant is True
    assert painting.has_upstream_blocking is True
    assert painting.has_downstream_starvation is True
    assert painting.score == 100
    assert res.primary_bottleneck == "Painting"


def test_victim_stage_downgraded_in_favor_of_true_constraint():
    def stage_fn(s_idx, name):
        if name == "Cutting":
            # Lowest effective capacity due to severe downtime, but heavily starved and low util
            return {
                "machines": 1,
                "rated_rate": 50.0,
                "downtime_min": 180.0,
                "starved_min": 120.0,
                "units_processed": 150,
                "defects": 5,
                "queue_end": 5,
            }
        if name == "Welding":
            # True constraint: high utilization, growing queue, downstream starvation
            return {
                "machines": 1,
                "rated_rate": 55.0,
                "downtime_min": 24.0,
                "units_processed": 410,
                "defects": 5,
                "queue_end": 20 + s_idx * 12,
            }
        if name == "Painting":
            return {
                "machines": 2,
                "rated_rate": 60.0,
                "starved_min": 80.0,
                "units_processed": 400,
                "queue_end": 5,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 400, "queue_end": 5}

    df = _build_line_df(6, stage_fn)
    cap = calculate_capacity(df)
    res = detect_bottleneck(df, cap)

    cutting = res.get_stage("Cutting")
    assert cutting is not None
    assert cutting.is_possible_victim is True
    assert cutting.victim_reason is not None
    assert any(v.stage == "Cutting" for v in res.possible_victim_stages)
    assert res.primary_bottleneck == "Welding"


def test_secondary_constraints_within_10_percent_only():
    def stage_fn(s_idx, name):
        if name == "Cutting":
            return {"machines": 2, "rated_rate": 60.0, "units_processed": 400}  # eff ~112
        if name == "Welding":
            # ~5% above Painting -> should be secondary constraint
            return {"machines": 1, "rated_rate": 63.0, "units_processed": 400}
        if name == "Painting":
            # Primary bottleneck
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "units_processed": 440,
                "queue_end": 10 + s_idx * 10,
            }
        # Assembly: much higher capacity -> NOT secondary constraint
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 400}

    df = _build_line_df(6, stage_fn)
    cap = calculate_capacity(df)
    res = detect_bottleneck(df, cap)

    assert res.primary_bottleneck == "Painting"
    sec_names = [s.stage for s in res.secondary_constraints]
    assert sec_names == ["Welding"]
    assert 0.0 < res.secondary_constraints[0].pct_above_primary <= 10.0


def test_confidence_score_boundaries_and_labels():
    assert _confidence_label(100) == "High"
    assert _confidence_label(75) == "High"
    assert _confidence_label(74) == "Medium"
    assert _confidence_label(50) == "Medium"
    assert _confidence_label(49) == "Low"
    assert _confidence_label(0) == "Low"


def test_insufficient_or_conflicting_evidence_warns():
    def stage_fn(s_idx, name):
        # All stages have low utilization (<50%), flat queues, no blocking/starvation
        rate = 50.0 if name == "Painting" else 60.0
        return {
            "machines": 1,
            "rated_rate": rate,
            "downtime_min": 20.0,
            "units_processed": 150,
            "defects": 2,
            "queue_end": 10,
        }

    df = _build_line_df(6, stage_fn)
    cap = calculate_capacity(df)
    res = detect_bottleneck(df, cap)

    assert res.has_sufficient_evidence is False
    assert res.confidence_label == "Low"
    assert len(res.warnings) > 0


def test_invalid_inputs_raise_errors():
    df = generate_scenario("breakdown", seed=42)
    cap = calculate_capacity(df)

    bad_df = df.drop(columns=["units_processed"])
    with pytest.raises(DataValidationError):
        detect_bottleneck(bad_df, cap)

    empty_cap = LineCapacityResult(stages=[], shift_count=0, total_scheduled_hours=0.0)
    with pytest.raises(ValueError):
        detect_bottleneck(df, empty_cap)


def test_natural_shift_ordering_for_queue_trend():
    """Shift 1, Shift 2, ..., Shift 10 on the same date must sort naturally."""
    stages = [("Cutting", 1), ("Welding", 2), ("Painting", 3), ("Assembly", 4)]
    rows = []
    # Provide in reverse/shuffled order so lexicographical sorting would misorder Shift 10 before Shift 2
    for shift_num in [10, 2, 1, 9, 3, 8, 4, 7, 5, 6]:
        shift_id = f"Shift {shift_num}"
        for name, order in stages:
            q = 10 + shift_num * 10 if name == "Painting" else 10
            units = 440 if name == "Painting" else 600
            machines = 1 if name == "Painting" else 2
            rows.append(
                _make_row(
                    "2026-11-23",
                    shift_id,
                    name,
                    order,
                    machines=machines,
                    units_processed=units,
                    queue_end=q,
                )
            )
    df = pd.DataFrame(rows)
    cap = calculate_capacity(df)
    res = detect_bottleneck(df, cap)

    painting = res.get_stage("Painting")
    assert painting is not None
    assert painting.queue_trend_direction == "increasing"
    assert painting.queue_trend_slope == pytest.approx(10.0)


def test_secondary_constraints_never_include_lower_capacity_or_negative_pct():
    """After a victim downgrade, secondary constraints must have >= primary capacity and pct >= 0."""
    def stage_fn(s_idx, name):
        if name == "Cutting":
            # Lowest capacity, victim stage (high starvation, low util)
            return {
                "machines": 1,
                "rated_rate": 40.0,
                "downtime_min": 120.0,
                "starved_min": 120.0,
                "units_processed": 150,
                "defects": 5,
                "queue_end": 5,
            }
        if name == "Welding":
            # Non-victim with lower capacity than Painting, but moderate util (score 10)
            return {
                "machines": 1,
                "rated_rate": 55.0,
                "downtime_min": 24.0,
                "units_processed": 360,
                "defects": 5,
                "queue_end": 10,
            }
        if name == "Painting":
            # Slightly higher capacity than Welding, but strongest constraint evidence (score 50)
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 24.0,
                "units_processed": 440,
                "defects": 5,
                "queue_end": 20 + s_idx * 15,
            }
        return {"machines": 1, "rated_rate": 62.0, "units_processed": 400, "queue_end": 5}

    df = _build_line_df(6, stage_fn)
    cap = calculate_capacity(df)
    res = detect_bottleneck(df, cap)

    assert res.primary_bottleneck == "Painting"
    for sc in res.secondary_constraints:
        assert sc.effective_capacity >= res.effective_capacity
        assert sc.pct_above_primary >= 0.0
    assert all(sc.stage != "Welding" for sc in res.secondary_constraints)
    assert any(sc.stage == "Assembly" for sc in res.secondary_constraints)

