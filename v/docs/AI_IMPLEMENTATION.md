# FAULTIQ — Generative AI & Multi-Agent Implementation

## 1. Design Philosophy: Grounded Reasoning, Never Guessing
FAULTIQ uses Generative AI where it creates genuine operational leverage: **multi-signal correlation, plain-English root-cause synthesis, ranked hypothesis evaluation, and recovery planning** — strictly bounded by deterministic safety policies.

### Swappable Provider Architecture
- Defined in `backend/app/services/ai_engine.py`.
- Primary provider: `AnthropicClaudeProvider` (`claude-sonnet-4-20250514` default, configurable via `FAULTIQ_LLM_MODEL` and `ANTHROPIC_API_KEY`).
- Easily swappable to OpenAI or local models via the `LLMProvider` protocol.
- **Deterministic Fallback Engine**: If `ANTHROPIC_API_KEY` is unset, times out, errors, or fails the Judge check, FAULTIQ gracefully degrades to `deterministic_investigate` and surfaces `ai_mode: "fallback_rule_engine"` plus the exact `fallback_reason` in the UI.

## 2. Investigation Tools (Function Calling)
The LLM Investigator cannot state a conclusion from memory; it calls 6 read-only tools:
1. `query_metrics(service_name)` — returns current SLIs (`latency_ms`, `error_rate`, `cpu_pct`, `memory_pct`, `unreadable_scan_rate`, `idempotency_conflict_rate`) vs rolling baseline.
2. `fetch_logs(service_name)` — retrieves ERROR/WARN/CRITICAL entries and clusters repeating `pattern_key` signatures.
3. `trace_request(service_name)` — retrieves failing parent-child distributed trace spans.
4. `check_deployments(service_name)` — inspects recent version rollouts, commit SHAs, authors, and code/config diffs.
5. `get_dependencies(service_name)` — maps upstream dependencies and downstream blast-radius dependents.
6. `search_past_incidents(service_name)` — retrieves resolved historical incidents and human operator feedback (`IncidentFeedback`) for continuous learning.

## 3. Two-Pass Judge / Critic Agent (Anti-Hallucination Gate)
`run_judge_agent()` inspects every hypothesis returned by the Investigator:
- Verifies tool evidence (`query_metrics`, `fetch_logs`, `check_deployments`) was actually gathered.
- Checks that every hypothesis includes concrete `evidence_citations`.
- Penalizes or strips unsupported claims, caps confidence below `0.70` when evidence is weak (triggering mandatory human escalation), and records `hallucination_flags` + `evidence_score`.
- If an LLM pass fails Judge verification, FAULTIQ falls back safely to the deterministic rule engine.

## 4. Strict Separation of AI vs Execution
- **The LLM can NEVER execute commands.**
- It outputs candidate actions from the 6-item allow-list (`restart_pod`, `scale_deployment`, `rollback_deployment`, `isolate_service`, `drain_node`, `flip_feature_flag`).
- The **Decision Engine** (`decision.py`) independently computes risk scores, enforces P0/confidence/autonomy gates, runs the **Digital Twin** sandbox simulation, and hands approved actions to the **Allow-Listed Executor** (`executor.py`).

## 5. Honest Evaluation
`scripts/evaluate.py` and `/api/evaluation/run` run all 4 ground-truth fault scenarios plus a healthy baseline check and compute:
- **MTTD** (Mean Time to Detect)
- **MTTI** (Mean Time to Investigate)
- **MTTR** (Mean Time to Recover)
- **Top-1 & Top-3 Root-Cause Accuracy**
- **False-Positive Rate**
- **False-Action Rate** (verified `0%`)
