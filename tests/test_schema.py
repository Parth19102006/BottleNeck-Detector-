"""Tests for src/schema.py."""
import io

import pandas as pd
import pytest

from src.generator import generate_scenario
from src.schema import (
    DataProfile,
    DataValidationError,
    MANDATORY_COLUMNS,
    OPTIONAL_COLUMNS,
    REQUIRED_COLUMNS,
    load_csv,
    validate,
)


@pytest.fixture
def good() -> pd.DataFrame:
    return generate_scenario("breakdown", days=3)  # 9 shifts x 4 stages


def errors_for(df) -> str:
    res = validate(df)
    assert not res.ok
    return " ".join(res.errors)


def test_valid_data_ok_and_typed(good):
    res = validate(good)
    assert res.ok and res.data is not None
    assert str(res.data["shift_date"].dtype).startswith("datetime64")
    assert res.data["machines"].dtype == "int64"
    assert res.data["shift_index"].nunique() == 9
    assert res.data["shift_index"].is_monotonic_increasing


def test_raise_if_invalid(good):
    good.loc[0, "machines"] = -1
    with pytest.raises(DataValidationError):
        validate(good).raise_if_invalid()


def test_missing_column(good):
    assert "Missing required column" in errors_for(good.drop(columns=["downtime_min"]))


def test_column_names_are_normalised(good):
    renamed = good.rename(columns={"shift_date": " Shift Date ", "queue_end": "QUEUE_END"})
    assert validate(renamed).ok


def test_extra_column_is_warning_only(good):
    good["notes"] = "x"
    res = validate(good)
    assert res.ok and any("unrecognised" in w for w in res.warnings)


def test_missing_value(good):
    good.loc[3, "defects"] = None
    msg = errors_for(good)
    assert "missing" in msg and "row 5" in msg  # index 3 -> spreadsheet row 5


def test_blank_string_counts_as_missing(good):
    good = good.astype(object)
    good.loc[2, "stage"] = "   "
    assert "missing" in errors_for(good)


def test_negative_value_rejected(good):
    good.loc[1, "downtime_min"] = -5
    assert "negative" in errors_for(good)


def test_zero_in_strictly_positive_column(good):
    good.loc[0, "machines"] = 0
    assert "greater than 0" in errors_for(good)


def test_non_numeric_value(good):
    good = good.astype(object)
    good.loc[0, "units_processed"] = "abc"
    assert "non-numeric" in errors_for(good)


def test_fractional_integer_column(good):
    good = good.astype(object)
    good.loc[0, "machines"] = 2.5
    assert "whole numbers" in errors_for(good)


@pytest.mark.parametrize("bad", ["23/11/2026", "2026-13-40", "yesterday"])
def test_invalid_dates(good, bad):
    good = good.astype(object)
    good.loc[0, "shift_date"] = bad
    assert "invalid date" in errors_for(good)


def test_date_out_of_range(good):
    good = good.astype(object)
    good.loc[:, "shift_date"] = "1850-01-01"
    assert "outside" in errors_for(good)


def test_stage_order_gap(good):
    good.loc[good.stage == "Assembly", "stage_order"] = 5
    assert "without gaps" in errors_for(good)


def test_stage_with_two_orders(good):
    good.loc[0, "stage_order"] = 2  # Cutting row claims position 2
    assert "several" in errors_for(good)


def test_stage_missing_from_a_shift(good):
    good = good.drop(index=5).reset_index(drop=True)
    assert "missing stage" in errors_for(good)


def test_duplicate_stage_rows(good):
    dup = pd.concat([good, good.iloc[[0]]], ignore_index=True)
    assert "Duplicate rows" in errors_for(dup)


def test_stage_names_differing_by_case(good):
    first_painting = good.index[good.stage == "Painting"][0]
    good.loc[first_painting, "stage"] = "painting"
    assert "upper/lower case" in errors_for(good)


def test_too_few_stages(good):
    assert "At least 2 stages" in errors_for(good[good.stage == "Cutting"])


