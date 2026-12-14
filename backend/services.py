"""Service layer bridging FastAPI endpoints and the pure Python src/ analytical engine."""

from __future__ import annotations

import hashlib
import io
import math
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd

from backend.schemas import (
    AnalysisResponse,
    BottleneckResultSchema,
    DataProfileSchema,
    DataQualityReportSchema,
    DatasetDetailResponse,
    DatasetUploadResponse,
    FinancialInputsSchema,
    FinancialResultSchema,
    LineCapacitySchema,
    MappingSuggestionSchema,
    RecommendationResultSchema,
    RecommendationSchema,
    RootCauseResultSchema,
    ScenarioInfo,
    SimulationResultSchema,
    SimulationRunResponse,
)
from backend.store import DatasetStore, StoredDataset
from src.capacity import calculate_capacity
from src.detection import detect_bottleneck
from src.economics import FinancialInputs, estimate_financial_impact
from src.fixes import Recommendation, recommend_fixes
from src.generator import SCENARIOS
from src.importer import (
    MAX_COLUMNS,
    MAX_UPLOAD_BYTES,
    ImportOptions,
    import_production_data,
    suggest_column_mapping,
)
from src.quality import assess_data_quality
from src.rootcause import analyze_root_cause
from src.schema import MAX_ROWS
from src.simulator import SimulationAssumption, get_default_assumption, simulate_fix


class APIError(Exception):
    """Structured API error mapped to JSON ErrorResponse."""

    def __init__(
        self,
        status_code: int,
        error_code: str,
        message: str,
        details: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.details = details or []


def sanitize_for_json(value: Any) -> Any:
    """Recursively convert dataclasses, NumPy/Pandas scalars, and NaN/Inf into JSON-safe types."""
    if is_dataclass(value) and not isinstance(value, type):
        return sanitize_for_json(asdict(value))
    if isinstance(value, dict):
        return {str(k): sanitize_for_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_for_json(v) for v in value]
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        fval = float(value)
        return None if not math.isfinite(fval) else fval
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if value is pd.NA:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value


def _build_dataset_id(filename: str, df: pd.DataFrame) -> str:
    h = hashlib.sha256()
    h.update("|".join(df.columns).encode("utf-8"))
    h.update(pd.util.hash_pandas_object(df, index=True).to_numpy().tobytes())
    safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in filename)[:32]
    return f"upload_{safe_name}_{h.hexdigest()[:12]}"


def _df_to_preview_rows(df: pd.DataFrame, limit: int = 100) -> list[dict[str, Any]]:
    subset = df.head(limit).copy()
    if "shift_date" in subset.columns and pd.api.types.is_datetime64_any_dtype(subset["shift_date"]):
        subset["shift_date"] = subset["shift_date"].dt.strftime("%Y-%m-%d")
    records = subset.to_dict(orient="records")
    return sanitize_for_json(records)


