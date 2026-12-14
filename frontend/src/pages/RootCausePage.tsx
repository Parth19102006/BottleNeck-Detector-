import React from "react";
import { useWorkspace } from "../context/WorkspaceContext";
import { KpiCard } from "../components/domain/KpiCard";

export const RootCausePage: React.FC = () => {
  const { analysis, loading } = useWorkspace();

  if (loading && !analysis) {
    return <div className="text-sm text-slate-500">Analyzing root causes...</div>;
  }
  if (!analysis) {
    return <div className="text-sm text-slate-500">Select or upload a dataset to view root-cause analysis.</div>;
  }

  const { root_cause } = analysis;
  const primary = root_cause.primary_analysis;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-bold text-slate-900">Root Cause Analysis</h1>
        <p className="text-xs text-slate-500">
          Separating downtime, speed degradation, quality scrap, and demand-driven structural under-capacity for{" "}
          <strong>{root_cause.primary_bottleneck}</strong>.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <KpiCard
          label="Dominant Cause"
          value={root_cause.dominant_cause}
          subtitle={`Evidence strength: ${root_cause.evidence_strength}`}
          accent="danger"
        />
        <KpiCard
          label="Downtime Loss"
          value={`${primary.downtime_loss.toFixed(1)} u/hr`}
          subtitle={`${primary.scheduled_downtime_pct.toFixed(1)}% of scheduled time`}
          accent="warning"
        />
        <KpiCard
          label="Speed Loss"
          value={primary.speed_loss !== null ? `${primary.speed_loss.toFixed(1)} u/hr` : "Unavailable"}
          subtitle={
            primary.avg_actual_cycle_sec !== null && primary.avg_std_cycle_sec !== null
              ? `Cycle: ${primary.avg_actual_cycle_sec.toFixed(1)}s vs ${primary.avg_std_cycle_sec.toFixed(1)}s std`
              : "Cycle times missing"
          }
          accent="primary"
        />
        <KpiCard
          label="Quality Loss"
          value={primary.quality_loss !== null ? `${primary.quality_loss.toFixed(1)} u/hr` : "Unavailable"}
          subtitle={
            primary.defect_rate_pct !== null
              ? `Defect rate: ${primary.defect_rate_pct.toFixed(2)}%`
              : "Defects missing"
          }
          accent="default"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white border border-slate-200 rounded-md p-4 space-y-2">
          <h2 className="text-sm font-semibold text-slate-900">Primary Stage Supporting Evidence</h2>
          <ul className="list-disc pl-5 text-xs text-slate-700 space-y-1.5">
            {root_cause.supporting_evidence.map((ev, idx) => (
              <li key={idx}>{ev}</li>
            ))}
          </ul>
          {primary.flow_evidence_notes.length > 0 && (
            <div className="pt-2 border-t border-slate-100">
              <div className="text-xs font-semibold text-slate-700 mb-1">Material-Flow Context</div>
              <ul className="list-disc pl-5 text-xs text-slate-600 space-y-1">
                {primary.flow_evidence_notes.map((n, i) => (
                  <li key={i}>{n}</li>
                ))}
              </ul>
            </div>
          )}
        </div>

        <div className="bg-white border border-slate-200 rounded-md p-4 space-y-2">
          <h2 className="text-sm font-semibold text-slate-900">Structural Demand Gap</h2>
          {root_cause.demand_available && primary.demand_per_hr !== null ? (
            <dl className="grid grid-cols-2 gap-3 text-xs pt-1">
              <div>
                <dt className="text-slate-500">Target Demand</dt>
                <dd className="font-semibold text-slate-900 tabular-nums">
                  {primary.demand_per_hr.toFixed(1)} u/hr
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Rated Capacity ({primary.stage})</dt>
                <dd className="font-semibold text-slate-900 tabular-nums">
                  {primary.rated_capacity.toFixed(1)} u/hr
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Structural Gap</dt>
                <dd className="font-semibold text-rose-700 tabular-nums">
                  {primary.structural_gap_units_hr !== null
                    ? `${primary.structural_gap_units_hr.toFixed(1)} u/hr (${primary.structural_gap_pct?.toFixed(1)}%)`
                    : "—"}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Secondary Causes</dt>
                <dd className="font-medium text-slate-800">
                  {root_cause.secondary_causes.length > 0
                    ? root_cause.secondary_causes.join(", ")
                    : "None"}
                </dd>
              </div>
            </dl>
          ) : (
            <p className="text-xs text-slate-500">
              Demand was not supplied in the top bar. Enter target demand (units/hr) to evaluate structural under-capacity.
            </p>
          )}
        </div>
      </div>

      {/* All Stages Root Cause Table */}
      <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200">
          <h2 className="text-sm font-semibold text-slate-900">Line-Wide Root Cause Comparison</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-3 py-2.5 font-semibold">Stage</th>
                <th className="px-3 py-2.5 font-semibold">Dominant Cause</th>
                <th className="px-3 py-2.5 font-semibold">Strength</th>
                <th className="px-3 py-2.5 font-semibold text-right">Downtime (u/hr)</th>
                <th className="px-3 py-2.5 font-semibold text-right">Speed (u/hr)</th>
                <th className="px-3 py-2.5 font-semibold text-right">Quality (u/hr)</th>
                <th className="px-3 py-2.5 font-semibold text-right">Structural Gap</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {root_cause.stage_analyses.map((s) => (
                <tr key={s.stage} className={s.stage === root_cause.primary_bottleneck ? "bg-rose-50/40" : ""}>
                  <td className="px-3 py-2 font-semibold text-slate-900">
                    {s.stage_order}. {s.stage}
                  </td>
                  <td className="px-3 py-2 font-medium text-slate-800">{s.dominant_cause}</td>
                  <td className="px-3 py-2">{s.evidence_strength}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{s.downtime_loss.toFixed(1)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {s.speed_loss !== null ? s.speed_loss.toFixed(1) : "Unavailable"}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {s.quality_loss !== null ? s.quality_loss.toFixed(1) : "Unavailable"}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {s.structural_gap_units_hr !== null ? `${s.structural_gap_units_hr.toFixed(1)} u/hr` : "Unavailable"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
