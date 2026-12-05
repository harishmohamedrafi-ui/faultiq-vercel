import React from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Cpu,
  FileSearch,
  Lock,
  RotateCcw,
  ShieldCheck,
  ShoppingCart,
  GraduationCap,
} from "lucide-react";

const LOOP_STAGES = [
  { name: "Monitor", role: "Passive telemetry ingestion", metric: "Logs, metrics, traces & deploys flowing" },
  { name: "Detect", role: "Z-score & EWMA + 10-60m forecaster", metric: "Alert within seconds" },
  { name: "Investigate", role: "LLM + tool calls + Judge/Critic pass", metric: "Evidence-cited hypotheses" },
  { name: "Decide", role: "Risk score, P0 gate & Digital Twin", metric: "Safe allow-listed action" },
  { name: "Act", role: "Restricted K8s/API executor", metric: "Immutable SHA-256 audit entry" },
  { name: "Verify", role: "SLO re-check & regression guard", metric: "SLOs restored or auto-rollback" },
  { name: "Learn", role: "Report + human feedback storage", metric: "Past patterns boost future RCA" },
];

export function LandingPage() {
  return (
    <div className="space-y-12 pb-12">
      {/* Hero */}
      <section className="relative overflow-hidden rounded-3xl border border-slate-200 dark:border-slate-800 bg-gradient-to-br from-slate-900 via-slate-950 to-indigo-950 text-white p-8 md:p-12 shadow-2xl">
        <div className="max-w-3xl space-y-5">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-500/15 border border-cyan-400/30 text-cyan-300 text-xs font-semibold">
            <Activity className="w-3.5 h-3.5" /> SA-HACKATHON &apos;26 &bull; CLOSED-LOOP RESILIENCE PLATFORM
          </div>
          <h1 className="text-4xl md:text-5xl font-extrabold tracking-tight leading-tight">
            FAULTIQ
            <span className="block text-2xl md:text-3xl font-semibold text-cyan-300 mt-2">
              &ldquo;Don&apos;t just monitor systems. Make them resilient.&rdquo;
            </span>
          </h1>
          <p className="text-slate-300 text-base md:text-lg leading-relaxed">
            FAULTIQ is an AI-powered autonomous incident-response platform that detects failures, investigates the root cause with evidence, tests and executes safe recovery, verifies the result, and learns from every incident — all in a closed, controlled, auditable and reversible loop.
          </p>
          <blockquote className="border-l-4 border-amber-400 pl-4 py-1 text-amber-200/95 italic text-base">
            &ldquo;Behind every failed system is a real person: a student who worked a year for those marks, a customer who paid and got nothing.&rdquo;
          </blockquote>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              to="/dashboard"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-sm transition shadow-lg shadow-cyan-500/25"
            >
              Open Live Mission Control <ArrowRight className="w-4 h-4" />
            </Link>
            <Link
              to="/metrics"
              className="inline-flex items-center gap-2 px-5 py-3 rounded-xl border border-slate-700 bg-slate-900/70 hover:bg-slate-800 text-slate-100 font-semibold text-sm transition"
            >
              View Measured Accuracy &amp; MTTR
            </Link>
          </div>
        </div>
      </section>

      {/* Real-World Problem Story */}
      <section className="space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div>
            <h2 className="text-2xl font-bold">Why Silent Failures Cost Real People</h2>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              Most teams stop at alerts and a chatbot summary. Meanwhile, silent regressions hurt users for ~55 minutes per incident.
            </p>
          </div>
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-400 text-xs font-semibold">
            <Clock className="w-4 h-4" /> Typical Incident: ~10m detect + ~30m diagnose + ~15m recover = ~55 min impact
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-6 space-y-3">
            <div className="flex items-center gap-2.5 text-amber-500 font-bold text-sm">
              <GraduationCap className="w-5 h-5" /> Case 1: 2026 CBSE Class 12 Board Exam OSM Portal
            </div>
            <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
              In 2026 (exams beginning 17 Feb 2026), CBSE introduced On-Screen Marking (OSM) for Class 12: physical answer sheets were scanned, uploaded, and evaluated by teachers on screen.
            </p>
            <ul className="text-xs text-slate-500 dark:text-slate-400 space-y-1.5 list-disc pl-5">
              <li>Blurred or unclear scans, missing pages, incomplete uploads, and mismatched or swapped answer books.</li>
              <li>Portal crashes, login failures, and interface issues while teachers worked under strict deadlines.</li>
              <li>Silent evaluation pipeline failures went undetected until results came out — triggering weeks of re-evaluation requests.</li>
            </ul>
          </div>

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-6 space-y-3">
            <div className="flex items-center gap-2.5 text-rose-500 font-bold text-sm">
              <ShoppingCart className="w-5 h-5" /> Case 2: E-Commerce Checkout &amp; Payment Outages
            </div>
            <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
              Customers complete payment, then hit failed orders, double charges from broken idempotency configs, or account lockouts.
            </p>
            <ul className="text-xs text-slate-500 dark:text-slate-400 space-y-1.5 list-disc pl-5">
              <li>Support teams only discover the failure after angry tickets pile up.</li>
              <li>One root failure cascades across 5 to 10 dependent microservices (auth, orders, inventory, checkout).</li>
              <li>Alert fatigue hides real incidents, and blind manual fixes often trigger second incidents.</li>
            </ul>
          </div>
        </div>
      </section>

      {/* The Closed Loop */}
      <section className="space-y-4">
        <h2 className="text-2xl font-bold">The Closed, Controlled Loop</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-7 gap-3">
          {LOOP_STAGES.map((st, idx) => (
            <div
              key={st.name}
              className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-4 flex flex-col justify-between"
            >
              <div>
                <div className="text-[11px] font-bold text-cyan-500 uppercase">0{idx + 1}. {st.name}</div>
                <div className="text-xs font-semibold mt-1">{st.role}</div>
              </div>
              <div className="mt-3 pt-2 border-t border-slate-100 dark:border-slate-800 text-[11px] text-slate-500 dark:text-slate-400">
                {st.metric}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Safety & Control Pillars */}
      <section className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {[
          { icon: FileSearch, title: "Tool-Grounded AI + Judge", desc: "LLM must cite metrics, logs, traces & deploy diffs. A second Judge pass catches hallucinations." },
          { icon: Lock, title: "Strict Allow-List Only", desc: "Only 6 safe K8s actions permitted. Zero arbitrary shell commands (no exec or sh -c)." },
          { icon: ShieldCheck, title: "Human Gate & P0 Guard", desc: "P0 services, low confidence (<0.7), or high risk (>0.5) always require human approval with dry-run." },
          { icon: RotateCcw, title: "Verify & Auto-Rollback", desc: "Re-checks SLOs after recovery. If a fix causes regression, FAULTIQ rolls back automatically." },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.title} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-2">
              <Icon className="w-5 h-5 text-cyan-500" />
              <h3 className="font-bold text-sm">{card.title}</h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">{card.desc}</p>
            </div>
          );
        })}
      </section>

      {/* Closing CTA */}
      <section className="rounded-2xl border border-emerald-500/30 bg-emerald-500/10 p-6 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <CheckCircle2 className="w-6 h-6 text-emerald-400 shrink-0" />
          <p className="text-sm md:text-base font-semibold">
            &ldquo;FAULTIQ turns silent failures into fast, safe recovery, so no student or customer pays for a system&apos;s mistake.&rdquo;
          </p>
        </div>
        <Link
          to="/dashboard"
          className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs transition"
        >
          Launch Demo Now
        </Link>
      </section>
    </div>
  );
}
