import React, { useEffect, useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  BarChart3,
  CheckSquare,
  FileText,
  Home,
  LayoutDashboard,
  Moon,
  Settings,
  Shield,
  Sun,
  Terminal,
} from "lucide-react";
import { api } from "../api/client";

export function Layout() {
  const [dark, setDark] = useState(true);
  const [pendingCount, setPendingCount] = useState(0);
  const [systemStatus, setSystemStatus] = useState("healthy");

  useEffect(() => {
    const root = document.documentElement;
    if (dark) root.classList.add("dark");
    else root.classList.remove("dark");
  }, [dark]);

  useEffect(() => {
    let alive = true;
    const poll = async () => {
      try {
        const ov = await api.overview();
        if (!alive) return;
        setPendingCount(ov.pending_approvals_count);
        setSystemStatus(ov.system_status);
      } catch {
        // ignore transient poll errors
      }
    };
    poll();
    const id = setInterval(poll, 3000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const navItems = [
    { to: "/", label: "Overview & Story", icon: Home, end: true },
    { to: "/dashboard", label: "Mission Control", icon: LayoutDashboard },
    { to: "/approvals", label: "Approvals", icon: CheckSquare, badge: pendingCount },
    { to: "/live-log", label: "Live Log & Audit", icon: Terminal },
    { to: "/reports", label: "Incident Reports", icon: FileText },
    { to: "/metrics", label: "Eval Metrics", icon: BarChart3 },
    { to: "/settings", label: "Safety & Settings", icon: Settings },
  ];

  const statusPill =
    systemStatus === "healthy"
      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
      : systemStatus === "critical"
      ? "bg-rose-500/15 text-rose-400 border-rose-500/30 animate-pulse"
      : "bg-amber-500/15 text-amber-400 border-amber-500/30";

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100 flex flex-col">
      <header className="no-print sticky top-0 z-30 border-b border-slate-200 dark:border-slate-800/80 bg-white/85 dark:bg-slate-950/85 backdrop-blur">
        <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between gap-4">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="relative w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-500 to-indigo-600 flex items-center justify-center shadow-md shadow-cyan-500/20">
              <Shield className="w-5 h-5 text-white" />
              <Activity className="w-3 h-3 text-cyan-200 absolute" />
            </div>
            <div>
              <div className="text-lg font-extrabold tracking-wider leading-none">FAULTIQ</div>
              <div className="text-[10px] text-slate-500 dark:text-slate-400 tracking-wide">
                AUTONOMOUS INCIDENT RESPONSE
              </div>
            </div>
          </Link>

          <nav className="hidden lg:flex items-center gap-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold transition ${
                      isActive
                        ? "bg-cyan-500/15 text-cyan-500 dark:text-cyan-400"
                        : "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-900"
                    }`
                  }
                >
                  <Icon className="w-4 h-4" />
                  <span>{item.label}</span>
                  {item.badge ? (
                    <span className="ml-1 px-1.5 py-0.2 rounded-full text-[10px] bg-rose-500 text-white font-bold">
                      {item.badge}
                    </span>
                  ) : null}
                </NavLink>
              );
            })}
          </nav>

          <div className="flex items-center gap-2.5">
            <span className={`px-3 py-1 rounded-full text-xs font-semibold border ${statusPill}`}>
              {systemStatus === "healthy" ? "System Healthy" : `Status: ${systemStatus.toUpperCase()}`}
            </span>
            <button
              onClick={() => setDark((d) => !d)}
              aria-label="Toggle theme"
              className="p-2 rounded-lg border border-slate-200 dark:border-slate-800 hover:bg-slate-100 dark:hover:bg-slate-900"
            >
              {dark ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-slate-700" />}
            </button>
          </div>
        </div>

        {/* Mobile Nav */}
        <div className="lg:hidden flex overflow-x-auto gap-1 px-3 pb-2">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `shrink-0 px-2.5 py-1 rounded-md text-xs font-medium ${
                  isActive ? "bg-cyan-500/20 text-cyan-400" : "text-slate-500"
                }`
              }
            >
              {item.label}
              {item.badge ? ` (${item.badge})` : ""}
            </NavLink>
          ))}
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}
