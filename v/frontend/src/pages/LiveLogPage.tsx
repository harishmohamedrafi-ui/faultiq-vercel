import React, { useEffect, useState } from "react";
import { Lock, ShieldCheck, Terminal } from "lucide-react";
import { api } from "../api/client";

export function LiveLogPage() {
  const [events, setEvents] = useState<Array<{ ts: string; event_type: string; message: string; data?: any }>>([]);
  const [auditEntries, setAuditEntries] = useState<any[]>([]);
  const [chainStatus, setChainStatus] = useState<Record<string, any>>({});
  const [wsConnected, setWsConnected] = useState(false);

  const loadAudit = async () => {
    try {
      const res = await api.auditLog(80);
      setAuditEntries(res.entries);
      setChainStatus(res.chain_verification);
    } catch {
      // ignore
    }
  };

  const loadEvents = async () => {
    try {
      const res = await api.liveEvents();
      setEvents(res.events);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadEvents();
    loadAudit();
    const pollId = setInterval(() => {
      loadEvents();
      loadAudit();
    }, 3500);

    const ws = import.meta.env.DEV
      ? new WebSocket(`${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}/ws/live-log`)
      : null;
    if (ws) {
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onmessage = (ev) => {
        try {
          const parsed = JSON.parse(ev.data);
          setEvents((prev) => [...prev.slice(-149), parsed]);
        } catch {
          // ignore
        }
      };
    }

    return () => {
      clearInterval(pollId);
      ws?.close();
    };
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Live Execution Stream &amp; Immutable Audit Chain</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Audit events refresh every few seconds and remain available across serverless instances.
          </p>
        </div>
        <span
          className={`px-3 py-1 rounded-full text-xs font-semibold border ${
            wsConnected
              ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
              : "bg-amber-500/15 text-amber-400 border-amber-500/30"
          }`}
        >
          {wsConnected ? "Local WebSocket Stream LIVE" : "Polling · 3.5s"}
        </span>
      </div>

      {/* Live Event Feed */}
      <div className="rounded-2xl border border-slate-800 bg-slate-950 text-slate-200 p-4 space-y-2">
        <div className="flex items-center gap-2 text-xs font-bold text-cyan-400 pb-2 border-b border-slate-800">
          <Terminal className="w-4 h-4" /> PERSISTENT EVENT FEED
        </div>
        <div className="h-64 overflow-y-auto space-y-1.5 font-mono text-xs">
          {events.length === 0 ? (
            <div className="text-slate-500">Waiting for live events... inject a fault on Mission Control to stream loop activity.</div>
          ) : (
            events
              .slice()
              .reverse()
              .map((ev, i) => (
                <div key={i} className="flex items-start gap-2 border-b border-slate-900 pb-1">
                  <span className="text-slate-500 shrink-0">{new Date(ev.ts).toLocaleTimeString()}</span>
                  <span className="px-1.5 py-0.2 rounded bg-cyan-500/15 text-cyan-300 font-bold shrink-0">
                    {ev.event_type}
                  </span>
                  <span>{ev.message}</span>
                </div>
              ))
          )}
        </div>
      </div>

      {/* Immutable Audit Chain */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-bold text-base">
            <Lock className="w-4 h-4 text-emerald-400" />
            <span>Immutable SHA-256 Hash-Chained Audit Log</span>
          </div>
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-400 text-xs font-semibold">
            <ShieldCheck className="w-4 h-4" />
            <span>{chainStatus.message || "Verifying hash chain..."}</span>
          </div>
        </div>

        <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400">
              <tr>
                <th className="p-3">Seq</th>
                <th className="p-3">Timestamp</th>
                <th className="p-3">Actor</th>
                <th className="p-3">Event</th>
                <th className="p-3">Service</th>
                <th className="p-3">Decision / Outcome</th>
                <th className="p-3">Entry Hash (SHA-256)</th>
              </tr>
            </thead>
            <tbody>
              {auditEntries.map((row) => (
                <tr key={row.seq} className="border-b border-slate-100 dark:border-slate-800/60">
                  <td className="p-3 font-mono font-bold">#{row.seq}</td>
                  <td className="p-3 font-mono text-slate-400">{new Date(row.timestamp).toLocaleTimeString()}</td>
                  <td className="p-3 font-mono">{row.actor_id}</td>
                  <td className="p-3 font-semibold text-cyan-400">{row.event_type}</td>
                  <td className="p-3 font-mono">{row.service_name}</td>
                  <td className="p-3">{row.decision} / {row.outcome}</td>
                  <td className="p-3 font-mono text-[11px] text-emerald-400" title={`prev=${row.prev_hash}`}>
                    {String(row.entry_hash).slice(0, 16)}...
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
