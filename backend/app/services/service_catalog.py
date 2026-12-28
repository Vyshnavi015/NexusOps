"""SQLite-backed service catalog CRUD, TTL cache, and GitHub sync service."""

import json
import logging
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Optional

from app.core.database import get_connection
from app.core.errors import AppError
from app.core.provenance import (
    AvailabilityStatus,
    CacheStatus,
    Provenance,
    utc_now_iso,
)
from app.models.service import (
    GitHubRepoMetadata,
    ServiceCreate,
    ServiceRecord,
    ServiceSyncResult,
    ServiceUpdate,
)
from app.services.github_client import (
    GitHubClient,
    GitHubIntegrationError,
    parse_github_repo_url,
)

logger = logging.getLogger(__name__)


def _row_to_service(row: sqlite3.Row) -> ServiceRecord:
    metadata: Optional[GitHubRepoMetadata] = None
    if row["repo_metadata_json"]:
        metadata = GitHubRepoMetadata.model_validate_json(row["repo_metadata_json"])
    provenance_raw = row["metadata_provenance"]
    return ServiceRecord(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        github_repo_url=row["github_repo_url"],
        repo_owner=row["repo_owner"],
        repo_name=row["repo_name"],
        health_url=row["health_url"],
        registered_at=row["registered_at"],
        updated_at=row["updated_at"],
        last_synced_at=row["last_synced_at"],
        metadata_status=row["metadata_status"],
        metadata_error=row["metadata_error"],
        metadata_source=row["metadata_source"],
        metadata_provenance=Provenance(provenance_raw) if provenance_raw else None,
        repository_metadata=metadata,
    )


