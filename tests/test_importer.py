"""Unit and integration tests for the Phase 7.2 data importer (src/importer.py)."""

import io
from pathlib import Path

import pandas as pd
import pytest

from src.generator import generate_scenario
from src.importer import (
    ImportOptions,
    ImportResult,
    import_csv,
    import_production_data,
    suggest_column_mapping,
)


def _alias_df() -> pd.DataFrame:
    base = generate_scenario("breakdown", days=2)  # 6 shifts x 4 stages
    return base.rename(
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
            "std_cycle_sec": "Standard_Cycle",
            "actual_cycle_sec": "Actual_Cycle",
            "queue_end": "Queue",
        }
    )


def test_automatic_alias_mapping_succeeds():
    df = _alias_df()
    res = import_production_data(df)

    assert isinstance(res, ImportResult)
    assert res.ok is True and res.data is not None and res.profile is not None
    assert res.profile.has_cycle_times is True
    assert res.profile.has_defects is True
    assert res.profile.has_queue_end is True
    assert len(res.data) == len(df)


def test_manual_column_mapping_and_unknown_columns():
    df = generate_scenario("breakdown", days=2).rename(
        columns={"shift_date": "Custom_Dt", "stage": "Custom_Stage"}
    )
    df["Operator_Notes"] = "ok"

    suggestion = suggest_column_mapping(df.columns)
    assert "Custom_Dt" in suggestion.unmapped_columns
    assert "Operator_Notes" in suggestion.unmapped_columns

    manual = dict(suggestion.suggested_mapping)
    manual["Custom_Dt"] = "shift_date"
    manual["Custom_Stage"] = "stage"

    res = import_production_data(df, column_mapping=manual)
    assert res.ok is True
    assert "Operator_Notes" in res.unmapped_columns
    assert any("Unmapped source column(s) ignored" in w for w in res.warnings)


def test_ambiguous_mapping_rejected_unless_explicitly_resolved():
    df = _alias_df()
    df["Work_Date"] = df["Date"]  # Two columns match shift_date

    res = import_production_data(df)
    assert res.ok is False
    assert "shift_date" in res.ambiguous_targets
    assert any("Ambiguous column mapping" in e for e in res.errors)

    # Resolving explicitly succeeds
    sugg = suggest_column_mapping(df.columns)
    manual = dict(sugg.suggested_mapping)
    manual["Date"] = "shift_date"
    res2 = import_production_data(df, column_mapping=manual)
    assert res2.ok is True


def test_date_formats_and_ambiguous_dates():
    base = generate_scenario("breakdown", days=2)

    # Unambiguous DD/MM/YYYY (day 23, 24 > 12)
    df_dmy = base.copy()
    df_dmy["shift_date"] = pd.to_datetime(df_dmy["shift_date"]).dt.strftime("%d/%m/%Y")
    res_dmy = import_production_data(df_dmy)
    assert res_dmy.ok is True
    assert any("DD/MM/YYYY" in c for c in res_dmy.conversions_applied)

    # Unambiguous MM/DD/YYYY (day 23, 24 > 12 in second position)
    df_mdy = base.copy()
    df_mdy["shift_date"] = pd.to_datetime(df_mdy["shift_date"]).dt.strftime("%m/%d/%Y")
    res_mdy = import_production_data(df_mdy)
    assert res_mdy.ok is True
    assert any("MM/DD/YYYY" in c for c in res_mdy.conversions_applied)

    # Timestamp strings
    df_ts = base.copy()
    df_ts["shift_date"] = df_ts["shift_date"].astype(str) + " 06:00:00"
    res_ts = import_production_data(df_ts)
    assert res_ts.ok is True
    assert any("timestamp" in c.lower() for c in res_ts.conversions_applied)

    # Ambiguous slash dates (all <= 12, e.g. 01/02/2026 and 02/02/2026)
    df_amb = base.copy()
    df_amb["shift_date"] = df_amb["shift_date"].replace(
        {"2026-11-23": "01/02/2026", "2026-11-24": "02/02/2026"}
    )
    res_amb = import_production_data(df_amb)
    assert res_amb.ok is False
    assert any("Ambiguous slash-separated dates" in e for e in res_amb.errors)

    # Explicitly selecting DD/MM/YYYY resolves ambiguity
    res_resolved = import_production_data(df_amb, options=ImportOptions(date_format="DD/MM/YYYY"))
    assert res_resolved.ok is True


