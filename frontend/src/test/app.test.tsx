import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { WorkspaceProvider } from "../context/WorkspaceContext";
import { AppRoutes } from "../App";
import { api } from "../api/client";
import type {
  AnalysisResponse,
  DatasetDetailResponse,
  DatasetUploadResponse,
  ScenarioInfo,
  SimulationRunResponse,
} from "../api/types";

const MOCK_SCENARIOS: ScenarioInfo[] = [
  {
    key: "breakdown",
    title: "Painting breakdowns",
    description: "Painting suffers frequent long breakdowns.",
    expected_bottleneck: "Painting",
    expected_cause: "downtime",
    demand_per_hr: 80,
    dataset_id: "scenario_breakdown",
  },
  {
    key: "slow_tooling",
    title: "Welding tool wear",
    description: "Welding cycle time creeps up.",
    expected_bottleneck: "Welding",
    expected_cause: "slow processing",
    demand_per_hr: 80,
    dataset_id: "scenario_slow_tooling",
  },
];

function makeAnalysis(datasetId: string, demand: number | null, bottleneck: string): AnalysisResponse {
  return {
    analysis_id: `anl_${datasetId}_${demand ?? "none"}`,
    dataset_id: datasetId,
    demand_per_hr: demand,
    quality_report: {
      quality_grade: "High",
      total_rows: 168,
      shift_count: 42,
      stage_count: 2,
      granularity: "stage_shift",
      completeness_pct: 100,
      available_signals: ["capacity", "downtime", "gross_throughput", "cycle_times", "defects"],
      missing_signals: [],
      suspicious_findings: [],
      summary: "All 15 canonical fields are populated.",
    },
    capacity: {
      stages: [
        {
          stage: "Cutting",
          stage_order: 1,
          shift_count: 42,
          machines: 2,
          rated_rate: 55,
          rated_capacity: 110,
          availability: 0.95,
          available_capacity: 104.5,
          performance: 0.97,
          quality: 0.99,
          effective_capacity: 100.3,
          effective_capacity_measured: true,
          gross_throughput: 82,
          good_throughput: 81.2,
          utilization: 80.9,
          total_scheduled_hours: 336,
          total_units_processed: 27552,
          total_defects: 275,
          good_units: 27277,
          avg_production_per_shift: 656,
          downtime_loss: 5.5,
          speed_loss: 3.1,
          quality_loss: 1.1,
          total_loss: 9.7,
          total_downtime_min: 1008,
          starvation_loss_equiv_min: 0,
          blocking_loss_equiv_min: 20,
          avg_queue_end: 5,
        },
        {
          stage: bottleneck,
          stage_order: 2,
          shift_count: 42,
          machines: 2,
          rated_rate: 48,
          rated_capacity: 96,
          availability: 0.72,
          available_capacity: 69.1,
          performance: 0.97,
          quality: 0.97,
          effective_capacity: 65.0,
          effective_capacity_measured: true,
          gross_throughput: 64,
          good_throughput: 62.1,
          utilization: 95.5,
          total_scheduled_hours: 336,
          total_units_processed: 21504,
          total_defects: 645,
          good_units: 20859,
          avg_production_per_shift: 512,
          downtime_loss: 26.9,
          speed_loss: 2.1,
          quality_loss: 2.0,
          total_loss: 31.0,
          total_downtime_min: 5644,
          starvation_loss_equiv_min: 0,
          blocking_loss_equiv_min: 0,
          avg_queue_end: 210,
        },
      ],
      shift_count: 42,
      total_scheduled_hours: 672,
      warnings: [],
    },
    detection: {
      primary_bottleneck: bottleneck,
      effective_capacity: 65.0,
      utilization: 95.5,
      confidence_score: 90,
      confidence_label: "High",
      has_sufficient_evidence: true,
      supporting_evidence: ["Lowest effective capacity in line (65.00 u/hr)."],
      selection_reasons: [`'${bottleneck}' has the lowest effective capacity in the line.`],
      possible_victim_stages: [],
      secondary_constraints: [],
      stage_results: [
        {
          stage: "Cutting",
          stage_order: 1,
          effective_capacity: 100.3,
          available_capacity: 104.5,
          good_throughput: 81.2,
          utilization: 80.9,
          utilization_evidence: "moderate",
          total_starvation_equiv_min: 0,
          total_blocking_equiv_min: 20,
          avg_queue_end: 5,
          queue_trend_direction: "stable",
          queue_trend_slope: 0.0,
          queue_trend_significant: false,
          has_upstream_blocking: false,
          has_downstream_starvation: false,
          is_possible_victim: false,
          victim_reason: null,
          score: 10,
          evidence_notes: [],
        },
        {
          stage: bottleneck,
          stage_order: 2,
          effective_capacity: 65.0,
          available_capacity: 69.1,
          good_throughput: 62.1,
          utilization: 95.5,
          utilization_evidence: "strong",
          total_starvation_equiv_min: 0,
          total_blocking_equiv_min: 0,
          avg_queue_end: 210,
          queue_trend_direction: "increasing",
          queue_trend_slope: 4.5,
          queue_trend_significant: true,
          has_upstream_blocking: false,
          has_downstream_starvation: false,
          is_possible_victim: false,
          victim_reason: null,
          score: 90,
          evidence_notes: ["High utilization (95.5% >= 90%)."],
        },
      ],
      warnings: [],
      finding_tier: "Confirmed",
      capacity_basis: "Effective Capacity",
    },
    root_cause: {
      primary_bottleneck: bottleneck,
      dominant_cause: "Downtime",
      secondary_causes: [],
      evidence_strength: "High",
      demand_per_hr: demand,
      demand_available: demand !== null,
      primary_analysis: {
        stage: bottleneck,
        stage_order: 2,
        rated_capacity: 96,
        available_capacity: 69.1,
        effective_capacity: 65.0,
        dominant_cause: "Downtime",
        secondary_causes: [],
        evidence_strength: "High",
        downtime_loss: 26.9,
        speed_loss: 2.1,
        quality_loss: 2.0,
        total_operational_loss: 31.0,
        downtime_loss_pct: 86.8,
        speed_loss_pct: 6.8,
        quality_loss_pct: 6.4,
        scheduled_downtime_pct: 28.0,
        avg_std_cycle_sec: 75,
        avg_actual_cycle_sec: 77,
        defect_rate_pct: 3.0,
        demand_per_hr: demand,
        demand_available: demand !== null,
        structural_gap_units_hr: demand !== null ? Math.max(0, demand - 96) : null,
        structural_gap_pct: demand !== null ? 0 : null,
        starvation_equiv_min: 0,
        blocking_equiv_min: 0,
        supporting_evidence: ["Downtime loss is 26.90 u/hr."],
        flow_evidence_notes: [],
      },
      stage_analyses: [],
      supporting_evidence: ["Downtime loss is 26.90 u/hr."],
      warnings: [],
    },
    recommendations: {
      primary_bottleneck: bottleneck,
      dominant_cause: "Downtime",
      secondary_causes: [],
      is_tentative: false,
      recommendations: [
        {
          rank: 1,
          fix_id: "dt_preventive_maint",
          title: "Preventive Maintenance Scheduling",
          category: "Downtime",
          target_stage: bottleneck,
          relevance_tier: "Dominant Cause",
          relevance_score: 79,
          ranking_reason: "Dominant Cause (+60) + High evidence (+10) + priority (+9) = 79.",
          why_suggested: `Downtime is the dominant cause at ${bottleneck}.`,
          supporting_signal: "Downtime = 26.9 u/hr",
          intended_issue: "Unplanned breakdowns",
          intended_benefit: "Reduce downtime and stabilize availability.",
          evidence_strength: "High",
          is_tentative: false,
          default_assumption_param: "downtime_reduction_pct",
          default_assumption_value: 40,
          default_assumption_unit: "%",
          default_assumption_description: "40% downtime reduction",
        },
      ],
      excluded_fixes: [],
      warnings: [],
    },
    queue_series: [],
  };
}

