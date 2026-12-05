import React, { useEffect, useState } from "react";
import { Play, ShieldCheck } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";

export function MetricsPage() {
  const [latest, setLatest] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const res = await api.evaluationMetrics();
    setLatest(res.latest);
  };

  useEffect(() => {
    load();
  }, []);

  async function runBench() {
    setBusy(true);
    try {
      const run = await api.runEvaluation();
      setLatest(run);
    } finally {
      setBusy(false);
    }
  }

  if (!latest) return <div className="py-12 text-center text-sm text-slate-400">Computing measured evaluation metrics...</div>;

  const cards = [
    { label: "MTTD (Mean Time to Detect)", value: `${latest.mttd_avg_s}s`, sub: "Target: < 120s" },
    { label: "MTTI (Mean Time to Investigate)", value: `${latest.mtti_avg_s}s`, sub: "Tool-grounded RCA + Judge" },
    { label: "MTTR (Mean Time to Recover)", value: `${latest.mttr_avg_s}s`, sub: "Vs ~55 min manual baseline" },
    { label: "Top-1 Root-Cause Accuracy", value: `${(latest.top1_accuracy * 100).toFixed(0)}%`, sub: `Top-3: ${(latest.top3_accuracy * 100).toFixed(0)}%` },
    { label: "False-Positive Rate", value: `${(latest.false_positive_rate * 100).toFixed(1)}%`, sub: "Healthy baseline + cascades" },
    { label: "False-Action Rate", value: `${(latest.false_action_rate * 100).toFixed(0)}%`, sub: "Must be 0% (allow-list enforced)" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Measured Evaluation &amp; Reliability Metrics</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Computed directly from executing all {latest.scenarios_tested} ground-truth fault scenarios plus healthy baseline checks — never hardcoded.
          </p>
        </div>
        <button
          onClick={runBench}
          disabled={busy}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs disabled:opacity-50"
        >
          <Play className="w-3.5 h-3.5" /> {busy ? "Running Benchmark..." : "Re-Run Ground-Truth Suite"}
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {cards.map((c) => (
          <div key={c.label} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
            <div className="text-xs text-slate-500 dark:text-slate-400">{c.label}</div>
            <div className="text-3xl font-extrabold mt-1 text-cyan-400">{c.value}</div>
            <div className="text-[11px] text-slate-400 mt-1">{c.sub}</div>
          </div>
        ))}
      </div>

      {/* Per-Scenario Timing Chart */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
        <h2 className="font-bold text-sm mb-3">Per-Scenario MTTD / MTTI / MTTR (seconds)</h2>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={latest.details_json || []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.35} />
              <XAxis dataKey="scenario_id" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 12 }} />
              <Bar dataKey="mttd_s" name="MTTD (s)" fill="#38bdf8" />
              <Bar dataKey="mtti_s" name="MTTI (s)" fill="#818cf8" />
              <Bar dataKey="mttr_s" name="MTTR (s)" fill="#34d399" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Scenario Ground-Truth Verification Table */}
      <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80">
        <table className="w-full text-xs text-left">
          <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400">
            <tr>
              <th className="p-3">Scenario</th>
              <th className="p-3">Target Service</th>
              <th className="p-3">Detected</th>
              <th className="p-3">Top-1 RCA</th>
              <th className="p-3">Chosen Action</th>
              <th className="p-3">Expected Action</th>
              <th className="p-3">SLO Restored</th>
            </tr>
          </thead>
          <tbody>
            {(latest.details_json || []).map((d: any) => (
              <tr key={d.scenario_id} className="border-b border-slate-100 dark:border-slate-800/60">
                <td className="p-3 font-mono font-semibold">{d.scenario_id}</td>
                <td className="p-3 font-mono">{d.service_name}</td>
                <td className="p-3">{d.detected ? "YES" : "NO"}</td>
                <td className="p-3 text-emerald-400 font-bold">{d.top1_match ? "PASS" : "MISS"}</td>
                <td className="p-3 font-mono text-cyan-400">{d.chosen_action}</td>
                <td className="p-3 font-mono">{d.expected_action}</td>
                <td className="p-3">
                  <span className="inline-flex items-center gap-1 text-emerald-400 font-semibold">
                    <ShieldCheck className="w-3.5 h-3.5" /> {d.slo_restored ? "Restored" : "Failed"}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
