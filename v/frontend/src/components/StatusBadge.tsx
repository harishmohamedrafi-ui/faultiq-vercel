import React from "react";

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  let cls = "bg-slate-500/15 text-slate-300 border-slate-500/30";
  if (["healthy", "resolved", "success", "completed", "approved"].includes(s)) {
    cls = "bg-emerald-500/15 text-emerald-400 border-emerald-500/30";
  } else if (["degraded", "awaiting_approval", "pending_approval", "investigating", "executing", "verifying", "auto_rolled_back", "rolled_back"].includes(s)) {
    cls = "bg-amber-500/15 text-amber-400 border-amber-500/30";
  } else if (["critical", "escalated", "failed", "blocked", "rejected"].includes(s)) {
    cls = "bg-rose-500/15 text-rose-400 border-rose-500/30";
  } else if (s === "isolated") {
    cls = "bg-indigo-500/15 text-indigo-400 border-indigo-500/30";
  }
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border ${cls}`}>
      <span className="w-1.5 h-1.5 rounded-full bg-current" />
      {status.replace(/_/g, " ").toUpperCase()}
    </span>
  );
}

export function CriticalityBadge({ level }: { level: string }) {
  const cls =
    level === "P0"
      ? "bg-rose-500/20 text-rose-300 border-rose-500/40"
      : level === "P1"
      ? "bg-amber-500/20 text-amber-300 border-amber-500/40"
      : "bg-sky-500/20 text-sky-300 border-sky-500/40";
  return (
    <span className={`px-2 py-0.5 rounded text-[11px] font-bold border ${cls}`}>
      {level}
    </span>
  );
}
