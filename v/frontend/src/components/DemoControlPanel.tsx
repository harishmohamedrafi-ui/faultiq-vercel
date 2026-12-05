import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Play, RotateCcw, ShieldAlert, Zap } from "lucide-react";
import { api, type ScenarioMeta } from "../api/client";

export function DemoControlPanel({
  scenarios,
  onUpdated,
}: {
  scenarios: ScenarioMeta[];
  onUpdated: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [simRegression, setSimRegression] = useState(false);
  const [banner, setBanner] = useState<string>("");
  const navigate = useNavigate();

  async function handleInject(scenarioId: string) {
    setBusy(true);
    setBanner("");
    try {
      const res = await api.injectFault(scenarioId, simRegression);
      onUpdated();
      if (res.incidents_created?.length) {
        setBanner(`Fault injected (${scenarioId}) -> Incident #${res.incidents_created[0]} detected & investigated.`);
      } else {
        setBanner(`Fault injected (${scenarioId}).`);
      }
    } catch (e: any) {
      setBanner(`Error: ${e.message}`);
    } finally {
      setBusy(false);
    }
  }

  async function handleReset() {
    setBusy(true);
    try {
      await api.resetDemo();
      onUpdated();
      setBanner("Cluster reset to healthy baseline.");
    } finally {
      setBusy(false);
    }
  }

  async function handleEval() {
    setBusy(true);
    try {
      await api.runEvaluation();
      navigate("/metrics");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-2xl border border-cyan-500/30 bg-white dark:bg-slate-900/90 p-5 shadow-lg">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div>
          <div className="flex items-center gap-2 text-cyan-500 font-semibold text-xs uppercase tracking-wider">
            <Zap className="w-4 h-4" /> One-Click Demo Mode Control Panel
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Inject reproducible real-world failures (CBSE 2026 OSM Portal &amp; E-Commerce Checkout) and watch the closed loop act safely.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-2 text-xs px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={simRegression}
              onChange={(e) => setSimRegression(e.target.checked)}
              className="rounded accent-amber-500"
            />
            <span>Simulate Regression (Auto-Rollback Demo)</span>
          </label>
          <button
            onClick={handleEval}
            disabled={busy}
            className="px-3 py-1.5 rounded-lg text-xs font-semibold border border-indigo-500/40 bg-indigo-500/10 text-indigo-400 hover:bg-indigo-500/20 disabled:opacity-50"
          >
            Run Benchmark Suite
          </button>
          <button
            onClick={handleReset}
            disabled={busy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white disabled:opacity-50"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Reset Healthy
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
        {scenarios.map((sc) => (
          <div
            key={sc.id}
            className="flex flex-col justify-between p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60"
          >
            <div>
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="text-[11px] font-bold uppercase tracking-wide text-cyan-500">
                  {sc.domain === "cbse_osm" ? "CBSE 2026 OSM" : sc.domain}
                </span>
                <span className="text-[11px] font-mono text-slate-400">{sc.target_service}</span>
              </div>
              <h4 className="text-sm font-semibold leading-snug mb-1">{sc.name}</h4>
              <p className="text-xs text-slate-500 dark:text-slate-400 line-clamp-3">{sc.description}</p>
            </div>
            <button
              onClick={() => handleInject(sc.id)}
              disabled={busy}
              className="mt-3 w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold bg-rose-600 hover:bg-rose-500 text-white disabled:opacity-50 transition"
            >
              <Play className="w-3.5 h-3.5" /> Inject Fault
            </button>
          </div>
        ))}
      </div>

      {banner && (
        <div className="mt-3 flex items-center gap-2 text-xs px-3 py-2 rounded-lg bg-cyan-500/10 border border-cyan-500/30 text-cyan-400">
          <ShieldAlert className="w-4 h-4 shrink-0" />
          <span>{banner}</span>
        </div>
      )}
    </div>
  );
}
