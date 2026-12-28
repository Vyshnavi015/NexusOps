"""Shared MCP stdio session helpers and A2A SDK server/client builders."""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Optional

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    add_a2a_routes_to_fastapi,
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCard, Message, Part, Role, SendMessageRequest, Task, TaskState
from fastapi import FastAPI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

REPO_ROOT = Path(__file__).resolve().parents[1]
MCP_DIR = REPO_ROOT / "mcp_servers"
DEFAULT_A2A_TIMEOUT = 30.0


def _server_env(extra: Optional[dict[str, str]] = None) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    if extra:
        env.update(extra)
    return env


def _extract_mcp_result(result: Any) -> dict[str, Any]:
    """Parse structured JSON returned by FastMCP tool calls."""
    if getattr(result, "isError", False):
        texts = [getattr(c, "text", str(c)) for c in (result.content or [])]
        return {
            "error": {
                "code": "mcp_tool_error",
                "message": "; ".join(texts) or "MCP tool returned an error.",
            }
        }

    # Prefer structured_content if present (mcp 2.x), otherwise parse text content
    structured = getattr(result, "structured_content", None) or getattr(
        result, "structuredContent", None
    )
    if isinstance(structured, dict):
        return structured

    content = getattr(result, "content", None) or []
    for item in content:
        text = getattr(item, "text", None)
        if isinstance(text, str):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return parsed
                return {"data": parsed}
            except ValueError:
                return {"data": text}
    return {"data": None}


async def list_mcp_tools(
    server_script: Path,
    extra_env: Optional[dict[str, str]] = None,
) -> list[str]:
    """Open a real stdio MCP ClientSession and return discovered tool names."""
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(server_script)],
        env=_server_env(extra_env),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            response = await session.list_tools()
            return [tool.name for tool in response.tools]


async def call_mcp_tool(
    server_script: Path,
    tool_name: str,
    arguments: Optional[dict[str, Any]] = None,
    extra_env: Optional[dict[str, str]] = None,
) -> dict[str, Any]:
    """Open a real stdio MCP ClientSession, initialize, and invoke one tool."""
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(server_script)],
        env=_server_env(extra_env),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments or {})
            return _extract_mcp_result(result)


def build_a2a_app(agent_card: AgentCard, executor: AgentExecutor) -> FastAPI:
    """Create a FastAPI app exposing official A2A Agent Card and JSON-RPC routes."""
    app = FastAPI(title=agent_card.name, version=agent_card.version)
    handler = DefaultRequestHandler(
        agent_card=agent_card,
        agent_executor=executor,
        task_store=InMemoryTaskStore(),
    )
    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=create_agent_card_routes(agent_card),
        jsonrpc_routes=create_jsonrpc_routes(request_handler=handler, rpc_url="/"),
    )
    return app


def extract_user_text(message: Optional[Message]) -> str:
    if message is None:
        return ""
    texts: list[str] = []
    for part in message.parts:
        if part.text:
            texts.append(part.text)
    return " ".join(texts).strip()


def make_agent_text_message(text: str) -> Message:
    return Message(
        message_id=str(uuid.uuid4()),
        role=Role.ROLE_AGENT,
        parts=[Part(text=text)],
    )


async def send_a2a_task(
    agent_url: str,
    text: str,
    timeout_seconds: float = DEFAULT_A2A_TIMEOUT,
) -> dict[str, Any]:
    """Discover an A2A Agent Card and send a real A2A task/message request."""
    base_url = agent_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as httpx_client:
            resolver = A2ACardResolver(httpx_client=httpx_client, base_url=base_url)
            agent_card = await resolver.get_agent_card()
            factory = ClientFactory(
                ClientConfig(
                    streaming=False,
                    httpx_client=httpx_client,
                )
            )
            client = factory.create(agent_card)
            msg = Message(
                message_id=str(uuid.uuid4()),
                role=Role.ROLE_USER,
                parts=[Part(text=text)],
            )
            request = SendMessageRequest(message=msg)
            last_task: Optional[Task] = None
            last_message: Optional[Message] = None
            async for event in client.send_message(request):
                if event.HasField("task"):
                    last_task = event.task
                elif event.HasField("message"):
                    last_message = event.message
                elif isinstance(event, Task):
                    last_task = event
                elif isinstance(event, Message):
                    last_message = event

        if last_task is not None:
            state_name = TaskState.Name(last_task.status.state) if last_task.status else "UNKNOWN"
            artifact_payload: Optional[dict[str, Any]] = None
            for artifact in last_task.artifacts:
                for part in artifact.parts:
                    if part.text:
                        try:
                            artifact_payload = json.loads(part.text)
                        except ValueError:
                            artifact_payload = {"text": part.text}
                        break
                if artifact_payload is not None:
                    break
            return {
                "ok": state_name == "TASK_STATE_COMPLETED",
                "agent_name": agent_card.name,
                "agent_url": base_url,
                "task_id": last_task.id,
                "context_id": last_task.context_id,
                "task_state": state_name,
                "payload": artifact_payload,
            }

        if last_message is not None:
            raw_text = extract_user_text(last_message)
            try:
                payload = json.loads(raw_text)
            except ValueError:
                payload = {"text": raw_text}
            return {
                "ok": True,
                "agent_name": agent_card.name,
                "agent_url": base_url,
                "task_id": last_message.task_id or None,
                "context_id": last_message.context_id or None,
                "task_state": "MESSAGE_RESPONSE",
                "payload": payload,
            }

        return {
            "ok": False,
            "agent_url": base_url,
            "task_state": "NO_RESPONSE",
            "error": "A2A server returned no task or message event.",
            "payload": None,
        }
    except httpx.TimeoutException:
        return {
            "ok": False,
            "agent_url": base_url,
            "task_state": "TIMEOUT",
            "error": f"Timed out contacting A2A agent at {base_url} after {timeout_seconds}s.",
            "payload": None,
        }
    except Exception as exc:
        return {
            "ok": False,
            "agent_url": base_url,
            "task_state": "UNAVAILABLE",
            "error": f"Unable to reach A2A agent at {base_url} ({type(exc).__name__}: {exc}).",
            "payload": None,
        }
