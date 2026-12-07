"""Unit and integration tests for the Phase 5 recommendation engine (src/fixes.py)."""

import pandas as pd
import pytest

from src.capacity import LineCapacityResult, calculate_capacity
from src.detection import BottleneckResult, detect_bottleneck
from src.fixes import RecommendationResult, recommend_fixes
from src.generator import SCENARIOS, generate_scenario
from src.rootcause import analyze_root_cause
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


def test_breakdown_scenario_recommends_maintenance_first():
    df = generate_scenario("breakdown", seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=SCENARIOS["breakdown"].demand_per_hr)
    res = recommend_fixes(df, cap, det, rc)

    assert isinstance(res, RecommendationResult)
    assert res.primary_bottleneck == "Painting"
    assert res.dominant_cause == "Downtime"
    assert res.is_tentative is False
    assert len(res.recommendations) > 0
    assert res.recommendations[0].category == "Downtime"
    assert res.recommendations[0].relevance_tier == "Dominant Cause"
    assert res.recommendations[0].target_stage == "Painting"


def test_slow_tooling_scenario_recommends_tooling_first():
    df = generate_scenario("slow_tooling", seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=SCENARIOS["slow_tooling"].demand_per_hr)
    res = recommend_fixes(df, cap, det, rc)

    assert res.primary_bottleneck == "Welding"
    assert res.dominant_cause == "Slow Processing"
    assert res.recommendations[0].category == "Slow Processing"
    assert res.recommendations[0].target_stage == "Welding"


def test_under_capacity_scenario_recommends_capacity_expansion_first():
    df = generate_scenario("under_capacity", seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=SCENARIOS["under_capacity"].demand_per_hr)
    res = recommend_fixes(df, cap, det, rc)

    assert res.primary_bottleneck == "Painting"
    assert res.dominant_cause == "Structural Under-Capacity"
    assert res.recommendations[0].category == "Structural Under-Capacity"
    # Secondary causes (Downtime, Slow Processing, Quality Loss) also produce secondary recs
    categories = {r.category for r in res.recommendations}
    assert "Downtime" in categories
    assert "Slow Processing" in categories


def test_quality_loss_case_recommends_quality_fixes_first():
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
    res = recommend_fixes(df, cap, det, rc)

    assert res.dominant_cause == "Quality Loss"
    assert res.recommendations[0].category == "Quality Loss"


def test_starvation_and_blocking_require_corresponding_evidence():
    # Case 1: No starvation or blocking on bottleneck -> excluded
    def fn_clean(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 96.0,
                "units_processed": 360,
                "queue_end": 10 + s_idx * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 360}

    df_clean = _build_line_df(6, fn_clean)
    cap_c = calculate_capacity(df_clean)
    det_c = detect_bottleneck(df_clean, cap_c)
    rc_c = analyze_root_cause(df_clean, cap_c, det_c, demand_per_hr=50.0)
    res_clean = recommend_fixes(df_clean, cap_c, det_c, rc_c)
    assert all(r.category not in ("Starvation", "Blocking") for r in res_clean.recommendations)

    # Case 2: Both starvation and blocking present -> included as Material Flow
    def fn_flow(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 96.0,
                "starved_min": 40.0,
                "blocked_min": 40.0,
                "units_processed": 300,
                "queue_end": 10 + s_idx * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 300}

    df_flow = _build_line_df(6, fn_flow)
    cap_f = calculate_capacity(df_flow)
    det_f = detect_bottleneck(df_flow, cap_f)
    rc_f = analyze_root_cause(df_flow, cap_f, det_f, demand_per_hr=50.0)
    res_flow = recommend_fixes(df_flow, cap_f, det_f, rc_f)
    flow_cats = {r.category for r in res_flow.recommendations}
    assert "Starvation" in flow_cats
    assert "Blocking" in flow_cats


def test_missing_demand_excludes_structural_recommendations():
    df = generate_scenario("under_capacity", seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=None)
    res = recommend_fixes(df, cap, det, rc)

    assert all(r.category != "Structural Under-Capacity" for r in res.recommendations)
    assert any(e.category == "Structural Under-Capacity" for e in res.excluded_fixes)


def test_no_significant_loss_produces_no_recommendations():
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
    res = recommend_fixes(df, cap, det, rc)

    assert res.recommendations == []
    assert any("no significant operational loss" in w.lower() for w in res.warnings)


def test_weak_detection_marks_recommendations_tentative():
    def fn(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 50.0,
                "downtime_min": 48.0,  # 5.0 u/hr downtime, but low util (<50%) & flat queue
                "units_processed": 150,
                "defects": 0,
                "queue_end": 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 150}

    df = _build_line_df(6, fn)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=None)
    res = recommend_fixes(df, cap, det, rc)

    assert det.has_sufficient_evidence is False
    assert res.is_tentative is True
    assert len(res.recommendations) > 0
    assert all(r.is_tentative for r in res.recommendations)


