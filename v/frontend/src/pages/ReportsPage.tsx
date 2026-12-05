import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Download, Printer, ThumbsDown, ThumbsUp } from "lucide-react";
import { api, type IncidentInfo } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";

export function ReportsPage() {
  const [searchParams] = useSearchParams();
  const [incidents, setIncidents] = useState<IncidentInfo[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [markdown, setMarkdown] = useState("");
  const [feedbacks, setFeedbacks] = useState<any[]>([]);
  const [correction, setCorrection] = useState("");
  const [fbMsg, setFbMsg] = useState("");

  useEffect(() => {
    api.incidents().then((list) => {
      setIncidents(list);
      const qId = Number(searchParams.get("incident"));
      if (qId && list.some((i) => i.id === qId)) setSelectedId(qId);
      else if (list.length > 0) setSelectedId(list[0].id);
    });
  }, [searchParams]);

  useEffect(() => {
    if (!selectedId) return;
    Promise.all([api.incidentReport(selectedId), api.incidentDetail(selectedId)]).then(([rep, det]) => {
      setMarkdown(rep.markdown);
      setFeedbacks(det.feedbacks || []);
    });
  }, [selectedId]);

  const current = incidents.find((i) => i.id === selectedId);

  function downloadMarkdown() {
    if (!current) return;
    const blob = new Blob([markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `FAULTIQ-INC-${current.id}.md`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function sendFeedback(rating: "up" | "down") {
    if (!current) return;
    await api.submitFeedback(current.id, rating, correction);
    setFbMsg("Feedback saved and indexed for future incident investigations.");
    setCorrection("");
    const [rep, det] = await Promise.all([api.incidentReport(current.id), api.incidentDetail(current.id)]);
    setMarkdown(rep.markdown);
    setFeedbacks(det.feedbacks || []);
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
      {/* Sidebar list */}
      <div className="no-print space-y-2">
        <h2 className="text-sm font-bold uppercase tracking-wider text-slate-400">Incident History ({incidents.length})</h2>
        <div className="space-y-2 max-h-[75vh] overflow-y-auto">
          {incidents.map((inc) => (
            <button
              key={inc.id}
              onClick={() => setSelectedId(inc.id)}
              className={`w-full text-left p-3 rounded-xl border transition ${
                selectedId === inc.id
                  ? "border-cyan-500 bg-cyan-500/10"
                  : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70"
              }`}
            >
              <div className="flex items-center justify-between gap-1 mb-1">
                <span className="text-xs font-mono text-cyan-400">INC-{inc.id}</span>
                <StatusBadge status={inc.status} />
              </div>
              <div className="text-xs font-semibold line-clamp-2">{inc.title}</div>
              <div className="text-[11px] text-slate-500 mt-1 font-mono">{inc.service_name}</div>
            </button>
          ))}
        </div>
      </div>

      {/* Forensic Report Viewer */}
      <div className="lg:col-span-3 space-y-5">
        {current ? (
          <>
            <div className="no-print flex flex-wrap items-center justify-between gap-3">
              <div>
                <h1 className="text-xl font-bold">Forensic Report: INC-{current.id}</h1>
                <p className="text-xs text-slate-500">Full timeline, evidence, action outcome, and continuous learning feedback.</p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={downloadMarkdown}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-900"
                >
                  <Download className="w-3.5 h-3.5" /> Export Markdown
                </button>
                <button
                  onClick={() => window.print()}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-bold"
                >
                  <Printer className="w-3.5 h-3.5" /> Export PDF / Print
                </button>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-6">
              <pre className="whitespace-pre-wrap font-mono text-xs leading-relaxed text-slate-700 dark:text-slate-200">
                {markdown}
              </pre>
            </div>

            {/* Human Feedback for Continuous Learning */}
            <div className="no-print rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-3">
              <h3 className="font-bold text-sm">Human Learning Feedback (Stored &amp; Reused by Investigator)</h3>
              <textarea
                value={correction}
                onChange={(e) => setCorrection(e.target.value)}
                placeholder="Optional note or correction for future similar incidents..."
                rows={2}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent p-2.5 text-xs"
              />
              <div className="flex flex-wrap items-center gap-2">
                <button
                  onClick={() => sendFeedback("up")}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold"
                >
                  <ThumbsUp className="w-3.5 h-3.5" /> Accurate Diagnosis
                </button>
                <button
                  onClick={() => sendFeedback("down")}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold"
                >
                  <ThumbsDown className="w-3.5 h-3.5" /> Needs Correction
                </button>
                {fbMsg && <span className="text-xs text-emerald-400">{fbMsg}</span>}
              </div>
              {feedbacks.length > 0 && (
                <div className="pt-2 space-y-1 text-xs text-slate-400">
                  {feedbacks.map((f) => (
                    <div key={f.id}>
                      &bull; <strong>{f.rating.toUpperCase()}</strong>: {f.correction_text || "Confirmed accurate."}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        ) : (
          <div className="text-sm text-slate-500">Select an incident to view its forensic report.</div>
        )}
      </div>
    </div>
  );
}