def _build_queue_series(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Return chronological shift-by-shift WIP queue series per stage if queue_end is present."""
    if "queue_end" not in df.columns or df["queue_end"].isna().all():
        return []
    ordered = df.sort_values(["shift_index", "stage_order"]).copy()
    ordered["shift_label"] = (
        ordered["shift_date"].dt.strftime("%Y-%m-%d") + " " + ordered["shift_id"].astype(str)
    )
    pivoted = ordered.pivot(index="shift_label", columns="stage", values="queue_end")
    # Preserve chronological shift order
    shift_order = ordered.drop_duplicates("shift_index").sort_values("shift_index")["shift_label"].tolist()
    pivoted = pivoted.reindex(shift_order)
    rows: list[dict[str, Any]] = []
    for label, row in pivoted.iterrows():
        entry: dict[str, Any] = {"shift": label}
        for col in pivoted.columns:
            entry[str(col)] = sanitize_for_json(row[col])
        rows.append(entry)
    return rows


def list_scenarios(dataset_store: DatasetStore) -> list[ScenarioInfo]:
    dataset_store.load_scenarios()
    return [
        ScenarioInfo(
            key=s.key,
            title=s.title,
            description=s.description,
            expected_bottleneck=s.expected_bottleneck,
            expected_cause=s.expected_cause,
            demand_per_hr=float(s.demand_per_hr),
            dataset_id=f"scenario_{s.key}",
        )
        for s in SCENARIOS.values()
    ]


def process_csv_upload(
    dataset_store: DatasetStore,
    raw_bytes: bytes,
    filename: str,
    column_mapping: dict[str, str] | None = None,
    options_dict: dict[str, str] | None = None,
) -> DatasetUploadResponse:
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise APIError(
            status_code=413,
            error_code="UPLOAD_TOO_LARGE",
            message=f"File size ({len(raw_bytes) / (1024 * 1024):.1f} MB) exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.",
        )

    try:
        raw_df = pd.read_csv(
            io.BytesIO(raw_bytes),
            dtype=str,
            skipinitialspace=True,
            encoding="utf-8-sig",
            nrows=MAX_ROWS + 1,
        )
    except pd.errors.EmptyDataError:
        return DatasetUploadResponse(ok=False, filename=filename, errors=["The file is empty."])
    except UnicodeDecodeError:
        return DatasetUploadResponse(
            ok=False,
            filename=filename,
            errors=["The file is not valid UTF-8 text. Save it as 'CSV UTF-8'."],
        )
    except (pd.errors.ParserError, ValueError, OSError) as exc:
        return DatasetUploadResponse(
            ok=False,
            filename=filename,
            errors=[f"Could not read the file as CSV: {exc}"],
        )

    if len(raw_df.columns) > MAX_COLUMNS:
        return DatasetUploadResponse(
            ok=False,
            filename=filename,
            columns=[str(c) for c in raw_df.columns],
            errors=[f"Too many columns ({len(raw_df.columns)}). Maximum supported is {MAX_COLUMNS} columns."],
        )

    try:
        opts = ImportOptions(**(options_dict or {}))
    except ValueError as exc:
        raise APIError(status_code=422, error_code="INVALID_IMPORT_OPTIONS", message=str(exc)) from exc

    suggestion = suggest_column_mapping(raw_df.columns)
    import_res = import_production_data(raw_df, column_mapping=column_mapping, options=opts)

    suggestion_schema = MappingSuggestionSchema(
        suggested_mapping=suggestion.suggested_mapping,
        ambiguous_targets=suggestion.ambiguous_targets,
        unmapped_columns=suggestion.unmapped_columns,
    )

    if not import_res.ok or import_res.data is None or import_res.validation_result is None:
        return DatasetUploadResponse(
            ok=False,
            filename=filename,
            row_count=len(raw_df),
            columns=[str(c) for c in raw_df.columns],
            mapping_suggestion=suggestion_schema,
            applied_mapping=import_res.applied_mapping,
            unmapped_columns=import_res.unmapped_columns,
            ambiguous_targets=import_res.ambiguous_targets,
            conversions_applied=import_res.conversions_applied,
            warnings=import_res.warnings,
            errors=import_res.errors,
        )

    quality = assess_data_quality(import_res.validation_result)
    dataset_id = _build_dataset_id(filename, import_res.data)
    stored = StoredDataset(
        dataset_id=dataset_id,
        source_type="upload",
        filename=filename,
        df=import_res.data,
        quality_report=quality,
        warnings=list(import_res.warnings),
    )
    dataset_store.save_upload(stored)

    return DatasetUploadResponse(
        ok=True,
        dataset_id=dataset_id,
        filename=filename,
        row_count=len(import_res.data),
        columns=[str(c) for c in raw_df.columns],
        mapping_suggestion=suggestion_schema,
        applied_mapping=import_res.applied_mapping,
        unmapped_columns=import_res.unmapped_columns,
        ambiguous_targets=import_res.ambiguous_targets,
        conversions_applied=import_res.conversions_applied,
        warnings=import_res.warnings,
        errors=[],
        quality_report=DataQualityReportSchema(**sanitize_for_json(quality)),
        preview_rows=_df_to_preview_rows(import_res.data, limit=100),
    )


def _resolve_dataset(
    dataset_store: DatasetStore,
    dataset_id: str | None,
    scenario_key: str | None,
) -> StoredDataset:
    if scenario_key:
        ds = dataset_store.get_scenario(scenario_key)
        if ds is None:
            raise APIError(
                status_code=404,
                error_code="SCENARIO_NOT_FOUND",
                message=f"Unknown scenario '{scenario_key}'.",
            )
        return ds
    if dataset_id:
        ds = dataset_store.get_dataset(dataset_id)
        if ds is None:
            raise APIError(
                status_code=404,
                error_code="DATASET_NOT_FOUND",
                message=f"Dataset '{dataset_id}' was not found or has expired. Please re-upload.",
            )
        return ds
    raise APIError(
        status_code=422,
        error_code="MISSING_DATASET_REFERENCE",
        message="Provide either 'dataset_id' or 'scenario_key'.",
    )


def get_dataset_detail(dataset_store: DatasetStore, dataset_id: str) -> DatasetDetailResponse:
    ds = _resolve_dataset(dataset_store, dataset_id=dataset_id, scenario_key=None)
    return DatasetDetailResponse(
        dataset_id=ds.dataset_id,
        source_type=ds.source_type,
        filename=ds.filename,
        row_count=len(ds.df),
        demand_per_hr=ds.default_demand_per_hr,
        quality_report=DataQualityReportSchema(**sanitize_for_json(ds.quality_report)),
        preview_rows=_df_to_preview_rows(ds.df, limit=100),
        warnings=list(ds.warnings),
    )


def _make_analysis_id(dataset_id: str, demand_per_hr: float | None) -> str:
    dem_str = repr(float(demand_per_hr)) if demand_per_hr is not None else "none"
    digest = hashlib.sha256(f"{dataset_id}|demand={dem_str}".encode("utf-8")).hexdigest()[:16]
    return f"anl_{digest}"


def run_analysis(
    dataset_store: DatasetStore,
    dataset_id: str | None = None,
    scenario_key: str | None = None,
    demand_per_hr: float | None = None,
) -> AnalysisResponse:
    ds = _resolve_dataset(dataset_store, dataset_id=dataset_id, scenario_key=scenario_key)
    effective_demand = demand_per_hr if demand_per_hr is not None else ds.default_demand_per_hr
    analysis_id = _make_analysis_id(ds.dataset_id, effective_demand)

    cached = dataset_store.get_analysis(analysis_id)
    if isinstance(cached, AnalysisResponse):
        return cached

    try:
        cap_res = calculate_capacity(ds.df, validated=True)
        det_res = detect_bottleneck(ds.df, cap_res, validated=True)
        rc_res = analyze_root_cause(
            ds.df, cap_res, det_res, demand_per_hr=effective_demand, validated=True
        )
        fix_res = recommend_fixes(ds.df, cap_res, det_res, rc_res, validated=True)
    except ValueError as exc:
        raise APIError(status_code=422, error_code="ANALYSIS_ERROR", message=str(exc)) from exc

    rec_items: list[RecommendationSchema] = []
    for rec in fix_res.recommendations:
        rec_dict = sanitize_for_json(rec)
        try:
            default_assump = get_default_assumption(rec.fix_id)
            rec_dict["default_assumption_param"] = default_assump.parameter_name
            rec_dict["default_assumption_value"] = default_assump.value
            rec_dict["default_assumption_unit"] = default_assump.unit
            rec_dict["default_assumption_description"] = default_assump.description
        except ValueError:
            pass
        rec_items.append(RecommendationSchema(**rec_dict))

    fix_dict = sanitize_for_json(fix_res)
    fix_dict["recommendations"] = rec_items

    response = AnalysisResponse(
        analysis_id=analysis_id,
        dataset_id=ds.dataset_id,
        demand_per_hr=effective_demand,
        quality_report=DataQualityReportSchema(**sanitize_for_json(ds.quality_report)),
        capacity=LineCapacitySchema(**sanitize_for_json(cap_res)),
        detection=BottleneckResultSchema(**sanitize_for_json(det_res)),
        root_cause=RootCauseResultSchema(**sanitize_for_json(rc_res)),
        recommendations=RecommendationResultSchema(**fix_dict),
        queue_series=_build_queue_series(ds.df),
    )
    dataset_store.save_analysis(analysis_id, response)
    return response


def run_simulation(
    dataset_store: DatasetStore,
    dataset_id: str | None,
    scenario_key: str | None,
    demand_per_hr: float | None,
    fix_id: str,
    target_stage: str | None,
    assumption_value: float | None,
    financial_inputs: FinancialInputsSchema | None,
) -> SimulationRunResponse:
    ds = _resolve_dataset(dataset_store, dataset_id=dataset_id, scenario_key=scenario_key)
    effective_demand = demand_per_hr if demand_per_hr is not None else ds.default_demand_per_hr

    try:
        cap_res = calculate_capacity(ds.df, validated=True)
        det_res = detect_bottleneck(ds.df, cap_res, validated=True)
        rc_res = analyze_root_cause(
            ds.df, cap_res, det_res, demand_per_hr=effective_demand, validated=True
        )
        fix_res = recommend_fixes(ds.df, cap_res, det_res, rc_res, validated=True)
    except ValueError as exc:
        raise APIError(status_code=422, error_code="ANALYSIS_ERROR", message=str(exc)) from exc

    matched_rec: Recommendation | None = next(
        (
            r
            for r in fix_res.recommendations
            if r.fix_id == fix_id and (target_stage is None or r.target_stage == target_stage)
        ),
        None,
    )
    if matched_rec is None:
        raise APIError(
            status_code=422,
            error_code="INVALID_RECOMMENDATION",
            message=f"Fix '{fix_id}' is not an active recommendation for this dataset.",
        )

    try:
        default_assump = get_default_assumption(fix_id)
        if assumption_value is not None:
            assumption = SimulationAssumption(
                fix_id=default_assump.fix_id,
                parameter_name=default_assump.parameter_name,
                value=float(assumption_value),
                unit=default_assump.unit,
                description=f"Custom assumption: {assumption_value} {default_assump.unit}.",
            )
        else:
            assumption = default_assump

        sim_res = simulate_fix(
            ds.df,
            cap_res,
            det_res,
            matched_rec,
            assumption=assumption,
            demand_per_hr=effective_demand,
            validated=True,
        )
    except ValueError as exc:
        raise APIError(status_code=422, error_code="SIMULATION_ERROR", message=str(exc)) from exc

    fin_schema: FinancialResultSchema | None = None
    if financial_inputs is not None:
        try:
            fin_in = FinancialInputs(
                contribution_margin_per_unit=financial_inputs.contribution_margin_per_unit,
                operating_hours_per_year=financial_inputs.operating_hours_per_year,
                implementation_cost=financial_inputs.implementation_cost,
                annual_operating_cost=financial_inputs.annual_operating_cost,
                realization_factor=financial_inputs.realization_factor,
                currency=financial_inputs.currency,
            )
            fin_res = estimate_financial_impact(sim_res, fin_in)
            fin_schema = FinancialResultSchema(**sanitize_for_json(fin_res))
        except (ValueError, TypeError) as exc:
            raise APIError(status_code=422, error_code="ECONOMICS_ERROR", message=str(exc)) from exc

    return SimulationRunResponse(
        simulation=SimulationResultSchema(**sanitize_for_json(sim_res)),
        financial=fin_schema,
    )
