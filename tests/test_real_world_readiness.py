"""End-to-end real-world readiness and data-quality tests (Phases 7.3-7.7)."""

import pandas as pd
import pytest

from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.economics import FinancialInputs, estimate_financial_impact
from src.fixes import recommend_fixes
from src.generator import SCENARIOS, generate_scenario
from src.importer import ImportOptions, import_production_data
from src.quality import DataQualityReport, assess_data_quality
from src.rootcause import analyze_root_cause
from src.schema import MANDATORY_COLUMNS, validate
from src.simulator import simulate_fix


def test_data_quality_report_grades_and_completeness():
    # Complete 15-col dataset -> High grade, 100% completeness
    full_df = generate_scenario("breakdown", days=3)  # 9 shifts
    full_val = validate(full_df)
    dq_full = assess_data_quality(full_val)
    assert isinstance(dq_full, DataQualityReport)
    assert dq_full.quality_grade == "High"
    assert dq_full.completeness_pct == pytest.approx(100.0)
    assert dq_full.missing_signals == ()

    # Missing 2 optional columns -> Moderate grade
    mod_df = full_df.drop(columns=["starved_min", "blocked_min"])
    dq_mod = assess_data_quality(validate(mod_df))
    assert dq_mod.quality_grade == "Moderate"
    assert dq_mod.missing_signals == ("starvation", "blocking")

    # Mandatory-only dataset (missing 6 optional columns) -> Limited grade, 60% completeness
    lim_df = full_df[MANDATORY_COLUMNS].copy()
    dq_lim = assess_data_quality(validate(lim_df))
    assert dq_lim.quality_grade == "Limited"
    assert dq_lim.completeness_pct == pytest.approx(60.0)
    assert len(dq_lim.missing_signals) == 5


def test_mandatory_only_dataset_runs_full_pipeline_gracefully():
    full_df = generate_scenario("breakdown", days=3)
    mandatory_df = full_df[MANDATORY_COLUMNS].copy()

    imp = import_production_data(mandatory_df)
    assert imp.ok is True and imp.data is not None and imp.profile is not None

    cap = calculate_capacity(imp.data)
    for stage in cap.stages:
        assert stage.effective_capacity_measured is False
        assert stage.effective_capacity is None
        assert stage.available_capacity > 0.0
        assert stage.utilization is None
        assert stage.total_loss is None
        assert stage.performance is None
        assert stage.quality is None
        assert stage.good_throughput is None
        assert stage.speed_loss is None
        assert stage.quality_loss is None
        assert stage.starvation_loss_equiv_min is None
        assert stage.blocking_loss_equiv_min is None
        assert stage.avg_queue_end is None

    det = detect_bottleneck(imp.data, cap)
    assert det.primary_bottleneck is not None
    assert det.capacity_basis == "Available Capacity (Partial)"
    assert det.finding_tier != "Confirmed"
    assert det.effective_capacity is None
    assert det.utilization is None
    for s in det.stage_results:
        assert s.queue_trend_direction == "unavailable"
        assert s.queue_trend_slope is None

    rc = analyze_root_cause(imp.data, cap, det, demand_per_hr=80.0)
    assert rc.primary_analysis.effective_capacity is None
    assert rc.primary_analysis.downtime_loss >= 0.0
    assert rc.primary_analysis.speed_loss is None
    assert rc.primary_analysis.quality_loss is None
    assert rc.primary_analysis.total_operational_loss is None
    assert rc.primary_analysis.downtime_loss_pct is None

    fx = recommend_fixes(imp.data, cap, det, rc)
    assert all(r.category not in ("Slow Processing", "Quality Loss", "Starvation", "Blocking") for r in fx.recommendations)

    if fx.recommendations:
        sim = simulate_fix(imp.data, cap, det, fx.recommendations[0], demand_per_hr=80.0)
        assert sim.original_line_capacity is None
        assert sim.simulated_line_capacity is None
        assert sim.estimated_upper_bound_gain is None
        fin = estimate_financial_impact(sim, FinancialInputs(25.0, 4000.0, 20000.0))
        assert fin.is_quantifiable is False
        assert fin.annual_net_benefit is None


