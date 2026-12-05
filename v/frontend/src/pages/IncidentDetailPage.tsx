import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  Bot,
  CheckCircle2,
  Cpu,
  FlaskConical,
  GitCommit,
  ShieldCheck,
} from "lucide-react";
import { api, type ActionExecutionInfo, type IncidentInfo } from "../api/client";
import { ClosedLoopStepper } from "../components/ClosedLoopStepper";
import { DependencyGraph } from "../components/DependencyGraph";
import { StatusBadge } from "../components/StatusBadge";

export function IncidentDetailPage() {
  const { id } = useParams();
  const [incident, setIncident] = useState<IncidentInfo | null>(null);
  const [actions, setActions] = useState<ActionExecutionInfo[]>([]);
  const [topology, setTopology] = useState<{ nodes: any[]; edges: any[] }>({ nodes: [], edges: [] });
  const [tab, setTab] = useState<"logs" | "metrics" | "traces" | "deploys" | "past">("logs");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    if (!id) return;
    const [detail, topo] = await Promise.all([api.incidentDetail(Number(id)), api.topology()]);
    setIncident(detail.incident);
    setActions(detail.actions);
    setTopology(topo);
  };

  useEffect(() => {
    load();
  }, [id]);

  if (!incident) return <div className="py-12 text-center text-sm text-slate-400">Loading incident...</div>;

  const ev = incident.evidence_json || {};
  const judge = incident.judge_verdict_json || {};
  const twin = incident.digital_twin_json || {};

  async function quickApprove(actionId: number) {
    setBusy(true);
    try {
      await api.approveAction(actionId);
      await load();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to="/dashboard" className="inline-flex items-center gap-1 text-xs text-cyan-500 hover:underline mb-1">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Mission Control
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold">INC-{incident.id}: {incident.title}</h1>
            <StatusBadge status={incident.status} />
          </div>
          <div className="text-xs text-slate-500 mt-1">
            Target Service: <span className="font-mono text-cyan-400">{incident.service_name}</span> &bull; MTTD: {incident.mttd_seconds}s &bull; MTTI: {incident.mtti_seconds}s &bull; MTTR: {incident.mttr_seconds}s
          </div>
        </div>
        <Link
          to={`/reports?incident=${incident.id}`}
          className="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-900"
        >
          Open Forensic Report
        </Link>
      </div>

      <ClosedLoopStepper currentStage={incident.loop_stage} status={incident.status} />

      {/* Graceful Degradation / AI Mode Banner */}
      <div className="rounded-xl border border-indigo-500/30 bg-indigo-500/10 p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2">
          <Bot className="w-4 h-4 text-indigo-400" />
          <span className="font-semibold">AI Investigation Mode:</span>
          <span className="font-mono px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300">{incident.ai_mode}</span>
          {incident.fallback_reason && <span className="text-slate-400">({incident.fallback_reason})</span>}
        </div>
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-emerald-400" />
          <span>Judge/Critic Agent:</span>
          <span className={judge.approved ? "text-emerald-400 font-semibold" : "text-amber-400 font-semibold"}>
            {judge.approved ? "Evidence Verified" : "Escalation Advised"} (score {judge.evidence_score ?? "N/A"})
          </span>
        </div>
      </div>

      {/* Root Cause & Hypotheses + Digital Twin */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-4">
          <h2 className="font-bold text-base">Root Cause Explanation (Plain English)</h2>
          <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
            {incident.plain_english_explanation || incident.root_cause_summary}
          </p>

          <div className="space-y-2.5 pt-2">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">Ranked Hypotheses &amp; Tool Evidence</h3>
            {(incident.hypotheses_json || []).map((h, i) => (
              <div key={i} className="p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold">#{i + 1} {h.cause}</span>
                  <span className="text-xs font-bold px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-400">
                    {(h.confidence * 100).toFixed(0)}% confidence
                  </span>
                </div>
                <ul className="text-xs text-slate-500 dark:text-slate-400 space-y-1 list-disc pl-4 font-mono">
                  {(h.evidence_citations || []).map((c, idx) => (
                    <li key={idx}>{c}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>

        {/* Digital Twin & Actions */}
        <div className="space-y-4">
          <div className="rounded-2xl border border-cyan-500/30 bg-white dark:bg-slate-900/80 p-5 space-y-3">
            <div className="flex items-center gap-2 font-bold text-sm text-cyan-400">
              <FlaskConical className="w-4 h-4" /> Digital Twin Sandbox Simulation
            </div>
            {twin.predicted_outcome ? (
              <div className="space-y-2 text-xs">
                <div className="flex justify-between">
                  <span className="text-slate-400">Predicted Outcome:</span>
                  <StatusBadge status={twin.predicted_outcome} />
                </div>
                <div className="grid grid-cols-2 gap-2 p-2.5 rounded-lg bg-slate-100 dark:bg-slate-950/70 font-mono">
                  <div>
                    <div className="text-[10px] text-slate-400">PRE-ACTION</div>
                    <div>{twin.pre_action?.latency_ms}ms / {(twin.pre_action?.error_rate * 100).toFixed(1)}%</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-400">POST-ACTION</div>
                    <div className="text-emerald-400">{twin.post_action?.latency_ms}ms / {(twin.post_action?.error_rate * 100).toFixed(2)}%</div>
                  </div>
                </div>
                <p className="text-slate-500 dark:text-slate-400">{twin.note}</p>
              </div>
            ) : (
              <p className="text-xs text-slate-500">No sandbox simulation attached.</p>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-3">
            <h3 className="font-bold text-sm">Proposed &amp; Executed Actions</h3>
            {actions.map((a) => (
              <div key={a.id} className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-cyan-400">{a.action_type}</span>
                  <StatusBadge status={a.status} />
                </div>
                <div className="text-slate-500">Risk: {a.risk_score.toFixed(2)} &bull; {a.gate_reason}</div>
                <pre className="p-2 rounded bg-slate-950 text-slate-200 text-[11px] overflow-x-auto whitespace-pre-wrap">
                  {a.dry_run_preview}
                </pre>
                {a.status === "pending_approval" && (
                  <button
                    onClick={() => quickApprove(a.id)}
                    disabled={busy}
                    className="w-full py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold"
                  >
                    Approve &amp; Execute Now
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Evidence Panel */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-bold text-base">Evidence Explorer (Tool Outputs)</h2>
          <div className="flex flex-wrap gap-1.5">
            {(["logs", "metrics", "traces", "deploys", "past"] as const).map((t) => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`px-3 py-1 rounded-lg text-xs font-semibold ${
                  tab === t ? "bg-cyan-500 text-slate-950" : "bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-300"
                }`}
              >
                {t.toUpperCase()}
              </button>
            ))}
          </div>
        </div>

        {tab === "logs" && (
          <div className="space-y-3">
            <div className="flex flex-wrap gap-2">
              {(ev.fetch_logs?.clustered_patterns || []).map((p: any) => (
                <span key={p.pattern} className="px-2.5 py-1 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs font-mono text-rose-400">
                  {p.pattern} &times;{p.count}
                </span>
              ))}
            </div>
            <div className="space-y-1.5 font-mono text-xs bg-slate-950 text-slate-200 p-3 rounded-xl overflow-x-auto">
              {(ev.fetch_logs?.snippets || []).map((s: any, idx: number) => (
                <div key={idx} className="border-b border-slate-800/70 pb-1">
                  <span className="text-rose-400">[{s.level}]</span> <span className="text-slate-400">{s.timestamp}</span> {s.message}
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === "metrics" && (
          <pre className="p-3 rounded-xl bg-slate-950 text-slate-200 text-xs overflow-x-auto">
            {JSON.stringify(ev.query_metrics || {}, null, 2)}
          </pre>
        )}

        {tab === "traces" && (
          <div className="space-y-2">
            {(ev.trace_request?.failing_traces || []).map((sp: any, idx: number) => (
              <div key={idx} className="p-2.5 rounded-lg border border-slate-800 bg-slate-950/70 text-xs font-mono flex flex-wrap justify-between">
                <span>{sp.service_name} &bull; {sp.operation}</span>
                <span className="text-rose-400">HTTP {sp.status_code} ({sp.duration_ms}ms)</span>
              </div>
            ))}
          </div>
        )}

        {tab === "deploys" && (
          <div className="space-y-3">
            {(ev.check_deployments?.recent_deployments || []).map((d: any, idx: number) => (
              <div key={idx} className="p-3 rounded-xl border border-slate-800 bg-slate-950/70 space-y-2">
                <div className="flex items-center gap-2 text-xs font-semibold">
                  <GitCommit className="w-4 h-4 text-cyan-400" />
                  <span>{d.version} (from {d.prev_version})</span>
                  <span className="font-mono text-slate-400">{d.commit_sha}</span>
                  <span className="text-slate-400">by {d.author}</span>
                </div>
                <pre className="text-xs font-mono text-amber-200 overflow-x-auto">{d.diff_text}</pre>
              </div>
            ))}
          </div>
        )}

        {tab === "past" && (
          <pre className="p-3 rounded-xl bg-slate-950 text-slate-200 text-xs overflow-x-auto">
            {JSON.stringify(ev.search_past_incidents || {}, null, 2)}
          </pre>
        )}
      </div>

      {/* Causal Timeline + Blast Radius */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-3">
          <h3 className="font-bold text-sm">Causal Incident Timeline Reconstruction</h3>
          <div className="space-y-2.5">
            {(incident.timeline_json || []).map((t, i) => (
              <div key={i} className="flex items-start gap-2.5 text-xs">
                <CheckCircle2 className="w-4 h-4 text-cyan-500 shrink-0 mt-0.5" />
                <div>
                  <span className="font-bold uppercase text-cyan-400">[{t.stage}]</span>{" "}
                  <span className="font-mono text-slate-400">{new Date(t.ts).toLocaleTimeString()}</span>
                  <div className="text-slate-600 dark:text-slate-300">{t.detail}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-2">
          <h3 className="font-bold text-sm">Blast-Radius Dependency View</h3>
          <DependencyGraph nodesData={topology.nodes} edgesData={topology.edges} focusService={incident.service_name} />
        </div>
      </div>
    </div>
  );
}
