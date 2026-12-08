"""End-to-end workflow integration tests across Phases 1-6 (P6.3 verification)."""

import io

import pandas as pd
import pytest

from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.economics import FinancialInputs, estimate_financial_impact
from src.fixes import recommend_fixes
from src.generator import SCENARIOS, generate_scenario
from src.rootcause import analyze_root_cause
from src.schema import load_csv
from src.simulator import simulate_fix


@pytest.mark.parametrize("scenario_key", ["breakdown", "slow_tooling", "under_capacity"])
def test_end_to_end_preloaded_scenarios_consistent(scenario_key):
    df = generate_scenario(scenario_key, seed=42)
    df_orig = df.copy(deep=True)
    demand = SCENARIOS[scenario_key].demand_per_hr

    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=demand)
    fx = recommend_fixes(df, cap, det, rc)
    sim = simulate_fix(df, cap, det, fx.recommendations[0], demand_per_hr=demand)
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

    pd.testing.assert_frame_equal(df, df_orig)
    assert fin.is_quantifiable is True
    assert fin.currency == "INR"
    assert fin.annual_net_benefit is not None and fin.annual_net_benefit > 0.0


def test_valid_and_invalid_custom_csv_upload_workflow():
    # Valid CSV upload via StringIO
    csv_text = generate_scenario("breakdown", seed=42).to_csv(index=False)
    valid_res = load_csv(io.StringIO(csv_text))
    assert valid_res.ok is True and valid_res.data is not None

    cap = calculate_capacity(valid_res.data)
    det = detect_bottleneck(valid_res.data, cap)
    # Missing demand
    rc = analyze_root_cause(valid_res.data, cap, det, demand_per_hr=None)
    assert rc.demand_available is False
    fx = recommend_fixes(valid_res.data, cap, det, rc)
    sim = simulate_fix(valid_res.data, cap, det, fx.recommendations[0], demand_per_hr=None)
    fin = estimate_financial_impact(
        sim,
        FinancialInputs(25.0, 4000.0, implementation_cost=10_000.0, currency="USD"),
    )
    assert fin.is_quantifiable is False
    assert fin.annual_net_benefit is None

    # Invalid CSV upload
    bad_res = load_csv(io.StringIO("shift_date,shift_id,stage\n2026-11-23,S1,Cutting\n"))
    assert bad_res.ok is False
    assert len(bad_res.errors) > 0


def test_no_significant_losses_produces_empty_recommendations():
    stages = [("Cutting", 1), ("Welding", 2), ("Painting", 3), ("Assembly", 4)]
    rows = []
    for s_idx in range(6):
        day = 23 + (s_idx // 3)
        shift_id = f"S{(s_idx % 3) + 1}"
        for name, order in stages:
            rows.append(
                {
                    "shift_date": f"2026-11-{day:02d}",
                    "shift_id": shift_id,
                    "stage": name,
                    "stage_order": order,
                    "machines": 1 if name == "Painting" else 2,
                    "rated_rate": 50.0 if name == "Painting" else 60.0,
                    "scheduled_min": 480.0,
                    "downtime_min": 0.0,
                    "starved_min": 0.0,
                    "blocked_min": 0.0,
                    "std_cycle_sec": 60.0,
                    "actual_cycle_sec": 60.0,
                    "units_processed": 300,
                    "defects": 0,
                    "queue_end": 10,
                }
            )
    df = pd.DataFrame(rows)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=None)
    fx = recommend_fixes(df, cap, det, rc)

    assert rc.dominant_cause == "No Significant Loss"
    assert fx.recommendations == []


def test_constraint_shift_without_diagnosed_shift_in_under_capacity():
    df = generate_scenario("under_capacity", seed=42)
    cap = calculate_capacity(df)
    det = detect_bottleneck(df, cap)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=80.0)
    fx = recommend_fixes(df, cap, det, rc)
    sim = simulate_fix(df, cap, det, fx.recommendations[0], demand_per_hr=80.0)

    assert sim.original_capacity_constraint == "Painting"
    assert sim.simulated_capacity_constraint == "Assembly"
    assert sim.capacity_constraint_shifted is True
    assert sim.original_diagnosed_bottleneck == "Painting"
    assert sim.simulated_diagnosed_bottleneck == "Painting"
    assert sim.diagnosed_bottleneck_shifted is False


