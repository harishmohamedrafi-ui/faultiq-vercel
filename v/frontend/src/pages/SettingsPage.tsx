import React, { useEffect, useState } from "react";
import { Lock, Save } from "lucide-react";
import { api } from "../api/client";

export function SettingsPage() {
  const [config, setConfig] = useState<Record<string, any>>({});
  const [allowList, setAllowList] = useState<Record<string, any>>({});
  const [services, setServices] = useState<any[]>([]);
  const [savedMsg, setSavedMsg] = useState("");

  useEffect(() => {
    api.settings().then((res) => {
      setConfig(res.config);
      setAllowList(res.allow_list);
      setServices(res.services);
    });
  }, []);

  async function handleSave() {
    const critOverrides: Record<string, string> = {};
    const scopeOverrides: Record<string, boolean> = {};
    for (const s of services) {
      critOverrides[s.name] = s.criticality;
      scopeOverrides[s.name] = s.in_autonomous_scope;
    }
    const res: any = await api.updateSettings({
      autonomy_level: Number(config.autonomy_level),
      z_score_threshold: Number(config.z_score_threshold),
      ewma_alpha: Number(config.ewma_alpha),
      confidence_threshold: Number(config.confidence_threshold),
      risk_approval_threshold: Number(config.risk_approval_threshold),
      llm_mode: config.llm_mode,
      slack_webhook_url: config.slack_webhook_url,
      service_criticality_overrides: critOverrides,
      service_scope_overrides: scopeOverrides,
    });
    setConfig(res.config);
    setServices(res.services);
    setSavedMsg("Settings & safety policies saved to audit log.");
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Safety Guardrails, Autonomy &amp; Policy Settings</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Configure autonomy levels, statistical thresholds, P0/P1/P2 criticality tags, and inspect the immutable action allow-list.
          </p>
        </div>
        <button
          onClick={handleSave}
          className="inline-flex items-center gap-2 px-5 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs"
        >
          <Save className="w-4 h-4" /> Save Policies
        </button>
      </div>

      {savedMsg && (
        <div className="p-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-400 text-xs">
          {savedMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Autonomy & Thresholds */}
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-4">
          <h2 className="font-bold text-sm">Autonomy Level &amp; Detection Thresholds</h2>

          <div className="space-y-2 text-xs">
            <label className="font-semibold block">Autonomy Level</label>
            {[
              { lvl: 1, title: "Level 1: Recommend-Only", desc: "AI investigates and recommends; humans decide and trigger all actions." },
              { lvl: 2, title: "Level 2: Approve-Then-Act (Default)", desc: "System proposes dry-run & Digital Twin simulation; executes after human approval." },
              { lvl: 3, title: "Level 3: Low-Risk Autonomous", desc: "Auto-executes low-risk (<=0.5) non-P0 actions (e.g. restart single pod); escalates P0/risky actions." },
            ].map((opt) => (
              <label
                key={opt.lvl}
                className={`flex items-start gap-2.5 p-3 rounded-xl border cursor-pointer ${
                  Number(config.autonomy_level) === opt.lvl
                    ? "border-cyan-500 bg-cyan-500/10"
                    : "border-slate-200 dark:border-slate-800"
                }`}
              >
                <input
                  type="radio"
                  name="autonomy"
                  checked={Number(config.autonomy_level) === opt.lvl}
                  onChange={() => setConfig({ ...config, autonomy_level: opt.lvl })}
                  className="mt-0.5 accent-cyan-500"
                />
                <div>
                  <div className="font-bold">{opt.title}</div>
                  <div className="text-slate-500">{opt.desc}</div>
                </div>
              </label>
            ))}
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <div>
              <label className="block font-semibold mb-1">Z-Score Threshold</label>
              <input
                type="number"
                step="0.1"
                value={config.z_score_threshold ?? 2.8}
                onChange={(e) => setConfig({ ...config, z_score_threshold: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
              />
            </div>
            <div>
              <label className="block font-semibold mb-1">Confidence Escalation Floor</label>
              <input
                type="number"
                step="0.05"
                value={config.confidence_threshold ?? 0.7}
                onChange={(e) => setConfig({ ...config, confidence_threshold: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
              />
            </div>
            <div>
              <label className="block font-semibold mb-1">Risk Approval Threshold</label>
              <input
                type="number"
                step="0.05"
                value={config.risk_approval_threshold ?? 0.5}
                onChange={(e) => setConfig({ ...config, risk_approval_threshold: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
              />
            </div>
            <div>
              <label className="block font-semibold mb-1">AI Provider Mode</label>
              <select
                value={config.llm_mode ?? "auto"}
                onChange={(e) => setConfig({ ...config, llm_mode: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
              >
                <option value="auto" className="bg-slate-900">Auto (Claude API + Fallback)</option>
                <option value="anthropic" className="bg-slate-900">Anthropic Claude Only</option>
                <option value="fallback" className="bg-slate-900">Deterministic Rule Engine</option>
              </select>
            </div>
          </div>
        </div>

        {/* Allow-List Policy Viewer */}
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-3">
          <div className="flex items-center gap-2 font-bold text-sm">
            <Lock className="w-4 h-4 text-emerald-400" />
            <span>Action Allow-List Policy (Read-Only Guardrail)</span>
          </div>
          <p className="text-xs text-slate-500">
            Arbitrary shell execution (<code className="text-rose-400">exec</code>, <code className="text-rose-400">sh -c</code>) is strictly prohibited. Rate limit: max 1 action/min/service.
          </p>
          <div className="space-y-2 max-h-80 overflow-y-auto">
            {Object.entries(allowList).map(([key, spec]: [string, any]) => (
              <div key={key} className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 text-xs">
                <div className="flex items-center justify-between font-semibold">
                  <span className="font-mono text-cyan-400">{key}</span>
                  <span className="text-slate-400">Base Risk: {spec.base_risk}</span>
                </div>
                <div className="text-slate-500 mt-0.5">{spec.description}</div>
                <div className="text-[11px] text-slate-400 mt-1">Blast Radius: {spec.blast_radius}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Service Criticality & Scope */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-3">
        <h2 className="font-bold text-sm">Service Criticality Tags (P0/P1/P2) &amp; Autonomous Scope</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400">
              <tr>
                <th className="p-2.5">Service</th>
                <th className="p-2.5">Domain</th>
                <th className="p-2.5">Criticality Tier</th>
                <th className="p-2.5">In Autonomous Scope</th>
                <th className="p-2.5">Replicas (Current / Optimal)</th>
              </tr>
            </thead>
            <tbody>
              {services.map((s, idx) => (
                <tr key={s.name} className="border-b border-slate-100 dark:border-slate-800/60">
                  <td className="p-2.5 font-mono font-semibold">{s.name}</td>
                  <td className="p-2.5">{s.domain}</td>
                  <td className="p-2.5">
                    <select
                      value={s.criticality}
                      onChange={(e) => {
                        const copy = [...services];
                        copy[idx] = { ...s, criticality: e.target.value };
                        setServices(copy);
                      }}
                      className="px-2 py-1 rounded border border-slate-300 dark:border-slate-700 bg-transparent"
                    >
                      <option value="P0" className="bg-slate-900">P0 (Mandatory Approval)</option>
                      <option value="P1" className="bg-slate-900">P1 (Core)</option>
                      <option value="P2" className="bg-slate-900">P2 (Load-Sheddable)</option>
                    </select>
                  </td>
                  <td className="p-2.5">
                    <input
                      type="checkbox"
                      checked={s.in_autonomous_scope}
                      onChange={(e) => {
                        const copy = [...services];
                        copy[idx] = { ...s, in_autonomous_scope: e.target.checked };
                        setServices(copy);
                      }}
                      className="accent-cyan-500"
                    />
                  </td>
                  <td className="p-2.5 font-mono">
                    {s.replicas} / {s.optimal_replicas}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
