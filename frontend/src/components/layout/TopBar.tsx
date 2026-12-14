import React from "react";
import { useWorkspace } from "../../context/WorkspaceContext";
import { SeverityBadge } from "../domain/SeverityBadge";

export const TopBar: React.FC = () => {
  const {
    scenarios,
    sourceMode,
    scenarioKey,
    uploadedDataset,
    demandPerHr,
    analysis,
    wakingBackend,
    selectScenario,
    setDemandPerHr,
  } = useWorkspace();

  return (
    <header className="h-14 bg-white border-b border-slate-200 px-6 flex items-center justify-between gap-4 shrink-0">
      <div className="flex items-center gap-3 min-w-0">
        <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider hidden sm:block">
          Dataset
        </div>
        {sourceMode === "scenario" ? (
          <select
            aria-label="Select Scenario"
            value={scenarioKey}
            onChange={(e) => selectScenario(e.target.value)}
            className="text-xs font-medium text-slate-800 bg-slate-50 border border-slate-300 rounded px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-700"
          >
            {scenarios.map((sc) => (
              <option key={sc.key} value={sc.key}>
                Scenario: {sc.title}
              </option>
            ))}
          </select>
        ) : (
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-slate-800 bg-brand-50 border border-brand-100 px-2.5 py-1 rounded truncate max-w-[220px]">
              CSV: {uploadedDataset?.filename ?? "Custom Upload"}
            </span>
            <button
              type="button"
              onClick={() => selectScenario(scenarioKey)}
              className="text-xs text-brand-700 hover:underline font-medium"
            >
              Switch to Scenario
            </button>
          </div>
        )}

        {analysis && (
          <div className="hidden md:flex items-center gap-1.5 text-xs text-slate-600">
            <span>Quality:</span>
            <SeverityBadge tier={analysis.quality_report.quality_grade} />
          </div>
        )}
      </div>

      <div className="flex items-center gap-3">
        {wakingBackend && (
          <span className="text-xs text-amber-700 bg-amber-50 border border-amber-200 px-2 py-1 rounded">
            Waking analysis engine...
          </span>
        )}

        <label className="flex items-center gap-2 text-xs text-slate-600">
          <span className="font-medium hidden sm:inline">Demand (u/hr):</span>
          <input
            type="number"
            min={1}
            step={5}
            placeholder="Optional"
            value={demandPerHr ?? ""}
            onChange={(e) => {
              const raw = e.target.value.trim();
              if (!raw) {
                setDemandPerHr(null);
              } else {
                const parsed = Number(raw);
                if (Number.isFinite(parsed) && parsed > 0) {
                  setDemandPerHr(parsed);
                }
              }
            }}
            className="w-24 text-xs font-medium text-slate-900 bg-slate-50 border border-slate-300 rounded px-2 py-1.5 tabular-nums focus:outline-none focus:ring-2 focus:ring-brand-700"
          />
        </label>
      </div>
    </header>
  );
};