def test_too_few_shifts(good):
    two = good[good.shift_id.isin(["S1"]) & (good.shift_date == good.shift_date.iloc[0])]
    assert "Only 1 shift" in errors_for(two)


def test_few_shifts_is_warning(good):
    res = validate(good.head(12 * 1))  # 3 shifts: valid but short
    assert res.ok and any("Trend signals" in w for w in res.warnings)


def test_defects_exceed_units(good):
    good.loc[0, "defects"] = good.loc[0, "units_processed"] + 1
    assert "defects is larger" in errors_for(good)


def test_downtime_exceeds_scheduled(good):
    good.loc[0, "downtime_min"] = 600
    assert "downtime_min is larger" in errors_for(good)


def test_idle_minutes_exceed_scheduled(good):
    good.loc[0, ["downtime_min", "starved_min", "blocked_min"]] = [200, 200, 200]
    assert "starved_min + blocked_min" in errors_for(good)


def test_impossible_overproduction(good):
    good.loc[0, "units_processed"] = 10_000_000
    assert "far above" in errors_for(good)


def test_scheduled_over_24h(good):
    good.loc[0, "scheduled_min"] = 2000
    assert "24 h" in errors_for(good)


def test_odd_cycle_time_is_warning(good):
    good.loc[0, "actual_cycle_sec"] = good.loc[0, "std_cycle_sec"] * 10
    res = validate(good)
    assert res.ok and any("actual_cycle_sec" in w for w in res.warnings)


def test_stage_with_no_output(good):
    good.loc[good.stage == "Cutting", ["units_processed", "defects"]] = 0
    assert "zero units_processed" in errors_for(good)


def test_all_errors_reported_together(good):
    good.loc[0, "defects"] = good.loc[0, "units_processed"] + 1
    good.loc[1, "downtime_min"] = 9999
    res = validate(good)
    assert len(res.errors) >= 2


def test_non_dataframe_input():
    assert not validate([1, 2, 3]).ok


# ----------------------------- load_csv ---------------------------------- #
def test_load_csv_from_buffer(good):
    res = load_csv(io.StringIO(good.to_csv(index=False)))
    assert res.ok


def test_load_csv_from_bytes_with_bom(good):
    raw = ("\ufeff" + good.to_csv(index=False)).encode("utf-8")
    assert load_csv(io.BytesIO(raw)).ok


def test_load_csv_missing_file():
    assert "not found" in " ".join(load_csv("/nonexistent/file.csv").errors).lower()


def test_load_csv_empty_file():
    assert "empty" in " ".join(load_csv(io.StringIO("")).errors).lower()


def test_load_csv_header_only():
    res = load_csv(io.StringIO(",".join(REQUIRED_COLUMNS) + "\n"))
    assert "no data rows" in " ".join(res.errors)


def test_load_csv_binary_garbage():
    res = load_csv(io.BytesIO(b"\xff\xfe\x00\x01\x80\x81garbage"))
    assert not res.ok


def test_load_csv_wrong_file_type():
    res = load_csv(io.StringIO("name,age\nAsha,20\n"))
    assert "Missing required column" in " ".join(res.errors)


def test_complete_dataset_data_profile_all_signals_available(good):
    res = validate(good)
    assert res.ok and res.profile is not None
    assert isinstance(res.profile, DataProfile)
    assert res.profile.has_cycle_times is True
    assert res.profile.has_defects is True
    assert res.profile.has_starvation is True
    assert res.profile.has_blocking is True
    assert res.profile.has_queue_end is True
    assert res.profile.shift_count == 9
    assert res.profile.granularity == "stage_shift"
    assert set(res.profile.available_signals) == {
        "capacity",
        "downtime",
        "gross_throughput",
        "cycle_times",
        "defects",
        "starvation",
        "blocking",
        "queue_end",
    }


def test_missing_optional_cycle_times_marked_unavailable_and_nan(good):
    partial = good.drop(columns=["std_cycle_sec", "actual_cycle_sec"])
    res = validate(partial)
    assert res.ok and res.data is not None and res.profile is not None
    assert res.profile.has_cycle_times is False
    assert "cycle_times" not in res.profile.available_signals
    assert res.data["std_cycle_sec"].isna().all()
    assert res.data["actual_cycle_sec"].isna().all()


