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
  X,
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

interface SidebarProps {
  mobileOpen?: boolean;
  onClose?: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ mobileOpen = false, onClose }) => {
  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/50 md:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}
      <aside
        aria-label="Primary Navigation"
        className={`fixed inset-y-0 left-0 z-40 w-60 shrink-0 bg-slate-900 text-slate-200 flex flex-col border-r border-slate-800 transition-transform md:static md:translate-x-0 md:min-h-screen ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="h-14 px-4 flex items-center justify-between border-b border-slate-800">
          <div className="flex items-center gap-2.5">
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
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close navigation menu"
              className="md:hidden p-1 rounded text-slate-400 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-600"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        <nav className="flex-1 px-2.5 py-4 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={onClose}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-3 py-2 rounded text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-600 ${
                  isActive
                    ? "bg-brand-700 text-white"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="p-3 border-t border-slate-800 text-[11px] text-slate-400 leading-relaxed">
          Deterministic OEE &amp; flow diagnostics. Zero black-box ML.
        </div>
      </aside>
    </>
  );
};
