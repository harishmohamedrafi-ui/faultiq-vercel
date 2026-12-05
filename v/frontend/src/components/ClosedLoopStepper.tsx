import React from "react";
import { CheckCircle2, Circle, Loader2 } from "lucide-react";

const STAGES = [
  { key: "monitor", label: "Monitor" },
  { key: "detect", label: "Detect" },
  { key: "investigate", label: "Investigate" },
  { key: "decide", label: "Decide" },
  { key: "act", label: "Act" },
  { key: "verify", label: "Verify" },
  { key: "learn", label: "Learn" },
];

export function ClosedLoopStepper({ currentStage, status }: { currentStage: string; status: string }) {
  const idx = STAGES.findIndex((s) => s.key === currentStage);
  const resolved = ["resolved", "auto_rolled_back"].includes(status);

  return (
    <div className="flex flex-wrap items-center gap-2 p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70">
      {STAGES.map((st, i) => {
        const done = resolved ? true : i < idx;
        const active = !resolved && i === idx;
        return (
          <React.Fragment key={st.key}>
            <div
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold transition-colors ${
                done
                  ? "bg-emerald-500/15 text-emerald-500"
                  : active
                  ? "bg-cyan-500/20 text-cyan-400 ring-1 ring-cyan-500/50"
                  : "text-slate-400 dark:text-slate-500"
              }`}
            >
              {done ? (
                <CheckCircle2 className="w-3.5 h-3.5" />
              ) : active ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Circle className="w-3.5 h-3.5" />
              )}
              <span>{st.label}</span>
            </div>
            {i < STAGES.length - 1 && <span className="text-slate-400 dark:text-slate-700 text-xs">&rarr;</span>}
          </React.Fragment>
        );
      })}
    </div>
  );
}
