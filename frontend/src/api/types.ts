export interface ErrorEnvelope {
  error_code: string;
  message: string;
  details: string[];
}

export interface ScenarioInfo {
  key: string;
  title: string;
  description: string;
  expected_bottleneck: string;
  expected_cause: string;
  demand_per_hr: number;
  dataset_id: string;
}

export interface DataQualityReport {
  quality_grade: "High" | "Moderate" | "Limited" | string;
  total_rows: number;
  shift_count: number;
  stage_count: number;
  granularity: string;
  completeness_pct: number;
  available_signals: string[];
  missing_signals: string[];
  suspicious_findings: string[];
  summary: string;
}

export interface MappingSuggestion {
  suggested_mapping: Record<string, string>;
  ambiguous_targets: Record<string, string[]>;
  unmapped_columns: string[];
}

export interface DatasetUploadResponse {
  ok: boolean;
  dataset_id: string | null;
  filename: string;
  row_count: number;
  columns: string[];
  mapping_suggestion: MappingSuggestion | null;
  applied_mapping: Record<string, string>;
  unmapped_columns: string[];
  ambiguous_targets: Record<string, string[]>;
  conversions_applied: string[];
  warnings: string[];
  errors: string[];
  quality_report: DataQualityReport | null;
  preview_rows: Record<string, unknown>[];
}

export interface DatasetDetailResponse {
  dataset_id: string;
  source_type: "scenario" | "upload";
  filename: string;
  row_count: number;
  demand_per_hr: number | null;
  quality_report: DataQualityReport;
  preview_rows: Record<string, unknown>[];
  warnings: string[];
}

export interface StageCapacity {
  stage: string;
  stage_order: number;
  shift_count: number;
  machines: number;
  rated_rate: number;
  rated_capacity: number;
  availability: number;
  available_capacity: number;
  performance: number | null;
  quality: number | null;
  effective_capacity: number | null;
  effective_capacity_measured: boolean;
  gross_throughput: number;
  good_throughput: number | null;
  utilization: number | null;
  total_scheduled_hours: number;
  total_units_processed: number;
  total_defects: number | null;
  good_units: number | null;
  avg_production_per_shift: number;
  downtime_loss: number;
  speed_loss: number | null;
  quality_loss: number | null;
  total_loss: number | null;
  total_downtime_min: number;
  starvation_loss_equiv_min: number | null;
  blocking_loss_equiv_min: number | null;
  avg_queue_end: number | null;
}

export interface LineCapacityResult {
  stages: StageCapacity[];
  shift_count: number;
  total_scheduled_hours: number;
  warnings: string[];
}

export interface StageDetection {
  stage: string;
  stage_order: number;
  effective_capacity: number | null;
  available_capacity: number;
  good_throughput: number | null;
  utilization: number | null;
  utilization_evidence: string;
  total_starvation_equiv_min: number | null;
  total_blocking_equiv_min: number | null;
  avg_queue_end: number | null;
  queue_trend_direction: string;
  queue_trend_slope: number | null;
  queue_trend_significant: boolean;
  has_upstream_blocking: boolean;
  has_downstream_starvation: boolean;
  is_possible_victim: boolean;
  victim_reason: string | null;
  score: number;
  evidence_notes: string[];
}

export interface SecondaryConstraint {
  stage: string;
  stage_order: number;
  effective_capacity: number;
  pct_above_primary: number;
  utilization: number;
}

export interface BottleneckResult {
  primary_bottleneck: string | null;
  effective_capacity: number | null;
  utilization: number | null;
  confidence_score: number;
  confidence_label: string;
  has_sufficient_evidence: boolean;
  supporting_evidence: string[];
  selection_reasons: string[];
  possible_victim_stages: StageDetection[];
  secondary_constraints: SecondaryConstraint[];
  stage_results: StageDetection[];
  warnings: string[];
  finding_tier: "Confirmed" | "Likely" | "Insufficient Evidence" | string;
  capacity_basis: string;
}

