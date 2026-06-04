"""Exposes the weather agent over the Agent2Agent (A2A) protocol.

The Microsoft Agent Framework ships an A2A integration (the
``agent-framework-a2a`` package) built on top of the official ``a2a-sdk``
Starlette/ASGI server, so we don't need a separate HTTP layer like FastMCP.

``A2AExecutor`` adapts our ChatAgent to the A2A server-side protocol. We then
serve it with the standard A2A routes:

    GET  /.well-known/agent-card.json   -> agent discovery (the AgentCard)
    POST /                              -> JSON-RPC message endpoint (auth required)

Authentication
--------------
The message endpoint requires a legacy cookie token:

    Cookie: LegacyToken=<token>

The expected token value is read from the ``LEGACY_TOKEN`` environment variable.
If the variable is not set the server runs in unauthenticated development mode
and all requests are accepted.

The agent card endpoint is always public so callers can discover the required
auth scheme before they have a token.
"""

import os

import uvicorn
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import (
    APIKeySecurityScheme,
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    SecurityRequirement,
    SecurityScheme,
    StringList,
)
from agent_framework.a2a import A2AExecutor
from dotenv import load_dotenv
from microsoft.opentelemetry._agent_framework import AgentFrameworkInstrumentor
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from agent import build_agent

load_dotenv()

trace.set_tracer_provider(TracerProvider())
AgentFrameworkInstrumentor().instrument()

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "9999"))
# The public URL advertised in the AgentCard so other agents know where to reach us.
PUBLIC_URL = os.getenv("PUBLIC_URL", f"http://localhost:{PORT}/")
# Expected token value. Leave unset to disable auth (development mode).
LEGACY_TOKEN = os.getenv("LEGACY_TOKEN", "")

AGENT_CARD_PATH = "/.well-known/agent-card.json"


class LegacyCookieAuthMiddleware(BaseHTTPMiddleware):
    """Validates Cookie: LegacyToken=<token> on all non-discovery requests."""

    async def dispatch(self, request: Request, call_next):
        # Agent card is always public — callers need it to discover the auth scheme.
        if request.url.path == AGENT_CARD_PATH:
            return await call_next(request)

        # Auth disabled in development mode.
        if not LEGACY_TOKEN:
            return await call_next(request)

        cookie_header = request.headers.get("cookie", "")
        token = _extract_legacy_token(cookie_header)

        if token != LEGACY_TOKEN:
            return JSONResponse(
                status_code=401,
                content={"error": "Missing or invalid LegacyToken cookie."},
            )

        return await call_next(request)


def _extract_legacy_token(cookie_header: str) -> str:
    """Return the value of LegacyToken from a raw Cookie header string."""
    for part in cookie_header.split(";"):
        name, _, value = part.strip().partition("=")
        if name.strip() == "LegacyToken":
            return value.strip()
    return ""


def build_agent_card() -> AgentCard:
    weather_skill = AgentSkill(
        id="get_weather",
        name="Get Weather",
        description="Look up the current weather conditions for any city.",
        tags=["weather", "forecast", "utility"],
        examples=[
            "What's the weather in London?",
            "Is it raining in Tokyo right now?",
        ],
    )

    card = AgentCard(
        name="Weather Agent",
        description="An agent that reports the current weather for a given city.",
        version="1.0.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(streaming=True),
        supported_interfaces=[AgentInterface(url=PUBLIC_URL, protocol_binding="JSONRPC")],
        skills=[weather_skill],
    )

    card.security_schemes["legacyCookieToken"].CopyFrom(
        SecurityScheme(
            api_key_security_scheme=APIKeySecurityScheme(
                description=(
                    "Legacy enterprise authentication token passed as a cookie. "
                    "Caller must send Cookie: LegacyToken=<token>."
                ),
                location="header",
                name="Cookie",
            )
        )
    )
    req = SecurityRequirement()
    req.schemes["legacyCookieToken"].CopyFrom(StringList())
    card.security_requirements.append(req)

    return card


def build_app() -> Starlette:
    agent_card = build_agent_card()

    request_handler = DefaultRequestHandler(
        agent_executor=A2AExecutor(build_agent()),
        task_store=InMemoryTaskStore(),
        agent_card=agent_card,
    )

    return Starlette(
        middleware=[Middleware(LegacyCookieAuthMiddleware)],
        routes=[
            *create_agent_card_routes(agent_card),
            *create_jsonrpc_routes(request_handler, "/", enable_v0_3_compat=True),
        ],
    )


if __name__ == "__main__":
    uvicorn.run(build_app(), host=HOST, port=PORT)
