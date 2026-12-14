import React from "react";
import { useWorkspace } from "../context/WorkspaceContext";
import { CapacityComparisonChart, LossBreakdownChart } from "../components/charts/ProductionCharts";

const fmtPct = (v: number | null, scale100 = true) =>
  v === null ? "Unavailable" : `${(scale100 ? v * 100 : v).toFixed(1)}%`;

const fmtNum = (v: number | null, suffix = "") =>
  v === null ? "Unavailable" : `${v.toFixed(1)}${suffix}`;

export const ProductionAnalysisPage: React.FC = () => {
  const { analysis, loading } = useWorkspace();

  if (loading && !analysis) {
    return <div className="text-sm text-slate-500">Calculating capacity metrics...</div>;
  }
  if (!analysis) {
    return <div className="text-sm text-slate-500">Select or upload a dataset to view capacity analysis.</div>;
  }

  const { capacity } = analysis;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-bold text-slate-900">Production Capacity &amp; OEE Analysis</h1>
        <p className="text-xs text-slate-500">
          Shift-weighted theoretical, available, and effective capacity across {capacity.stages.length} stages ({capacity.total_scheduled_hours.toFixed(1)} scheduled hrs).
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <CapacityComparisonChart stages={capacity.stages} />
        <LossBreakdownChart stages={capacity.stages} />
      </div>

      {/* Stage-wise Metrics Table */}
      <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200">
          <h2 className="text-sm font-semibold text-slate-900">Stage-Wise Performance Breakdown</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-3 py-2.5 font-semibold">Stage</th>
                <th className="px-3 py-2.5 font-semibold text-right">Machines</th>
                <th className="px-3 py-2.5 font-semibold text-right">Rated (u/hr)</th>
                <th className="px-3 py-2.5 font-semibold text-right">Avail. Cap</th>
                <th className="px-3 py-2.5 font-semibold text-right">Eff. Cap</th>
                <th className="px-3 py-2.5 font-semibold text-right">Good TP</th>
                <th className="px-3 py-2.5 font-semibold text-right">Availability</th>
                <th className="px-3 py-2.5 font-semibold text-right">Performance</th>
                <th className="px-3 py-2.5 font-semibold text-right">Quality</th>
                <th className="px-3 py-2.5 font-semibold text-right">Utilization</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {capacity.stages.map((st) => (
                <tr key={st.stage} className="hover:bg-slate-50">
                  <td className="px-3 py-2 font-semibold text-slate-900">
                    {st.stage_order}. {st.stage}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">{st.machines.toFixed(1)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{st.rated_capacity.toFixed(1)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{st.available_capacity.toFixed(1)}</td>
                  <td className="px-3 py-2 text-right tabular-nums font-semibold text-slate-900">
                    {fmtNum(st.effective_capacity)}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">{fmtNum(st.good_throughput)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{fmtPct(st.availability)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{fmtPct(st.performance)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{fmtPct(st.quality)}</td>
                  <td className="px-3 py-2 text-right tabular-nums font-medium">
                    {fmtPct(st.utilization, false)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {capacity.warnings.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 rounded-md p-3 text-xs text-amber-900 space-y-1">
          <div className="font-semibold">Engine Notes</div>
          <ul className="list-disc pl-5 space-y-0.5">
            {capacity.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};
