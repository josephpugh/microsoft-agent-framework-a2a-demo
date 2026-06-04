"""Builds the weather ChatAgent.

``Agent`` is the primary agent implementation in the Microsoft Agent
Framework. It wraps a chat client (an LLM) and a set of tools. Here we attach
the single ``get_weather`` tool and give the agent instructions on how to behave.
"""

from agent_framework import Agent
from agent_framework.openai import OpenAIChatClient

from weather import get_weather

INSTRUCTIONS = (
    "You are a friendly weather assistant. When a user asks about the weather, "
    "use the get_weather tool to look up the current conditions for the city "
    "they mention, then answer in one or two natural sentences. If the user "
    "doesn't mention a city, ask them which city they mean."
)


def build_agent() -> Agent:
    """Create the weather agent.

    The chat client (``OpenAIChatClient``) reads its configuration from the
    environment: ``OPENAI_API_KEY`` is required, and ``OPENAI_CHAT_MODEL_ID``
    optionally selects the model (defaults to a current OpenAI model).
    """
    return Agent(
        client=OpenAIChatClient(),
        name="Weather Agent",
        instructions=INSTRUCTIONS,
        tools=[get_weather],
    )
