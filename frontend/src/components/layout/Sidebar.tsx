import React from "react";
import { NavLink } from "react-router-dom";
import {
  LayoutDashboard,
  Database,
  BarChart3,
  AlertOctagon,
  SearchCheck,
  Wrench,
  SlidersHorizontal,
  Factory,
} from "lucide-react";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/data", label: "Data Management", icon: Database },
  { to: "/production", label: "Production Analysis", icon: BarChart3 },
  { to: "/bottlenecks", label: "Bottleneck Detection", icon: AlertOctagon },
  { to: "/root-causes", label: "Root Cause Analysis", icon: SearchCheck },
  { to: "/recommendations", label: "Recommendations", icon: Wrench },
  { to: "/simulator", label: "What-If Simulator", icon: SlidersHorizontal },
];

export const Sidebar: React.FC = () => {
  return (
    <aside className="w-60 shrink-0 bg-slate-900 text-slate-200 flex flex-col border-r border-slate-800 min-h-screen">
      <div className="h-14 px-4 flex items-center gap-2.5 border-b border-slate-800">
        <div className="w-7 h-7 rounded bg-brand-700 flex items-center justify-center text-white">
          <Factory className="w-4 h-4" />
        </div>
        <div>
          <div className="text-sm font-bold tracking-tight text-white leading-none">
            Bottleneck Doctor
          </div>
          <div className="text-[10px] font-medium text-slate-400 mt-0.5">
            v2.0 · Industrial Diagnostics
          </div>
        </div>
      </div>

      <nav className="flex-1 px-2.5 py-4 space-y-1">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              `flex items-center gap-2.5 px-3 py-2 rounded text-xs font-medium transition-colors ${
                isActive
                  ? "bg-brand-700 text-white"
                  : "text-slate-300 hover:bg-slate-800 hover:text-white"
              }`
            }
          >
            <Icon className="w-4 h-4 shrink-0" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="p-3 border-t border-slate-800 text-[11px] text-slate-400 leading-relaxed">
        Deterministic OEE &amp; flow diagnostics. Zero black-box ML.
      </div>
    </aside>
  );
};
