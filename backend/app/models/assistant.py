"""Pydantic schemas for the Phase 6 AI Operations Assistant (LangGraph + A2A)."""

from typing import Any, Optional

from pydantic import BaseModel, Field


class AssistantQueryRequest(BaseModel):
    """Natural-language operational question submitted to the assistant."""

    query: str = Field(..., min_length=2, max_length=1000)


class AgentExecutionStep(BaseModel):
    """One recorded step in the bounded LangGraph + A2A execution trace."""

    step: str
    status: str
    duration_ms: float
    detail: Optional[str] = None


class AssistantQueryResponse(BaseModel):
    """Structured read-only response from the LangGraph assistant."""

    query: str
    selected_workflow: str
    llm_mode: str
    llm_provider: str
    llm_calls_made: int
    summary: str
    findings: list[str] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    recommendations: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    provenances: list[str] = Field(default_factory=list)
    execution_trace: list[AgentExecutionStep] = Field(default_factory=list)
    total_duration_ms: float
