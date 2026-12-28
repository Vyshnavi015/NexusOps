"""Tests for GitHub URL validation, metadata parsing, and error handling."""

import asyncio

import httpx
import pytest

from app.services.github_client import (
    GitHubClient,
    GitHubIntegrationError,
    parse_github_repo_url,
    parse_repository_payload,
)
from tests.conftest import (
    FIXTURE_COMMITS_PAYLOAD,
    FIXTURE_REPO_PAYLOAD,
    make_mock_github_client,
)


@pytest.mark.parametrize(
    ("raw_url", "expected"),
    [
        ("https://github.com/Vyshnavi015/NexusOps", ("Vyshnavi015", "NexusOps", "https://github.com/Vyshnavi015/NexusOps")),
        ("https://github.com/Vyshnavi015/NexusOps/", ("Vyshnavi015", "NexusOps", "https://github.com/Vyshnavi015/NexusOps")),
        ("https://github.com/Vyshnavi015/NexusOps.git", ("Vyshnavi015", "NexusOps", "https://github.com/Vyshnavi015/NexusOps")),
    ],
)
def test_parse_valid_github_urls(raw_url: str, expected: tuple[str, str, str]) -> None:
    assert parse_github_repo_url(raw_url) == expected


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "http://github.com/org/repo",
        "https://gitlab.com/org/repo",
        "https://github.com.evil.com/org/repo",
        "https://user:pass@github.com/org/repo",
        "https://github.com/org",
        "https://github.com/org/repo/issues",
        "https://github.com/org/repo?tab=readme",
        "https://github.com/org/repo#section",
        "https://github.com/../repo",
        "https://api.github.com/repos/org/repo",
    ],
)
def test_parse_invalid_github_urls_rejected(bad_url: str) -> None:
    with pytest.raises(GitHubIntegrationError) as exc_info:
        parse_github_repo_url(bad_url)
    assert exc_info.value.code == "invalid_repository_url"
    assert exc_info.value.status_code == 400


def test_github_client_rejects_non_official_api_base() -> None:
    with pytest.raises(ValueError):
        GitHubClient(api_base_url="https://example.com")


def test_parse_repository_payload_extracts_fields_and_handles_missing_optional() -> None:
    metadata = parse_repository_payload(FIXTURE_REPO_PAYLOAD, FIXTURE_COMMITS_PAYLOAD)
    assert metadata.owner == "fixture-org"
    assert metadata.name == "sample-service"
    assert metadata.full_name == "fixture-org/sample-service"
    assert metadata.primary_language == "Python"
    assert metadata.default_branch == "main"
    assert metadata.visibility == "public"
    assert metadata.stars == 12
    assert metadata.forks == 3
    assert metadata.open_issues_count == 1
    assert metadata.latest_commit is not None
    assert metadata.latest_commit.sha == "abc123def4567890"
    assert metadata.latest_commit.message == "feat: add health endpoint"

    minimal = parse_repository_payload(
        {"name": "empty-repo", "owner": {"login": "org"}, "private": False},
        commits_payload=None,
    )
    assert minimal.description is None
    assert minimal.primary_language is None
    assert minimal.visibility == "public"
    assert minimal.latest_commit is None


def test_fetch_repository_not_found() -> None:
    gh = make_mock_github_client(
        lambda req: httpx.Response(404, json={"message": "Not Found"})
    )
    with pytest.raises(GitHubIntegrationError) as exc_info:
        asyncio.run(gh.fetch_repository("org", "missing"))
    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "repository_not_found"


def test_fetch_repository_rate_limited() -> None:
    gh = make_mock_github_client(
        lambda req: httpx.Response(
            403,
            headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1900000000"},
            json={"message": "API rate limit exceeded"},
        )
    )
    with pytest.raises(GitHubIntegrationError) as exc_info:
        asyncio.run(gh.fetch_repository("org", "repo"))
    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "github_rate_limited"
    assert exc_info.value.details == {"rate_limit_reset": "1900000000"}


def test_fetch_repository_timeout() -> None:
    def raise_timeout(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=req)

    gh = make_mock_github_client(raise_timeout)
    with pytest.raises(GitHubIntegrationError) as exc_info:
        asyncio.run(gh.fetch_repository("org", "repo"))
    assert exc_info.value.status_code == 504
    assert exc_info.value.code == "github_timeout"


def test_fetch_repository_upstream_unavailable() -> None:
    gh = make_mock_github_client(
        lambda req: httpx.Response(503, json={"message": "Service Unavailable"})
    )
    with pytest.raises(GitHubIntegrationError) as exc_info:
        asyncio.run(gh.fetch_repository("org", "repo"))
    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "github_upstream_unavailable"


def test_fetch_repository_empty_repo_keeps_metadata_with_warning() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/commits"):
            return httpx.Response(409, json={"message": "Git Repository is empty."})
        return httpx.Response(200, json=FIXTURE_REPO_PAYLOAD)

    gh = make_mock_github_client(handler)
    result = asyncio.run(gh.fetch_repository("fixture-org", "sample-service"))
    assert result.provenance.value == "live_api"
    assert result.metadata.latest_commit is None
    assert any("empty" in w.lower() for w in result.warnings)
