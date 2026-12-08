"""P10.2 efficiency, validation fast-path, and safe caching tests."""

from __future__ import annotations

import pandas as pd
import pytest

import app
import src.capacity as cap_mod
import src.detection as det_mod
import src.fixes as fx_mod
import src.rootcause as rc_mod
import src.schema as schema_mod
import src.simulator as sim_mod
from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.economics import FinancialInputs, estimate_financial_impact
from src.fixes import recommend_fixes
from src.generator import generate_scenario
from src.rootcause import analyze_root_cause
from src.schema import DataProfile, validate
from src.simulator import DEFAULT_ASSUMPTIONS, simulate_fix


def _make_invalid_df() -> pd.DataFrame:
    """Return a DataFrame missing required columns so validate() must reject it."""
    return pd.DataFrame({"stage": ["Cut"], "output_units": [100.0]})


def _make_partial_oee_df(full_df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of full_df with optional cycle-time and defect columns dropped."""
    return full_df.drop(
        columns=["std_cycle_sec", "actual_cycle_sec", "defects"], errors="ignore"
    ).copy()


def _run_pipeline(df: pd.DataFrame, *, validated: bool, profile: DataProfile | None = None):
    cap = calculate_capacity(df, validated=validated, profile=profile)
    det = detect_bottleneck(df, cap, validated=validated)
    rc = analyze_root_cause(df, cap, det, demand_per_hr=100.0, validated=validated)
    fx = recommend_fixes(df, cap, det, rc, validated=validated)
    rec = fx.recommendations[0]
    assumption = DEFAULT_ASSUMPTIONS[rec.fix_id]
    sim = simulate_fix(df, cap, det, rec, assumption, demand_per_hr=100.0, validated=validated)
    return cap, det, rc, fx, sim


# ---------------------------------------------------------------------------
# Part 1: Validation fast-path correctness
# ---------------------------------------------------------------------------


def test_default_validated_false_rejects_invalid_dataframes():
    """Public pipeline functions default to validated=False and reject invalid inputs."""
    valid_df = generate_scenario("breakdown", seed=42)
    cap, det, rc, fx, _ = _run_pipeline(valid_df, validated=False)
    rec = fx.recommendations[0]
    bad_df = _make_invalid_df()

    with pytest.raises(ValueError):
        calculate_capacity(bad_df)
    with pytest.raises(ValueError):
        detect_bottleneck(bad_df, cap)
    with pytest.raises(ValueError):
        analyze_root_cause(bad_df, cap, det)
    with pytest.raises(ValueError):
        recommend_fixes(bad_df, cap, det, rc)
    with pytest.raises(ValueError):
        simulate_fix(bad_df, cap, det, rec)


@pytest.mark.parametrize("validated_flag", [False, True])
def test_detect_bottleneck_none_capacity_result_raises_value_error(validated_flag: bool):
    """detect_bottleneck raises ValueError when capacity_result is None on both paths."""
    valid_df = validate(generate_scenario("breakdown", seed=42)).raise_if_invalid()
    with pytest.raises(ValueError, match="capacity_result"):
        detect_bottleneck(valid_df, None, validated=validated_flag)  # type: ignore[arg-type]


@pytest.mark.parametrize("partial_oee", [False, True])
def test_validated_true_matches_validated_false_and_skips_redundant_validate(
    monkeypatch, partial_oee: bool
):
    """validated=True produces identical results and skips redundant validate() calls."""
    raw_df = generate_scenario("breakdown", seed=42)
    df = _make_partial_oee_df(raw_df) if partial_oee else raw_df
    val_res = validate(df)
    clean_df = val_res.raise_if_invalid()

    expected = _run_pipeline(clean_df, validated=False)

    validate_calls = 0

    def _forbid_validate(*args, **kwargs):
        nonlocal validate_calls
        validate_calls += 1
        raise AssertionError("validate() must not be called on validated=True fast path")

    for mod in (schema_mod, cap_mod, det_mod, rc_mod, fx_mod, sim_mod):
        monkeypatch.setattr(mod, "validate", _forbid_validate)

    actual = _run_pipeline(clean_df, validated=True, profile=val_res.profile)

    assert validate_calls == 0
    assert actual[0] == expected[0]
    assert actual[1] == expected[1]
    assert actual[2] == expected[2]
    assert actual[3] == expected[3]
    assert actual[4] == expected[4]


def test_simulate_fix_validated_false_only_validates_once(monkeypatch):
    """simulate_fix(validated=False) validates once on entry, not in internal sub-calls."""
    raw_df = generate_scenario("breakdown", seed=42)
    cap, det, _, fx, _ = _run_pipeline(raw_df, validated=False)
    rec = fx.recommendations[0]
    assumption = DEFAULT_ASSUMPTIONS[rec.fix_id]

    calls = {"sim": 0, "cap": 0, "det": 0}
    orig_validate = schema_mod.validate

    def _wrap(module_key: str):
        def _inner(df, *args, **kwargs):
            calls[module_key] += 1
            return orig_validate(df, *args, **kwargs)

        return _inner

    monkeypatch.setattr(sim_mod, "validate", _wrap("sim"))
    monkeypatch.setattr(cap_mod, "validate", _wrap("cap"))
    monkeypatch.setattr(det_mod, "validate", _wrap("det"))

    simulate_fix(raw_df, cap, det, rec, assumption, demand_per_hr=100.0)
    assert calls == {"sim": 1, "cap": 0, "det": 0}


# ---------------------------------------------------------------------------
# Part 2: Safe Streamlit caching in app.py
# ---------------------------------------------------------------------------


def _clear_app_caches():
    app._load_scenario_cached.clear()
    app._import_uploaded_cached.clear()
    app._run_baseline_pipeline_cached.clear()
    app._run_simulation_cached.clear()


def test_scenario_and_baseline_cache_reuse_and_invalidation(monkeypatch):
    """Identical inputs hit cache; changing demand_per_hr invalidates; finance stays uncached."""
    _clear_app_caches()

    scenario_res_1 = app._load_scenario_cached("breakdown")
    scenario_res_2 = app._load_scenario_cached("breakdown")
    assert scenario_res_1 is not None and scenario_res_2 is not None
    pd.testing.assert_frame_equal(scenario_res_1[0], scenario_res_2[0])
    assert scenario_res_1[1].profile == scenario_res_2[1].profile

    clean_df, _ = scenario_res_1
    df_snapshot = clean_df.copy(deep=True)

    calc_calls = 0
    orig_calc = app.calculate_capacity

    def _counting_calc(*args, **kwargs):
        nonlocal calc_calls
        calc_calls += 1
        return orig_calc(*args, **kwargs)

    monkeypatch.setattr(app, "calculate_capacity", _counting_calc)

    b1 = app._run_baseline_pipeline_cached("scenario:breakdown", clean_df, 100.0)
    b2 = app._run_baseline_pipeline_cached("scenario:breakdown", clean_df, 100.0)
    assert calc_calls == 1
    assert b1[0] == b2[0]
    assert b1[1] == b2[1]

    # Financial parameter changes must not invalidate the baseline or simulation caches.
    cap_res, det_res, _, rec_res = b1
    sim_calls = 0
    orig_sim = app.simulate_fix

    def _counting_sim(*args, **kwargs):
        nonlocal sim_calls
        sim_calls += 1
        return orig_sim(*args, **kwargs)

    monkeypatch.setattr(app, "simulate_fix", _counting_sim)

    sim_1 = app._run_simulation_cached(
        "scenario:breakdown",
        clean_df,
        cap_res,
        det_res,
        rec_res.recommendations[0],
        DEFAULT_ASSUMPTIONS[rec_res.recommendations[0].fix_id],
        100.0,
    )
    sim_2 = app._run_simulation_cached(
        "scenario:breakdown",
        clean_df,
        cap_res,
        det_res,
        rec_res.recommendations[0],
        DEFAULT_ASSUMPTIONS[rec_res.recommendations[0].fix_id],
        100.0,
    )
    assert sim_calls == 1
    assert sim_1 == sim_2

    fin_low = estimate_financial_impact(
        sim_1,
        FinancialInputs(
            contribution_margin_per_unit=10.0,
            operating_hours_per_year=4000.0,
            implementation_cost=40_000.0,
            currency="USD",
        ),
    )
    fin_high = estimate_financial_impact(
        sim_1,
        FinancialInputs(
            contribution_margin_per_unit=50.0,
            operating_hours_per_year=4000.0,
            implementation_cost=40_000.0,
            currency="INR",
        ),
    )
    assert fin_low.currency == "USD"
    assert fin_high.currency == "INR"
    assert fin_low.annual_net_benefit != fin_high.annual_net_benefit

    app._run_baseline_pipeline_cached("scenario:breakdown", clean_df, 100.0)
    assert calc_calls == 1

    # Changing demand_per_hr produces a distinct baseline cache entry.
    b3 = app._run_baseline_pipeline_cached("scenario:breakdown", clean_df, 200.0)
    assert calc_calls == 2
    assert b3[2] != b1[2]

    # Cached DataFrame must never be mutated.
    pd.testing.assert_frame_equal(clean_df, df_snapshot)


def test_import_uploaded_cached_keys_by_bytes_mapping_and_options(monkeypatch):
    """_import_uploaded_cached reuses identical imports and distinguishes bytes/options."""
    _clear_app_caches()

    df_a = generate_scenario("breakdown", seed=42)
    df_b = df_a.copy()
    df_b["units_processed"] = df_b["units_processed"] - 5
    csv_a = df_a.to_csv(index=False).encode("utf-8")
    csv_b = df_b.to_csv(index=False).encode("utf-8")

    import_calls = 0
    orig_import = app.import_uploaded_dataframe

    def _counting_import(*args, **kwargs):
        nonlocal import_calls
        import_calls += 1
        return orig_import(*args, **kwargs)

    monkeypatch.setattr(app, "import_uploaded_dataframe", _counting_import)

    mapping = tuple((c, c) for c in df_a.columns)

    res_a1, hash_a1 = app._import_uploaded_cached(
        csv_a, "line.csv", mapping, "auto", "minutes", "minutes", "seconds"
    )
    res_a2, hash_a2 = app._import_uploaded_cached(
        csv_a, "line.csv", mapping, "auto", "minutes", "minutes", "seconds"
    )
    assert import_calls == 1
    assert hash_a1 == hash_a2
    assert res_a1.data is not None and res_a2.data is not None
    pd.testing.assert_frame_equal(res_a1.data, res_a2.data)

    res_b, hash_b = app._import_uploaded_cached(
        csv_b, "line.csv", mapping, "auto", "minutes", "minutes", "seconds"
    )
    assert import_calls == 2
    assert hash_b != hash_a1
    assert res_b.data is not None
    assert res_b.data["units_processed"].sum() != res_a1.data["units_processed"].sum()

    res_cycle_min, _ = app._import_uploaded_cached(
        csv_a, "line.csv", mapping, "auto", "minutes", "minutes", "minutes"
    )
    assert import_calls == 3
    assert res_cycle_min.data is not None
    assert res_cycle_min.data["std_cycle_sec"].iloc[0] == pytest.approx(
        res_a1.data["std_cycle_sec"].iloc[0] * 60.0
    )


def test_scenario_and_upload_switching_no_stale_cache():
    """Switching scenarios or uploaded datasets never returns stale cached pipeline results."""
    _clear_app_caches()

    sc_break = app._load_scenario_cached("breakdown")
    sc_slow = app._load_scenario_cached("slow_tooling")
    assert sc_break is not None and sc_slow is not None
    df_break, _ = sc_break
    df_slow, _ = sc_slow

    b_break = app._run_baseline_pipeline_cached("scenario:breakdown", df_break, 100.0)
    b_slow = app._run_baseline_pipeline_cached("scenario:slow_tooling", df_slow, 100.0)
    assert b_break[1].primary_bottleneck != b_slow[1].primary_bottleneck or (
        b_break[2].primary_root_cause != b_slow[2].primary_root_cause
    )

    # Switching from scenario to uploaded CSV with distinct dataset_id returns upload results.
    df_up = df_break.drop(columns=["shift_index"], errors="ignore").copy()
    df_up["units_processed"] = (df_up["units_processed"] * 0.5).round().astype(int)
    csv_up = df_up.to_csv(index=False).encode("utf-8")
    mapping = tuple((c, c) for c in df_up.columns)
    imp_up, hash_up = app._import_uploaded_cached(
        csv_up, "upload.csv", mapping, "auto", "minutes", "minutes", "seconds"
    )
    assert imp_up.data is not None
    b_up = app._run_baseline_pipeline_cached(f"upload:{hash_up}", imp_up.data, 100.0)
    assert b_up[0] != b_break[0]