@pytest.mark.parametrize("missing_cols", [["defects"], ["std_cycle_sec", "actual_cycle_sec"]])
def test_partial_oee_missing_defects_or_cycle_times_never_fabricates_effective_capacity(
    missing_cols,
):
    partial_df = generate_scenario("breakdown", days=3).drop(columns=missing_cols)
    cap = calculate_capacity(partial_df)
    det = detect_bottleneck(partial_df, cap)
    rc = analyze_root_cause(partial_df, cap, det, demand_per_hr=80.0)
    fx = recommend_fixes(partial_df, cap, det, rc)

    for s in cap.stages:
        assert s.effective_capacity_measured is False
        assert s.effective_capacity is None
        assert s.utilization is None
        assert s.total_loss is None
        assert s.available_capacity > 0.0
        assert s.downtime_loss >= 0.0
        assert s.quality_loss is None

        if missing_cols == ["defects"]:
            assert s.performance is not None
            assert s.speed_loss is not None
            assert s.quality is None
        else:
            # Cycle times missing, defects available -> standalone quality is measurable,
            # but quality_loss (u/hr) must remain None (no assumed 100% performance).
            assert s.quality is not None
            assert s.performance is None
            assert s.speed_loss is None

    if missing_cols != ["defects"]:
        assert rc.primary_analysis.quality_loss is None
        assert rc.primary_analysis.total_operational_loss is None
        assert rc.primary_analysis.downtime_loss_pct is None
        assert rc.primary_analysis.downtime_loss >= 0.0
        assert rc.primary_analysis.dominant_cause != "Quality Loss" if hasattr(rc.primary_analysis, "dominant_cause") else True
        assert rc.dominant_cause != "Quality Loss"
        assert "Quality Loss" not in rc.secondary_causes
    else:
        assert rc.primary_analysis.speed_loss is not None
        assert rc.primary_analysis.total_operational_loss is None
        assert rc.primary_analysis.downtime_loss_pct is None

    assert det.capacity_basis == "Available Capacity (Partial)"
    assert det.finding_tier != "Confirmed"

    if fx.recommendations:
        sim = simulate_fix(partial_df, cap, det, fx.recommendations[0], demand_per_hr=80.0)
        assert sim.simulated_line_capacity is None
        fin = estimate_financial_impact(sim, FinancialInputs(25.0, 4000.0, 20000.0))
        assert fin.is_quantifiable is False


def test_detection_finding_tiers_confirmed_likely_insufficient():
    # Breakdown scenario -> Confirmed
    df_bd = generate_scenario("breakdown", seed=42)
    det_bd = detect_bottleneck(df_bd, calculate_capacity(df_bd))
    assert det_bd.finding_tier == "Confirmed"

    # Healthy low-utilization line -> Insufficient Evidence
    stages = [("Cutting", 1), ("Welding", 2), ("Painting", 3), ("Assembly", 4)]
    rows = []
    for s_idx in range(6):
        day = 23 + (s_idx // 3)
        for name, order in stages:
            rows.append(
                {
                    "shift_date": f"2026-11-{day:02d}",
                    "shift_id": f"S{(s_idx % 3) + 1}",
                    "stage": name,
                    "stage_order": order,
                    "machines": 1,
                    "rated_rate": 50.0 if name == "Painting" else 60.0,
                    "scheduled_min": 480.0,
                    "downtime_min": 0.0,
                    "units_processed": 150,
                    "queue_end": 10,
                }
            )
    df_healthy = pd.DataFrame(rows)
    cap_h = calculate_capacity(df_healthy)
    det_h = detect_bottleneck(df_healthy, cap_h)
    assert det_h.finding_tier == "Insufficient Evidence"


def test_factory_export_with_units_and_good_units_end_to_end():
    raw = generate_scenario("slow_tooling", seed=42).copy()
    raw["Good_Units"] = raw["units_processed"] - raw["defects"]
    raw = raw.drop(columns=["defects"])
    raw["downtime_min"] = raw["downtime_min"] / 60.0
    raw["std_cycle_sec"] = raw["std_cycle_sec"] / 60.0
    raw["actual_cycle_sec"] = raw["actual_cycle_sec"] / 60.0
    raw["shift_date"] = pd.to_datetime(raw["shift_date"]).dt.strftime("%d/%m/%Y")
    raw = raw.rename(
        columns={
            "shift_date": "Date",
            "shift_id": "Shift",
            "stage": "Process",
            "stage_order": "Position",
            "machines": "Machine_Count",
            "rated_rate": "Production_Rate",
            "scheduled_min": "Planned_Time",
            "downtime_min": "Breakdown_Time",
            "units_processed": "Total_Production",
            "std_cycle_sec": "Standard_Cycle",
            "actual_cycle_sec": "Actual_Cycle",
            "queue_end": "Queue",
        }
    )

    imp = import_production_data(
        raw,
        options=ImportOptions(
            date_format="DD/MM/YYYY",
            downtime_unit="hours",
            cycle_time_unit="minutes",
        ),
    )
    assert imp.ok is True and imp.data is not None
    cap = calculate_capacity(imp.data)
    det = detect_bottleneck(imp.data, cap)
    rc = analyze_root_cause(imp.data, cap, det, demand_per_hr=SCENARIOS["slow_tooling"].demand_per_hr)
    fx = recommend_fixes(imp.data, cap, det, rc)
    sim = simulate_fix(imp.data, cap, det, fx.recommendations[0], demand_per_hr=80.0)
    fin = estimate_financial_impact(sim, FinancialInputs(25.0, 4000.0, 30000.0))

    assert det.primary_bottleneck == "Welding"
    assert rc.dominant_cause == "Slow Processing"
    assert fx.recommendations[0].category == "Slow Processing"
    assert sim.simulated_line_capacity > sim.original_line_capacity
    assert fin.is_quantifiable is True and fin.annual_net_benefit > 0.0
