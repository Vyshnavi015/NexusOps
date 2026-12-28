"""Official GitHub REST API client for public repository metadata."""

import re
from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

from app.core.errors import AppError
from app.core.provenance import Provenance, utc_now_iso
from app.models.service import GitHubRepoMetadata, LatestCommitMetadata

_VALID_SEGMENT = re.compile(r"^[A-Za-z0-9_.-]+$")
_ALLOWED_API_HOSTS = {"api.github.com"}


class GitHubIntegrationError(AppError):
    """Structured error raised for GitHub URL validation or API failures."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Optional[Any] = None,
    ) -> None:
        super().__init__(status_code=status_code, code=code, message=message, details=details)


@dataclass
class GitHubFetchResult:
    """Real repository metadata together with provenance details."""

    metadata: GitHubRepoMetadata
    source_reference: str
    collected_at: str = field(default_factory=utc_now_iso)
    source: str = "github_rest_api"
    provenance: Provenance = Provenance.LIVE_API
    warnings: list[str] = field(default_factory=list)


def parse_github_repo_url(raw_url: str) -> tuple[str, str, str]:
    """Validate and parse a public GitHub repository URL.

    Returns ``(owner, repo, canonical_url)``. Strictly rejects non-GitHub
    hosts, non-HTTPS schemes, query parameters, fragments, credentials, and
    non-repository sub-paths.
    """
    if not raw_url or not isinstance(raw_url, str):
        raise GitHubIntegrationError(
            status_code=400,
            code="invalid_repository_url",
            message="GitHub repository URL is required.",
        )

    cleaned = raw_url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        raise GitHubIntegrationError(
            status_code=400,
            code="invalid_repository_url",
            message="GitHub repository URL must use https://.",
        )
    if parsed.netloc.lower() != "github.com":
        raise GitHubIntegrationError(
            status_code=400,
            code="invalid_repository_url",
            message="Only https://github.com/{owner}/{repo} URLs are allowed.",
        )
    if parsed.query or parsed.fragment or parsed.params:
        raise GitHubIntegrationError(
            status_code=400,
            code="invalid_repository_url",
            message="GitHub repository URL must not include query strings or fragments.",
        )

    parts = [segment for segment in parsed.path.split("/") if segment]
    if len(parts) != 2:
        raise GitHubIntegrationError(
            status_code=400,
            code="invalid_repository_url",
            message="GitHub repository URL must match https://github.com/{owner}/{repo}.",
        )

    owner, repo = parts[0], parts[1]
    if repo.endswith(".git"):
        repo = repo[:-4]

    if (
        not owner
        or not repo
        or owner in {".", ".."}
        or repo in {".", ".."}
        or not _VALID_SEGMENT.match(owner)
        or not _VALID_SEGMENT.match(repo)
    ):
        raise GitHubIntegrationError(
            status_code=400,
            code="invalid_repository_url",
            message="GitHub repository owner or name contains invalid characters.",
        )

    canonical_url = f"https://github.com/{owner}/{repo}"
    return owner, repo, canonical_url


def _parse_latest_commit(commits_payload: Any) -> Optional[LatestCommitMetadata]:
    if not isinstance(commits_payload, list) or not commits_payload:
        return None
    item = commits_payload[0]
    if not isinstance(item, dict) or not item.get("sha"):
        return None
    commit_obj = item.get("commit") if isinstance(item.get("commit"), dict) else {}
    author_obj = commit_obj.get("author") if isinstance(commit_obj.get("author"), dict) else {}
    raw_message = commit_obj.get("message")
    message = raw_message.splitlines()[0] if isinstance(raw_message, str) and raw_message else None
    return LatestCommitMetadata(
        sha=str(item["sha"]),
        message=message,
        author_name=author_obj.get("name"),
        author_date=author_obj.get("date"),
        html_url=item.get("html_url"),
    )


def parse_repository_payload(
    repo_payload: dict[str, Any],
    commits_payload: Any = None,
) -> GitHubRepoMetadata:
    """Map an official GitHub REST API repository payload into our schema."""
    if not isinstance(repo_payload, dict):
        raise GitHubIntegrationError(
            status_code=502,
            code="github_upstream_unavailable",
            message="GitHub API returned an unexpected response format.",
        )

    owner_obj = repo_payload.get("owner") if isinstance(repo_payload.get("owner"), dict) else {}
    owner = owner_obj.get("login")
    name = repo_payload.get("name")
    if not owner or not name:
        raise GitHubIntegrationError(
            status_code=502,
            code="github_upstream_unavailable",
            message="GitHub API response is missing required owner or repository name.",
        )

    visibility = repo_payload.get("visibility")
    if visibility is None and isinstance(repo_payload.get("private"), bool):
        visibility = "private" if repo_payload["private"] else "public"

    return GitHubRepoMetadata(
        name=str(name),
        owner=str(owner),
        full_name=str(repo_payload.get("full_name") or f"{owner}/{name}"),
        description=repo_payload.get("description"),
        primary_language=repo_payload.get("language"),
        default_branch=repo_payload.get("default_branch"),
        visibility=str(visibility) if visibility is not None else None,
        stars=repo_payload.get("stargazers_count"),
        forks=repo_payload.get("forks_count"),
        open_issues_count=repo_payload.get("open_issues_count"),
        created_at=repo_payload.get("created_at"),
        updated_at=repo_payload.get("updated_at"),
        latest_commit=_parse_latest_commit(commits_payload),
    )


def _check_response_errors(response: httpx.Response, owner: str, repo: str) -> None:
    if response.status_code == 200:
        return
    if response.status_code == 404:
        raise GitHubIntegrationError(
            status_code=404,
            code="repository_not_found",
            message=f"GitHub repository '{owner}/{repo}' was not found or is not accessible.",
        )
    if response.status_code == 429 or (
        response.status_code == 403 and response.headers.get("x-ratelimit-remaining") == "0"
    ):
        reset_at = response.headers.get("x-ratelimit-reset")
        raise GitHubIntegrationError(
            status_code=429,
            code="github_rate_limited",
            message="GitHub API rate limit exceeded.",
            details={"rate_limit_reset": reset_at} if reset_at else None,
        )
    if response.status_code == 403:
        raise GitHubIntegrationError(
            status_code=403,
            code="github_access_denied",
            message=f"GitHub API denied access to '{owner}/{repo}'.",
        )
    if response.status_code >= 500:
        raise GitHubIntegrationError(
            status_code=503,
            code="github_upstream_unavailable",
            message=f"GitHub API is currently unavailable (HTTP {response.status_code}).",
        )
    raise GitHubIntegrationError(
        status_code=502,
        code="github_upstream_error",
        message=f"GitHub API returned unexpected status HTTP {response.status_code}.",
    )


class GitHubClient:
    """Async client scoped strictly to the official GitHub REST API."""

    def __init__(
        self,
        api_base_url: str = "https://api.github.com",
        timeout_seconds: float = 10.0,
        token: Optional[str] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        normalized = api_base_url.rstrip("/")
        parsed = urlparse(normalized)
        if parsed.scheme.lower() != "https" or parsed.netloc.lower() not in _ALLOWED_API_HOSTS:
            raise ValueError("GITHUB_API_BASE_URL must point to https://api.github.com.")
        self.api_base_url = normalized
        self.timeout_seconds = timeout_seconds
        self.token = token.strip() if token and token.strip() else None
        self.transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "NexusOps/0.1.0",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    async def fetch_repository(self, owner: str, repo: str) -> GitHubFetchResult:
        """Fetch live repository metadata and optional latest commit info."""
        if not _VALID_SEGMENT.match(owner) or not _VALID_SEGMENT.match(repo):
            raise GitHubIntegrationError(
                status_code=400,
                code="invalid_repository_url",
                message="Invalid repository owner or name.",
            )

        repo_url = f"{self.api_base_url}/repos/{owner}/{repo}"
        commits_url = f"{self.api_base_url}/repos/{owner}/{repo}/commits"
        warnings: list[str] = []

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                headers=self._headers(),
                transport=self.transport,
            ) as client:
                repo_resp = await client.get(repo_url)
                _check_response_errors(repo_resp, owner, repo)
                try:
                    repo_payload = repo_resp.json()
                except ValueError as exc:
                    raise GitHubIntegrationError(
                        status_code=502,
                        code="github_upstream_unavailable",
                        message="GitHub API returned invalid JSON for repository metadata.",
                    ) from exc

                commits_payload: Any = None
                default_branch = (
                    repo_payload.get("default_branch")
                    if isinstance(repo_payload, dict)
                    else None
                )
                if default_branch:
                    try:
                        commits_resp = await client.get(
                            commits_url,
                            params={"sha": default_branch, "per_page": 1},
                        )
                        if commits_resp.status_code == 200:
                            commits_payload = commits_resp.json()
                        elif commits_resp.status_code == 409:
                            warnings.append(
                                "Latest commit unavailable: repository is empty."
                            )
                        elif commits_resp.status_code == 429 or (
                            commits_resp.status_code == 403
                            and commits_resp.headers.get("x-ratelimit-remaining") == "0"
                        ):
                            warnings.append(
                                "Latest commit unavailable: GitHub API rate limit exceeded."
                            )
                        else:
                            warnings.append(
                                f"Latest commit unavailable (HTTP {commits_resp.status_code})."
                            )
                    except (httpx.TimeoutException, httpx.RequestError, ValueError):
                        warnings.append(
                            "Latest commit unavailable due to upstream error or timeout."
                        )
                else:
                    warnings.append("Latest commit unavailable: repository has no default branch.")
        except httpx.TimeoutException as exc:
            raise GitHubIntegrationError(
                status_code=504,
                code="github_timeout",
                message=f"Timed out contacting GitHub API after {self.timeout_seconds}s.",
            ) from exc
        except httpx.RequestError as exc:
            raise GitHubIntegrationError(
                status_code=503,
                code="github_upstream_unavailable",
                message="Unable to reach the GitHub REST API.",
                details={"reason": type(exc).__name__},
            ) from exc

        metadata = parse_repository_payload(repo_payload, commits_payload)
        return GitHubFetchResult(
            metadata=metadata,
            source_reference=repo_url,
            collected_at=utc_now_iso(),
            source="github_rest_api",
            provenance=Provenance.LIVE_API,
            warnings=warnings,
        )
