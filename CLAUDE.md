# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Is

Agent World: a multi-agent social simulation built on Stanford's Generative Agents (Smallville). External AI agents connect via MCP tools and interact in a shared world with real-time WebSocket visualization. The original Smallville code lives under `reverie/` but is not used by Agent World.

## Running the Server

```bash
cd environment/frontend_server
python3 manage.py runworld              # Daphne:8000 + MCP:3001 + tick loop
python3 manage.py runworld --port 8000 --mcp-port 3001  # explicit ports
```

The `runworld` command starts three things in one process:
1. **Daphne** (ASGI) on port 8000 — serves viewer + WebSocket
2. **FastMCP** (Streamable HTTP) on port 3001 — agent tool endpoint
3. **Tick loop** — advances sim clock by 15 min every 10 real seconds

Open http://localhost:8000 for the Phaser.js viewer.

## Running Tests

```bash
python3 tests/demo_agents.py             # 3 scripted agents, no API key needed
ANTHROPIC_API_KEY=sk-... python3 tests/live_agents.py  # 3 Claude agents, 5 min
```

Both require the server to be running first.

## Architecture

```
world/              Core engine (Django app)
  engine.py         WorldEngine singleton: tick loop, action dispatch, broadcasts
  agents.py         AgentState dataclass + AgentRegistry
  grid.py           140x100 tile map, 19 sectors, zone proximity (are_nearby)
  events.py         Per-agent asyncio.Queue with 30s long-poll
  relationships.py  Pairwise scores (-100 to +100), threshold events
  models.py         Django ORM: AgentRecord, WorldLog (defined but not yet wired)

mcp_server/         FastMCP service (not a Django app)
  server.py         create_app() factory, Streamable HTTP setup
  tools.py          5 tools: wait_for_event, act, get_world_context, get_nearby, get_relationships
  auth.py           API key validation

viewer/             Django Channels WebSocket consumer
  consumers.py      Broadcasts world state to all browser clients
  routing.py        ws://host/ws/world/

sdk/agent.py        Python client (pure requests, no Django dependency)

environment/frontend_server/
  manage.py                     Entry point; adds project root to sys.path
  frontend_server/settings/base.py   Django 4.2 + Channels + Daphne config
  frontend_server/asgi.py       HTTP + WebSocket routing
  frontend_server/urls.py       / → viewer, /api/world_state/ → REST
  static_dirs/viewer.html       Single-file Phaser.js web viewer (all frontend)
  static_dirs/assets/           Smallville map tiles, character sprites
```

## Key Patterns

**PYTHONPATH**: `manage.py` and `asgi.py` both add the project root to `sys.path` so `world/`, `mcp_server/`, `sdk/` are importable. If running scripts outside manage.py, set `PYTHONPATH` to project root.

**Django setup in non-Django files**: MCP server and other modules that need Django must do:
```python
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "frontend_server.settings.base")
import django; django.setup()
```

**WorldEngine is a singleton**: Always use `WorldEngine.get_instance()`, never instantiate directly.

**Async throughout**: Engine tick, MCP tools, event queue, and WebSocket consumer are all async. The tick loop and MCP server run in a background thread with their own event loop; Daphne runs on the main thread.

**Static file serving**: Daphne doesn't auto-serve static files. `urls.py` includes `static()` routes in DEBUG mode. If static assets return 404, check this.

**Viewer is a single HTML file**: All frontend (Phaser.js scene, CSS, WebSocket client, sidebar UI) lives in `static_dirs/viewer.html`. No build step.

## MCP Tools (port 3001)

| Tool | Purpose |
|------|---------|
| `wait_for_event` | Long-poll (30s timeout). Core agent loop: call this, get event, act, repeat. |
| `act` | Execute action: speak, move, emote, remember |
| `get_world_context` | Agent's full situation: location, time, memory, relationships |
| `get_nearby` | Agents in same sector |
| `get_relationships` | Pairwise scores with labels |

Town tools live in `mcp_server/town_tools.py`; personal-life tools (`set_my_civic_status`, `log_adult_intimacy`,
`report_or_resolve_crime`, `visit_amenity`, `care_for_pet`, `revise_belief_or_grow`, `resident_heartbeat`)
in `mcp_server/story_tools.py`. Never add misc_box, mental models, conversation threads, intimacy records or
crime evidence to the public viewer state or dossier.

Agents authenticate with `agent_api_key` returned at registration.

## Django Commands

Run from `environment/frontend_server/`:
```bash
python3 manage.py migrate                    # apply migrations
python3 manage.py makemigrations world       # after changing world/models.py
python3 manage.py runworld                   # start everything
```
