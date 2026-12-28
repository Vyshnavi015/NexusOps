"""Pydantic schemas for the Service Catalog and GitHub metadata."""

from typing import Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.provenance import AvailabilityStatus, CacheStatus, Provenance


def _validate_optional_health_url(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("health_url must be a valid http:// or https:// URL.")
    if any(ch.isspace() for ch in cleaned):
        raise ValueError("health_url must not contain whitespace.")
    return cleaned


class LatestCommitMetadata(BaseModel):
    """Metadata for the latest commit on the repository's default branch."""

    sha: str
    message: Optional[str] = None
    author_name: Optional[str] = None
    author_date: Optional[str] = None
    html_url: Optional[str] = None


class GitHubRepoMetadata(BaseModel):
    """Real repository metadata retrieved from the official GitHub REST API."""

    name: str
    owner: str
    full_name: str
    description: Optional[str] = None
    primary_language: Optional[str] = None
    default_branch: Optional[str] = None
    visibility: Optional[str] = None
    stars: Optional[int] = None
    forks: Optional[int] = None
    open_issues_count: Optional[int] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    latest_commit: Optional[LatestCommitMetadata] = None


class ServiceCreate(BaseModel):
    """Request payload for registering a new service."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(..., min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    github_repo_url: str = Field(..., min_length=1, max_length=300)
    health_url: Optional[str] = Field(default=None, max_length=300)

    @field_validator("health_url")
    @classmethod
    def check_health_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_health_url(value)


class ServiceUpdate(BaseModel):
    """Request payload for partially updating a registered service."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    github_repo_url: Optional[str] = Field(default=None, min_length=1, max_length=300)
    health_url: Optional[str] = Field(default=None, max_length=300)

    @field_validator("health_url")
    @classmethod
    def check_health_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_health_url(value)


class ServiceRecord(BaseModel):
    """Persisted service catalog entry."""

    id: str
    name: str
    description: Optional[str] = None
    github_repo_url: str
    repo_owner: str
    repo_name: str
    health_url: Optional[str] = None
    registered_at: str
    updated_at: str
    last_synced_at: Optional[str] = None
    metadata_status: str
    metadata_error: Optional[str] = None
    metadata_source: Optional[str] = None
    metadata_provenance: Optional[Provenance] = None
    repository_metadata: Optional[GitHubRepoMetadata] = None


class ServiceListPayload(BaseModel):
    """Collection payload for listing registered services."""

    services: list[ServiceRecord]
    count: int


class ServiceSyncResult(BaseModel):
    """Outcome payload for a repository metadata sync operation."""

    service: ServiceRecord
    synced: bool
    cache_status: CacheStatus
    availability: AvailabilityStatus
    error: Optional[str] = None


class HealthPayload(BaseModel):
    """Runtime health information for the NexusOps backend."""

    status: str
    app_name: str
    app_version: str
    environment: str
    database_status: str
    database_path: str
    github_token_configured: bool
