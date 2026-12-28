"""Phase 6 REST API endpoint exposing the read-only LangGraph AI Operations Assistant."""

import sys
from pathlib import Path

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.provenance import (
    AvailabilityStatus,
    CacheStatus,
    Provenance,
    ProvenanceEnvelope,
)
from app.models.assistant import AssistantQueryRequest, AssistantQueryResponse

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post(
    "/query",
    response_model=ProvenanceEnvelope[AssistantQueryResponse],
    summary="Query the read-only LangGraph AI Operations Assistant",
)
async def assistant_query(
    payload: AssistantQueryRequest,
    settings: Settings = Depends(get_settings),
) -> ProvenanceEnvelope[AssistantQueryResponse]:
    from agents.supervisor.langgraph_orchestrator import run_assistant_query

    result = await run_assistant_query(
        query=payload.query,
        gemini_api_key=settings.gemini_api_key or "",
    )
    availability = (
        AvailabilityStatus.AVAILABLE
        if result["evidence"]
        else AvailabilityStatus.PARTIAL
    )
    return ProvenanceEnvelope(
        source="nexusops_langgraph_assistant",
        provenance=Provenance.LIVE_TELEMETRY,
        cache_status=CacheStatus.LIVE,
        source_reference="/api/v1/assistant/query",
        availability=availability,
        warnings=result["limitations"],
        data=AssistantQueryResponse.model_validate(result),
    )
