import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ChevronDown, ChevronRight } from "lucide-react";
import { useWorkspace } from "../context/WorkspaceContext";

export const RecommendationsPage: React.FC = () => {
  const { analysis, loading } = useWorkspace();
  const [showExcluded, setShowExcluded] = useState(false);

  if (loading && !analysis) {
    return <div className="text-sm text-slate-500">Generating recommendations...</div>;
  }
  if (!analysis) {
    return <div className="text-sm text-slate-500">Select or upload a dataset to view recommendations.</div>;
  }

  const { recommendations } = analysis;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Solution Recommendations</h1>
          <p className="text-xs text-slate-500">
            Ranked shop-floor interventions for <strong>{recommendations.primary_bottleneck}</strong> ({recommendations.dominant_cause}).
          </p>
        </div>
        {recommendations.is_tentative && (
          <span className="text-xs font-semibold px-2.5 py-1 rounded bg-amber-50 text-amber-800 border border-amber-200">
            Tentative — Limited Evidence
          </span>
        )}
      </div>

      {recommendations.recommendations.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-md p-6 text-sm text-slate-600">
          No actionable recommendations were triggered for this dataset.
        </div>
      ) : (
        <div className="space-y-3">
          {recommendations.recommendations.map((rec) => (
            <div
              key={`${rec.fix_id}-${rec.target_stage}`}
              className="bg-white border border-slate-200 rounded-md p-4 flex flex-col sm:flex-row sm:items-start justify-between gap-4"
            >
              <div className="space-y-1.5 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-bold px-2 py-0.5 rounded bg-slate-900 text-white tabular-nums">
                    #{rec.rank}
                  </span>
                  <span className="text-xs font-semibold px-2 py-0.5 rounded bg-brand-50 text-brand-800 border border-brand-100">
                    {rec.category}
                  </span>
                  <span className="text-xs font-medium text-slate-600">
                    Target: <strong>{rec.target_stage}</strong>
                  </span>
                  <span className="text-xs text-slate-400">· {rec.relevance_tier} (Score {rec.relevance_score})</span>
                </div>

                <h3 className="text-sm font-bold text-slate-900">{rec.title}</h3>
                <p className="text-xs text-slate-700 leading-relaxed">{rec.why_suggested}</p>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-2 pt-1 text-xs">
                  <div className="bg-slate-50 border border-slate-100 rounded px-2.5 py-1.5 text-slate-600">
                    <strong className="text-slate-700">Signal:</strong> {rec.supporting_signal}
                  </div>
                  <div className="bg-slate-50 border border-slate-100 rounded px-2.5 py-1.5 text-slate-600">
                    <strong className="text-slate-700">Intended Benefit:</strong> {rec.intended_benefit}
                  </div>
                </div>
              </div>

              <div className="shrink-0">
                <Link
                  to={`/simulator?fix=${encodeURIComponent(rec.fix_id)}`}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-brand-700 hover:bg-brand-800 text-white text-xs font-semibold"
                >
                  Simulate <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}

      {recommendations.excluded_fixes.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-md">
          <button
            type="button"
            onClick={() => setShowExcluded((v) => !v)}
            className="w-full px-4 py-3 flex items-center justify-between text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <span>Excluded Catalog Fixes ({recommendations.excluded_fixes.length})</span>
            {showExcluded ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
          </button>
          {showExcluded && (
            <div className="border-t border-slate-200 divide-y divide-slate-100">
              {recommendations.excluded_fixes.map((ex) => (
                <div key={ex.fix_id} className="px-4 py-2 text-xs flex flex-wrap justify-between gap-2">
                  <span className="font-medium text-slate-800">
                    {ex.title} <span className="text-slate-400">({ex.category})</span>
                  </span>
                  <span className="text-slate-500">{ex.reason}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
