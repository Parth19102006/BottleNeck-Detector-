import React from "react";

interface KpiCardProps {
  label: string;
  value: string;
  subtitle?: string;
  accent?: "default" | "primary" | "danger" | "warning" | "success";
}

const ACCENT_BORDER: Record<NonNullable<KpiCardProps["accent"]>, string> = {
  default: "border-t-slate-300",
  primary: "border-t-brand-700",
  danger: "border-t-rose-600",
  warning: "border-t-amber-500",
  success: "border-t-emerald-600",
};

export const KpiCard: React.FC<KpiCardProps> = ({
  label,
  value,
  subtitle,
  accent = "default",
}) => {
  return (
    <div
      className={`bg-white border border-slate-200 border-t-2 ${ACCENT_BORDER[accent]} rounded-md px-4 py-3.5`}
    >
      <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
        {label}
      </div>
      <div className="mt-1.5 text-2xl font-bold text-slate-900 tabular-nums leading-tight">
        {value}
      </div>
      {subtitle && (
        <div className="mt-1 text-xs text-slate-500 leading-snug">{subtitle}</div>
      )}
    </div>
  );
};
