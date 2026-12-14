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

export const WorkspaceProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [sourceMode, setSourceMode] = useState<"scenario" | "upload">("scenario");
  const [scenarioKey, setScenarioKey] = useState<string>("breakdown");
  const [uploadedDataset, setUploadedDatasetState] = useState<DatasetUploadResponse | null>(null);
  const [demandPerHr, setDemandState] = useState<number | null>(80);
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [wakingBackend, setWakingBackend] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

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
        const first = list.find((s) => s.key === "breakdown") ?? list[0];
        if (first) {
          setScenarioKey(first.key);
          setDemandState(first.demand_per_hr);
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
          demand_per_hr: demandPerHr,
        });
        setAnalysis(res);
      } else if (uploadedDataset?.ok && uploadedDataset.dataset_id) {
        const res = await api.runAnalysis({
          dataset_id: uploadedDataset.dataset_id,
          demand_per_hr: demandPerHr,
        });
        setAnalysis(res);
      } else {
        setAnalysis(null);
      }
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 404 && sourceMode === "upload") {
        setError("Uploaded dataset expired on server. Please re-upload your CSV in Data Management.");
      } else {
        setError(err instanceof Error ? err.message : "Analysis failed.");
      }
    } finally {
      setLoading(false);
    }
  }, [sourceMode, scenarioKey, uploadedDataset, demandPerHr]);

  useEffect(() => {
    void refreshAnalysis();
  }, [refreshAnalysis]);

  const selectScenario = useCallback(
    (key: string) => {
      setSourceMode("scenario");
      setScenarioKey(key);
      const meta = scenarios.find((s) => s.key === key);
      if (meta) {
        setDemandState(meta.demand_per_hr);
      }
    },
    [scenarios]
  );

  const setUploadedDataset = useCallback((res: DatasetUploadResponse) => {
    setUploadedDatasetState(res);
    if (res.ok && res.dataset_id) {
      setSourceMode("upload");
    }
  }, []);

  const setDemandPerHr = useCallback((demand: number | null) => {
    setDemandState(demand);
  }, []);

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
