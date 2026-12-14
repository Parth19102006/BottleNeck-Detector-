"""Actual HTTP endpoint tests using FastAPI TestClient (P1.1)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.store import DatasetStore, store
from src.importer import MAX_UPLOAD_BYTES


@pytest.fixture()
def client() -> TestClient:
    with TestClient(app) as tc:
        yield tc


def test_http_health_scenarios_and_template(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "version": "2.0.0"}

    scenarios = client.get("/api/scenarios")
    assert scenarios.status_code == 200
    keys = {s["key"] for s in scenarios.json()["scenarios"]}
    assert keys == {"breakdown", "slow_tooling", "under_capacity"}

    tpl = client.get("/api/template")
    assert tpl.status_code == 200
    assert "text/csv" in tpl.headers["content-type"]
    assert "shift_date,shift_id,stage" in tpl.text


def test_http_analysis_and_simulation_lifecycle(client: TestClient) -> None:
    anl = client.post("/api/analysis/run", json={"scenario_key": "breakdown"})
    assert anl.status_code == 200
    body = anl.json()
    assert body["detection"]["primary_bottleneck"] == "Painting"

    # Cached GET /api/analysis/{analysis_id}
    cached = client.get(f"/api/analysis/{body['analysis_id']}")
    assert cached.status_code == 200
    assert cached.json()["analysis_id"] == body["analysis_id"]

    # Distinct high-precision demand values must not collide
    a1 = client.post("/api/analysis/run", json={"scenario_key": "breakdown", "demand_per_hr": 80.00001})
    a2 = client.post("/api/analysis/run", json={"scenario_key": "breakdown", "demand_per_hr": 80.00002})
    assert a1.status_code == 200 and a2.status_code == 200
    assert a1.json()["analysis_id"] != a2.json()["analysis_id"]

    # Simulation endpoint
    top_rec = body["recommendations"]["recommendations"][0]
    sim = client.post(
        "/api/simulation/run",
        json={
            "scenario_key": "breakdown",
            "fix_id": top_rec["fix_id"],
            "target_stage": top_rec["target_stage"],
            "assumption_value": 40.0,
            "financial_inputs": {
                "contribution_margin_per_unit": 25.0,
                "operating_hours_per_year": 4000.0,
                "implementation_cost": 40000.0,
                "annual_operating_cost": 2000.0,
                "realization_factor": 0.85,
                "currency": "INR",
            },
        },
    )
    assert sim.status_code == 200
    assert sim.json()["financial"]["is_quantifiable"] is True


def test_http_error_handling_and_upload_security(client: TestClient) -> None:
    # Missing dataset / analysis
    assert client.get("/api/datasets/does_not_exist").status_code == 404
    assert client.get("/api/analysis/anl_does_not_exist").status_code == 404
    assert client.post("/api/analysis/run", json={"scenario_key": "unknown"}).status_code == 404

    # Invalid simulation input
    bad_sim = client.post(
        "/api/simulation/run",
        json={"scenario_key": "breakdown", "fix_id": "nonexistent_fix"},
    )
    assert bad_sim.status_code == 422

    # Bad extension
    bad_ext = client.post(
        "/api/datasets/upload",
        files={"file": ("data.txt", b"a,b\n1,2\n", "text/csv")},
    )
    assert bad_ext.status_code == 422

    # Bad MIME type even with .csv extension
    bad_mime = client.post(
        "/api/datasets/upload",
        files={"file": ("data.csv", b"a,b\n1,2\n", "application/pdf")},
    )
    assert bad_mime.status_code == 422

    # Empty CSV
    empty = client.post(
        "/api/datasets/upload",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert empty.status_code == 200
    assert empty.json()["ok"] is False

    # Non-UTF-8 CSV
    non_utf8 = client.post(
        "/api/datasets/upload",
        files={"file": ("bad_enc.csv", b"\xff\xfe\x00\x00", "text/csv")},
    )
    assert non_utf8.status_code == 200
    assert non_utf8.json()["ok"] is False

    # Oversized (>10 MB)
    oversized = b"a" * (MAX_UPLOAD_BYTES + 10)
    big = client.post(
        "/api/datasets/upload",
        files={"file": ("huge.csv", oversized, "text/csv")},
    )
    assert big.status_code == 413


def test_http_upload_and_expiration_lifecycle(client: TestClient) -> None:
    csv_text = "\n".join([
        "shift_date,shift_id,stage,stage_order,machines,rated_rate,scheduled_min,downtime_min,units_processed",
        "2026-11-23,S1,Cut,1,2,50,480,10,360",
        "2026-11-23,S1,Pack,2,1,80,480,60,350",
        "2026-11-24,S1,Cut,1,2,50,480,12,355",
        "2026-11-24,S1,Pack,2,1,80,480,55,345",
        "2026-11-25,S1,Cut,1,2,50,480,8,365",
        "2026-11-25,S1,Pack,2,1,80,480,70,340",
    ])
    up = client.post(
        "/api/datasets/upload",
        files={"file": ("line.csv", csv_text.encode("utf-8-sig"), "text/csv")},
    )
    assert up.status_code == 200
    ds_id = up.json()["dataset_id"]
    assert ds_id is not None

    detail = client.get(f"/api/datasets/{ds_id}")
    assert detail.status_code == 200
    assert detail.json()["row_count"] == 6

    anl = client.post("/api/analysis/run", json={"dataset_id": ds_id})
    assert anl.status_code == 200
    anl_id = anl.json()["analysis_id"]

    # Simulate TTL expiration of uploaded dataset
    stored = store._uploads[ds_id]
    stored.created_at = time.time() - (store._ttl_seconds + 10)
    assert client.get(f"/api/datasets/{ds_id}").status_code == 404
    assert client.get(f"/api/analysis/{anl_id}").status_code == 404