def test_downtime_hours_and_cycle_minutes_conversions():
    df = generate_scenario("breakdown", days=2)
    expected_down = df["downtime_min"].copy()
    expected_std_cyc = df["std_cycle_sec"].copy()
    expected_act_cyc = df["actual_cycle_sec"].copy()

    df["downtime_min"] = df["downtime_min"] / 60.0
    df["std_cycle_sec"] = df["std_cycle_sec"] / 60.0
    df["actual_cycle_sec"] = df["actual_cycle_sec"] / 60.0

    res = import_production_data(
        df,
        options=ImportOptions(downtime_unit="hours", cycle_time_unit="minutes"),
    )
    assert res.ok is True and res.data is not None
    assert res.data["downtime_min"].sum() == pytest.approx(expected_down.sum(), rel=1e-4)
    assert res.data["std_cycle_sec"].sum() == pytest.approx(expected_std_cyc.sum(), rel=1e-4)
    assert res.data["actual_cycle_sec"].sum() == pytest.approx(expected_act_cyc.sum(), rel=1e-4)


def test_good_units_derives_defects_and_rejects_excess():
    df = generate_scenario("breakdown", days=2)
    expected_defects = df["defects"].copy()
    df["Good_Units"] = df["units_processed"] - df["defects"]
    df = df.drop(columns=["defects"])

    res = import_production_data(df)
    assert res.ok is True and res.data is not None and res.profile is not None
    assert res.profile.has_defects is True
    assert res.data["defects"].sum() == int(expected_defects.sum())
    assert any("Derived defects" in c for c in res.conversions_applied)

    # Good_Units > units_processed must fail
    bad = df.copy()
    bad.loc[0, "Good_Units"] = int(bad.loc[0, "units_processed"]) + 5
    res_bad = import_production_data(bad)
    assert res_bad.ok is False
    assert any("good_units cannot exceed units_processed" in e for e in res_bad.errors)


def test_missing_optional_measurements_preserved_as_unavailable():
    df = _alias_df().drop(columns=["Queue", "Standard_Cycle", "Actual_Cycle", "starved_min", "blocked_min"])
    res = import_production_data(df)

    assert res.ok is True and res.profile is not None and res.data is not None
    assert res.profile.has_queue_end is False
    assert res.profile.has_cycle_times is False
    assert res.profile.has_starvation is False
    assert res.profile.has_blocking is False
    assert res.data["queue_end"].isna().all()


def test_duplicate_stage_shift_records_rejected_clearly():
    df = generate_scenario("breakdown", days=2)
    dup_df = pd.concat([df, df.iloc[[0]]], ignore_index=True)

    res = import_production_data(dup_df)
    assert res.ok is False
    assert any("aggregation is not supported yet" in e for e in res.errors)


def test_invalid_manual_mappings_rejected():
    df = generate_scenario("breakdown", days=2)

    res_bad_target = import_production_data(df, column_mapping={"shift_date": "not_a_col"})
    assert res_bad_target.ok is False
    assert any("Invalid mapping target" in e for e in res_bad_target.errors)

    res_dup_target = import_production_data(
        df, column_mapping={"shift_date": "stage", "stage": "stage"}
    )
    assert res_dup_target.ok is False
    assert any("Duplicate mapping target" in e for e in res_dup_target.errors)

    res_missing_src = import_production_data(df, column_mapping={"missing_src": "shift_date"})
    assert res_missing_src.ok is False
    assert any("does not exist" in e for e in res_missing_src.errors)


def test_existing_canonical_csv_import_works():
    sample_path = Path("data/sample_breakdown.csv")
    res = import_csv(sample_path)
    assert res.ok is True and res.data is not None and res.profile is not None
    assert len(res.data) == 168

    empty_res = import_csv(io.StringIO(""))
    assert empty_res.ok is False


def test_excessive_column_count_rejected():
    from src.importer import MAX_COLUMNS

    wide_df = pd.DataFrame({f"col_{i}": [1] for i in range(MAX_COLUMNS + 5)})
    res = import_production_data(wide_df)
    assert res.ok is False
    assert any("Too many columns" in e for e in res.errors)
