# FAULTIQ

> **"Don't just monitor systems. Make them resilient."**

**FAULTIQ** is an AI-powered autonomous incident-response platform that detects failures, investigates the root cause with evidence, tests and executes safe recovery, verifies the result, and learns from every incident — all in a closed, controlled, auditable and reversible loop.

Source project: [harishmohamedrafi-ui/faultiq](https://github.com/harishmohamedrafi-ui/faultiq).

---

## Quick Start (Local Development)

### 1. Backend (FastAPI + SQLAlchemy)
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
*(Works out of the box with local SQLite `faultiq.db` and deterministic rule-engine fallback; set `DATABASE_URL` for PostgreSQL and `ANTHROPIC_API_KEY` for live Claude tool-calling.)*

### 2. Frontend (React + Vite + Tailwind + Recharts + React Flow)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 3. Docker Compose (PostgreSQL + Backend + Frontend)
```bash
docker compose up --build
```
Open `http://localhost:3000`.

---

## Deploy to Vercel

The repository root includes a Vercel entry point for the FastAPI backend and a build configuration for the Vite frontend. Import the repository into Vercel with the **project root set to the repository root**; the included `vercel.json` builds `frontend/` and serves the FastAPI application from `main.py`.

Before the first deployment, add these environment variables in the Vercel project settings:

| Variable | Required | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | Yes | Connection URL for a hosted PostgreSQL database. Vercel Functions cannot keep the local SQLite file persistent. |
| `ANTHROPIC_API_KEY` | No | Enables live Claude tool-calling; without it, FAULTIQ uses its deterministic fallback. |
| `FAULTIQ_LLM_PROVIDER` | No | Defaults to `anthropic`. |
| `FAULTIQ_LLM_MODEL` | No | Defaults to `claude-sonnet-4-20250514`. |
| `FAULTIQ_EXECUTOR_MODE` | No | Defaults to `simulated`. Keep simulated mode for the demo. |

Deploy after saving the variables. The first API request initializes the schema and seeds the demo data. Vercel runs the API as a request-driven function, so the local background monitor is disabled in production. The demo still processes an injected fault in that request. The live log polls persisted audit events instead of relying on a long-lived WebSocket connection.

For local development, leave `DATABASE_URL` unset to keep using SQLite and the background telemetry worker. See [Vercel deployment notes](docs/DEPLOYMENT.md#vercel) for the runtime differences.

---

## 7-to-10 Minute Live Demo Flow
1. **Healthy Baseline (`0–1 min`)**: Open `/dashboard` — all 10 CBSE OSM & E-Commerce microservices show **System Healthy** (~10ms latency, ~0.1% error rate).
2. **Inject Fault (`1–2 min`)**: In the **One-Click Demo Mode Control Panel**, click **Inject Fault** on **Scenario C: CBSE OSM Scan & Upload Pipeline Failure** (or Scenario A/B/D). Metrics spike and the Z-score/EWMA anomaly detector fires.
3. **Investigate (`2–3 min`)**: Click the active incident to inspect clustered error logs, trace spans, deployment config diff (`OCR_CONFIDENCE_MIN: 0.94`), ranked hypotheses, Judge/Critic verification, Digital Twin sandbox simulation, and cascading blast-radius graph.
4. **Decide & Approve (`3–4 min`)**: Open `/approvals` — inspect risk score, gate reason, dry-run K8s diff, and click **Approve & Execute**. *(Tip: check **Force post-action regression** to demonstrate automatic rollback!)*
5. **Live Execution (`4–5 min`)**: Watch `/live-log` stream events over WebSocket and inspect the SHA-256 hash-chained immutable audit log.
6. **Verify & Report (`5–7 min`)**: Verify SLO restoration (or auto-rollback), open `/reports` to export Markdown/PDF and submit human learning feedback, and visit `/metrics` to re-run the ground-truth evaluation suite (`0%` false-action rate).

---

## Documentation
- [Architecture & Cloud Design](docs/ARCHITECTURE.md)
- [Generative AI & Judge Agent](docs/AI_IMPLEMENTATION.md)
- [Cloud & Kubernetes Deployment](docs/DEPLOYMENT.md)
- [Pitch & Submission Summary](docs/PITCH_AND_SUBMISSION.md)