export interface StageRootCause {
  stage: string;
  stage_order: number;
  rated_capacity: number;
  available_capacity: number;
  effective_capacity: number | null;
  dominant_cause: string;
  secondary_causes: string[];
  evidence_strength: string;
  downtime_loss: number;
  speed_loss: number | null;
  quality_loss: number | null;
  total_operational_loss: number | null;
  downtime_loss_pct: number | null;
  speed_loss_pct: number | null;
  quality_loss_pct: number | null;
  scheduled_downtime_pct: number;
  avg_std_cycle_sec: number | null;
  avg_actual_cycle_sec: number | null;
  defect_rate_pct: number | null;
  demand_per_hr: number | null;
  demand_available: boolean;
  structural_gap_units_hr: number | null;
  structural_gap_pct: number | null;
  starvation_equiv_min: number | null;
  blocking_equiv_min: number | null;
  supporting_evidence: string[];
  flow_evidence_notes: string[];
}

export interface RootCauseResult {
  primary_bottleneck: string;
  dominant_cause: string;
  secondary_causes: string[];
  evidence_strength: string;
  demand_per_hr: number | null;
  demand_available: boolean;
  primary_analysis: StageRootCause;
  stage_analyses: StageRootCause[];
  supporting_evidence: string[];
  warnings: string[];
}

export interface Recommendation {
  rank: number;
  fix_id: string;
  title: string;
  category: string;
  target_stage: string;
  relevance_tier: string;
  relevance_score: number;
  ranking_reason: string;
  why_suggested: string;
  supporting_signal: string;
  intended_issue: string;
  intended_benefit: string;
  evidence_strength: string;
  is_tentative: boolean;
  default_assumption_param: string | null;
  default_assumption_value: number | null;
  default_assumption_unit: string | null;
  default_assumption_description: string | null;
}

export interface ExcludedFix {
  fix_id: string;
  title: string;
  category: string;
  reason: string;
}

export interface RecommendationResult {
  primary_bottleneck: string;
  dominant_cause: string;
  secondary_causes: string[];
  is_tentative: boolean;
  recommendations: Recommendation[];
  excluded_fixes: ExcludedFix[];
  warnings: string[];
}

export interface AnalysisResponse {
  analysis_id: string;
  dataset_id: string;
  demand_per_hr: number | null;
  quality_report: DataQualityReport;
  capacity: LineCapacityResult;
  detection: BottleneckResult;
  root_cause: RootCauseResult;
  recommendations: RecommendationResult;
  queue_series: Array<Record<string, string | number | null>>;
}

export interface FinancialInputs {
  contribution_margin_per_unit: number;
  operating_hours_per_year: number;
  implementation_cost: number;
  annual_operating_cost: number;
  realization_factor: number;
  currency: "INR" | "USD";
}

export interface FinancialResult {
  fix_id: string;
  recommendation_title: string;
  currency: "INR" | "USD";
  is_quantifiable: boolean;
  upper_bound_gain_units_hr: number | null;
  realized_gain_units_hr: number | null;
  annual_additional_units: number | null;
  annual_contribution_benefit: number | null;
  annual_net_benefit: number | null;
  implementation_cost: number;
  annual_operating_cost: number;
  roi_pct: number | null;
  payback_months: number | null;
  warnings: string[];
}

export interface StageSimulation {
  stage: string;
  stage_order: number;
  original_effective_capacity: number | null;
  simulated_effective_capacity: number | null;
  capacity_change: number | null;
  original_available_capacity: number;
  simulated_available_capacity: number;
  historical_good_throughput: number | null;
  original_utilization: number | null;
}

export interface SimulationResult {
  recommendation_title: string;
  fix_id: string;
  target_stage: string;
  assumption: {
    fix_id: string;
    parameter_name: string;
    value: number;
    unit: string;
    description: string;
  };
  original_line_capacity: number | null;
  simulated_line_capacity: number | null;
  capacity_gain_units_hr: number | null;
  original_available_capacity: number;
  simulated_available_capacity: number;
  historical_line_good_throughput: number | null;
  demand_per_hr: number | null;
  estimated_upper_bound_throughput: number | null;
  estimated_upper_bound_gain: number | null;
  estimated_pct_improvement: number | null;
  original_capacity_constraint: string;
  simulated_capacity_constraint: string;
  capacity_constraint_shifted: boolean;
  original_diagnosed_bottleneck: string;
  simulated_diagnosed_bottleneck: string;
  diagnosed_bottleneck_shifted: boolean;
  secondary_constraints_after: string[];
  stage_simulations: StageSimulation[];
  warnings: string[];
}

export interface SimulationRunResponse {
  simulation: SimulationResult;
  financial: FinancialResult | null;
}
