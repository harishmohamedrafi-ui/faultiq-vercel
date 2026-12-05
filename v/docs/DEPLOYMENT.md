# FAULTIQ — Cloud Deployment & Kubernetes Guide

## 1. Local Docker Compose (Full Stack + PostgreSQL)
```bash
cp .env.example .env
# Optional: set ANTHROPIC_API_KEY in .env (works with deterministic fallback even without a key)
docker compose up --build
```
- Frontend: `http://localhost:3000`
- Backend API & Swagger: `http://localhost:8000/docs`
- Prometheus metrics: `http://localhost:8000/metrics`

## 2. Cloud Deployment (GKE / EKS / AKS + Managed PostgreSQL)
1. **Provision Managed PostgreSQL**: Cloud SQL (`db-f1-micro`) or AWS RDS (`db.t4g.micro`).
2. **Build & Push Images**:
   ```bash
   docker build -t <registry>/faultiq-backend:latest ./backend
   docker build -t <registry>/faultiq-frontend:latest ./frontend
   docker push <registry>/faultiq-backend:latest
   docker push <registry>/faultiq-frontend:latest
   ```
3. **Apply Restricted RBAC & Workloads** (scoped strictly to `faultiq-demo` namespace — never `cluster-admin`, never `pods/exec`):
   ```bash
   kubectl apply -f k8s/namespace.yaml
   kubectl apply -f k8s/rbac.yaml
   kubectl apply -f k8s/postgres.yaml
   kubectl apply -f k8s/backend.yaml
   kubectl apply -f k8s/frontend.yaml
   kubectl apply -f k8s/demo-app.yaml
   ```
4. **Optional Chaos Fault Job**:
   ```bash
   kubectl apply -f k8s/chaos-fault-job.yaml
   ```

## 3. Cloud Cost & Resource Profile
| Component | Sizing | Est. Monthly Cost |
|---|---|---|
| FastAPI Control Plane (2 replicas) | 0.5 vCPU, 512 MiB | ~$18–$24 |
| Managed PostgreSQL | 1 vCPU shared / 10 GB | ~$12–$15 |
| React Nginx Frontend (2 replicas) | 0.2 vCPU, 128 MiB | ~$5–$8 |
| **Total** | | **~$35–$47/month** |
# Vercel

The repository-root `main.py` exports the existing FastAPI application. `vercel.json` builds the Vite frontend, includes its generated files with the Python function, and sets a 60-second function duration. React Router paths are served through the FastAPI fallback; `/assets` is mounted from the Vite build.

## Required project setup

1. Import the repository into Vercel and keep the project root at the repository root.
2. Provision a hosted PostgreSQL database and set `DATABASE_URL` in Vercel Project Settings for every environment you plan to use. Standard `postgres://` and `postgresql://` URLs are normalized to the included Psycopg SQLAlchemy driver.
3. Optionally set `ANTHROPIC_API_KEY` to enable Claude tool-calling. Without a key, the deterministic rule-engine fallback remains active.
4. Deploy. On startup, FAULTIQ creates its tables and seeds demo services if needed.

## Vercel runtime differences

- SQLite remains the local-development default, but the API rejects SQLite when running in Vercel. Serverless storage is temporary; use hosted PostgreSQL for durable incidents, settings, metrics, and audit entries.
- Vercel Functions do not keep the background telemetry loop alive. The demo's fault-injection request still executes one detection and response pass. Continuous monitoring requires a separately scheduled worker or a persistent backend host.
- The Vercel live log refreshes persisted audit events every 3.5 seconds. Local development continues to use the WebSocket stream.
- Kubernetes manifests, Docker Compose, and the local backend workflow remain available for persistent deployments and development.

## Local Vercel preview

Install the Vercel CLI and run `vercel dev` from the repository root after setting the Vercel environment variables locally. For the existing two-process local workflow, start the backend and frontend as described in the root README instead.