def test_missing_optional_defects_marked_unavailable_and_nan(good):
    partial = good.drop(columns=["defects"])
    res = validate(partial)
    assert res.ok and res.data is not None and res.profile is not None
    assert res.profile.has_defects is False
    assert "defects" not in res.profile.available_signals
    assert res.data["defects"].isna().all()


def test_missing_optional_starvation_and_blocking_marked_unavailable(good):
    partial = good.drop(columns=["starved_min", "blocked_min"])
    res = validate(partial)
    assert res.ok and res.data is not None and res.profile is not None
    assert res.profile.has_starvation is False
    assert res.profile.has_blocking is False
    assert "starvation" not in res.profile.available_signals
    assert "blocking" not in res.profile.available_signals
    assert res.data["starved_min"].isna().all()
    assert res.data["blocked_min"].isna().all()


def test_missing_optional_queue_end_marked_unavailable(good):
    partial = good.drop(columns=["queue_end"])
    res = validate(partial)
    assert res.ok and res.data is not None and res.profile is not None
    assert res.profile.has_queue_end is False
    assert "queue_end" not in res.profile.available_signals
    assert res.data["queue_end"].isna().all()


def test_mandatory_only_dataset_passes_with_all_optional_unavailable(good):
    mandatory_only = good[MANDATORY_COLUMNS].copy()
    res = validate(mandatory_only)
    assert res.ok and res.data is not None and res.profile is not None
    for col in OPTIONAL_COLUMNS:
        assert res.data[col].isna().all()
    assert res.profile.available_signals == ("capacity", "downtime", "gross_throughput")


def test_actual_zero_values_in_optional_columns_remain_available(good):
    good = good.copy()
    good["defects"] = 0
    good["starved_min"] = 0.0
    good["blocked_min"] = 0.0
    good["queue_end"] = 0
    res = validate(good)
    assert res.ok and res.data is not None and res.profile is not None
    assert res.profile.has_defects is True
    assert res.profile.has_starvation is True
    assert res.profile.has_blocking is True
    assert res.profile.has_queue_end is True
    assert (res.data["defects"] == 0).all()
    assert (res.data["starved_min"] == 0.0).all()


def test_mandatory_only_canonical_df_revalidates_cleanly(good):
    mandatory_only = good[MANDATORY_COLUMNS].copy()
    first = validate(mandatory_only)
    assert first.ok and first.data is not None and first.profile is not None

    # Revalidate the canonical DataFrame returned by validate()
    second = validate(first.data)
    assert second.ok and second.data is not None and second.profile is not None
    assert second.profile.has_cycle_times is False
    assert second.profile.has_defects is False
    assert second.profile.has_starvation is False
    assert second.profile.has_blocking is False
    assert second.profile.has_queue_end is False
    assert second.profile.available_signals == ("capacity", "downtime", "gross_throughput")
    for col in OPTIONAL_COLUMNS:
        assert second.data[col].isna().all()


def test_entirely_blank_optional_column_is_unavailable_not_zero(good):
    df = good.copy().astype(object)
    df["queue_end"] = "   "
    df["starved_min"] = None
    res = validate(df)
    assert res.ok and res.data is not None and res.profile is not None
    assert res.profile.has_queue_end is False
    assert res.profile.has_starvation is False
    assert res.profile.has_blocking is True
    assert res.data["queue_end"].isna().all()
    assert res.data["starved_min"].isna().all()


def test_partially_missing_optional_column_is_rejected(good):
    df = good.copy()
    df.loc[0, "queue_end"] = None
    res = validate(df)
    assert not res.ok
    assert any("queue_end" in err and "missing" in err for err in res.errors)


def test_partial_column_dataset_passes_capacity_calculation(good):
    from src.capacity import calculate_capacity

    partial = good.drop(columns=["starved_min", "blocked_min", "queue_end"])
    val_res = validate(partial)
    assert val_res.ok and val_res.data is not None

    cap_res = calculate_capacity(val_res.data)
    assert len(cap_res.stages) == 4


