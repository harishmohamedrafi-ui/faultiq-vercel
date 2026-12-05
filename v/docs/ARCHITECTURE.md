# FAULTIQ — System Architecture & Design Plan

> **"Don't just monitor systems. Make them resilient."**  
> *FAULTIQ is an AI-powered autonomous incident-response platform that detects failures, investigates the root cause with evidence, tests and executes safe recovery, verifies the result, and learns from every incident, all in a closed, controlled, auditable and reversible loop.*

---

## 1. Closed-Loop Operational Architecture

FAULTIQ closes the reliability loop across seven deterministic + AI-assisted stages:

1. **MONITOR** — Continuous ingestion of time-series metrics (latency p50/p95, error rate, CPU, memory, domain-specific SLIs such as unreadable scan rate & idempotency conflicts), structured logs, distributed trace spans, and deployment/config events.
2. **DETECT** — Dual statistical anomaly detection (**rolling Z-score** + **EWMA**) triggers incidents within seconds of degradation, alongside **predictive forecasting** (10–60 min horizon for memory/load exhaustion).
3. **INVESTIGATE** — Multi-tool AI Investigator (Anthropic Claude API with native tool-use, swappable provider, deterministic rule-engine fallback) queries `query_metrics`, `fetch_logs`, `trace_request`, `check_deployments`, `get_dependencies`, and `search_past_incidents`. A second **Judge/Critic Agent** cross-checks every hypothesis against cited tool evidence to catch hallucinations and calibrate confidence.
4. **DECIDE** — Policy-driven Decision Engine scores risk (`0.0–1.0`), evaluates business criticality (`P0`/`P1`/`P2`), enforces autonomy level (`1` Recommend, `2` Approve-then-act, `3` Low-risk Autonomous), checks scope, rate limit (`<= 1 action/min/service`), and blast-radius limits (`<= 1 replica/namespace` without approval), and simulates candidate actions in a **Digital Twin** before execution.
5. **ACT** — Restricted Allow-list Executor runs ONLY pre-approved operations (`restart_pod`, `scale_deployment`, `rollback_deployment`, `isolate_service`, `drain_node`, `flip_feature_flag`). Every decision and command is written to an **append-only SHA-256 hash-chained audit log**.
6. **VERIFY** — Verifier monitors post-action SLO recovery. If latency/error SLIs worsen (regression detected), it triggers **automatic rollback**; if rollback fails, it escalates to humans with full forensic context.
7. **LEARN** — Generates structured Markdown/PDF-exportable post-incident reports, captures human thumbs-up/down + correction feedback, and indexes past incidents for retrieval in future investigations.

---

## 2. Cloud Architecture Diagram

```mermaid
flowchart LR
    subgraph DemoCluster["Demo Target Cluster (Kubernetes / Simulator)"]
        LoadGen["Load Generator"] --> TargetApps["Microservices (CBSE OSM Portal & E-Commerce Checkout)"]
        FaultInj["Chaos / Fault Injector (Scenarios A, B, C, D)"] -.-> TargetApps
    end

    subgraph Telemetry["Telemetry Layer"]
        Prom["Prometheus / Metrics Collector"]
        Loki["Loki / Structured Log Store"]
        Jaeger["OpenTelemetry / Jaeger Traces"]
    end

    TargetApps --> Prom
    TargetApps --> Loki
    TargetApps --> Jaeger

    subgraph Backend["FAULTIQ Control Plane (FastAPI)"]
        Detector["Anomaly Detector (Z-Score + EWMA + Forecaster)"]
        Investigator["AI Investigator + Tool Router"]
        Judge["Judge / Critic Agent"]
        Decision["Decision Engine (Allow-List, Risk, Scope, Digital Twin)"]
        Executor["Safe Executor (Restricted K8s API / Sim)"]
        Verifier["SLO Verifier + Auto-Rollback"]
        Audit["Immutable Hash-Chained Audit Log"]
    end

    Prom --> Detector
    Loki --> Investigator
    Jaeger --> Investigator
    Prom --> Investigator

    Detector --> Investigator --> Judge --> Decision --> Executor --> Verifier
    Verifier -- "Regression -> Auto-Rollback" --> Executor
    Decision --> Audit
    Executor --> Audit
    Verifier --> Audit

    subgraph Storage["Managed Database"]
        PG[("PostgreSQL (Incidents, Audit Chain, Feedback, Settings)")]
    end

    Backend <--> PG

    subgraph UI["React Mission Control Dashboard"]
        Dash["Operational Dashboard & Demo Controls"]
        Approval["Human Approval Gate"]
        Stream["Live Execution Stream (WS/SSE)"]
        Reports["Reports, Metrics & Settings"]
    end

    Backend <--> UI
```

