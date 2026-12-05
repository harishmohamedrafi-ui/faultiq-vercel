import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowUpRight,
  Cpu,
  DollarSign,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, type OverviewResponse } from "../api/client";
import { DemoControlPanel } from "../components/DemoControlPanel";
import { DependencyGraph } from "../components/DependencyGraph";
import { CriticalityBadge, StatusBadge } from "../components/StatusBadge";

export function DashboardPage() {
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [selectedService, setSelectedService] = useState<string>("osm-scan-processor");
  const [series, setSeries] = useState<Array<Record<string, any>>>([]);
  const [topology, setTopology] = useState<{ nodes: any[]; edges: any[] }>({ nodes: [], edges: [] });

  const refresh = useCallback(async () => {
    try {
      const [ov, ts, topo] = await Promise.all([
        api.overview(),
        api.timeseries(selectedService, 24),
        api.topology(),
      ]);
      setOverview(ov);
      setSeries(
        ts.map((p) => ({
          ...p,
          time: new Date(p.timestamp).toLocaleTimeString([], { hour12: false, minute: "2-digit", second: "2-digit" }),
          error_pct: Number((p.error_rate * 100).toFixed(2)),
        }))
      );
      setTopology(topo);
    } catch {
      // ignore poll error
    }
  }, [selectedService]);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 2500);
    return () => clearInterval(id);
  }, [refresh]);

  if (!overview) {
    return <div className="text-sm text-slate-400 py-12 text-center">Loading FAULTIQ Mission Control...</div>;
  }

  return (
    <div className="space-y-6">
      {/* Status Banner */}
      <div
        className={`rounded-2xl border p-4 flex flex-wrap items-center justify-between gap-4 ${
          overview.system_status === "healthy"
            ? "border-emerald-500/30 bg-emerald-500/10"
            : "border-rose-500/40 bg-rose-500/10"
        }`}
      >
        <div className="flex items-center gap-3">
          {overview.system_status === "healthy" ? (
            <ShieldCheck className="w-7 h-7 text-emerald-400" />
          ) : (
            <AlertTriangle className="w-7 h-7 text-rose-400 animate-pulse" />
          )}
          <div>
            <h1 className="text-xl font-bold">{overview.status_label}</h1>
            <p className="text-xs text-slate-500 dark:text-slate-300">
              {overview.system_status === "healthy"
                ? "All 10 monitored CBSE OSM & E-Commerce microservices within SLO targets."
                : `Active fault(s) on: ${overview.active_faults.join(", ")}. Business-aware autopilot protecting P0 services.`}
            </p>
          </div>
        </div>
        {overview.pending_approvals_count > 0 && (
          <Link
            to="/approvals"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs"
          >
            Review {overview.pending_approvals_count} Pending Approval(s) <ArrowUpRight className="w-4 h-4" />
          </Link>
        )}
      </div>

      {/* One-Click Demo Control Panel */}
      <DemoControlPanel scenarios={overview.scenarios} onUpdated={refresh} />

      {/* Active Incidents */}
      {overview.active_incidents.length > 0 && (
        <div className="rounded-2xl border border-rose-500/30 bg-white dark:bg-slate-900/80 p-5 space-y-3">
          <h2 className="text-sm font-bold uppercase tracking-wider text-rose-400">Active Incidents</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {overview.active_incidents.map((inc) => (
              <Link
                key={inc.id}
                to={`/incidents/${inc.id}`}
                className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 hover:border-cyan-500/60 bg-slate-50 dark:bg-slate-950/60 flex items-start justify-between gap-3 transition"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono text-cyan-500">INC-{inc.id}</span>
                    <StatusBadge status={inc.status} />
                  </div>
                  <div className="font-semibold text-sm">{inc.title}</div>
                  <div className="text-xs text-slate-500 dark:text-slate-400 line-clamp-2">
                    {inc.root_cause_summary || "Investigating..."}
                  </div>
                </div>
                <ArrowUpRight className="w-4 h-4 text-cyan-500 shrink-0" />
              </Link>
            ))}
          </div>
        </div>
      )}

      {/* Service Health Grid */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold">Service Health Grid (Click a service to chart metrics)</h2>
          <span className="text-xs text-slate-500">10 Services &bull; P0 Checkout &amp; CBSE OSM Protected</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          {overview.services.map((svc) => (
            <button
              key={svc.name}
              onClick={() => setSelectedService(svc.name)}
              className={`text-left p-3.5 rounded-xl border transition ${
                selectedService === svc.name
                  ? "ring-2 ring-cyan-500 border-cyan-500/50"
                  : "border-slate-200 dark:border-slate-800"
              } bg-white dark:bg-slate-900/80`}
            >
              <div className="flex items-center justify-between gap-1 mb-1.5">
                <CriticalityBadge level={svc.criticality} />
                <StatusBadge status={svc.status} />
              </div>
              <div className="font-bold text-xs truncate">{svc.name}</div>
              <div className="text-[11px] text-slate-500 truncate mb-2">
                {svc.version} &bull; {svc.replicas} rep
              </div>
              <div className="grid grid-cols-2 gap-1 text-[11px] font-mono">
                <span>Lat: {svc.latency_ms.toFixed(1)}ms</span>
                <span>Err: {(svc.error_rate * 100).toFixed(2)}%</span>
                <span>CPU: {svc.cpu_pct.toFixed(0)}%</span>
                <span>Mem: {svc.memory_pct.toFixed(0)}%</span>
              </div>
              {svc.unreadable_scan_rate > 0.02 && (
                <div className="mt-1.5 text-[11px] font-semibold text-rose-400">
                  Unreadable scans: {(svc.unreadable_scan_rate * 100).toFixed(1)}%
                </div>
              )}
              {svc.idempotency_conflict_rate > 0.005 && (
                <div className="mt-1.5 text-[11px] font-semibold text-rose-400">
                  Double-charge risk: {(svc.idempotency_conflict_rate * 100).toFixed(1)}%
                </div>
              )}
              {svc.shed_load && (
                <div className="mt-1.5 text-[10px] font-bold text-amber-400">P2 Load Shedding ON</div>
              )}
            </button>
          ))}
        </div>
      </div>

      {/* Live Charts + Predictive Alerts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h3 className="font-bold text-sm">Live Telemetry: <span className="font-mono text-cyan-500">{selectedService}</span></h3>
              <p className="text-xs text-slate-500">Latency (ms) &amp; Error Rate (%) rolling stream</p>
            </div>
            <select
              value={selectedService}
              onChange={(e) => setSelectedService(e.target.value)}
              className="px-2.5 py-1 rounded-lg text-xs border border-slate-300 dark:border-slate-700 bg-transparent"
            >
              {overview.services.map((s) => (
                <option key={s.name} value={s.name} className="bg-slate-900">
                  {s.name}
                </option>
              ))}
            </select>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.35} />
                <XAxis dataKey="time" tick={{ fontSize: 10 }} />
                <YAxis yAxisId="left" tick={{ fontSize: 10 }} />
                <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 10 }} />
                <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 12 }} />
                <Line yAxisId="left" type="monotone" dataKey="latency_ms" name="Latency (ms)" stroke="#22d3ee" strokeWidth={2} dot={false} />
                <Line yAxisId="right" type="monotone" dataKey="error_pct" name="Error (%)" stroke="#f43f5e" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Predictive Failure & Cost Optimization */}
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-bold">
            <TrendingUp className="w-4 h-4 text-amber-400" />
            <span>Predictive Warnings &amp; Cost Advisor</span>
          </div>
          {overview.forecasts.length === 0 ? (
            <p className="text-xs text-slate-500">No imminent exhaustion trends predicted in the 10–60 min window.</p>
          ) : (
            <div className="space-y-2.5 max-h-60 overflow-y-auto">
              {overview.forecasts.map((f, idx) => (
                <div
                  key={idx}
                  className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 space-y-1"
                >
                  <div className="flex items-center justify-between text-xs font-semibold">
                    <span className="font-mono text-cyan-400">{f.service_name}</span>
                    {f.metric === "over_provisioned_replicas" ? (
                      <span className="inline-flex items-center gap-1 text-emerald-400">
                        <DollarSign className="w-3 h-3" /> Cost Savings
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-amber-400">
                        <Cpu className="w-3 h-3" /> ETA {f.eta_minutes}m
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 dark:text-slate-400">{f.summary}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Cascading Dependency Graph */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold">Cascading Failure &amp; Service Dependency Graph</h2>
          <span className="text-xs text-slate-500">Red animated edges highlight active blast-radius propagation</span>
        </div>
        <DependencyGraph nodesData={topology.nodes} edgesData={topology.edges} focusService={selectedService} />
      </div>
    </div>
  );
}
