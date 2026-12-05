import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Check, FlaskConical, ShieldAlert, X } from "lucide-react";
import { api, type ActionExecutionInfo } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";

export function ApprovalsPage() {
  const [actions, setActions] = useState<ActionExecutionInfo[]>([]);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  const [simRegMap, setSimRegMap] = useState<Record<number, boolean>>({});

  const load = async () => {
    const data = await api.actions();
    setActions(data);
  };

  useEffect(() => {
    load();
    const id = setInterval(load, 3000);
    return () => clearInterval(id);
  }, []);

  async function handleApprove(action: ActionExecutionInfo) {
    setBusyId(action.id);
    setMessage("");
    try {
      const regOverride = simRegMap[action.id];
      const res = await api.approveAction(action.id, "operator@faultiq.io", regOverride);
      setMessage(
        `Action #${action.id} (${action.action_type}) executed -> Verification: ${res.verification.decision}`
      );
      await load();
    } catch (e: any) {
      setMessage(`Error: ${e.message}`);
    } finally {
      setBusyId(null);
    }
  }

  async function handleReject(action: ActionExecutionInfo) {
    setBusyId(action.id);
    try {
      await api.rejectAction(action.id, "Operator declined automated recovery");
      setMessage(`Action #${action.id} rejected and escalated.`);
      await load();
    } finally {
      setBusyId(null);
    }
  }

  const pending = actions.filter((a) => a.status === "pending_approval");
  const history = actions.filter((a) => a.status !== "pending_approval");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Human-in-the-Loop Approval Gate</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          High-risk (&gt;0.5), low-confidence (&lt;0.7), Level 1/2, and all P0 service actions pause here with dry-run diffs and Digital Twin predictions.
        </p>
      </div>

      {message && (
        <div className="p-3 rounded-xl border border-cyan-500/30 bg-cyan-500/10 text-cyan-300 text-xs font-medium">
          {message}
        </div>
      )}

      <div className="space-y-4">
        <h2 className="text-sm font-bold uppercase tracking-wider text-amber-400">
          Pending Approval ({pending.length})
        </h2>
        {pending.length === 0 ? (
          <div className="p-8 rounded-2xl border border-slate-200 dark:border-slate-800 text-center text-sm text-slate-500">
            No pending approvals. Inject a fault from Mission Control to trigger an approval gate.
          </div>
        ) : (
          pending.map((a) => (
            <div
              key={a.id}
              className="rounded-2xl border border-amber-500/40 bg-white dark:bg-slate-900/80 p-5 space-y-4 shadow-lg"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <ShieldAlert className="w-5 h-5 text-amber-400" />
                  <span className="font-bold text-base font-mono text-cyan-400">{a.action_type}</span>
                  <span className="text-sm">on</span>
                  <span className="font-mono font-semibold">{a.service_name}</span>
                  <Link to={`/incidents/${a.incident_id}`} className="text-xs text-cyan-500 hover:underline">
                    (INC-{a.incident_id})
                  </Link>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  <span className="px-2.5 py-1 rounded-lg bg-rose-500/15 text-rose-400 font-bold">
                    Risk: {a.risk_score.toFixed(2)}
                  </span>
                  <span className="px-2.5 py-1 rounded-lg bg-cyan-500/15 text-cyan-400 font-bold">
                    Confidence: {(a.confidence * 100).toFixed(0)}%
                  </span>
                </div>
              </div>

              <div className="text-xs text-amber-300/90 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
                <strong>Gate Reason:</strong> {a.gate_reason}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-1">
                  <div className="text-[11px] font-bold uppercase text-slate-400">Dry-Run Execution Preview</div>
                  <pre className="p-3 rounded-xl bg-slate-950 text-slate-200 text-xs overflow-x-auto whitespace-pre-wrap">
                    {a.dry_run_preview}
                  </pre>
                </div>
                <div className="space-y-1">
                  <div className="text-[11px] font-bold uppercase text-slate-400 flex items-center gap-1">
                    <FlaskConical className="w-3.5 h-3.5 text-cyan-400" /> Digital Twin Result
                  </div>
                  <div className="p-3 rounded-xl bg-slate-950 text-slate-200 text-xs space-y-1">
                    <div>
                      Outcome:{" "}
                      <span className="font-bold text-emerald-400">
                        {a.digital_twin_result_json?.predicted_outcome || "success"}
                      </span>
                    </div>
                    <div className="text-slate-400">{a.digital_twin_result_json?.note}</div>
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <label className="flex items-center gap-2 text-xs text-slate-400 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={simRegMap[a.id] ?? a.simulate_regression}
                    onChange={(e) => setSimRegMap({ ...simRegMap, [a.id]: e.target.checked })}
                    className="accent-amber-500"
                  />
                  <span>Force post-action regression (test Auto-Rollback)</span>
                </label>

                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleReject(a)}
                    disabled={busyId === a.id}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-rose-500/40 text-rose-400 hover:bg-rose-500/15 text-xs font-bold"
                  >
                    <X className="w-4 h-4" /> Reject &amp; Escalate
                  </button>
                  <button
                    onClick={() => handleApprove(a)}
                    disabled={busyId === a.id}
                    className="inline-flex items-center gap-1.5 px-5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold"
                  >
                    <Check className="w-4 h-4" /> Approve &amp; Execute
                  </button>
                </div>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Recent Action History */}
      <div className="space-y-3">
        <h2 className="text-sm font-bold uppercase tracking-wider text-slate-400">Action History</h2>
        <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400">
              <tr>
                <th className="p-3">ID</th>
                <th className="p-3">Service</th>
                <th className="p-3">Action</th>
                <th className="p-3">Risk</th>
                <th className="p-3">Approved By</th>
                <th className="p-3">Status</th>
                <th className="p-3">Verification</th>
              </tr>
            </thead>
            <tbody>
              {history.slice(0, 15).map((a) => (
                <tr key={a.id} className="border-b border-slate-100 dark:border-slate-800/60">
                  <td className="p-3 font-mono">#{a.id}</td>
                  <td className="p-3 font-mono">{a.service_name}</td>
                  <td className="p-3 font-mono text-cyan-400">{a.action_type}</td>
                  <td className="p-3">{a.risk_score.toFixed(2)}</td>
                  <td className="p-3">{a.approved_by || "-"}</td>
                  <td className="p-3"><StatusBadge status={a.status} /></td>
                  <td className="p-3 font-mono">{a.verification_result_json?.decision || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
