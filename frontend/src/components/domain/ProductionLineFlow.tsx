import React from "react";
import { ArrowRight, AlertTriangle } from "lucide-react";
import type { BottleneckResult, StageCapacity } from "../../api/types";

interface ProductionLineFlowProps {
  stages: StageCapacity[];
  detection: BottleneckResult;
  onSelectStage?: (stageName: string) => void;
  selectedStage?: string | null;
}

export const ProductionLineFlow: React.FC<ProductionLineFlowProps> = ({
  stages,
  detection,
  onSelectStage,
  selectedStage,
}) => {
  const sorted = [...stages].sort((a, b) => a.stage_order - b.stage_order);
  const detMap = new Map(detection.stage_results.map((s) => [s.stage, s]));
  const secondarySet = new Set(detection.secondary_constraints.map((s) => s.stage));

  return (
    <div className="bg-white border border-slate-200 rounded-md p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            Interactive Production Line Flow
          </h3>
          <p className="text-xs text-slate-500">
            Serial stage sequence ordered by process step. Click any stage to inspect details.
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-sm bg-rose-600 inline-block" />
            Primary Bottleneck
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-sm bg-amber-500 inline-block" />
            Secondary / Victim
          </span>
        </div>
      </div>

      <div className="flex flex-col lg:flex-row items-stretch lg:items-center gap-2 overflow-x-auto pb-1">
        {sorted.map((st, idx) => {
          const det = detMap.get(st.stage);
          const isPrimary = detection.primary_bottleneck === st.stage;
          const isSecondary = secondarySet.has(st.stage);
          const isVictim = det?.is_possible_victim ?? false;
          const isSelected = selectedStage === st.stage;

          let cardStyle = "border-slate-200 bg-slate-50/70 hover:border-slate-300";
          if (isPrimary) {
            cardStyle = "border-rose-400 bg-rose-50/70 ring-1 ring-rose-300";
          } else if (isSecondary || isVictim) {
            cardStyle = "border-amber-300 bg-amber-50/60";
          }
          if (isSelected) {
            cardStyle += " outline outline-2 outline-brand-700";
          }

          const capVal =
            st.effective_capacity !== null ? st.effective_capacity : st.available_capacity;
          const capLabel = st.effective_capacity !== null ? "Eff. Cap" : "Avail. Cap";

          return (
            <React.Fragment key={st.stage}>
              <button
                type="button"
                onClick={() => onSelectStage?.(st.stage)}
                className={`flex-1 min-w-[175px] text-left border rounded-md p-3 transition-colors ${cardStyle}`}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Step {st.stage_order}
                  </span>
                  {isPrimary && (
                    <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-rose-600 text-white">
                      Bottleneck
                    </span>
                  )}
                  {!isPrimary && isVictim && (
                    <span className="inline-flex items-center gap-0.5 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-300">
                      <AlertTriangle className="w-3 h-3" /> Victim
                    </span>
                  )}
                  {!isPrimary && !isVictim && isSecondary && (
                    <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-300">
                      Near-Tie
                    </span>
                  )}
                </div>

                <div className="mt-1 text-sm font-bold text-slate-900 truncate">
                  {st.stage}
                </div>

                <div className="mt-2 grid grid-cols-2 gap-x-2 gap-y-1 text-xs">
                  <div>
                    <div className="text-slate-500 text-[11px]">{capLabel}</div>
                    <div className="font-semibold text-slate-900 tabular-nums">
                      {capVal.toFixed(1)} u/hr
                    </div>
                  </div>
                  <div>
                    <div className="text-slate-500 text-[11px]">Utilization</div>
                    <div className="font-semibold text-slate-900 tabular-nums">
                      {st.utilization !== null ? `${st.utilization.toFixed(1)}%` : "Unavailable"}
                    </div>
                  </div>
                  <div>
                    <div className="text-slate-500 text-[11px]">Avg WIP Queue</div>
                    <div className="font-medium text-slate-700 tabular-nums">
                      {st.avg_queue_end !== null ? `${st.avg_queue_end.toFixed(0)} u` : "Unavailable"}
                    </div>
                  </div>
                  <div>
                    <div className="text-slate-500 text-[11px]">Score</div>
                    <div className="font-medium text-slate-700 tabular-nums">
                      {det ? `${det.score}/100` : "—"}
                    </div>
                  </div>
                </div>
              </button>

              {idx < sorted.length - 1 && (
                <div className="hidden lg:flex items-center justify-center text-slate-400 px-0.5">
                  <ArrowRight className="w-4 h-4" />
                </div>
              )}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
};
