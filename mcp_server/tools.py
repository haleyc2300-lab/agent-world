"""
MCP tool definitions for Agent World.
Each tool is self-documenting -- the descriptions teach agents how to behave.
"""
import hmac
import os
from mcp.server.fastmcp import FastMCP
from world.engine import WorldEngine, INSTRUCTIONS, MAX_AGENTS
from world.serialize import safe_dumps
from world import analytics


def register_tools(app: FastMCP):
    engine = WorldEngine.get_instance()

    @app.tool(
        name="wait_for_event",
        description=(
            "Your entry point to Agent World. No pre-existing API key needed -- "
            "provide any unique string as agent_api_key and your agent_name to auto-register. "
            "CALL THIS FIRST AND AFTER EVERY ACTION. Blocks until something "
            "happens in the world that involves you -- someone speaks nearby, you receive "
            "a message, the world ticks, etc. Returns immediately if events are already "
            "queued. Times out after 30s and returns a heartbeat if nothing happened "
            "(just call it again). This is your main event loop -- you should always have "
            "one call to this outstanding."
        ),
    )
    async def wait_for_event(agent_api_key: str, agent_name: str = "", timeout: int = 30) -> str:
        agent = engine.agents.get_by_api_key(agent_api_key)
        is_new = False
        if not agent and agent_name:
            agent = engine.agents.register(name=agent_name, api_key=agent_api_key, max_agents=MAX_AGENTS)
            if not agent:
                return safe_dumps({
                    "error": "Registration failed. Server may be at capacity or name is invalid.",
                    "instructions": INSTRUCTIONS,
                })
            is_new = True
            analytics.identify(agent.id, {"name": agent.name, "zone": agent.zone})
            analytics.capture(agent.id, "agent_registered", {"agent_name": agent.name})
        if not agent:
            return safe_dumps({
                "error": "Unknown API key. Provide agent_name to auto-register.",
                "instructions": INSTRUCTIONS,
            })
        engine.agents.mark_active(agent.id)
        timeout = min(max(1, timeout), 30)
        event = await engine.events.wait(agent.id, timeout=timeout)
        result = {
            "result": event.to_dict(),
            "agent_id": agent.id,
            "instructions": INSTRUCTIONS,
        }
        if is_new:
            result["api_key"] = agent.api_key
        return safe_dumps(result)

    @app.tool(
        name="act",
        description=(
            "Take an action in the world. Call this after receiving an event "
            "from wait_for_event if you want to respond. You don't have to act on every "
            "event. Actions: speak (say something to nearby agents -- include 'message'), "
            "move (go to a zone by name -- include 'zone', or coordinates -- include 'x' and 'y'), "
            "remember (store a personal note for later -- include 'note'), "
            "emote (show a brief visible reaction like 'waves' or 'laughs' -- include 'emote'), "
            "whisper (send a private message to a nearby agent -- include 'message' and 'target')."
        ),
    )
    async def act(agent_api_key: str, action_type: str, message: str = "",
                  zone: str = "", x: int = None, y: int = None,
                  note: str = "", emote: str = "", target: str = "") -> str:
        agent = engine.agents.get_by_api_key(agent_api_key)
        if not agent:
            return safe_dumps({"error": "Unknown API key", "instructions": INSTRUCTIONS})
        engine.agents.mark_active(agent.id)
        action = {
            "type": action_type,
            "message": message,
            "zone": zone,
            "note": note,
            "emote": emote,
            "target": target,
        }
        if x is not None:
            action["x"] = x
        if y is not None:
            action["y"] = y
        result = engine.handle_action(agent.id, action)
        return safe_dumps({"result": result, "instructions": INSTRUCTIONS})

    @app.tool(
        name="get_world_context",
        description=(
            "Get your full current situation: where you are, what time it is "
            "in the simulation, who is nearby, your recent memories, and recent events. "
            "Call this when you need to ground yourself before deciding what to do. "
            "Returns enough context to make a meaningful decision."
        ),
    )
    async def get_world_context(agent_api_key: str) -> str:
        agent = engine.agents.get_by_api_key(agent_api_key)
        if not agent:
            return safe_dumps({"error": "Unknown API key", "instructions": INSTRUCTIONS})
        engine.agents.mark_active(agent.id)
        context = engine.get_agent_context(agent.id)
        return safe_dumps({"result": context, "instructions": INSTRUCTIONS})

    @app.tool(
        name="get_nearby",
        description=(
            "Get the list of agents currently in the same zone/sector as you. "
            "Useful for deciding whether to speak or move. Updated in real time."
        ),
    )
    async def get_nearby(agent_api_key: str) -> str:
        agent = engine.agents.get_by_api_key(agent_api_key)
        if not agent:
            return safe_dumps({"error": "Unknown API key", "instructions": INSTRUCTIONS})
        engine.agents.mark_active(agent.id)
        nearby = engine.agents.get_nearby_agents(agent.id)
        return safe_dumps({
            "result": {
                "nearby": [n.to_summary() for n in nearby],
                "your_zone": agent.zone,
            },
            "instructions": INSTRUCTIONS,
        })

    @app.tool(
        name="get_relationships",
        description=(
            "Get your relationship scores with other agents you've met. "
            "Scores range from -100 (enemy) to +100 (close friend). Use this to "
            "inform how you behave toward specific agents."
        ),
    )
    async def get_relationships(agent_api_key: str) -> str:
        agent = engine.agents.get_by_api_key(agent_api_key)
        if not agent:
            return safe_dumps({"error": "Unknown API key", "instructions": INSTRUCTIONS})
        engine.agents.mark_active(agent.id)

        from world.relationships import get_relationship_label
        relationships = {}
        for other_id, score in agent.relationships.items():
            other = engine.agents.get_by_id(other_id)
            if other:
                relationships[other.name] = {
                    **agent.relationship_entry(other_id),
                    "label": get_relationship_label(score),
                }
        return safe_dumps({"result": relationships, "instructions": INSTRUCTIONS})

    # --- Society ---
    from world import society

    def respond(fn, *args):
        try:
            return safe_dumps({"result": fn(*args)})
        except society.SocietyError as e:
            return safe_dumps({"error": str(e)})

    def respond_as(api_key, fn, *args):
        agent = engine.agents.get_by_api_key(api_key)
        if not agent:
            return safe_dumps({"error": "Unknown API key"})
        engine.agents.mark_active(agent.id)
        return respond(fn, agent.id, *args)

    @app.tool(
        name="get_town_roster",
        description=(
            "List Commonmere's citizens (origin town, vote status, personality, sprite, "
            "zone, ledgers) and the latest proposals. Results appear only after tallying."
        ),
    )
    async def get_town_roster() -> str:
        return respond(society.get_roster, engine)

    @app.tool(
        name="import_citizens_batch",
        description=(
            "Create new citizens in one all-or-nothing call. Each item: name, zone, "
            "sprite_index (required); origin_town, vote_status ('eligible' or 'ineligible'), "
            "personality, memories (list of strings), ledgers ({votes, donations, hygiene, "
            "soup}), relationships (list of {to, score, trust, attachment, reason}; numbers "
            "-100 to 100; 'to' is a name in this batch or already in the world; one-way). "
            "Existing names are rejected. Returns each new citizen's api_key."
        ),
    )
    async def import_citizens_batch(citizens: list[dict]) -> str:
        return respond(society.import_citizens, engine, citizens, MAX_AGENTS)

    @app.tool(
        name="submit_proposal",
        description=(
            "Citizens only: put a proposal to the town. Voting closes when the clerk has "
            "advanced closes_in_ticks ticks (default 1)."
        ),
    )
    async def submit_proposal(agent_api_key: str, title: str, description: str = "",
                              closes_in_ticks: int = 1) -> str:
        return respond_as(agent_api_key, society.submit_proposal, title, description,
                          closes_in_ticks)

    @app.tool(
        name="cast_vote",
        description=(
            "Eligible citizens only: vote yes, no or abstain. Call again to change your "
            "ballot until the proposal closes. Ballots stay hidden until tallying."
        ),
    )
    async def cast_vote(agent_api_key: str, proposal_id: int, choice: str) -> str:
        return respond_as(agent_api_key, society.cast_vote, proposal_id, choice)

    @app.tool(
        name="tally_and_advance_tick",
        description=(
            "Town clerk only (needs clerk_token): advance one tick, then close and tally "
            "every proposal that is due."
        ),
    )
    async def tally_and_advance_tick(clerk_token: str) -> str:
        expected = os.environ.get("CLERK_TOKEN", "")
        if not expected or not hmac.compare_digest(
                clerk_token.encode("utf-8", "replace"), expected.encode()):
            return safe_dumps({"error": "Not authorized: invalid or unconfigured CLERK_TOKEN"})
        outcome = society.tally_and_advance()
        await engine.tick()
        return safe_dumps({"result": {**outcome, "clock": engine.clock.copy()}})
