"""Reusable data provenance envelope aligned with ARCHITECTURE.md."""

from datetime import datetime, timezone
from enum import Enum
from typing import Generic, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class Provenance(str, Enum):
    """Explicit classification of where returned data originates."""

    LIVE_API = "live_api"
    LIVE_TELEMETRY = "live_telemetry"
    HISTORICAL_PRODUCTION = "historical_production"
    TEST_FIXTURE = "test_fixture"


class CacheStatus(str, Enum):
    """Cache state for data returned by an endpoint or integration."""

    LIVE = "live"
    HIT = "hit"
    MISS = "miss"
    BYPASS = "bypass"
    NONE = "none"


class AvailabilityStatus(str, Enum):
    """Availability state of the requested data."""

    AVAILABLE = "available"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class ProvenanceEnvelope(BaseModel, Generic[T]):
    """Standard wrapper carrying source metadata and data provenance."""

    source: str
    provenance: Provenance
    collected_at: str = Field(default_factory=utc_now_iso)
    cache_status: CacheStatus = CacheStatus.NONE
    source_reference: Optional[str] = None
    availability: AvailabilityStatus = AvailabilityStatus.AVAILABLE
    warnings: list[str] = Field(default_factory=list)
    data: T
