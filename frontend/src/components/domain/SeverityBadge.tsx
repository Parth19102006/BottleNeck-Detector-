import React from "react";

interface SeverityBadgeProps {
  tier: string;
}

export const SeverityBadge: React.FC<SeverityBadgeProps> = ({ tier }) => {
  const normalized = tier.toLowerCase();
  let classes = "bg-slate-100 text-slate-700 border-slate-300";
  if (normalized === "confirmed") {
    classes = "bg-rose-50 text-rose-800 border-rose-200";
  } else if (normalized === "likely") {
    classes = "bg-amber-50 text-amber-800 border-amber-200";
  } else if (normalized === "high") {
    classes = "bg-emerald-50 text-emerald-800 border-emerald-200";
  } else if (normalized === "moderate" || normalized === "medium") {
    classes = "bg-amber-50 text-amber-800 border-amber-200";
  } else if (normalized === "limited" || normalized === "low") {
    classes = "bg-slate-100 text-slate-700 border-slate-300";
  }

  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded border text-xs font-semibold ${classes}`}
    >
      {tier}
    </span>
  );
};
