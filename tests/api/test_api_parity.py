"""FastAPI backend parity, upload validation, OpenAPI schema, and simulation tests (P1)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import pytest

from backend.main import app
from backend.schemas import FinancialInputsSchema
from backend.services import (
    APIError,
    get_dataset_detail,
    list_scenarios,
    process_csv_upload,
    run_analysis,
    run_simulation,
    sanitize_for_json,
)
from backend.store import DatasetStore
from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.economics import FinancialInputs, estimate_financial_impact
from src.fixes import recommend_fixes
from src.generator import SCENARIOS
from src.importer import MAX_UPLOAD_BYTES
from src.rootcause import analyze_root_cause
from src.schema import validate
from src.simulator import SimulationAssumption, simulate_fix

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"


def test_openapi_schema_and_routes_registered() -> None:
    schema = app.openapi()
    paths = set(schema["paths"].keys())
    expected = {
        "/api/health",
        "/api/scenarios",
        "/api/template",
        "/api/datasets/upload",
        "/api/datasets/{dataset_id}",
        "/api/analysis/run",
        "/api/analysis/{analysis_id}",
        "/api/simulation/run",
    }
    assert expected.issubset(paths)


def test_scenarios_listed() -> None:
    local_store = DatasetStore()
    scenarios = list_scenarios(local_store)
    keys = {s.key for s in scenarios}
    assert keys == {"breakdown", "slow_tooling", "under_capacity"}


@pytest.mark.parametrize("scenario_key", ["breakdown", "slow_tooling", "under_capacity"])
def test_analysis_parity_with_src_engine(scenario_key: str) -> None:
    csv_map = {
        "breakdown": DATA_DIR / "sample_breakdown.csv",
        "slow_tooling": DATA_DIR / "sample_slow_tooling.csv",
        "under_capacity": DATA_DIR / "sample_under_capacity.csv",
    }
    raw_df = pd.read_csv(csv_map[scenario_key])
    clean_df = validate(raw_df).raise_if_invalid()
    demand = float(SCENARIOS[scenario_key].demand_per_hr)

    cap_ref = calculate_capacity(clean_df, validated=True)
    det_ref = detect_bottleneck(clean_df, cap_ref, validated=True)
    rc_ref = analyze_root_cause(clean_df, cap_ref, det_ref, demand_per_hr=demand, validated=True)
    fix_ref = recommend_fixes(clean_df, cap_ref, det_ref, rc_ref, validated=True)

    local_store = DatasetStore()
    res = run_analysis(local_store, scenario_key=scenario_key)
    # Verify strict JSON serialization (no NaN/Inf/NumPy scalars)
    serialized = json.dumps(res.model_dump(), allow_nan=False)
    assert len(serialized) > 0

    assert res.detection.primary_bottleneck == det_ref.primary_bottleneck
    assert res.detection.finding_tier == det_ref.finding_tier
    assert res.detection.confidence_score == det_ref.confidence_score
    assert res.root_cause.dominant_cause == rc_ref.dominant_cause
    assert len(res.recommendations.recommendations) == len(fix_ref.recommendations)

    for api_stage, ref_stage in zip(res.capacity.stages, cap_ref.stages):
        assert api_stage.stage == ref_stage.stage
        assert math.isclose(api_stage.rated_capacity, ref_stage.rated_capacity, rel_tol=1e-9)
        assert math.isclose(api_stage.available_capacity, ref_stage.available_capacity, rel_tol=1e-9)
        if ref_stage.effective_capacity is not None:
            assert api_stage.effective_capacity is not None
            assert math.isclose(api_stage.effective_capacity, ref_stage.effective_capacity, rel_tol=1e-9)

    # Cached retrieval matches
    cached = local_store.get_analysis(res.analysis_id)
    assert cached is res


def test_simulation_and_economics_parity() -> None:
    raw_df = pd.read_csv(DATA_DIR / "sample_breakdown.csv")
    clean_df = validate(raw_df).raise_if_invalid()
    demand = float(SCENARIOS["breakdown"].demand_per_hr)

    cap_ref = calculate_capacity(clean_df, validated=True)
    det_ref = detect_bottleneck(clean_df, cap_ref, validated=True)
    rc_ref = analyze_root_cause(clean_df, cap_ref, det_ref, demand_per_hr=demand, validated=True)
    fix_ref = recommend_fixes(clean_df, cap_ref, det_ref, rc_ref, validated=True)
    top_rec = fix_ref.recommendations[0]

    assump = SimulationAssumption(
        fix_id=top_rec.fix_id,
        parameter_name="downtime_reduction_pct",
        value=40.0,
        unit="%",
        description="Custom",
    )
    sim_ref = simulate_fix(
        clean_df, cap_ref, det_ref, top_rec, assumption=assump, demand_per_hr=demand, validated=True
    )
    fin_in = FinancialInputs(
        contribution_margin_per_unit=25.0,
        operating_hours_per_year=4000.0,
        implementation_cost=40000.0,
        annual_operating_cost=2000.0,
        realization_factor=0.85,
        currency="INR",
    )
    fin_ref = estimate_financial_impact(sim_ref, fin_in)

    local_store = DatasetStore()
    resp = run_simulation(
        local_store,
        dataset_id=None,
        scenario_key="breakdown",
        demand_per_hr=None,
        fix_id=top_rec.fix_id,
        target_stage=top_rec.target_stage,
        assumption_value=40.0,
        financial_inputs=FinancialInputsSchema(
            contribution_margin_per_unit=25.0,
            operating_hours_per_year=4000.0,
            implementation_cost=40000.0,
            annual_operating_cost=2000.0,
            realization_factor=0.85,
            currency="INR",
        ),
    )
    json.dumps(resp.model_dump(), allow_nan=False)

    assert resp.simulation.simulated_line_capacity is not None
    assert sim_ref.simulated_line_capacity is not None
    assert math.isclose(resp.simulation.simulated_line_capacity, sim_ref.simulated_line_capacity, rel_tol=1e-9)
    assert resp.simulation.capacity_constraint_shifted == sim_ref.capacity_constraint_shifted
    assert resp.financial is not None
    assert resp.financial.is_quantifiable is True
    assert resp.financial.roi_pct is not None and fin_ref.roi_pct is not None
    assert math.isclose(resp.financial.roi_pct, fin_ref.roi_pct, rel_tol=1e-9)
    assert resp.financial.payback_months is not None and fin_ref.payback_months is not None
    assert math.isclose(resp.financial.payback_months, fin_ref.payback_months, rel_tol=1e-9)


def test_csv_upload_partial_signals_and_security_guards() -> None:
    local_store = DatasetStore()
    partial_csv = "\n".join([
        "shift_date,shift_id,stage,stage_order,machines,rated_rate,scheduled_min,downtime_min,units_processed",
        "2026-11-23,S1,Cut,1,2,50,480,10,360",
        "2026-11-23,S1,Pack,2,1,80,480,60,350",
        "2026-11-24,S1,Cut,1,2,50,480,12,355",
        "2026-11-24,S1,Pack,2,1,80,480,55,345",
        "2026-11-25,S1,Cut,1,2,50,480,8,365",
        "2026-11-25,S1,Pack,2,1,80,480,70,340",
    ])
    up_res = process_csv_upload(
        local_store,
        raw_bytes=partial_csv.encode("utf-8"),
        filename="partial.csv",
    )
    assert up_res.ok is True
    assert up_res.dataset_id is not None

    detail = get_dataset_detail(local_store, up_res.dataset_id)
    assert detail.row_count == 6
    json.dumps(detail.model_dump(), allow_nan=False)

    anl_res = run_analysis(local_store, dataset_id=up_res.dataset_id)
    assert anl_res.capacity.stages[0].effective_capacity is None
    json.dumps(anl_res.model_dump(), allow_nan=False)

    # Reject >10 MB upload
    oversized = b"a" * (MAX_UPLOAD_BYTES + 10)
    with pytest.raises(APIError) as exc_big:
        process_csv_upload(local_store, raw_bytes=oversized, filename="huge.csv")
    assert exc_big.value.status_code == 413

    # Unknown dataset returns 404
    with pytest.raises(APIError) as exc_404:
        get_dataset_detail(local_store, "nonexistent_id")
    assert exc_404.value.status_code == 404


def test_sanitize_for_json_handles_nan_and_inf() -> None:
    cleaned = sanitize_for_json({"a": float("nan"), "b": float("inf"), "c": 1.5})
    assert cleaned == {"a": None, "b": None, "c": 1.5}


def test_analysis_cache_key_precision_and_store_lru_ttl() -> None:
    import time

    local_store = DatasetStore(max_datasets=2, max_analyses=10, ttl_seconds=60)
    r1 = run_analysis(local_store, scenario_key="breakdown", demand_per_hr=80.00001)
    r2 = run_analysis(local_store, scenario_key="breakdown", demand_per_hr=80.00002)
    assert r1.analysis_id != r2.analysis_id

    # Upload 3 datasets into max_datasets=2 store -> oldest upload & its analysis evicted
    ids: list[str] = []
    anl_ids: list[str] = []
    for idx in range(3):
        csv_text = "\n".join([
            "shift_date,shift_id,stage,stage_order,machines,rated_rate,scheduled_min,downtime_min,units_processed",
            f"2026-11-23,S1,Cut,1,2,{50 + idx},480,10,360",
            f"2026-11-23,S1,Pack,2,1,80,480,60,350",
            f"2026-11-24,S1,Cut,1,2,{50 + idx},480,12,355",
            f"2026-11-24,S1,Pack,2,1,80,480,55,345",
            f"2026-11-25,S1,Cut,1,2,{50 + idx},480,8,365",
            f"2026-11-25,S1,Pack,2,1,80,480,70,340",
        ])
        up = process_csv_upload(local_store, raw_bytes=csv_text.encode("utf-8"), filename=f"u{idx}.csv")
        assert up.ok and up.dataset_id is not None
        anl = run_analysis(local_store, dataset_id=up.dataset_id)
        ids.append(up.dataset_id)
        anl_ids.append(anl.analysis_id)

    assert local_store.get_dataset(ids[0]) is None
    assert local_store.get_analysis(anl_ids[0]) is None
    assert local_store.get_dataset(ids[2]) is not None

    # Scenarios remain protected and unaffected by upload LRU
    assert local_store.get_scenario("breakdown") is not None

    # TTL expiration purges upload and its cached analysis
    local_store._uploads[ids[2]].created_at = time.time() - 120
    assert local_store.get_dataset(ids[2]) is None
    assert local_store.get_analysis(anl_ids[2]) is None
