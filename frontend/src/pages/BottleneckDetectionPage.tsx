import React from "react";
import { useWorkspace } from "../context/WorkspaceContext";
import { KpiCard } from "../components/domain/KpiCard";
import { SeverityBadge } from "../components/domain/SeverityBadge";
import { QueueTrendChart } from "../components/charts/ProductionCharts";

export const BottleneckDetectionPage: React.FC = () => {
  const { analysis, loading } = useWorkspace();

  if (loading && !analysis) {
    return <div className="text-sm text-slate-500">Running bottleneck detection...</div>;
  }
  if (!analysis) {
    return <div className="text-sm text-slate-500">Select or upload a dataset to view bottleneck detection.</div>;
  }

  const { detection, queue_series, capacity } = analysis;
  const stageNames = capacity.stages.map((s) => s.stage);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Bottleneck Detection &amp; Evidence</h1>
          <p className="text-xs text-slate-500">
            Explainable multi-signal diagnosis combining capacity, utilization, WIP queue trends, and flow blocking/starvation.
          </p>
        </div>
        <SeverityBadge tier={detection.finding_tier} />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
        <KpiCard
          label="Primary Bottleneck"
          value={detection.primary_bottleneck ?? "Undetermined"}
          subtitle={detection.capacity_basis}
          accent="danger"
        />
        <KpiCard
          label="Heuristic Confidence"
          value={`${detection.confidence_score}/100`}
          subtitle={`${detection.confidence_label} confidence`}
          accent="primary"
        />
        <KpiCard
          label="Utilization"
          value={detection.utilization !== null ? `${detection.utilization.toFixed(1)}%` : "Unavailable"}
          subtitle="Good throughput / Effective capacity"
          accent="default"
        />
      </div>

      {/* Selection Reasons & Supporting Evidence */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white border border-slate-200 rounded-md p-4">
          <h2 className="text-sm font-semibold text-slate-900 mb-2">Selection Reasons</h2>
          <ul className="list-disc pl-5 text-xs text-slate-700 space-y-1.5">
            {detection.selection_reasons.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
        </div>

        <div className="bg-white border border-slate-200 rounded-md p-4">
          <h2 className="text-sm font-semibold text-slate-900 mb-2">
            Secondary Constraints &amp; Victim Checks
          </h2>
          {detection.secondary_constraints.length > 0 ? (
            <div className="space-y-1.5 text-xs text-slate-700 mb-3">
              {detection.secondary_constraints.map((sc) => (
                <div key={sc.stage} className="bg-amber-50 border border-amber-200 rounded px-2.5 py-1.5">
                  <strong>{sc.stage}</strong> is within +{sc.pct_above_primary.toFixed(1)}% of primary capacity ({sc.effective_capacity.toFixed(1)} u/hr).
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-500 mb-3">No secondary constraints within 10% of primary.</p>
          )}

          {detection.possible_victim_stages.length > 0 && (
            <div className="space-y-1.5 text-xs text-slate-700">
              {detection.possible_victim_stages.map((v) => (
                <div key={v.stage} className="bg-slate-50 border border-slate-200 rounded px-2.5 py-1.5">
                  <strong>Possible Victim — {v.stage}:</strong> {v.victim_reason}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <QueueTrendChart queueSeries={queue_series} stageNames={stageNames} />

      {/* Stage Evidence Table */}
      <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200">
          <h2 className="text-sm font-semibold text-slate-900">Stage-Level Detection Matrix</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-3 py-2.5 font-semibold">Stage</th>
                <th className="px-3 py-2.5 font-semibold text-right">Score</th>
                <th className="px-3 py-2.5 font-semibold text-right">Util. Evidence</th>
                <th className="px-3 py-2.5 font-semibold">Queue Trend</th>
                <th className="px-3 py-2.5 font-semibold text-right">Starved (eq. min)</th>
                <th className="px-3 py-2.5 font-semibold text-right">Blocked (eq. min)</th>
                <th className="px-3 py-2.5 font-semibold">Evidence Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {detection.stage_results.map((s) => (
                <tr key={s.stage} className={s.stage === detection.primary_bottleneck ? "bg-rose-50/40" : ""}>
                  <td className="px-3 py-2 font-semibold text-slate-900">
                    {s.stage_order}. {s.stage}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums font-semibold">{s.score}/100</td>
                  <td className="px-3 py-2 text-right capitalize">{s.utilization_evidence}</td>
                  <td className="px-3 py-2 capitalize">
                    {s.queue_trend_direction}
                    {s.queue_trend_slope !== null ? ` (${s.queue_trend_slope >= 0 ? "+" : ""}${s.queue_trend_slope.toFixed(2)}/shift)` : ""}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {s.total_starvation_equiv_min !== null ? s.total_starvation_equiv_min.toFixed(1) : "Unavailable"}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {s.total_blocking_equiv_min !== null ? s.total_blocking_equiv_min.toFixed(1) : "Unavailable"}
                  </td>
                  <td className="px-3 py-2 text-slate-600">{s.evidence_notes.join(" · ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
