"""Phase 8.2 benchmark validation tests against independent reference formulas."""

import pandas as pd
import pytest

from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.generator import SCENARIOS, generate_scenario
from src.rootcause import analyze_root_cause
from tests.benchmarks.reference_calculations import compute_reference_line


def _make_shift_rows(shifts: int, per_stage_fn) -> pd.DataFrame:
    stages = [("Cutting", 1), ("Welding", 2), ("Painting", 3), ("Assembly", 4)]
    rows = []
    for s_idx in range(shifts):
        day = 23 + (s_idx // 3)
        shift_id = f"S{(s_idx % 3) + 1}"
        shift_date = f"2026-11-{day:02d}"
        for name, order in stages:
            base = {
                "shift_date": shift_date,
                "shift_id": shift_id,
                "stage": name,
                "stage_order": order,
                "machines": 2,
                "rated_rate": 60.0,
                "scheduled_min": 480.0,
                "downtime_min": 24.0,
                "starved_min": 0.0,
                "blocked_min": 0.0,
                "std_cycle_sec": 60.0,
                "actual_cycle_sec": 60.0,
                "units_processed": 700,
                "defects": 14,
                "queue_end": 10,
            }
            base.update(per_stage_fn(s_idx, name))
            rows.append(base)
    return pd.DataFrame(rows)


def _assert_matches_reference(df: pd.DataFrame, *, has_cycle_times: bool = True, has_defects: bool = True):
    ref = compute_reference_line(df, has_cycle_times=has_cycle_times, has_defects=has_defects)
    cap = calculate_capacity(df)

    for stage_cap in cap.stages:
        r = ref[stage_cap.stage]
        assert stage_cap.rated_capacity == pytest.approx(r.rated_capacity, rel=1e-6)
        assert stage_cap.availability == pytest.approx(r.availability, rel=1e-6)
        assert stage_cap.gross_throughput == pytest.approx(r.gross_throughput, rel=1e-6)
        assert stage_cap.downtime_loss == pytest.approx(r.downtime_loss, rel=1e-6)

        if r.performance is None:
            assert stage_cap.performance is None
            assert stage_cap.speed_loss is None
        else:
            assert stage_cap.performance == pytest.approx(r.performance, rel=1e-6)
            assert stage_cap.speed_loss == pytest.approx(r.speed_loss, rel=1e-6)

        if r.quality is None:
            assert stage_cap.quality is None
            assert stage_cap.good_throughput is None
        else:
            assert stage_cap.quality == pytest.approx(r.quality, rel=1e-6)
            assert stage_cap.good_throughput == pytest.approx(r.good_throughput, rel=1e-6)

        if r.effective_capacity is None:
            assert stage_cap.effective_capacity is None
            assert stage_cap.utilization is None
            assert stage_cap.quality_loss is None
        else:
            assert stage_cap.effective_capacity == pytest.approx(r.effective_capacity, rel=1e-6)
            assert stage_cap.utilization == pytest.approx(r.utilization, rel=1e-6)
            assert stage_cap.quality_loss == pytest.approx(r.quality_loss, rel=1e-6)
    return cap


def test_benchmark_01_healthy_production_line():
    df = _make_shift_rows(
        6,
        lambda s_idx, name: {
            "machines": 1 if name == "Painting" else 2,
            "rated_rate": 60.0,
            "downtime_min": 0.0,
            "units_processed": 200,
            "defects": 0,
            "queue_end": 10,
        },
    )
    cap = _assert_matches_reference(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=None)
    assert det.finding_tier == "Insufficient Evidence"
    assert rc.dominant_cause == "No Significant Loss"


def test_benchmark_02_downtime_dominated_stage():
    df = _make_shift_rows(
        6,
        lambda s_idx, name: (
            {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 144.0,  # 30% downtime -> 42 u/hr eff cap
                "units_processed": 325,
                "defects": 3,
                "queue_end": 20 + s_idx * 12,
            }
            if name == "Painting"
            else {"units_processed": 325, "defects": 3}
        ),
    )
    cap = _assert_matches_reference(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=50.0)
    assert det.primary_bottleneck == "Painting"
    assert det.finding_tier == "Confirmed"
    assert rc.dominant_cause == "Downtime"


def test_benchmark_03_slow_processing_dominated_stage():
    df = _make_shift_rows(
        6,
        lambda s_idx, name: (
            {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 12.0,
                "std_cycle_sec": 60.0,
                "actual_cycle_sec": 90.0,  # perf = 2/3 -> eff ~38.6 u/hr
                "units_processed": 295,
                "defects": 3,
                "queue_end": 15 + s_idx * 12,
            }
            if name == "Welding"
            else {"units_processed": 295, "defects": 3}
        ),
    )
    cap = _assert_matches_reference(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=50.0)
    assert det.primary_bottleneck == "Welding"
    assert det.finding_tier == "Confirmed"
    assert rc.dominant_cause == "Slow Processing"


def test_benchmark_04_quality_dominated_stage():
    df = _make_shift_rows(
        6,
        lambda s_idx, name: (
            {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 12.0,
                "units_processed": 440,
                "defects": 110,  # 25% defects -> eff ~43.88 u/hr
                "queue_end": 15 + s_idx * 12,
            }
            if name == "Painting"
            else {"units_processed": 330, "defects": 3}
        ),
    )
    cap = _assert_matches_reference(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=50.0)
    assert det.primary_bottleneck == "Painting"
    assert rc.dominant_cause == "Quality Loss"


def test_benchmark_05_structural_under_capacity():
    df = _make_shift_rows(
        6,
        lambda s_idx, name: (
            {
                "machines": 1,
                "rated_rate": 50.0,  # below 80 u/hr demand
                "downtime_min": 12.0,
                "units_processed": 380,
                "defects": 4,
                "queue_end": 20 + s_idx * 15,
            }
            if name == "Painting"
            else {"units_processed": 380, "defects": 4}
        ),
    )
    cap = _assert_matches_reference(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=80.0)
    assert det.primary_bottleneck == "Painting"
    assert det.finding_tier == "Confirmed"
    assert rc.dominant_cause == "Structural Under-Capacity"


def test_benchmark_06_two_stages_nearly_equal_capacity():
    df = _make_shift_rows(
        6,
        lambda s_idx, name: (
            {
                "machines": 1,
                "rated_rate": 50.0,
                "downtime_min": 24.0,
                "units_processed": 370,
                "defects": 4,
                "queue_end": 15 + s_idx * 10,
            }
            if name == "Painting"
            else (
                {
                    "machines": 1,
                    "rated_rate": 51.0,
                    "downtime_min": 24.0,
                    "units_processed": 370,
                    "defects": 4,
                }
                if name == "Assembly"
                else {"units_processed": 370, "defects": 4}
            )
        ),
    )
    cap = _assert_matches_reference(df)
    det = detect_bottleneck(df, cap)
    assert det.primary_bottleneck == "Painting"
    assert any(sc.stage == "Assembly" for sc in det.secondary_constraints)


def test_benchmark_07_and_08_zero_downtime_and_zero_defects():
    df = _make_shift_rows(
        6,
        lambda s_idx, name: (
            {"downtime_min": 0.0, "defects": 0, "units_processed": 400}
            if name == "Cutting"
            else {"units_processed": 400, "defects": 4}
        ),
    )
    cap = _assert_matches_reference(df)
    cutting = cap.get_stage("Cutting")
    assert cutting is not None
    assert cutting.availability == pytest.approx(1.0)
    assert cutting.downtime_loss == pytest.approx(0.0)
    assert cutting.quality == pytest.approx(1.0)
    assert cutting.quality_loss == pytest.approx(0.0)


def test_benchmark_09_low_demand_line_not_confirmed():
    df = _make_shift_rows(
        6,
        lambda s_idx, name: {
            "machines": 2,
            "rated_rate": 60.0,
            "downtime_min": 24.0,
            "units_processed": 200,  # ~25 u/hr vs ~111 u/hr cap -> ~22% util
            "defects": 2,
            "queue_end": 5,
        },
    )
    cap = _assert_matches_reference(df)
    det = detect_bottleneck(df, cap)
    assert det.finding_tier == "Insufficient Evidence"
    assert det.has_sufficient_evidence is False


def test_benchmark_10_missing_optional_measurements():
    df = _make_shift_rows(
        6,
        lambda s_idx, name: {
            "machines": 1 if name == "Painting" else 2,
            "rated_rate": 60.0,
            "downtime_min": 48.0 if name == "Painting" else 12.0,
            "units_processed": 350,
        },
    ).drop(
        columns=["defects", "std_cycle_sec", "actual_cycle_sec", "starved_min", "blocked_min", "queue_end"]
    )
    cap = _assert_matches_reference(df, has_cycle_times=False, has_defects=False)
    det = detect_bottleneck(df, cap)
    assert det.capacity_basis == "Available Capacity (Partial)"
    assert det.finding_tier != "Confirmed"


@pytest.mark.parametrize("scenario_key", ["breakdown", "slow_tooling", "under_capacity"])
def test_benchmark_existing_synthetic_scenarios_match_reference(scenario_key):
    df = generate_scenario(scenario_key, seed=42)
    cap = _assert_matches_reference(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=SCENARIOS[scenario_key].demand_per_hr)
    assert det.finding_tier == "Confirmed"
    assert rc.dominant_cause in ("Downtime", "Slow Processing", "Structural Under-Capacity")