def test_uploaded_dataset_id_fingerprint_and_widget_key_isolation():
    from app import _build_uploaded_dataset_id

    df1 = generate_scenario("breakdown", seed=42)
    df2 = generate_scenario("slow_tooling", seed=42)
    assert len(df1) == len(df2)

    id1_a = _build_uploaded_dataset_id("production.csv", df1)
    id1_b = _build_uploaded_dataset_id("production.csv", df1.copy(deep=True))
    id2 = _build_uploaded_dataset_id("production.csv", df2)

    # Identical contents -> stable identical ID
    assert id1_a == id1_b
    # Same filename & row count, different contents -> different IDs
    assert id1_a != id2

    # Dataset-specific simulation widget keys do not collide
    assert f"sim_rec_select_{id1_a}" != f"sim_rec_select_{id2}"
    assert f"sim_val_{id1_a}_dt_preventive_maint" != f"sim_val_{id2}_dt_preventive_maint"


def test_app_import_workflow_factory_canonical_ambiguous_and_manual():
    from app import import_uploaded_dataframe
    from src.importer import ImportOptions

    # 1. Canonical CSV works
    canon_df = generate_scenario("breakdown", days=2)
    res_canon, id_canon = import_uploaded_dataframe(canon_df, "canon.csv")
    assert res_canon.ok is True and res_canon.data is not None
    assert id_canon.startswith("upload_canon.csv_")

    # 2. Factory-style CSV with aliases, DD/MM/YYYY dates, and downtime in hours
    factory_df = canon_df.copy()
    factory_df["downtime_min"] = factory_df["downtime_min"] / 60.0
    factory_df["shift_date"] = pd.to_datetime(factory_df["shift_date"]).dt.strftime("%d/%m/%Y")
    factory_df = factory_df.rename(
        columns={
            "shift_date": "Date",
            "shift_id": "Shift",
            "stage": "Workstation",
            "stage_order": "Position",
            "machines": "Machine_Count",
            "rated_rate": "Production_Rate",
            "scheduled_min": "Planned_Time",
            "downtime_min": "Breakdown_Time",
            "units_processed": "Total_Production",
            "defects": "Scrap",
        }
    )
    res_factory, id_factory = import_uploaded_dataframe(
        factory_df,
        "factory.csv",
        options=ImportOptions(date_format="DD/MM/YYYY", downtime_unit="hours"),
    )
    assert res_factory.ok is True and res_factory.data is not None
    assert id_factory.startswith("upload_factory.csv_")
    cap = calculate_capacity(res_factory.data)
    det = detect_bottleneck(res_factory.data, cap)
    assert det.primary_bottleneck is not None

    # 3. Ambiguous mappings cannot reach the analysis pipeline
    amb_df = factory_df.copy()
    amb_df["Work_Date"] = amb_df["Date"]
    res_amb, id_amb = import_uploaded_dataframe(amb_df, "amb.csv")
    assert res_amb.ok is False and res_amb.data is None
    assert id_amb == "invalid_amb.csv"

    # 4. Invalid dates cannot reach the analysis pipeline
    bad_date_df = canon_df.copy()
    bad_date_df["shift_date"] = "not-a-date"
    res_bad_dt, _ = import_uploaded_dataframe(bad_date_df, "bad_dt.csv")
    assert res_bad_dt.ok is False and res_bad_dt.data is None

    # 5. Manual mapping + dataset ID collision protection preserved
    manual_df = canon_df.rename(columns={"stage": "Custom_Stage"})
    res_m1, id_m1 = import_uploaded_dataframe(
        manual_df,
        "same.csv",
        column_mapping={
            **{c: c for c in canon_df.columns if c != "stage"},
            "Custom_Stage": "stage",
        },
    )
    canon_df2 = generate_scenario("slow_tooling", days=2)
    res_m2, id_m2 = import_uploaded_dataframe(canon_df2, "same.csv")
    assert res_m1.ok is True and res_m2.ok is True
    assert id_m1 != id_m2


def test_oversized_upload_rejected_before_getvalue():
    from app import read_uploaded_csv_bytes
    from src.importer import MAX_UPLOAD_BYTES

    class _OversizedStub:
        size = MAX_UPLOAD_BYTES + 1024

        def getvalue(self):
            raise AssertionError("getvalue() must not be called for oversized uploads")

    raw, err = read_uploaded_csv_bytes(_OversizedStub())
    assert raw is None
    assert err is not None and err.ok is False
    assert any("upload limit" in e for e in err.errors)

    class _ValidStub:
        def __init__(self, payload: bytes):
            self._payload = payload
            self.size = len(payload)

        def getvalue(self) -> bytes:
            return self._payload

    ok_raw, ok_err = read_uploaded_csv_bytes(_ValidStub(b"a,b\n1,2\n"))
    assert ok_err is None and ok_raw == b"a,b\n1,2\n"
