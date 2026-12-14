import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { useWorkspace } from "../context/WorkspaceContext";
import { KpiCard } from "../components/domain/KpiCard";
import { ProductionLineFlow } from "../components/domain/ProductionLineFlow";
import { SeverityBadge } from "../components/domain/SeverityBadge";

export const OverviewPage: React.FC = () => {
  const { analysis, loading, error } = useWorkspace();
  const [selectedStage, setSelectedStage] = useState<string | null>(null);

  if (loading && !analysis) {
    return <div className="text-sm text-slate-500">Running production diagnostics...</div>;
  }

  if (error && !analysis) {
    return (
      <div className="bg-rose-50 border border-rose-200 text-rose-800 rounded-md p-4 text-sm">
        {error}
      </div>
    );
  }

  if (!analysis) {
    return (
      <div className="bg-white border border-slate-200 rounded-md p-6 text-sm text-slate-600">
        No active dataset. Select a scenario in the top bar or upload a CSV in{" "}
        <Link to="/data" className="text-brand-700 font-medium hover:underline">
          Data Management
        </Link>
        .
      </div>
    );
  }

  const { detection, root_cause, recommendations, capacity, quality_report } = analysis;
  const primaryCap = capacity.stages.find((s) => s.stage === detection.primary_bottleneck);
  const lineCap = primaryCap?.effective_capacity ?? primaryCap?.available_capacity ?? null;
  const topRec = recommendations.recommendations[0];
  const inspected = selectedStage
    ? capacity.stages.find((s) => s.stage === selectedStage)
    : primaryCap;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Production Line Overview</h1>
          <p className="text-xs text-slate-500">
            {quality_report.stage_count} stages · {quality_report.shift_count} shifts ·{" "}
            {quality_report.completeness_pct.toFixed(0)}% schema completeness
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500">Finding Tier:</span>
          <SeverityBadge tier={detection.finding_tier} />
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <KpiCard
          label="Primary Bottleneck"
          value={detection.primary_bottleneck ?? "Undetermined"}
          subtitle={`Confidence: ${detection.confidence_score}/100 (${detection.confidence_label})`}
          accent="danger"
        />
        <KpiCard
          label="Line Constraint Capacity"
          value={lineCap !== null ? `${lineCap.toFixed(1)} u/hr` : "Unavailable"}
          subtitle={detection.capacity_basis}
          accent="primary"
        />
        <KpiCard
          label="Dominant Root Cause"
          value={root_cause.dominant_cause}
          subtitle={`Evidence: ${root_cause.evidence_strength}`}
          accent="warning"
        />
        <KpiCard
          label="Target Demand"
          value={analysis.demand_per_hr !== null ? `${analysis.demand_per_hr.toFixed(1)} u/hr` : "Not Provided"}
          subtitle={
            analysis.demand_per_hr !== null
              ? "Structural gap & ROI enabled"
              : "Provide demand for ROI"
          }
          accent="default"
        />
      </div>

      <ProductionLineFlow
        stages={capacity.stages}
        detection={detection}
        selectedStage={inspected?.stage ?? null}
        onSelectStage={setSelectedStage}
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white border border-slate-200 rounded-md p-4">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-sm font-semibold text-slate-900">
              Stage Snapshot: {inspected?.stage ?? "—"}
            </h3>
            <Link
              to="/bottlenecks"
              className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
            >
              Detection details <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          {inspected ? (
            <dl className="grid grid-cols-2 gap-3 text-xs mt-3">
              <div>
                <dt className="text-slate-500">Availability</dt>
                <dd className="font-semibold text-slate-900 tabular-nums">
                  {(inspected.availability * 100).toFixed(1)}%
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Performance</dt>
                <dd className="font-semibold text-slate-900 tabular-nums">
                  {inspected.performance !== null
                    ? `${(inspected.performance * 100).toFixed(1)}%`
                    : "Unavailable"}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Quality</dt>
                <dd className="font-semibold text-slate-900 tabular-nums">
                  {inspected.quality !== null
                    ? `${(inspected.quality * 100).toFixed(1)}%`
                    : "Unavailable"}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Good Throughput</dt>
                <dd className="font-semibold text-slate-900 tabular-nums">
                  {inspected.good_throughput !== null
                    ? `${inspected.good_throughput.toFixed(1)} u/hr`
                    : "Unavailable"}
                </dd>
              </div>
            </dl>
          ) : null}
        </div>

        <div className="bg-white border border-slate-200 rounded-md p-4">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-sm font-semibold text-slate-900">Top Recommended Action</h3>
            <Link
              to="/simulator"
              className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
            >
              Simulate impact <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          {topRec ? (
            <div className="mt-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold px-2 py-0.5 rounded bg-brand-50 text-brand-800 border border-brand-100">
                  #{topRec.rank} · {topRec.category}
                </span>
                <span className="text-xs text-slate-500">Target: {topRec.target_stage}</span>
              </div>
              <div className="mt-1.5 text-sm font-semibold text-slate-900">{topRec.title}</div>
              <p className="mt-1 text-xs text-slate-600 leading-relaxed">{topRec.why_suggested}</p>
            </div>
          ) : (
            <p className="text-xs text-slate-500 mt-2">
              No actionable interventions triggered for this dataset.
            </p>
          )}
        </div>
      </div>
    </div>
  );
};
