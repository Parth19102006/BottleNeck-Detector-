import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiClientError } from "../api/client";
import type {
  AnalysisResponse,
  DatasetUploadResponse,
  ScenarioInfo,
} from "../api/types";

interface WorkspaceState {
  scenarios: ScenarioInfo[];
  sourceMode: "scenario" | "upload";
  scenarioKey: string;
  uploadedDataset: DatasetUploadResponse | null;
  demandPerHr: number | null;
  analysis: AnalysisResponse | null;
  loading: boolean;
  wakingBackend: boolean;
  error: string | null;
  selectScenario: (key: string) => void;
  setUploadedDataset: (res: DatasetUploadResponse) => void;
  setDemandPerHr: (demand: number | null) => void;
  refreshAnalysis: () => Promise<void>;
}

const WorkspaceContext = createContext<WorkspaceState | undefined>(undefined);

const STORAGE_KEY = "bd_workspace_v2";

interface PersistedWorkspace {
  sourceMode: "scenario" | "upload";
  scenarioKey: string;
  uploadedDatasetId: string | null;
  uploadedFilename: string | null;
  uploadDemandPerHr: number | null;
}

function loadPersisted(): PersistedWorkspace {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<PersistedWorkspace>;
      return {
        sourceMode: parsed.sourceMode === "upload" ? "upload" : "scenario",
        scenarioKey: typeof parsed.scenarioKey === "string" ? parsed.scenarioKey : "breakdown",
        uploadedDatasetId: typeof parsed.uploadedDatasetId === "string" ? parsed.uploadedDatasetId : null,
        uploadedFilename: typeof parsed.uploadedFilename === "string" ? parsed.uploadedFilename : null,
        uploadDemandPerHr: typeof parsed.uploadDemandPerHr === "number" ? parsed.uploadDemandPerHr : null,
      };
    }
  } catch {
    // Ignore storage errors
  }
  return {
    sourceMode: "scenario",
    scenarioKey: "breakdown",
    uploadedDatasetId: null,
    uploadedFilename: null,
    uploadDemandPerHr: null,
  };
}

export const WorkspaceProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const initial = loadPersisted();

  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [sourceMode, setSourceMode] = useState<"scenario" | "upload">(initial.sourceMode);
  const [scenarioKey, setScenarioKey] = useState<string>(initial.scenarioKey);
  const [uploadedDataset, setUploadedDatasetState] = useState<DatasetUploadResponse | null>(
    initial.uploadedDatasetId
      ? {
          ok: true,
          dataset_id: initial.uploadedDatasetId,
          filename: initial.uploadedFilename ?? "Uploaded CSV",
          row_count: 0,
          columns: [],
          mapping_suggestion: null,
          applied_mapping: {},
          unmapped_columns: [],
          ambiguous_targets: {},
          conversions_applied: [],
          warnings: [],
          errors: [],
          quality_report: null,
          preview_rows: [],
        }
      : null
  );
  const [scenarioDemandPerHr, setScenarioDemandPerHr] = useState<number | null>(null);
  const [uploadDemandPerHr, setUploadDemandPerHr] = useState<number | null>(initial.uploadDemandPerHr);
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [wakingBackend, setWakingBackend] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const demandPerHr = sourceMode === "scenario" ? scenarioDemandPerHr : uploadDemandPerHr;

  useEffect(() => {
    try {
      const payload: PersistedWorkspace = {
        sourceMode,
        scenarioKey,
        uploadedDatasetId: uploadedDataset?.ok ? uploadedDataset.dataset_id : null,
        uploadedFilename: uploadedDataset?.filename ?? null,
        uploadDemandPerHr,
      };
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
    } catch {
      // Ignore storage errors
    }
  }, [sourceMode, scenarioKey, uploadedDataset, uploadDemandPerHr]);

  useEffect(() => {
    let active = true;
    const wakeTimer = window.setTimeout(() => {
      if (active) setWakingBackend(true);
    }, 2500);

    api
      .listScenarios()
      .then((list) => {
        if (!active) return;
        setScenarios(list);
        const match = list.find((s) => s.key === scenarioKey) ?? list.find((s) => s.key === "breakdown") ?? list[0];
        if (match) {
          setScenarioKey(match.key);
          setScenarioDemandPerHr(match.demand_per_hr);
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to connect to analysis API.");
      })
      .finally(() => {
        window.clearTimeout(wakeTimer);
        if (active) setWakingBackend(false);
      });

    return () => {
      active = false;
      window.clearTimeout(wakeTimer);
    };
  }, []);

  const refreshAnalysis = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      if (sourceMode === "scenario") {
        const res = await api.runAnalysis({
          scenario_key: scenarioKey,
          demand_per_hr: scenarioDemandPerHr,
        });
        setAnalysis(res);
        if (scenarioDemandPerHr === null && res.demand_per_hr !== null) {
          setScenarioDemandPerHr(res.demand_per_hr);
        }
      } else if (uploadedDataset?.ok && uploadedDataset.dataset_id) {
        const res = await api.runAnalysis({
          dataset_id: uploadedDataset.dataset_id,
          demand_per_hr: uploadDemandPerHr,
        });
        setAnalysis(res);
      } else {
        setAnalysis(null);
      }
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 404 && sourceMode === "upload") {
        setAnalysis(null);
        setError("Uploaded dataset expired on server. Please re-upload your CSV in Data Management.");
      } else {
        setError(err instanceof Error ? err.message : "Analysis failed.");
      }
    } finally {
      setLoading(false);
    }
  }, [sourceMode, scenarioKey, scenarioDemandPerHr, uploadedDataset, uploadDemandPerHr]);

  useEffect(() => {
    void refreshAnalysis();
  }, [refreshAnalysis]);

  const selectScenario = useCallback(
    (key: string) => {
      setSourceMode("scenario");
      setScenarioKey(key);
      const meta = scenarios.find((s) => s.key === key);
      setScenarioDemandPerHr(meta ? meta.demand_per_hr : null);
    },
    [scenarios]
  );

  const setUploadedDataset = useCallback((res: DatasetUploadResponse) => {
    setUploadedDatasetState(res);
    if (res.ok && res.dataset_id) {
      setSourceMode("upload");
      // Never inherit previous scenario or previous upload demand
      setUploadDemandPerHr(null);
    }
  }, []);

  const setDemandPerHr = useCallback(
    (demand: number | null) => {
      if (sourceMode === "scenario") {
        setScenarioDemandPerHr(demand);
      } else {
        setUploadDemandPerHr(demand);
      }
    },
    [sourceMode]
  );

  return (
    <WorkspaceContext.Provider
      value={{
        scenarios,
        sourceMode,
        scenarioKey,
        uploadedDataset,
        demandPerHr,
        analysis,
        loading,
        wakingBackend,
        error,
        selectScenario,
        setUploadedDataset,
        setDemandPerHr,
        refreshAnalysis,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
};

export function useWorkspace(): WorkspaceState {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used within WorkspaceProvider");
  }
  return ctx;
}
