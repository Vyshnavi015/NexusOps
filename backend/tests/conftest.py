"""Shared pytest fixtures for NexusOps backend tests (test_fixture provenance)."""

import sys
from pathlib import Path
from typing import Any, Callable

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.services import get_catalog_service, get_github_client
from app.core.config import Settings, get_settings
from app.core.database import init_database
from app.core.provenance import Provenance, utc_now_iso
from app.main import create_app
from app.services.github_client import GitHubClient, GitHubFetchResult, parse_repository_payload
from app.services.service_catalog import ServiceCatalogService


# Clearly labeled static test fixture — never presented as live API data.
FIXTURE_REPO_PAYLOAD: dict[str, Any] = {
    "name": "sample-service",
    "full_name": "fixture-org/sample-service",
    "owner": {"login": "fixture-org"},
    "description": "Fixture microservice repository for automated tests.",
    "language": "Python",
    "default_branch": "main",
    "visibility": "public",
    "private": False,
    "stargazers_count": 12,
    "forks_count": 3,
    "open_issues_count": 1,
    "created_at": "2026-01-10T08:00:00Z",
    "updated_at": "2026-06-15T12:30:00Z",
}

FIXTURE_COMMITS_PAYLOAD: list[dict[str, Any]] = [
    {
        "sha": "abc123def4567890",
        "html_url": "https://github.com/fixture-org/sample-service/commit/abc123def4567890",
        "commit": {
            "message": "feat: add health endpoint\n\nExtended description.",
            "author": {
                "name": "Fixture Author",
                "date": "2026-06-15T12:00:00Z",
            },
        },
    }
]


class FixtureGitHubClient(GitHubClient):
    """Fake GitHub client returning explicitly tagged test_fixture results."""

    def __init__(self, handler: Callable[[str, str], GitHubFetchResult] | None = None) -> None:
        super().__init__(api_base_url="https://api.github.com", timeout_seconds=5.0)
        self.call_count = 0
        self._handler = handler

    async def fetch_repository(self, owner: str, repo: str) -> GitHubFetchResult:
        self.call_count += 1
        if self._handler is not None:
            return self._handler(owner, repo)
        payload = {
            **FIXTURE_REPO_PAYLOAD,
            "name": repo,
            "owner": {"login": owner},
            "full_name": f"{owner}/{repo}",
        }
        metadata = parse_repository_payload(payload, FIXTURE_COMMITS_PAYLOAD)
        return GitHubFetchResult(
            metadata=metadata,
            source_reference=f"fixture://github/{owner}/{repo}",
            collected_at=utc_now_iso(),
            source="unit_fixture",
            provenance=Provenance.TEST_FIXTURE,
            warnings=[],
        )


def make_mock_github_client(handler: Callable[[httpx.Request], httpx.Response]) -> GitHubClient:
    """Create a real GitHubClient backed by httpx.MockTransport."""
    return GitHubClient(
        api_base_url="https://api.github.com",
        timeout_seconds=5.0,
        transport=httpx.MockTransport(handler),
    )


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_nexusops.db"
    return Settings(
        app_name="NexusOps Test",
        app_env="test",
        app_version="0.1.0-test",
        sqlite_db_path=str(db_file),
        github_cache_ttl_seconds=300,
    )


@pytest.fixture()
def fixture_github() -> FixtureGitHubClient:
    return FixtureGitHubClient()


@pytest.fixture()
def client(test_settings: Settings, fixture_github: FixtureGitHubClient) -> TestClient:
    init_database(test_settings.resolved_db_path)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_github_client] = lambda: fixture_github
    app.dependency_overrides[get_catalog_service] = lambda: ServiceCatalogService(
        db_path=test_settings.resolved_db_path,
        github_client=fixture_github,
        cache_ttl_seconds=test_settings.github_cache_ttl_seconds,
    )
    with TestClient(app) as test_client:
        yield test_client
