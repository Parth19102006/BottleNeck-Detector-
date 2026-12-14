import React from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  LineChart,
  Line,
} from "recharts";
import type { FinancialResult, StageCapacity, StageSimulation } from "../../api/types";

const STAGE_LINE_COLORS = ["#1D4ED8", "#0F766E", "#D97706", "#DC2626", "#7C3AED", "#0284C7"];

export const CapacityComparisonChart: React.FC<{ stages: StageCapacity[] }> = ({ stages }) => {
  const data = stages.map((s) => ({
    stage: s.stage,
    "Rated Capacity": Number(s.rated_capacity.toFixed(2)),
    "Available Capacity": Number(s.available_capacity.toFixed(2)),
    "Effective Capacity":
      s.effective_capacity !== null ? Number(s.effective_capacity.toFixed(2)) : null,
    "Good Throughput": s.good_throughput !== null ? Number(s.good_throughput.toFixed(2)) : null,
  }));

  return (
    <div
      role="img"
      aria-label="Bar chart comparing rated, available, effective capacity and good throughput per stage"
      className="bg-white border border-slate-200 rounded-md p-4"
    >
      <h3 className="text-sm font-semibold text-slate-900">Capacity vs. Throughput (units/hr)</h3>
      <p className="text-xs text-slate-500 mb-3">
        Stage-by-stage rated, available, effective capacity, and observed good throughput.
      </p>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
            <XAxis dataKey="stage" tick={{ fontSize: 12, fill: "#334155" }} />
            <YAxis tick={{ fontSize: 12, fill: "#334155" }} />
            <Tooltip />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Bar dataKey="Rated Capacity" fill="#94A3B8" radius={[3, 3, 0, 0]} />
            <Bar dataKey="Available Capacity" fill="#3B82F6" radius={[3, 3, 0, 0]} />
            <Bar dataKey="Effective Capacity" fill="#1D4ED8" radius={[3, 3, 0, 0]} />
            <Bar dataKey="Good Throughput" fill="#0F766E" radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export const LossBreakdownChart: React.FC<{ stages: StageCapacity[] }> = ({ stages }) => {
  const data = stages.map((s) => ({
    stage: s.stage,
    "Downtime Loss": Number(s.downtime_loss.toFixed(2)),
    "Speed Loss": s.speed_loss !== null ? Number(s.speed_loss.toFixed(2)) : 0,
    "Quality Loss": s.quality_loss !== null ? Number(s.quality_loss.toFixed(2)) : 0,
  }));

  return (
    <div
      role="img"
      aria-label="Bar chart comparing rated, available, effective capacity and good throughput per stage"
      className="bg-white border border-slate-200 rounded-md p-4"
    >
      <h3 className="text-sm font-semibold text-slate-900">OEE Loss Breakdown (units/hr)</h3>
      <p className="text-xs text-slate-500 mb-3">
        Capacity lost to downtime, cycle-time slowdown, and quality defects.
      </p>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
            <XAxis dataKey="stage" tick={{ fontSize: 12, fill: "#334155" }} />
            <YAxis tick={{ fontSize: 12, fill: "#334155" }} />
            <Tooltip />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Bar dataKey="Downtime Loss" stackId="loss" fill="#DC2626" />
            <Bar dataKey="Speed Loss" stackId="loss" fill="#D97706" />
            <Bar dataKey="Quality Loss" stackId="loss" fill="#7C3AED" />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export const QueueTrendChart: React.FC<{
  queueSeries: Array<Record<string, string | number | null>>;
  stageNames: string[];
}> = ({ queueSeries, stageNames }) => {
  if (queueSeries.length === 0) {
    return (
      <div className="bg-white border border-slate-200 rounded-md p-4 text-xs text-slate-500">
        WIP queue trend unavailable (no <code>queue_end</code> signal in dataset).
      </div>
    );
  }

  return (
    <div
      role="img"
      aria-label="Bar chart comparing rated, available, effective capacity and good throughput per stage"
      className="bg-white border border-slate-200 rounded-md p-4"
    >
      <h3 className="text-sm font-semibold text-slate-900">WIP Queue Trend Across Shifts</h3>
      <p className="text-xs text-slate-500 mb-3">
        Shift-end work-in-process waiting before each stage (units).
      </p>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={queueSeries} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
            <XAxis dataKey="shift" tick={{ fontSize: 11, fill: "#475569" }} hide={queueSeries.length > 20} />
            <YAxis tick={{ fontSize: 12, fill: "#334155" }} />
            <Tooltip />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            {stageNames.map((name, idx) => (
              <Line
                key={name}
                type="monotone"
                dataKey={name}
                stroke={STAGE_LINE_COLORS[idx % STAGE_LINE_COLORS.length]}
                strokeWidth={2}
                dot={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export const SimulationComparisonChart: React.FC<{ stages: StageSimulation[] }> = ({ stages }) => {
  const usesEffective = stages.every(
    (s) => s.original_effective_capacity !== null && s.simulated_effective_capacity !== null
  );
  const data = stages.map((s) => ({
    stage: s.stage,
    Baseline: Number(
      (usesEffective ? s.original_effective_capacity! : s.original_available_capacity).toFixed(2)
    ),
    Simulated: Number(
      (usesEffective ? s.simulated_effective_capacity! : s.simulated_available_capacity).toFixed(2)
    ),
  }));

  return (
    <div
      role="img"
      aria-label="Bar chart comparing rated, available, effective capacity and good throughput per stage"
      className="bg-white border border-slate-200 rounded-md p-4"
    >
      <h3 className="text-sm font-semibold text-slate-900">
        Before vs. After Stage Capacity ({usesEffective ? "Effective" : "Available"}, units/hr)
      </h3>
      <div className="h-64 mt-3">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
            <XAxis dataKey="stage" tick={{ fontSize: 12, fill: "#334155" }} />
            <YAxis tick={{ fontSize: 12, fill: "#334155" }} />
            <Tooltip />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Bar dataKey="Baseline" fill="#94A3B8" radius={[3, 3, 0, 0]} />
            <Bar dataKey="Simulated" fill="#1D4ED8" radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export const RoiFinancialChart: React.FC<{ financial: FinancialResult }> = ({ financial }) => {
  if (!financial.is_quantifiable) return null;
  const sym = financial.currency === "INR" ? "₹" : "$";
  const data = [
    { metric: "Impl. Cost", amount: Number(financial.implementation_cost.toFixed(0)) },
    { metric: "Annual Op Cost", amount: Number(financial.annual_operating_cost.toFixed(0)) },
    {
      metric: "Gross Benefit/Yr",
      amount: Number((financial.annual_contribution_benefit ?? 0).toFixed(0)),
    },
    {
      metric: "Net Benefit/Yr",
      amount: Number((financial.annual_net_benefit ?? 0).toFixed(0)),
    },
  ];

  return (
    <div
      role="img"
      aria-label="Bar chart of first-year implementation cost, operating cost, and annual financial benefit"
      className="bg-white border border-slate-200 rounded-md p-4"
    >
      <h3 className="text-sm font-semibold text-slate-900">
        First-Year Financial Impact Breakdown ({sym})
      </h3>
      <div className="h-64 mt-3">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 16, left: 8, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
            <XAxis dataKey="metric" tick={{ fontSize: 12, fill: "#334155" }} />
            <YAxis tick={{ fontSize: 12, fill: "#334155" }} />
            <Tooltip formatter={(val: number) => `${sym}${val.toLocaleString()}`} />
            <Bar dataKey="amount" name={`Amount (${sym})`} fill="#0F766E" radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};
