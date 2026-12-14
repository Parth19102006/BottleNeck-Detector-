import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { FinancialInputs, SimulationRunResponse } from "../api/types";
import { useWorkspace } from "../context/WorkspaceContext";
import { KpiCard } from "../components/domain/KpiCard";
import { SimulationComparisonChart, RoiFinancialChart } from "../components/charts/ProductionCharts";

export const SimulatorPage: React.FC = () => {
  const { analysis, sourceMode, scenarioKey, uploadedDataset, demandPerHr } = useWorkspace();
  const [searchParams] = useSearchParams();

  const recs = analysis?.recommendations.recommendations ?? [];
  const requestedFix = searchParams.get("fix");

  const [selectedFixKey, setSelectedFixKey] = useState<string>("");
  const [assumptionVal, setAssumptionVal] = useState<number>(40);

  const [currency, setCurrency] = useState<"INR" | "USD">("INR");
  const [margin, setMargin] = useState<number>(25);
  const [opHours, setOpHours] = useState<number>(4000);
  const [implCost, setImplCost] = useState<number>(40000);
  const [annualOpCost, setAnnualOpCost] = useState<number>(2000);
  const [realization, setRealization] = useState<number>(0.85);

  const [simResult, setSimResult] = useState<SimulationRunResponse | null>(null);
  const [simLoading, setSimLoading] = useState(false);
  const [simError, setSimError] = useState<string | null>(null);

  useEffect(() => {
    if (recs.length === 0) return;
    const match = requestedFix
      ? recs.find((r) => r.fix_id === requestedFix) ?? recs[0]
      : recs[0];
    setSelectedFixKey(`${match.fix_id}::${match.target_stage}`);
    setAssumptionVal(match.default_assumption_value ?? 25);
  }, [analysis?.analysis_id, requestedFix]);

  const activeRec = recs.find(
    (r) => `${r.fix_id}::${r.target_stage}` === selectedFixKey
  );

  const runSim = async () => {
    if (!activeRec) return;
    if (!Number.isFinite(opHours) || opHours <= 0) {
      setSimError("Operating hours per year must be greater than 0.");
      return;
    }
    if (!Number.isFinite(implCost) || implCost < 0 || !Number.isFinite(annualOpCost) || annualOpCost < 0) {
      setSimError("Implementation and operating costs must be non-negative.");
      return;
    }
    if (!Number.isFinite(realization) || realization <= 0 || realization > 1) {
      setSimError("Realization factor must be between 0 (exclusive) and 1 (inclusive).");
      return;
    }
    setSimLoading(true);
    setSimError(null);
    try {
      const finInputs: FinancialInputs = {
        contribution_margin_per_unit: margin,
        operating_hours_per_year: opHours,
        implementation_cost: implCost,
        annual_operating_cost: annualOpCost,
        realization_factor: realization,
        currency,
      };
      const res = await api.runSimulation({
        scenario_key: sourceMode === "scenario" ? scenarioKey : undefined,
        dataset_id: sourceMode === "upload" ? uploadedDataset?.dataset_id ?? undefined : undefined,
        demand_per_hr: demandPerHr,
        fix_id: activeRec.fix_id,
        target_stage: activeRec.target_stage,
        assumption_value: assumptionVal,
        financial_inputs: finInputs,
      });
      setSimResult(res);
    } catch (err) {
      setSimError(err instanceof Error ? err.message : "Simulation failed.");
    } finally {
      setSimLoading(false);
    }
  };

  useEffect(() => {
    if (activeRec) {
      void runSim();
    }
  }, [selectedFixKey, assumptionVal, demandPerHr, currency, margin, opHours, implCost, annualOpCost, realization]);

  if (!analysis) {
    return <div className="text-sm text-slate-500">Select or upload a dataset to run simulations.</div>;
  }

  if (recs.length === 0) {
    return (
      <div className="bg-white border border-slate-200 rounded-md p-6 text-sm text-slate-600">
        No actionable recommendations are available to simulate for this dataset.
      </div>
    );
  }

  const sym = currency === "INR" ? "₹" : "$";
  const sim = simResult?.simulation;
  const fin = simResult?.financial;

  const isMachines = activeRec?.default_assumption_param === "additional_machines";
  const maxSlider = isMachines ? 10 : activeRec?.default_assumption_param?.includes("cycle") || activeRec?.default_assumption_param?.includes("workload") ? 95 : 100;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-bold text-slate-900">What-If Simulator &amp; Financial ROI</h1>
        <p className="text-xs text-slate-500">
          Model explicit intervention assumptions, detect constraint shifts, and estimate conservative financial payback.
        </p>
      </div>

      {/* Controls */}
      <div className="bg-white border border-slate-200 rounded-md p-4 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <label className="text-xs">
            <span className="block font-semibold text-slate-700 mb-1">Recommended Intervention</span>
            <select
              value={selectedFixKey}
              onChange={(e) => {
                const key = e.target.value;
                setSelectedFixKey(key);
                const found = recs.find((r) => `${r.fix_id}::${r.target_stage}` === key);
                if (found?.default_assumption_value !== null && found?.default_assumption_value !== undefined) {
                  setAssumptionVal(found.default_assumption_value);
                }
              }}
              className="w-full border border-slate-300 rounded px-2.5 py-2 text-xs bg-white font-medium"
            >
              {recs.map((r) => (
                <option key={`${r.fix_id}::${r.target_stage}`} value={`${r.fix_id}::${r.target_stage}`}>
                  #{r.rank} · {r.title} ({r.target_stage})
                </option>
              ))}
            </select>
          </label>

          <div className="text-xs">
            <div className="flex items-center justify-between mb-1">
              <span className="font-semibold text-slate-700">
                {activeRec?.default_assumption_param ?? "Assumption"} ({activeRec?.default_assumption_unit ?? "%"})
              </span>
              <span className="font-bold text-brand-700 tabular-nums">
                {assumptionVal} {activeRec?.default_assumption_unit ?? "%"}
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={maxSlider}
              step={isMachines ? 1 : 5}
              value={assumptionVal}
              onChange={(e) => setAssumptionVal(Number(e.target.value))}
              className="w-full accent-brand-700"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 pt-3 border-t border-slate-100 text-xs">
          <label>
            <span className="block text-slate-500 mb-1">Currency</span>
            <select
              value={currency}
              onChange={(e) => setCurrency(e.target.value as "INR" | "USD")}
              className="w-full border border-slate-300 rounded px-2 py-1.5 bg-white"
            >
              <option value="INR">INR (₹)</option>
              <option value="USD">USD ($)</option>
            </select>
          </label>
          <label>
            <span className="block text-slate-500 mb-1">Margin ({sym}/u)</span>
            <input
              type="number"
              value={margin}
              onChange={(e) => setMargin(Number(e.target.value))}
              className="w-full border border-slate-300 rounded px-2 py-1.5 tabular-nums"
            />
          </label>
          <label>
            <span className="block text-slate-500 mb-1">Op. Hours / Yr</span>
            <input
              type="number"
              min={100}
              step={250}
              value={opHours}
              onChange={(e) => setOpHours(Math.max(1, Number(e.target.value)))}
              className="w-full border border-slate-300 rounded px-2 py-1.5 tabular-nums"
            />
          </label>
          <label>
            <span className="block text-slate-500 mb-1">Impl. Cost ({sym})</span>
            <input
              type="number"
              min={0}
              step={5000}
              value={implCost}
              onChange={(e) => setImplCost(Math.max(0, Number(e.target.value)))}
              className="w-full border border-slate-300 rounded px-2 py-1.5 tabular-nums"
            />
          </label>
          <label>
            <span className="block text-slate-500 mb-1">Annual Op Cost ({sym})</span>
            <input
              type="number"
              min={0}
              step={1000}
              value={annualOpCost}
              onChange={(e) => setAnnualOpCost(Math.max(0, Number(e.target.value)))}
              className="w-full border border-slate-300 rounded px-2 py-1.5 tabular-nums"
            />
          </label>
          <label>
            <span className="block text-slate-500 mb-1">Realization (0-1)</span>
            <input
              type="number"
              min={0.1}
              max={1}
              step={0.05}
              value={realization}
              onChange={(e) => setRealization(Math.min(1, Math.max(0.05, Number(e.target.value))))}
              className="w-full border border-slate-300 rounded px-2 py-1.5 tabular-nums"
            />
          </label>
        </div>
      </div>

      {simError && (
        <div className="bg-rose-50 border border-rose-200 text-rose-800 rounded-md p-3 text-xs">
          {simError}
        </div>
      )}

      {sim && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            <KpiCard
              label="Simulated Line Capacity"
              value={sim.simulated_line_capacity !== null ? `${sim.simulated_line_capacity.toFixed(1)} u/hr` : "Unavailable"}
              subtitle={
                sim.capacity_gain_units_hr !== null
                  ? `Gain: ${sim.capacity_gain_units_hr >= 0 ? "+" : ""}${sim.capacity_gain_units_hr.toFixed(1)} u/hr`
                  : "Partial-signal dataset"
              }
              accent="primary"
            />
            <KpiCard
              label="Constraint Shift"
              value={sim.capacity_constraint_shifted ? `Shifted → ${sim.simulated_capacity_constraint}` : `Remains ${sim.simulated_capacity_constraint}`}
              subtitle={`Diagnosed bottleneck: ${sim.simulated_diagnosed_bottleneck}`}
              accent={sim.capacity_constraint_shifted ? "warning" : "default"}
            />
            <KpiCard
              label="1st-Year ROI"
              value={fin?.is_quantifiable && fin.roi_pct !== null ? `${fin.roi_pct.toFixed(1)}%` : "Unavailable"}
              subtitle={fin?.is_quantifiable ? `Net: ${sym}${(fin.annual_net_benefit ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}/yr` : "Requires demand & gain"}
              accent="success"
            />
            <KpiCard
              label="Payback Period"
              value={fin?.is_quantifiable && fin.payback_months !== null ? `${fin.payback_months.toFixed(1)} mo` : "Unavailable"}
              subtitle={simLoading ? "Updating..." : `Realization: ${(realization * 100).toFixed(0)}%`}
              accent="default"
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <SimulationComparisonChart stages={sim.stage_simulations} />
            {fin && <RoiFinancialChart financial={fin} />}
          </div>

          {sim.warnings.length > 0 && (
            <div className="bg-amber-50 border border-amber-200 rounded-md p-3 text-xs text-amber-900 space-y-1">
              <div className="font-semibold">Simulation &amp; Financial Caveats</div>
              <ul className="list-disc pl-5 space-y-0.5">
                {sim.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </div>
  );
};