---

## 3. Folder Structure

```text
faultiq/
├── README.md
├── docker-compose.yml
├── .env.example
├── docs/
│   ├── ARCHITECTURE.md
│   ├── AI_IMPLEMENTATION.md
│   ├── DEPLOYMENT.md
│   └── PITCH_AND_SUBMISSION.md
├── k8s/
│   ├── namespace.yaml
│   ├── rbac.yaml
│   ├── postgres.yaml
│   ├── backend.yaml
│   ├── frontend.yaml
│   ├── demo-app.yaml
│   └── chaos-fault-job.yaml
├── scripts/
│   ├── evaluate.py
│   └── inject_fault.py
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── models.py
│   │   ├── schemas.py
│   │   ├── seed.py
│   │   └── services/
│   │       ├── telemetry.py
│   │       ├── anomaly.py
│   │       ├── ai_engine.py
│   │       ├── decision.py
│   │       ├── executor.py
│   │       ├── verifier.py
│   │       ├── audit.py
│   │       ├── reporting.py
│   │       └── loop_worker.py
│   └── tests/
└── frontend/
    ├── Dockerfile
    ├── nginx.conf
    ├── package.json
    └── src/
```

---

## 4. Tech Stack Justification

| Layer | Choice | Justification |
|---|---|---|
| **Backend** | Python 3.12 + FastAPI + Uvicorn | Native async loop orchestration, WebSocket/SSE streaming, Pydantic validation, seamless integration with AI SDKs and Kubernetes Python client. |
| **Frontend** | React + Vite + Tailwind + Recharts + React Flow | Fast responsive mission-control UI, composable time-series charts, interactive service dependency & blast-radius graph. |
| **Database** | PostgreSQL (SQLAlchemy 2.0 ORM, SQLite local fallback) | ACID transactions for immutable audit chains, incident timelines, feedback history, and reproducible local/cloud execution. |
| **AI Engine** | Anthropic Claude API (tool use) + Swappable Provider + Deterministic Fallback | Tool-grounded RCA prevents hallucinations; second-pass Judge validates evidence; deterministic fallback guarantees zero downtime if API keys/network fail. |
| **Anomaly Detection** | Rolling Z-Score + EWMA + Linear Trend Forecaster | Interpretable, sub-second latency, zero training cold-start, low false-positive rate via consecutive-window confirmation. |
| **Observability** | Prometheus/Loki/OTel-shaped Built-in Simulator + `/metrics` | Zero-dependency live demo reliability while matching production Prometheus/Loki/Jaeger schemas. |

---

## 5. Reliability, Failure Modes & Cloud Cost Justification

- **Component Isolation**: Frontend, FastAPI control plane, PostgreSQL, and Demo Cluster run in separate containers. If the UI disconnects, the backend closed loop continues safely; if the LLM API fails or times out, the deterministic fallback engine takes over; if PostgreSQL is unreachable transiently, buffered audit events fail closed (no un-audited autonomous actions execute).
- **Autoscaling & Low Cost**:
  - FastAPI backend: 2× lightweight pods (`0.5 vCPU`, `512 MiB` RAM each) behind HPA (`CPU > 70%`).
  - Managed PostgreSQL (e.g., Cloud SQL `db-f1-micro` / RDS `db.t4g.micro`): `~$12–$15/month`.
  - React static SPA served via Nginx/CDN: `< $5/month`.
  - Total hackathon/pilot cloud footprint: **~$35–$55/month**, avoiding GPU hosting by using API-based LLM reasoning + lightweight statistical anomaly detection.