function renderApp(initialRoute = "/") {
  return render(
    <MemoryRouter initialEntries={[initialRoute]}>
      <WorkspaceProvider>
        <AppRoutes />
      </WorkspaceProvider>
    </MemoryRouter>
  );
}

describe("Bottleneck Doctor 2.0 Frontend", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.restoreAllMocks();
    vi.spyOn(api, "listScenarios").mockResolvedValue(MOCK_SCENARIOS);
    vi.spyOn(api, "runAnalysis").mockImplementation(async (payload) => {
      if (payload.dataset_id) {
        return makeAnalysis(payload.dataset_id, payload.demand_per_hr ?? null, "CustomStage");
      }
      const key = payload.scenario_key ?? "breakdown";
      return makeAnalysis(
        `scenario_${key}`,
        payload.demand_per_hr ?? 80,
        key === "slow_tooling" ? "Welding" : "Painting"
      );
    });
    vi.spyOn(api, "getDataset").mockResolvedValue({
      dataset_id: "scenario_breakdown",
      source_type: "scenario",
      filename: "sample_breakdown.csv",
      row_count: 168,
      demand_per_hr: 80,
      quality_report: makeAnalysis("scenario_breakdown", 80, "Painting").quality_report,
      preview_rows: [{ shift_date: "2026-11-23", shift_id: "S1", stage: "Painting" }],
      warnings: [],
    } as DatasetDetailResponse);
  });

  it("renders Overview KPIs from API and navigates across all sidebar routes", async () => {
    renderApp("/");
    await waitFor(() => {
      expect(screen.getByText("Production Line Overview")).toBeInTheDocument();
    });
    expect(screen.getAllByText("65.0 u/hr").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("link", { name: "Bottleneck Detection" }));
    await waitFor(() => {
      expect(screen.getByText("Bottleneck Detection & Evidence")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("link", { name: "Root Cause Analysis" }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Root Cause Analysis" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("link", { name: "Recommendations" }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Solution Recommendations" })).toBeInTheDocument();
    });
  });

  it("does NOT inherit scenario demand when uploading a custom CSV", async () => {
    const uploadSpy = vi.spyOn(api, "uploadCsv").mockResolvedValue({
      ok: true,
      dataset_id: "upload_factory_123",
      filename: "factory.csv",
      row_count: 12,
      columns: ["shift_date", "shift_id", "stage"],
      mapping_suggestion: { suggested_mapping: {}, ambiguous_targets: {}, unmapped_columns: [] },
      applied_mapping: {},
      unmapped_columns: [],
      ambiguous_targets: {},
      conversions_applied: [],
      warnings: [],
      errors: [],
      quality_report: makeAnalysis("upload_factory_123", null, "CustomStage").quality_report,
      preview_rows: [],
    } as DatasetUploadResponse);

    renderApp("/data");
    await waitFor(() => {
      expect(screen.getByLabelText("Target demand in units per hour")).toHaveValue(80);
    });

    const fileInput = screen.getByLabelText("Upload production CSV file");
    const csvFile = new File(["a,b\n1,2\n"], "factory.csv", { type: "text/csv" });
    fireEvent.change(fileInput, { target: { files: [csvFile] } });

    await waitFor(() => {
      expect(uploadSpy).toHaveBeenCalled();
      expect(screen.getByLabelText("Target demand in units per hour")).toHaveValue(null);
    });
  });

  it("handles API errors gracefully without crashing", async () => {
    vi.spyOn(api, "runAnalysis").mockRejectedValue(new Error("Backend unreachable"));
    renderApp("/");
    await waitFor(() => {
      expect(screen.getByText("Backend unreachable")).toBeInTheDocument();
    });
  });

  it("runs simulation and displays ROI metrics", async () => {
    const simSpy = vi.spyOn(api, "runSimulation").mockResolvedValue({
      simulation: {
        recommendation_title: "Preventive Maintenance Scheduling",
        fix_id: "dt_preventive_maint",
        target_stage: "Painting",
        assumption: {
          fix_id: "dt_preventive_maint",
          parameter_name: "downtime_reduction_pct",
          value: 40,
          unit: "%",
          description: "40% reduction",
        },
        original_line_capacity: 65,
        simulated_line_capacity: 78,
        capacity_gain_units_hr: 13,
        original_available_capacity: 69.1,
        simulated_available_capacity: 82.9,
        historical_line_good_throughput: 62.1,
        demand_per_hr: 80,
        estimated_upper_bound_throughput: 78,
        estimated_upper_bound_gain: 13,
        estimated_pct_improvement: 20,
        original_capacity_constraint: "Painting",
        simulated_capacity_constraint: "Painting",
        capacity_constraint_shifted: false,
        original_diagnosed_bottleneck: "Painting",
        simulated_diagnosed_bottleneck: "Painting",
        diagnosed_bottleneck_shifted: false,
        secondary_constraints_after: [],
        stage_simulations: [
          {
            stage: "Painting",
            stage_order: 2,
            original_effective_capacity: 65,
            simulated_effective_capacity: 78,
            capacity_change: 13,
            original_available_capacity: 69.1,
            simulated_available_capacity: 82.9,
            historical_good_throughput: 62.1,
            original_utilization: 95.5,
          },
        ],
        warnings: [],
      },
      financial: {
        fix_id: "dt_preventive_maint",
        recommendation_title: "Preventive Maintenance Scheduling",
        currency: "INR",
        is_quantifiable: true,
        upper_bound_gain_units_hr: 13,
        realized_gain_units_hr: 11.05,
        annual_additional_units: 44200,
        annual_contribution_benefit: 1105000,
        annual_net_benefit: 1103000,
        implementation_cost: 40000,
        annual_operating_cost: 2000,
        roi_pct: 2657.5,
        payback_months: 0.44,
        warnings: [],
      },
    } as SimulationRunResponse);

    renderApp("/simulator");
    await waitFor(() => {
      expect(simSpy).toHaveBeenCalled();
      expect(screen.getByText("78.0 u/hr")).toBeInTheDocument();
      expect(screen.getByText("2657.5%")).toBeInTheDocument();
    });
  });
});
