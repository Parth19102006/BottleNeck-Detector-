"""FastAPI application entry point for Bottleneck Doctor 2.0."""

from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from backend.schemas import (
    AnalysisResponse,
    AnalysisRunRequest,
    DatasetDetailResponse,
    DatasetUploadResponse,
    ErrorResponse,
    HealthResponse,
    ScenariosListResponse,
    SimulationRunRequest,
    SimulationRunResponse,
)
from backend.services import (
    APIError,
    get_dataset_detail,
    list_scenarios,
    process_csv_upload,
    run_analysis,
    run_simulation,
)
from backend.store import DATA_DIR, store
from src.importer import MAX_UPLOAD_BYTES


@asynccontextmanager
async def lifespan(_app: FastAPI):
    store.load_scenarios()
    yield


app = FastAPI(
    title="Bottleneck Doctor API",
    description="Intelligent Production Bottleneck Detection & Optimization Platform (v2.0)",
    version="2.0.0",
    lifespan=lifespan,
)

_raw_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


ALLOWED_CSV_MIME_TYPES = frozenset(
    {"", "text/csv", "application/csv", "application/vnd.ms-excel", "text/plain", "application/x-csv"}
)


@app.exception_handler(APIError)
async def api_error_handler(_request: Request, exc: APIError) -> JSONResponse:
    payload = ErrorResponse(
        error_code=exc.error_code,
        message=exc.message,
        details=exc.details,
    )
    return JSONResponse(status_code=exc.status_code, content=payload.model_dump())


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    payload = ErrorResponse(
        error_code="INTERNAL_ERROR",
        message="An unexpected server error occurred.",
    )
    return JSONResponse(status_code=500, content=payload.model_dump())


@app.get("/api/health", response_model=HealthResponse, tags=["System"])
async def health() -> HealthResponse:
    return HealthResponse(status="ok", version="2.0.0")


@app.get("/api/scenarios", response_model=ScenariosListResponse, tags=["Datasets"])
async def get_scenarios() -> ScenariosListResponse:
    return ScenariosListResponse(scenarios=list_scenarios(store))


@app.get("/api/template", tags=["Datasets"])
async def download_template() -> FileResponse:
    template_path: Path = DATA_DIR / "template.csv"
    if not template_path.exists():
        raise APIError(status_code=404, error_code="TEMPLATE_NOT_FOUND", message="CSV template not found.")
    return FileResponse(
        path=template_path,
        media_type="text/csv",
        filename="bottleneck_doctor_template.csv",
    )


@app.post("/api/datasets/upload", response_model=DatasetUploadResponse, tags=["Datasets"])
async def upload_dataset(
    request: Request,
    file: UploadFile = File(...),
    column_mapping: str | None = Form(default=None),
    options: str | None = Form(default=None),
) -> DatasetUploadResponse:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_UPLOAD_BYTES + 65_536:
                raise APIError(
                    status_code=413,
                    error_code="UPLOAD_TOO_LARGE",
                    message=f"Upload exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
                )
        except ValueError:
            pass

    filename = file.filename or "uploaded.csv"
    if not filename.lower().endswith(".csv"):
        raise APIError(
            status_code=422,
            error_code="INVALID_FILE_TYPE",
            message="Only .csv files are supported.",
        )

    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_CSV_MIME_TYPES:
        raise APIError(
            status_code=422,
            error_code="INVALID_FILE_TYPE",
            message=f"Unsupported media type '{content_type}' for CSV upload.",
        )

    chunks: list[bytes] = []
    total_bytes = 0
    while True:
        chunk = await file.read(65_536)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > MAX_UPLOAD_BYTES:
            raise APIError(
                status_code=413,
                error_code="UPLOAD_TOO_LARGE",
                message=f"File size exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.",
            )
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)

    parsed_mapping: dict[str, str] | None = None
    if column_mapping:
        try:
            parsed_mapping = json.loads(column_mapping)
            if not isinstance(parsed_mapping, dict):
                raise ValueError("column_mapping must be a JSON object.")
        except (json.JSONDecodeError, ValueError) as exc:
            raise APIError(
                status_code=422,
                error_code="INVALID_MAPPING_JSON",
                message=f"Invalid column_mapping JSON: {exc}",
            ) from exc

    parsed_options: dict[str, str] | None = None
    if options:
        try:
            parsed_options = json.loads(options)
            if not isinstance(parsed_options, dict):
                raise ValueError("options must be a JSON object.")
        except (json.JSONDecodeError, ValueError) as exc:
            raise APIError(
                status_code=422,
                error_code="INVALID_OPTIONS_JSON",
                message=f"Invalid options JSON: {exc}",
            ) from exc

    return process_csv_upload(
        store,
        raw_bytes=raw_bytes,
        filename=filename,
        column_mapping=parsed_mapping,
        options_dict=parsed_options,
    )


@app.get("/api/datasets/{dataset_id}", response_model=DatasetDetailResponse, tags=["Datasets"])
async def get_dataset(dataset_id: str) -> DatasetDetailResponse:
    return get_dataset_detail(store, dataset_id)


@app.post("/api/analysis/run", response_model=AnalysisResponse, tags=["Analysis"])
async def post_run_analysis(body: AnalysisRunRequest) -> AnalysisResponse:
    return run_analysis(
        store,
        dataset_id=body.dataset_id,
        scenario_key=body.scenario_key,
        demand_per_hr=body.demand_per_hr,
    )


@app.get("/api/analysis/{analysis_id}", response_model=AnalysisResponse, tags=["Analysis"])
async def get_analysis(analysis_id: str) -> AnalysisResponse:
    cached = store.get_analysis(analysis_id)
    if not isinstance(cached, AnalysisResponse):
        raise APIError(
            status_code=404,
            error_code="ANALYSIS_NOT_FOUND",
            message=f"Analysis '{analysis_id}' was not found or has expired.",
        )
    return cached


@app.post("/api/simulation/run", response_model=SimulationRunResponse, tags=["Simulation"])
async def post_run_simulation(body: SimulationRunRequest) -> SimulationRunResponse:
    return run_simulation(
        store,
        dataset_id=body.dataset_id,
        scenario_key=body.scenario_key,
        demand_per_hr=body.demand_per_hr,
        fix_id=body.fix_id,
        target_stage=body.target_stage,
        assumption_value=body.assumption_value,
        financial_inputs=body.financial_inputs,
    )
