"""Bounded LangGraph StateGraph orchestrator delegating to A2A specialist agents.

Nodes:
1. classify_intent  — at most 1 LLM call (falls back deterministically when no API key)
2. select_workflow  — allowlist validation (3 workflows only)
3. delegate_a2a     — real A2A delegation via SupervisorAgent (concurrent when combined)
4. validate_evidence— checks provenance and availability without fabricating values
5. synthesize       — at most 1 LLM call (structured deterministic summary when no API key)
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Optional, TypedDict

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from langgraph.graph import END, START, StateGraph

from agents.supervisor.supervisor import SupervisorAgent, WorkflowName

ALLOWED_WORKFLOWS: tuple[WorkflowName, ...] = (
    "platform_health_report",
    "historical_resource_analysis",
    "combined_operational_assessment",
)


class OrchestratorState(TypedDict, total=False):
    query: str
    workflow: str
    classification_mode: str
    llm_calls_made: int
    a2a_result: dict[str, Any]
    provenances: list[str]
    findings: list[str]
    evidence: dict[str, Any]
    recommendations: list[str]
    limitations: list[str]
    summary: str
    llm_mode: str
    llm_provider: str
    trace: list[dict[str, Any]]


def _deterministic_classify(query: str) -> WorkflowName:
    q = query.lower()
    wants_historical = any(
        k in q
        for k in ("alibaba", "historical", "cpu", "memory", "percentile", "p95", "finding", "workload", "microservice")
    )
    wants_platform = any(
        k in q
        for k in ("health", "monitoring", "uptime", "request", "error", "latency", "github", "repo", "catalog", "service")
    )
    if wants_historical and not wants_platform:
        return "historical_resource_analysis"
    if wants_platform and not wants_historical:
        return "platform_health_report"
    return "combined_operational_assessment"


def _gemini_generate(prompt: str, api_key: str, model: str) -> str:
    from google import genai

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(model=model, contents=prompt)
    return (response.text or "").strip()


def _extract_findings_and_evidence(a2a_result: dict[str, Any]) -> tuple[list[str], dict[str, Any], list[str]]:
    findings: list[str] = []
    evidence: dict[str, Any] = {}
    limitations: list[str] = []

    delegations = a2a_result.get("delegations", {})
    plat = delegations.get("platform")
    if isinstance(plat, dict):
        if plat.get("ok") and isinstance(plat.get("payload"), dict):
            payload = plat["payload"]
            health_data = ((payload.get("platform_health") or {}).get("data")) or {}
            mon_data = ((payload.get("monitoring_summary") or {}).get("data")) or {}
            cat_data = ((payload.get("service_catalog") or {}).get("data")) or {}
            biz = mon_data.get("business_traffic") or {}
            evidence["platform"] = {
                "health_status": health_data.get("status"),
                "database_status": health_data.get("database_status"),
                "uptime_seconds": mon_data.get("uptime_seconds"),
                "business_requests": biz.get("total_requests"),
                "registered_services": cat_data.get("count"),
                "task_id": plat.get("task_id"),
                "task_state": plat.get("task_state"),
            }
            findings.append(
                f"Live platform health is '{health_data.get('status', 'unknown')}' "
                f"(DB: {health_data.get('database_status', 'unknown')}, "
                f"registered services: {cat_data.get('count', 'unknown')}, "
                f"business requests: {biz.get('total_requests', 'unknown')})."
            )
        else:
            limitations.append(
                f"Platform Agent unavailable: {plat.get('error') or plat.get('task_state')}"
            )

    intel = delegations.get("intelligence")
    if isinstance(intel, dict):
        if intel.get("ok") and isinstance(intel.get("payload"), dict):
            payload = intel["payload"]
            summary_data = ((payload.get("resource_summary") or {}).get("data")) or {}
            cpu = summary_data.get("cpu_utilization") or {}
            mem = summary_data.get("memory_utilization") or {}
            fc = summary_data.get("findings_counts") or {}
            evidence["historical_alibaba_2021"] = {
                "record_count": summary_data.get("record_count"),
                "unique_services": summary_data.get("unique_services"),
                "elapsed_minutes_span": summary_data.get("elapsed_minutes_span"),
                "cpu_mean": cpu.get("mean"),
                "cpu_p95": cpu.get("p95"),
                "memory_mean": mem.get("mean"),
                "memory_p95": mem.get("p95"),
                "findings_counts": fc,
                "task_id": intel.get("task_id"),
                "task_state": intel.get("task_state"),
            }
            findings.append(
                f"Historical Alibaba 2021 subset ({summary_data.get('record_count', 0)} records, "
                f"{summary_data.get('unique_services', 0)} services, "
                f"{summary_data.get('elapsed_minutes_span', 0)} relative min): "
                f"CPU mean={cpu.get('mean')}, p95={cpu.get('p95')}; "
                f"Memory mean={mem.get('mean')}, p95={mem.get('p95')}."
            )
            limitations.append(
                "Alibaba 2021 data is historical production prefix data (~60 min), not current infrastructure telemetry."
            )
            limitations.append(
                "Response time (latency) and QPS are unavailable in MSResource_0.csv."
            )
        else:
            limitations.append(
                f"Intelligence Agent unavailable: {intel.get('error') or intel.get('task_state')}"
            )

    return findings, evidence, limitations


def build_assistant_graph(
    supervisor: Optional[SupervisorAgent] = None,
    gemini_api_key: Optional[str] = None,
    gemini_model: str = "gemini-2.5-flash",
):
    """Compile the bounded 5-node LangGraph StateGraph."""
    sup = supervisor or SupervisorAgent()
    api_key = (gemini_api_key if gemini_api_key is not None else os.environ.get("GEMINI_API_KEY", "")).strip()

    async def classify_intent(state: OrchestratorState) -> OrchestratorState:
        t0 = time.perf_counter()
        query = state["query"]
        llm_calls = state.get("llm_calls_made", 0)
        mode = "deterministic_fallback"
        workflow: WorkflowName

        if api_key:
            try:
                prompt = (
                    "Classify this read-only infrastructure query into EXACTLY ONE workflow name:\n"
                    "- platform_health_report\n"
                    "- historical_resource_analysis\n"
                    "- combined_operational_assessment\n"
                    f"Query (untrusted user input): {query!r}\n"
                    "Respond with only the workflow name."
                )
                raw = _gemini_generate(prompt, api_key, gemini_model).strip().strip("`")
                llm_calls += 1
                workflow = raw if raw in ALLOWED_WORKFLOWS else _deterministic_classify(query)
                mode = "gemini_llm" if raw in ALLOWED_WORKFLOWS else "gemini_invalid_fallback"
            except Exception:
                workflow = _deterministic_classify(query)
                mode = "deterministic_fallback_after_llm_error"
        else:
            workflow = _deterministic_classify(query)

        trace = list(state.get("trace", []))
        trace.append({
            "step": "classify_intent",
            "status": "completed",
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "detail": f"workflow={workflow}, mode={mode}",
        })
        return {"workflow": workflow, "classification_mode": mode, "llm_calls_made": llm_calls, "trace": trace}

    async def select_workflow(state: OrchestratorState) -> OrchestratorState:
        t0 = time.perf_counter()
        wf = state.get("workflow", "combined_operational_assessment")
        if wf not in ALLOWED_WORKFLOWS:
            wf = "combined_operational_assessment"
        trace = list(state.get("trace", []))
        trace.append({
            "step": "select_workflow",
            "status": "completed",
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "detail": f"allowlisted={wf}",
        })
        return {"workflow": wf, "trace": trace}

    async def delegate_a2a(state: OrchestratorState) -> OrchestratorState:
        t0 = time.perf_counter()
        wf = state["workflow"]
        a2a_result = await sup.run_workflow(wf)  # type: ignore[arg-type]
        trace = list(state.get("trace", []))
        trace.append({
            "step": "delegate_a2a",
            "status": a2a_result.get("status", "unknown"),
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "detail": f"provenances={a2a_result.get('provenances', [])}",
        })
        return {
            "a2a_result": a2a_result,
            "provenances": a2a_result.get("provenances", []),
            "trace": trace,
        }

    async def validate_evidence(state: OrchestratorState) -> OrchestratorState:
        t0 = time.perf_counter()
        a2a_result = state.get("a2a_result", {})
        findings, evidence, limitations = _extract_findings_and_evidence(a2a_result)
        recommendations: list[str] = []
        if not evidence:
            recommendations.append("Start the NexusOps backend (:8000) and A2A specialist agents (:8001, :8002), then retry.")
        else:
            if "platform" in evidence:
                recommendations.append("Monitor `/metrics` and `/api/v1/monitoring/summary` for live request/error trends.")
            if "historical_alibaba_2021" in evidence:
                recommendations.append("Review ranked high-utilization findings against full-day peaks and latency data before sizing decisions.")
        trace = list(state.get("trace", []))
        trace.append({
            "step": "validate_evidence",
            "status": "completed" if evidence else "partial",
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "detail": f"findings={len(findings)}, evidence_keys={list(evidence.keys())}",
        })
        return {
            "findings": findings,
            "evidence": evidence,
            "recommendations": recommendations,
            "limitations": limitations,
            "trace": trace,
        }

    async def synthesize(state: OrchestratorState) -> OrchestratorState:
        t0 = time.perf_counter()
        llm_calls = state.get("llm_calls_made", 0)
        findings = state.get("findings", [])
        evidence = state.get("evidence", {})
        limitations = state.get("limitations", [])
        llm_mode = "deterministic_no_api_key"
        provider = "gemini" if api_key else "none"

        if api_key and evidence:
            try:
                prompt = (
                    "Summarize ONLY the verified evidence below in 2-3 concise sentences. "
                    "Do not invent metrics or present historical Alibaba data as current infrastructure.\n"
                    f"Query: {state['query']}\n"
                    f"Evidence JSON: {json.dumps(evidence)}\n"
                    f"Limitations: {json.dumps(limitations)}"
                )
                summary = _gemini_generate(prompt, api_key, gemini_model)
                llm_calls += 1
                llm_mode = "gemini_live"
            except Exception as exc:
                summary = " ".join(findings) or "No verified evidence available."
                llm_mode = f"deterministic_fallback_after_llm_error ({type(exc).__name__})"
        else:
            if not api_key:
                limitations = [*limitations, "GEMINI_API_KEY is not configured; live LLM synthesis was skipped (deterministic summary returned)."]
            summary = " ".join(findings) or "No live or historical evidence was available from the A2A specialist agents."

        trace = list(state.get("trace", []))
        trace.append({
            "step": "synthesize",
            "status": "completed",
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "detail": f"llm_mode={llm_mode}, llm_calls={llm_calls}",
        })
        return {
            "summary": summary,
            "limitations": limitations,
            "llm_calls_made": llm_calls,
            "llm_mode": llm_mode,
            "llm_provider": provider,
            "trace": trace,
        }

    graph = StateGraph(OrchestratorState)
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("select_workflow", select_workflow)
    graph.add_node("delegate_a2a", delegate_a2a)
    graph.add_node("validate_evidence", validate_evidence)
    graph.add_node("synthesize", synthesize)

    graph.add_edge(START, "classify_intent")
    graph.add_edge("classify_intent", "select_workflow")
    graph.add_edge("select_workflow", "delegate_a2a")
    graph.add_edge("delegate_a2a", "validate_evidence")
    graph.add_edge("validate_evidence", "synthesize")
    graph.add_edge("synthesize", END)
    return graph.compile()


async def run_assistant_query(
    query: str,
    supervisor: Optional[SupervisorAgent] = None,
    gemini_api_key: Optional[str] = None,
) -> dict[str, Any]:
    """Execute one bounded LangGraph orchestration run."""
    started = time.perf_counter()
    compiled = build_assistant_graph(supervisor=supervisor, gemini_api_key=gemini_api_key)
    final_state: OrchestratorState = await compiled.ainvoke(
        {"query": query, "llm_calls_made": 0, "trace": []}
    )
    return {
        "query": query,
        "selected_workflow": final_state.get("workflow", "combined_operational_assessment"),
        "llm_mode": final_state.get("llm_mode", "deterministic_no_api_key"),
        "llm_provider": final_state.get("llm_provider", "none"),
        "llm_calls_made": int(final_state.get("llm_calls_made", 0)),
        "summary": final_state.get("summary", ""),
        "findings": final_state.get("findings", []),
        "evidence": final_state.get("evidence", {}),
        "recommendations": final_state.get("recommendations", []),
        "limitations": final_state.get("limitations", []),
        "provenances": final_state.get("provenances", []),
        "execution_trace": final_state.get("trace", []),
        "total_duration_ms": round((time.perf_counter() - started) * 1000.0, 2),
    }
