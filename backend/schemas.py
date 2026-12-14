"""Pydantic v2 request and response schemas for Bottleneck Doctor 2.0 API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    error_code: str
    message: str
    details: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "2.0.0"


class ScenarioInfo(BaseModel):
    key: str
    title: str
    description: str
    expected_bottleneck: str
    expected_cause: str
    demand_per_hr: float
    dataset_id: str


class ScenariosListResponse(BaseModel):
    scenarios: list[ScenarioInfo]


class DataProfileSchema(BaseModel):
    has_cycle_times: bool
    has_defects: bool
    has_starvation: bool
    has_blocking: bool
    has_queue_end: bool
    shift_count: int
    granularity: str
    available_signals: list[str]


class DataQualityReportSchema(BaseModel):
    quality_grade: str
    total_rows: int
    shift_count: int
    stage_count: int
    granularity: str
    completeness_pct: float
    available_signals: list[str]
    missing_signals: list[str]
    suspicious_findings: list[str] = Field(default_factory=list)
    summary: str = ""


class MappingSuggestionSchema(BaseModel):
    suggested_mapping: dict[str, str]
    ambiguous_targets: dict[str, list[str]]
    unmapped_columns: list[str]


class DatasetUploadResponse(BaseModel):
    ok: bool
    dataset_id: str | None = None
    filename: str
    row_count: int = 0
    columns: list[str] = Field(default_factory=list)
    mapping_suggestion: MappingSuggestionSchema | None = None
    applied_mapping: dict[str, str] = Field(default_factory=dict)
    unmapped_columns: list[str] = Field(default_factory=list)
    ambiguous_targets: dict[str, list[str]] = Field(default_factory=dict)
    conversions_applied: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    quality_report: DataQualityReportSchema | None = None
    preview_rows: list[dict[str, Any]] = Field(default_factory=list)


class DatasetDetailResponse(BaseModel):
    dataset_id: str
    source_type: Literal["scenario", "upload"]
    filename: str
    row_count: int
    demand_per_hr: float | None = None
    quality_report: DataQualityReportSchema
    preview_rows: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class AnalysisRunRequest(BaseModel):
    dataset_id: str | None = None
    scenario_key: str | None = None
    demand_per_hr: float | None = Field(default=None, gt=0)


class StageCapacitySchema(BaseModel):
    stage: str
    stage_order: int
    shift_count: int
    machines: float
    rated_rate: float
    rated_capacity: float
    availability: float
    available_capacity: float
    performance: float | None = None
    quality: float | None = None
    effective_capacity: float | None = None
    effective_capacity_measured: bool
    gross_throughput: float
    good_throughput: float | None = None
    utilization: float | None = None
    total_scheduled_hours: float
    total_units_processed: int
    total_defects: int | None = None
    good_units: int | None = None
    avg_production_per_shift: float
    downtime_loss: float
    speed_loss: float | None = None
    quality_loss: float | None = None
    total_loss: float | None = None
    total_downtime_min: float
    starvation_loss_equiv_min: float | None = None
    blocking_loss_equiv_min: float | None = None
    avg_queue_end: float | None = None


class LineCapacitySchema(BaseModel):
    stages: list[StageCapacitySchema]
    shift_count: int
    total_scheduled_hours: float
    warnings: list[str] = Field(default_factory=list)
    profile: DataProfileSchema | None = None


class StageDetectionSchema(BaseModel):
    stage: str
    stage_order: int
    effective_capacity: float | None = None
    available_capacity: float
    good_throughput: float | None = None
    utilization: float | None = None
    utilization_evidence: str
    total_starvation_equiv_min: float | None = None
    total_blocking_equiv_min: float | None = None
    avg_queue_end: float | None = None
    queue_trend_direction: str
    queue_trend_slope: float | None = None
    queue_trend_significant: bool
    has_upstream_blocking: bool
    has_downstream_starvation: bool
    is_possible_victim: bool
    victim_reason: str | None = None
    score: int
    evidence_notes: list[str] = Field(default_factory=list)


class SecondaryConstraintSchema(BaseModel):
    stage: str
    stage_order: int
    effective_capacity: float
    pct_above_primary: float
    utilization: float


class BottleneckResultSchema(BaseModel):
    primary_bottleneck: str | None
    effective_capacity: float | None = None
    utilization: float | None = None
    confidence_score: int
    confidence_label: str
    has_sufficient_evidence: bool
    supporting_evidence: list[str] = Field(default_factory=list)
    selection_reasons: list[str] = Field(default_factory=list)
    possible_victim_stages: list[StageDetectionSchema] = Field(default_factory=list)
    secondary_constraints: list[SecondaryConstraintSchema] = Field(default_factory=list)
    stage_results: list[StageDetectionSchema] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    finding_tier: str
    capacity_basis: str


class StageRootCauseSchema(BaseModel):
    stage: str
    stage_order: int
    rated_capacity: float
    available_capacity: float
    effective_capacity: float | None = None
    dominant_cause: str
    secondary_causes: list[str] = Field(default_factory=list)
    evidence_strength: str
    downtime_loss: float
    speed_loss: float | None = None
    quality_loss: float | None = None
    total_operational_loss: float | None = None
    downtime_loss_pct: float | None = None
    speed_loss_pct: float | None = None
    quality_loss_pct: float | None = None
    scheduled_downtime_pct: float
    avg_std_cycle_sec: float | None = None
    avg_actual_cycle_sec: float | None = None
    defect_rate_pct: float | None = None
    demand_per_hr: float | None = None
    demand_available: bool
    structural_gap_units_hr: float | None = None
    structural_gap_pct: float | None = None
    starvation_equiv_min: float | None = None
    blocking_equiv_min: float | None = None
    supporting_evidence: list[str] = Field(default_factory=list)
    flow_evidence_notes: list[str] = Field(default_factory=list)


class RootCauseResultSchema(BaseModel):
    primary_bottleneck: str
    dominant_cause: str
    secondary_causes: list[str] = Field(default_factory=list)
    evidence_strength: str
    demand_per_hr: float | None = None
    demand_available: bool
    primary_analysis: StageRootCauseSchema
    stage_analyses: list[StageRootCauseSchema] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class RecommendationSchema(BaseModel):
    rank: int
    fix_id: str
    title: str
    category: str
    target_stage: str
    relevance_tier: str
    relevance_score: int
    ranking_reason: str
    why_suggested: str
    supporting_signal: str
    intended_issue: str
    intended_benefit: str
    evidence_strength: str
    is_tentative: bool
    default_assumption_param: str | None = None
    default_assumption_value: float | None = None
    default_assumption_unit: str | None = None
    default_assumption_description: str | None = None


class ExcludedFixSchema(BaseModel):
    fix_id: str
    title: str
    category: str
    reason: str


class RecommendationResultSchema(BaseModel):
    primary_bottleneck: str
    dominant_cause: str
    secondary_causes: list[str] = Field(default_factory=list)
    is_tentative: bool
    recommendations: list[RecommendationSchema] = Field(default_factory=list)
    excluded_fixes: list[ExcludedFixSchema] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class AnalysisResponse(BaseModel):
    analysis_id: str
    dataset_id: str
    demand_per_hr: float | None = None
    quality_report: DataQualityReportSchema
    capacity: LineCapacitySchema
    detection: BottleneckResultSchema
    root_cause: RootCauseResultSchema
    recommendations: RecommendationResultSchema
    queue_series: list[dict[str, Any]] = Field(default_factory=list)


class FinancialInputsSchema(BaseModel):
    contribution_margin_per_unit: float
    operating_hours_per_year: float = Field(gt=0)
    implementation_cost: float = Field(ge=0)
    annual_operating_cost: float = Field(default=0.0, ge=0)
    realization_factor: float = Field(default=0.85, gt=0, le=1.0)
    currency: Literal["INR", "USD"] = "INR"


class FinancialResultSchema(BaseModel):
    fix_id: str
    recommendation_title: str
    currency: str
    is_quantifiable: bool
    upper_bound_gain_units_hr: float | None = None
    realized_gain_units_hr: float | None = None
    annual_additional_units: float | None = None
    annual_contribution_benefit: float | None = None
    annual_net_benefit: float | None = None
    implementation_cost: float
    annual_operating_cost: float
    roi_pct: float | None = None
    payback_months: float | None = None
    warnings: list[str] = Field(default_factory=list)


class SimulationAssumptionSchema(BaseModel):
    fix_id: str
    parameter_name: str
    value: float
    unit: str
    description: str


class StageSimulationSchema(BaseModel):
    stage: str
    stage_order: int
    original_effective_capacity: float | None = None
    simulated_effective_capacity: float | None = None
    capacity_change: float | None = None
    original_available_capacity: float
    simulated_available_capacity: float
    historical_good_throughput: float | None = None
    original_utilization: float | None = None


class SimulationResultSchema(BaseModel):
    recommendation_title: str
    fix_id: str
    target_stage: str
    assumption: SimulationAssumptionSchema
    original_line_capacity: float | None = None
    simulated_line_capacity: float | None = None
    capacity_gain_units_hr: float | None = None
    original_available_capacity: float
    simulated_available_capacity: float
    historical_line_good_throughput: float | None = None
    demand_per_hr: float | None = None
    estimated_upper_bound_throughput: float | None = None
    estimated_upper_bound_gain: float | None = None
    estimated_pct_improvement: float | None = None
    original_capacity_constraint: str
    simulated_capacity_constraint: str
    capacity_constraint_shifted: bool
    original_diagnosed_bottleneck: str
    simulated_diagnosed_bottleneck: str
    diagnosed_bottleneck_shifted: bool
    secondary_constraints_after: list[str] = Field(default_factory=list)
    stage_simulations: list[StageSimulationSchema] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class SimulationRunRequest(BaseModel):
    dataset_id: str | None = None
    scenario_key: str | None = None
    demand_per_hr: float | None = Field(default=None, gt=0)
    fix_id: str
    target_stage: str | None = None
    assumption_value: float | None = None
    financial_inputs: FinancialInputsSchema | None = None


class SimulationRunResponse(BaseModel):
    simulation: SimulationResultSchema
    financial: FinancialResultSchema | None = None
