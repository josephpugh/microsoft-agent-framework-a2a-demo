# Enterprise A2A Reference Agent

A production-grade reference implementation demonstrating how to build an
**Agent2Agent (A2A) compliant agent** using the
[Microsoft Agent Framework](https://github.com/microsoft/agent-framework),
instrumented with the **[Microsoft Agent 365 SDK](https://learn.microsoft.com/en-us/microsoft-agent-365/developer/agent-365-sdk)**
for enterprise observability.

The agent exposes a simple weather capability — deliberately lightweight so the
infrastructure patterns are front and centre.

---

## Why this matters

The A2A protocol is rapidly becoming the standard handshake between autonomous
agents in enterprise environments. This repository shows what a **minimal but
production-worthy A2A agent** looks like end-to-end:

| Concern | How it's addressed |
|---|---|
| **Interoperability** | Full A2A JSON-RPC protocol compliance — any A2A-compatible orchestrator can discover and invoke this agent without custom integration code |
| **Observability** | Every LLM call, tool invocation, and agent turn is automatically traced via OpenTelemetry through the Agent 365 instrumentation layer, giving you full inference-level visibility from day one |
| **Discoverability** | The agent publishes a structured `AgentCard` at a well-known endpoint, advertising its identity, capabilities, and interface — a requirement for operating in multi-agent systems |
| **Provider flexibility** | The Microsoft Agent Framework's client abstraction means swapping from OpenAI to Azure OpenAI, or any other supported provider, is a one-line change in `agent.py` |
| **Extensibility** | Tools are plain Python functions. Adding capabilities — database lookups, document retrieval, API calls — follows the same pattern as `get_weather` |

This is the foundation you fork and build on. The scaffolding that enterprise
teams spend weeks arguing about — protocol compliance, telemetry, agent identity,
multi-provider support — is already in place.

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│                  server.py                       │
│                                                  │
│  Agent 365 OpenTelemetry instrumentation         │
│  ┌──────────────────────────────────────────┐   │
│  │  A2A Server  (Starlette / a2a-sdk)        │   │
│  │  POST /           JSON-RPC messages       │   │
│  │  GET  /.well-known/agent-card.json        │   │
│  └──────────────┬───────────────────────────┘   │
│                 │ A2AExecutor                     │
│  ┌──────────────▼───────────────────────────┐   │
│  │  agent.py  (Microsoft Agent Framework)    │   │
│  │  Agent + OpenAIChatClient                 │   │
│  └──────────────┬───────────────────────────┘   │
│                 │ tool call                       │
│  ┌──────────────▼───────────────────────────┐   │
│  │  weather.py  — get_weather tool           │   │
│  │  Open-Meteo API (no key required)         │   │
│  └──────────────────────────────────────────┘   │
└─────────────────────────────────────────────────┘
```

---

## Files

| File | Purpose |
|---|---|
| `weather.py` | The `get_weather` tool — geocoding and current conditions via the free Open-Meteo API |
| `agent.py` | Builds the `Agent`, attaches the tool, and configures the LLM client |
| `server.py` | Wraps the agent in an `A2AExecutor`, initialises Agent 365 telemetry, and serves the A2A endpoints |
| `requirements.txt` | Dependencies |

---

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install --pre -r requirements.txt

cp .env.example .env
# Edit .env and set OPENAI_API_KEY and OPENAI_MODEL (e.g. gpt-4o)
```

> **Provider swap:** replace `OpenAIChatClient` in `agent.py` with
> `AzureOpenAIChatClient` (from `agent-framework-azure-ai`) or any other
> supported connector — no other changes required.

---

## Run

```bash
python server.py
```

The A2A server starts on `http://localhost:9999` with two endpoints:

| Endpoint | Description |
|---|---|
| `GET /.well-known/agent-card.json` | Agent discovery — capabilities, skills, interface URL |
| `POST /` | A2A JSON-RPC message endpoint |

---

## Try it

**Fetch the AgentCard:**

```bash
curl http://localhost:9999/.well-known/agent-card.json
```

**Send a message:**

```bash
curl -X POST http://localhost:9999/ \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "message/send",
    "params": {
      "message": {
        "kind": "message",
        "role": "user",
        "messageId": "msg-1",
        "parts": [{ "kind": "text", "text": "What is the weather in London?" }]
      }
    }
  }'
```

**Call it from another Agent Framework agent:**

```python
from agent_framework.a2a import A2AAgent

async with A2AAgent(name="weather", url="http://localhost:9999/") as agent:
    response = await agent.run("Is it raining in Tokyo?")
    print(response.messages[-1].text)
```

---

## Observability

Agent 365 OpenTelemetry instrumentation is initialised automatically at server
startup. Every agent turn produces structured spans covering:

- LLM inference (model, token counts, latency)
- Tool invocations (inputs, outputs, duration)
- End-to-end agent turn timing

To export traces to a collector, configure a standard OTLP exporter in
`server.py` before starting the server. The instrumentation layer is
provider-agnostic and compatible with Azure Monitor, Jaeger, Grafana Tempo,
and any OTLP-compatible backend.

---

## Extending this agent

Adding a new capability follows three steps:

1. **Write a tool** — a plain Python function with type-annotated parameters
   and a docstring. The framework handles JSON schema generation and tool
   dispatch automatically.
2. **Register it** — add the function to the `tools=[...]` list in `agent.py`.
3. **Update the AgentCard** — add a corresponding `AgentSkill` in `server.py`
   so the capability is advertised to orchestrators.

That's it. No framework ceremony, no boilerplate adapters.
