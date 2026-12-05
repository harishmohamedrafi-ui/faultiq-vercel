# FAULTIQ — Pitch & Hackathon Submission Summary

## 1. Elevator Pitch (60 Seconds)
> "In February 2026, CBSE introduced On-Screen Marking for Class 12 board exams. Teachers saw blurred scans, missing pages, mismatched answer books, and portal crashes — and because no one detected those silent failures in real time, students only found out when results arrived. The same thing happens on shopping sites when customers get double-charged after a quiet config push.
>
> **FAULTIQ** fixes this. Don't just monitor systems — make them resilient. Instead of stopping at an alert and a chatbot summary, FAULTIQ closes the entire loop: **Monitor, Detect, Investigate with tool-grounded AI and a Judge agent, Decide via risk scores and Digital Twin simulation, Act using only allow-listed Kubernetes operations, Verify SLOs with automatic rollback on regression, and Learn from every incident** — reducing ~55 minutes of silent user impact to seconds, with zero unauthorized actions."

## 2. Submission Summary
- **Problem Solved**: Eliminates silent failures, ~55-minute manual MTTR, cascading service outages, and unsafe blind fixes in mission-critical platforms like CBSE OSM evaluation portals and e-commerce checkout flows.
- **Generative AI Usage**: Tool-using LLM Investigator (Claude via Anthropic API, swappable, with automatic deterministic fallback) calling 6 live observability tools (`query_metrics`, `fetch_logs`, `trace_request`, `check_deployments`, `get_dependencies`, `search_past_incidents`), verified by a second-pass **Judge/Critic Agent** to eliminate hallucinations.
- **Safety & Control**: Strict 6-action allow-list (no `exec`/`sh -c`), P0/confidence/risk human approval gates, dry-run previews, Digital Twin sandbox pre-checks, rate & blast-radius limits, auto-rollback on SLO regression, and a tamper-evident SHA-256 hash-chained audit log.
- **Cloud Architecture**: Containerized FastAPI control plane + PostgreSQL + React Mission Control SPA + restricted Kubernetes RBAC manifests (`k8s/rbac.yaml`).