def test_ranking_is_deterministic():
    df = generate_scenario("breakdown", seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=80.0)

    res1 = recommend_fixes(df, cap, det, rc)
    res2 = recommend_fixes(df, cap, det, rc)
    assert [r.fix_id for r in res1.recommendations] == [r.fix_id for r in res2.recommendations]
    assert [r.relevance_score for r in res1.recommendations] == [
        r.relevance_score for r in res2.recommendations
    ]


def test_invalid_inputs_raise_errors():
    df = generate_scenario("breakdown", seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=80.0)

    with pytest.raises(DataValidationError):
        recommend_fixes(df.drop(columns=["stage"]), cap, det, rc)

    empty_cap = LineCapacityResult(stages=[], shift_count=0, total_scheduled_hours=0.0)
    with pytest.raises(ValueError):
        recommend_fixes(df, empty_cap, det, rc)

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
        recommend_fixes(df, cap, bad_det, rc)


def test_starvation_and_blocking_at_painting_target_adjacent_stages_and_buffers():
    def fn_flow(s_idx, name):
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 96.0,
                "starved_min": 60.0,
                "blocked_min": 60.0,
                "units_processed": 280,
                "queue_end": 10 + s_idx * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 280}

    df = _build_line_df(6, fn_flow)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=50.0)
    res = recommend_fixes(df, cap, det, rc)

    by_id = {r.fix_id: r for r in res.recommendations}
    # Starvation at Painting -> Welding or Welding -> Painting Buffer
    assert by_id["st_upstream_avail"].target_stage == "Welding"
    assert by_id["st_upstream_sched"].target_stage == "Welding"
    assert by_id["st_buffer_policy"].target_stage == "Welding → Painting Buffer"

    # Blocking at Painting -> Assembly, Painting -> Assembly Buffer, or Welding (release)
    assert by_id["bl_downstream_cap"].target_stage == "Assembly"
    assert by_id["bl_buffer_cap"].target_stage == "Painting → Assembly Buffer"
    assert by_id["bl_release_sched"].target_stage == "Welding"

    # Material-flow fixes must not target Painting itself
    for fix_id in (
        "st_upstream_avail",
        "st_upstream_sched",
        "st_buffer_policy",
        "bl_downstream_cap",
        "bl_buffer_cap",
        "bl_release_sched",
    ):
        assert by_id[fix_id].target_stage != "Painting"


def test_first_stage_starvation_and_last_stage_blocking_boundary_handling():
    # First stage (Cutting) is bottleneck with starvation
    def fn_first(s_idx, name):
        if name == "Cutting":
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 96.0,
                "starved_min": 60.0,
                "units_processed": 300,
                "queue_end": 10 + s_idx * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 300}

    df_first = _build_line_df(6, fn_first)
    cap1 = calculate_capacity(df_first)
    det1 = detect_bottleneck(df_first, cap1)
    rc1 = analyze_root_cause(df_first, cap1, det1, demand_per_hr=50.0)
    res1 = recommend_fixes(df_first, cap1, det1, rc1)

    assert res1.primary_bottleneck == "Cutting"
    assert all(r.category != "Starvation" for r in res1.recommendations)
    assert any(
        e.category == "Starvation" and "No upstream stage precedes Cutting" in e.reason
        for e in res1.excluded_fixes
    )

    # Last stage (Assembly) is bottleneck with blocking
    def fn_last(s_idx, name):
        if name == "Assembly":
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 96.0,
                "blocked_min": 60.0,
                "units_processed": 300,
                "queue_end": 10 + s_idx * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 300}

    df_last = _build_line_df(6, fn_last)
    cap2 = calculate_capacity(df_last)
    det2 = detect_bottleneck(df_last, cap2)
    rc2 = analyze_root_cause(df_last, cap2, det2, demand_per_hr=50.0)
    res2 = recommend_fixes(df_last, cap2, det2, rc2)

    assert res2.primary_bottleneck == "Assembly"
    assert all(r.fix_id not in ("bl_downstream_cap", "bl_buffer_cap") for r in res2.recommendations)
    assert any(
        e.fix_id == "bl_downstream_cap" and "No downstream stage follows Assembly" in e.reason
        for e in res2.excluded_fixes
    )
    # Upstream release scheduling at Painting is still valid when Assembly is blocked
    by_id2 = {r.fix_id: r for r in res2.recommendations}
    assert by_id2["bl_release_sched"].target_stage == "Painting"