class ServiceCatalogService:
    """Manages registered services and cached GitHub repository metadata."""

    def __init__(
        self,
        db_path: Path,
        github_client: GitHubClient,
        cache_ttl_seconds: int = 300,
    ) -> None:
        self.db_path = db_path
        self.github_client = github_client
        self.cache_ttl_seconds = cache_ttl_seconds

    @staticmethod
    def _cache_key(owner: str, repo: str) -> str:
        return f"{owner.lower()}/{repo.lower()}"

    def list_services(self) -> list[ServiceRecord]:
        """Return all registered services ordered by registration time."""
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM services ORDER BY registered_at DESC"
            ).fetchall()
        return [_row_to_service(row) for row in rows]

    def get_service(self, service_id: str) -> ServiceRecord:
        """Fetch a single service by ID or raise 404."""
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM services WHERE id = ?",
                (service_id,),
            ).fetchone()
        if row is None:
            raise AppError(
                status_code=404,
                code="service_not_found",
                message=f"Service '{service_id}' was not found.",
            )
        return _row_to_service(row)

    async def create_service(self, payload: ServiceCreate) -> tuple[ServiceRecord, CacheStatus, AvailabilityStatus, list[str], str, Provenance, str]:
        """Register a new service and perform an initial GitHub metadata sync."""
        owner, repo, canonical_url = parse_github_repo_url(payload.github_repo_url)
        service_id = str(uuid.uuid4())
        now = utc_now_iso()

        try:
            with get_connection(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO services (
                        id, name, description, github_repo_url,
                        repo_owner, repo_name, health_url,
                        registered_at, updated_at, metadata_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        service_id,
                        payload.name,
                        payload.description,
                        canonical_url,
                        owner,
                        repo,
                        payload.health_url,
                        now,
                        now,
                        "not_synced",
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise AppError(
                status_code=409,
                code="duplicate_repository",
                message=f"Repository '{owner}/{repo}' is already registered.",
            ) from exc

        sync_result, warnings, source, provenance, collected_at = await self._sync_internal(
            service_id=service_id,
            owner=owner,
            repo=repo,
            force=False,
        )
        return (
            sync_result.service,
            sync_result.cache_status,
            sync_result.availability,
            warnings,
            source,
            provenance,
            collected_at,
        )

    def update_service(self, service_id: str, payload: ServiceUpdate) -> ServiceRecord:
        """Update mutable fields of a registered service."""
        existing = self.get_service(service_id)
        fields_set = payload.model_fields_set

        new_name = payload.name if "name" in fields_set and payload.name is not None else existing.name
        new_description = (
            payload.description if "description" in fields_set else existing.description
        )
        new_health_url = (
            payload.health_url if "health_url" in fields_set else existing.health_url
        )

        new_url = existing.github_repo_url
        new_owner = existing.repo_owner
        new_repo = existing.repo_name
        repo_changed = False

        if "github_repo_url" in fields_set and payload.github_repo_url is not None:
            parsed_owner, parsed_repo, canonical_url = parse_github_repo_url(
                payload.github_repo_url
            )
            if (parsed_owner.lower(), parsed_repo.lower()) != (
                existing.repo_owner.lower(),
                existing.repo_name.lower(),
            ):
                new_owner = parsed_owner
                new_repo = parsed_repo
                new_url = canonical_url
                repo_changed = True

        now = utc_now_iso()
        try:
            with get_connection(self.db_path) as conn:
                if repo_changed:
                    conn.execute(
                        """
                        UPDATE services
                        SET name = ?, description = ?, github_repo_url = ?,
                            repo_owner = ?, repo_name = ?, health_url = ?,
                            updated_at = ?, last_synced_at = NULL,
                            repo_metadata_json = NULL, metadata_status = 'not_synced',
                            metadata_error = NULL, metadata_source = NULL,
                            metadata_provenance = NULL
                        WHERE id = ?
                        """,
                        (
                            new_name,
                            new_description,
                            new_url,
                            new_owner,
                            new_repo,
                            new_health_url,
                            now,
                            service_id,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE services
                        SET name = ?, description = ?, health_url = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            new_name,
                            new_description,
                            new_health_url,
                            now,
                            service_id,
                        ),
                    )
        except sqlite3.IntegrityError as exc:
            raise AppError(
                status_code=409,
                code="duplicate_repository",
                message=f"Repository '{new_owner}/{new_repo}' is already registered.",
            ) from exc

        return self.get_service(service_id)

    def delete_service(self, service_id: str) -> ServiceRecord:
        """Delete a service by ID and return its final snapshot."""
        existing = self.get_service(service_id)
        with get_connection(self.db_path) as conn:
            conn.execute("DELETE FROM services WHERE id = ?", (service_id,))
        return existing

    def _read_cache(self, cache_key: str) -> Optional[sqlite3.Row]:
        if self.cache_ttl_seconds <= 0:
            return None
        now_epoch = time.time()
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM github_repo_cache WHERE cache_key = ? AND expires_at > ?",
                (cache_key, now_epoch),
            ).fetchone()
        return row

    def _write_cache(
        self,
        cache_key: str,
        payload_json: str,
        fetched_at: str,
        source: str,
        provenance: Provenance,
        source_reference: str,
    ) -> None:
        if self.cache_ttl_seconds <= 0:
            return
        expires_at = time.time() + self.cache_ttl_seconds
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO github_repo_cache (
                    cache_key, payload_json, fetched_at, expires_at,
                    source, provenance, source_reference
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    fetched_at = excluded.fetched_at,
                    expires_at = excluded.expires_at,
                    source = excluded.source,
                    provenance = excluded.provenance,
                    source_reference = excluded.source_reference
                """,
                (
                    cache_key,
                    payload_json,
                    fetched_at,
                    expires_at,
                    source,
                    provenance.value,
                    source_reference,
                ),
            )

    async def sync_service(
        self,
        service_id: str,
        force: bool = False,
    ) -> tuple[ServiceSyncResult, list[str], str, Provenance, str, Optional[str]]:
        """Synchronize a registered service with the GitHub REST API (TTL-cached)."""
        existing = self.get_service(service_id)
        result, warnings, source, provenance, collected_at = await self._sync_internal(
            service_id=existing.id,
            owner=existing.repo_owner,
            repo=existing.repo_name,
            force=force,
        )
        source_ref = f"{self.github_client.api_base_url}/repos/{existing.repo_owner}/{existing.repo_name}"
        return result, warnings, source, provenance, collected_at, source_ref

    async def _sync_internal(
        self,
        service_id: str,
        owner: str,
        repo: str,
        force: bool,
    ) -> tuple[ServiceSyncResult, list[str], str, Provenance, str]:
        cache_key = self._cache_key(owner, repo)
        cached_row = None if force else self._read_cache(cache_key)

        if cached_row is not None:
            cached_data = json.loads(cached_row["payload_json"])
            metadata = GitHubRepoMetadata.model_validate(cached_data["metadata"])
            warnings = list(cached_data.get("warnings", []))
            fetched_at = cached_row["fetched_at"]
            source = cached_row["source"]
            provenance = Provenance(cached_row["provenance"])
            now = utc_now_iso()
            with get_connection(self.db_path) as conn:
                conn.execute(
                    """
                    UPDATE services
                    SET last_synced_at = ?, updated_at = ?,
                        repo_metadata_json = ?, metadata_status = 'available',
                        metadata_error = NULL, metadata_source = ?,
                        metadata_provenance = ?
                    WHERE id = ?
                    """,
                    (
                        fetched_at,
                        now,
                        metadata.model_dump_json(),
                        source,
                        provenance.value,
                        service_id,
                    ),
                )
            service = self.get_service(service_id)
            availability = (
                AvailabilityStatus.PARTIAL if warnings else AvailabilityStatus.AVAILABLE
            )
            return (
                ServiceSyncResult(
                    service=service,
                    synced=True,
                    cache_status=CacheStatus.HIT,
                    availability=availability,
                    error=None,
                ),
                warnings,
                source,
                provenance,
                fetched_at,
            )

        cache_status = CacheStatus.BYPASS if force else CacheStatus.LIVE
        try:
            fetch_result = await self.github_client.fetch_repository(owner, repo)
        except GitHubIntegrationError as exc:
            logger.warning(
                "GitHub metadata sync failed",
                extra={
                    "service_id": service_id,
                    "repo": f"{owner}/{repo}",
                    "error_code": exc.code,
                },
            )
            now = utc_now_iso()
            with get_connection(self.db_path) as conn:
                conn.execute(
                    """
                    UPDATE services
                    SET updated_at = ?, metadata_status = 'unavailable',
                        metadata_error = ?
                    WHERE id = ?
                    """,
                    (now, exc.message, service_id),
                )
            service = self.get_service(service_id)
            return (
                ServiceSyncResult(
                    service=service,
                    synced=False,
                    cache_status=CacheStatus.MISS if not force else CacheStatus.BYPASS,
                    availability=AvailabilityStatus.UNAVAILABLE,
                    error=exc.message,
                ),
                [exc.message],
                "github_rest_api",
                Provenance.LIVE_API,
                now,
            )

        payload_json = json.dumps(
            {
                "metadata": fetch_result.metadata.model_dump(),
                "warnings": fetch_result.warnings,
            }
        )
        self._write_cache(
            cache_key=cache_key,
            payload_json=payload_json,
            fetched_at=fetch_result.collected_at,
            source=fetch_result.source,
            provenance=fetch_result.provenance,
            source_reference=fetch_result.source_reference,
        )

        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE services
                SET last_synced_at = ?, updated_at = ?,
                    repo_metadata_json = ?, metadata_status = 'available',
                    metadata_error = NULL, metadata_source = ?,
                    metadata_provenance = ?
                WHERE id = ?
                """,
                (
                    fetch_result.collected_at,
                    now,
                    fetch_result.metadata.model_dump_json(),
                    fetch_result.source,
                    fetch_result.provenance.value,
                    service_id,
                ),
            )

        service = self.get_service(service_id)
        availability = (
            AvailabilityStatus.PARTIAL
            if fetch_result.warnings
            else AvailabilityStatus.AVAILABLE
        )
        return (
            ServiceSyncResult(
                service=service,
                synced=True,
                cache_status=cache_status,
                availability=availability,
                error=None,
            ),
            fetch_result.warnings,
            fetch_result.source,
            fetch_result.provenance,
            fetch_result.collected_at,
        )
