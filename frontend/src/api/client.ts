import type {
  AnalysisResponse,
  DatasetDetailResponse,
  DatasetUploadResponse,
  ErrorEnvelope,
  FinancialInputs,
  ScenarioInfo,
  SimulationRunResponse,
} from "./types";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, "") ?? "";

export class ApiClientError extends Error {
  status: number;
  code: string;
  details: string[];

  constructor(status: number, code: string, message: string, details: string[] = []) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, init);
  if (!res.ok) {
    let err: ErrorEnvelope | null = null;
    try {
      err = (await res.json()) as ErrorEnvelope;
    } catch {
      err = null;
    }
    throw new ApiClientError(
      res.status,
      err?.error_code ?? "HTTP_ERROR",
      err?.message ?? `Request failed (${res.status})`,
      err?.details ?? []
    );
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => requestJson<{ status: string; version: string }>("/api/health"),

  listScenarios: async (): Promise<ScenarioInfo[]> => {
    const res = await requestJson<{ scenarios: ScenarioInfo[] }>("/api/scenarios");
    return res.scenarios;
  },

  templateUrl: () => `${BASE_URL}/api/template`,

  uploadCsv: async (
    file: File,
    columnMapping?: Record<string, string>,
    options?: {
      date_format?: string;
      downtime_unit?: string;
      scheduled_unit?: string;
      cycle_time_unit?: string;
    }
  ): Promise<DatasetUploadResponse> => {
    const form = new FormData();
    form.append("file", file);
    if (columnMapping && Object.keys(columnMapping).length > 0) {
      form.append("column_mapping", JSON.stringify(columnMapping));
    }
    if (options) {
      form.append("options", JSON.stringify(options));
    }
    return requestJson<DatasetUploadResponse>("/api/datasets/upload", {
      method: "POST",
      body: form,
    });
  },

  getDataset: (datasetId: string) =>
    requestJson<DatasetDetailResponse>(`/api/datasets/${encodeURIComponent(datasetId)}`),

  runAnalysis: (payload: {
    dataset_id?: string;
    scenario_key?: string;
    demand_per_hr?: number | null;
  }) =>
    requestJson<AnalysisResponse>("/api/analysis/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  runSimulation: (payload: {
    dataset_id?: string;
    scenario_key?: string;
    demand_per_hr?: number | null;
    fix_id: string;
    target_stage?: string;
    assumption_value?: number | null;
    financial_inputs?: FinancialInputs | null;
  }) =>
    requestJson<SimulationRunResponse>("/api/simulation/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};
