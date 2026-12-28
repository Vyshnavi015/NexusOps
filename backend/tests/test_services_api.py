"""Tests for Service Catalog CRUD, duplicate prevention, caching, and provenance."""

from fastapi.testclient import TestClient

from app.api.services import get_catalog_service, get_github_client
from app.core.config import Settings
from app.services.github_client import GitHubIntegrationError
from app.services.service_catalog import ServiceCatalogService
from tests.conftest import FixtureGitHubClient


def test_service_crud_lifecycle_and_provenance(
    client: TestClient,
    fixture_github: FixtureGitHubClient,
) -> None:
    # Create
    create_resp = client.post(
        "/api/v1/services",
        json={
            "name": "Fixture API",
            "description": "Initial description",
            "github_repo_url": "https://github.com/fixture-org/sample-service.git",
            "health_url": "http://127.0.0.1:8000/health",
        },
    )
    assert create_resp.status_code == 201
    created_env = create_resp.json()
    assert created_env["provenance"] == "test_fixture"
    assert created_env["source"] == "unit_fixture"
    assert created_env["cache_status"] == "live"
    assert created_env["availability"] == "available"

    service = created_env["data"]
    service_id = service["id"]
    assert service["github_repo_url"] == "https://github.com/fixture-org/sample-service"
    assert service["repo_owner"] == "fixture-org"
    assert service["repo_name"] == "sample-service"
    assert service["metadata_status"] == "available"
    assert service["metadata_provenance"] == "test_fixture"
    assert service["repository_metadata"]["primary_language"] == "Python"
    assert fixture_github.call_count == 1

    # List
    list_resp = client.get("/api/v1/services")
    assert list_resp.status_code == 200
    assert list_resp.json()["data"]["count"] == 1
    assert list_resp.json()["data"]["services"][0]["id"] == service_id

    # Read
    get_resp = client.get(f"/api/v1/services/{service_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["provenance"] == "test_fixture"
    assert get_resp.json()["cache_status"] == "hit"
    assert get_resp.json()["data"]["name"] == "Fixture API"

    # Update
    patch_resp = client.patch(
        f"/api/v1/services/{service_id}",
        json={"name": "Fixture API v2", "description": None},
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()["data"]
    assert updated["name"] == "Fixture API v2"
    assert updated["description"] is None
    assert updated["health_url"] == "http://127.0.0.1:8000/health"

    # Delete
    del_resp = client.delete(f"/api/v1/services/{service_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["data"]["id"] == service_id

    # Confirm 404 after delete
    missing_resp = client.get(f"/api/v1/services/{service_id}")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "service_not_found"


def test_duplicate_repository_prevented_case_insensitive(client: TestClient) -> None:
    payload = {
        "name": "Service One",
        "github_repo_url": "https://github.com/Fixture-Org/My-Repo",
    }
    first = client.post("/api/v1/services", json=payload)
    assert first.status_code == 201

    dup = client.post(
        "/api/v1/services",
        json={
            "name": "Service Two",
            "github_repo_url": "https://github.com/fixture-org/my-repo/",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "duplicate_repository"


def test_invalid_repository_url_returns_structured_error(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/services",
        json={
            "name": "Bad Repo",
            "github_repo_url": "https://evil.example.com/org/repo",
        },
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "invalid_repository_url"


def test_sync_uses_cache_then_bypasses_on_force(
    client: TestClient,
    fixture_github: FixtureGitHubClient,
) -> None:
    create_resp = client.post(
        "/api/v1/services",
        json={
            "name": "Cache Test",
            "github_repo_url": "https://github.com/fixture-org/cached-repo",
        },
    )
    service_id = create_resp.json()["data"]["id"]
    assert fixture_github.call_count == 1

    # Second sync should hit TTL cache
    cached_sync = client.post(f"/api/v1/services/{service_id}/sync")
    assert cached_sync.status_code == 200
    assert cached_sync.json()["cache_status"] == "hit"
    assert cached_sync.json()["data"]["synced"] is True
    assert fixture_github.call_count == 1

    # Forced sync bypasses cache
    forced_sync = client.post(f"/api/v1/services/{service_id}/sync?force=true")
    assert forced_sync.status_code == 200
    assert forced_sync.json()["cache_status"] == "bypass"
    assert fixture_github.call_count == 2


def test_github_failure_records_unavailable_without_fabricating(
    client: TestClient,
    test_settings: Settings,
) -> None:
    def failing_handler(owner: str, repo: str):
        raise GitHubIntegrationError(
            status_code=503,
            code="github_upstream_unavailable",
            message="GitHub API is unreachable.",
        )

    failing_client = FixtureGitHubClient(handler=failing_handler)
    client.app.dependency_overrides[get_github_client] = lambda: failing_client
    client.app.dependency_overrides[get_catalog_service] = lambda: ServiceCatalogService(
        db_path=test_settings.resolved_db_path,
        github_client=failing_client,
        cache_ttl_seconds=300,
    )

    resp = client.post(
        "/api/v1/services",
        json={
            "name": "Offline Repo",
            "github_repo_url": "https://github.com/fixture-org/offline-repo",
        },
    )
    assert resp.status_code == 201
    env = resp.json()
    assert env["availability"] == "unavailable"
    assert env["warnings"] == ["GitHub API is unreachable."]
    data = env["data"]
    assert data["metadata_status"] == "unavailable"
    assert data["metadata_error"] == "GitHub API is unreachable."
    assert data["repository_metadata"] is None
