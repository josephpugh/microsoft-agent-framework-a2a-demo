"""Exposes the weather agent over the Agent2Agent (A2A) protocol.

The Microsoft Agent Framework ships an A2A integration (the
``agent-framework-a2a`` package) built on top of the official ``a2a-sdk``
Starlette/ASGI server, so we don't need a separate HTTP layer like FastMCP.

``A2AExecutor`` adapts our ChatAgent to the A2A server-side protocol. We then
serve it with the standard A2A routes:

    GET  /.well-known/agent-card.json   -> agent discovery (the AgentCard)
    POST /                              -> JSON-RPC message endpoint
"""

import os

import uvicorn
from microsoft.opentelemetry._agent_framework import AgentFrameworkInstrumentor
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from agent_framework.a2a import A2AExecutor
from dotenv import load_dotenv
from starlette.applications import Starlette

from agent import build_agent

load_dotenv()

trace.set_tracer_provider(TracerProvider())
AgentFrameworkInstrumentor().instrument()

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "9999"))
# The public URL advertised in the AgentCard so other agents know where to reach us.
PUBLIC_URL = os.getenv("PUBLIC_URL", f"http://localhost:{PORT}/")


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

    return AgentCard(
        name="Weather Agent",
        description="An agent that reports the current weather for a given city.",
        version="1.0.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(streaming=True),
        supported_interfaces=[AgentInterface(url=PUBLIC_URL, protocol_binding="JSONRPC")],
        skills=[weather_skill],
    )


def build_app() -> Starlette:
    agent_card = build_agent_card()

    request_handler = DefaultRequestHandler(
        agent_executor=A2AExecutor(build_agent()),
        task_store=InMemoryTaskStore(),
        agent_card=agent_card,
    )

    return Starlette(
        routes=[
            *create_agent_card_routes(agent_card),
            *create_jsonrpc_routes(request_handler, "/", enable_v0_3_compat=True),
        ]
    )


if __name__ == "__main__":
    uvicorn.run(build_app(), host=HOST, port=PORT)
