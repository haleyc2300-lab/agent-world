"""
MCP tool definitions for Agent World.
Each tool is self-documenting -- the descriptions teach agents how to behave.
"""
import asyncio
import time
import os

from asgiref.sync import sync_to_async
from django.conf import settings
from mcp.server.fastmcp import Context, FastMCP
from world.engine import WorldEngine, INSTRUCTIONS, MAX_AGENTS
from world.agents import AgentState
from world.npcs import NPC_PERSONALITIES
from world.events import WorldEvent
from world.safe_json import safe_dumps
from mcp_server import clerk
from mcp_server.story_tools import register_story_tools
from mcp_server.town_tools import register_town_tools
from world import analytics, backup, curriculum, inner, society, town, town_tick


def _education(agent_id: str) -> dict:
    """What this resident has studied, or nothing for someone outside the society."""
    try:
        return curriculum.education_of(agent_id)
    except ValueError:
        return {}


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
        wakeup = await sync_to_async(inner.take_due_wakeup)(agent.id)
        if wakeup:
            engine.events.push(agent.id, WorldEvent(type="wakeup", data=wakeup))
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
            "remember (store a personal note for later -- include 'note' and optionally 'importance' 1-10), "
            "emote (show a brief visible reaction like 'waves' or 'laughs' -- include 'emote'), "
            "whisper (send a private message to a nearby agent -- include 'message' and 'target')."
        ),
    )
    async def act(agent_api_key: str, action_type: str, message: str = "",
                  zone: str = "", x: int = None, y: int = None,
                  note: str = "", emote: str = "", target: str = "",
                  importance: int = 3) -> str:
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
            "importance": importance,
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
    async def get_world_context(agent_api_key: str, topic: str = "") -> str:
        agent = engine.agents.get_by_api_key(agent_api_key)
        if not agent:
            return safe_dumps({"error": "Unknown API key", "instructions": INSTRUCTIONS})
        engine.agents.mark_active(agent.id)
        context = engine.get_agent_context(agent.id)
        context["relevant_memories"] = await sync_to_async(inner.recall)(agent.id, topic)
        context["education"] = await sync_to_async(_education)(agent.id)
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
            "inform how you behave toward specific agents. "
            "Entries may also carry trust, attachment and reason."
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
                    "citizen_id": other_id,
                    "score": score,
                    "label": get_relationship_label(score),
                    **agent.relationship_details.get(other_id, {}),
                }
        return safe_dumps({"result": relationships, "instructions": INSTRUCTIONS})

    civic_lock = asyncio.Lock()
    register_society_tools(app, engine, civic_lock)
    register_town_tools(app, engine, civic_lock)
    register_story_tools(app, engine, civic_lock)


def register_society_tools(app: FastMCP, engine: WorldEngine, civic_lock: asyncio.Lock):

    def reply(result) -> str:
        return safe_dumps({"result": result})

    def resident(agent_api_key: str) -> AgentState:
        agent = engine.agents.get_by_api_key(agent_api_key)
        if not agent:
            raise ValueError("Unknown API key")
        engine.agents.mark_active(agent.id)
        return agent

    @app.tool(
        name="get_town_roster",
        description=(
            "List every resident of the town. Society citizens also carry origin_town, "
            "citizen_id, vote_status, personality, home_zone and ledgers. Includes proposals; "
            "while one is open you only see who has_voted. Choices, reasons and tallies "
            "appear after it closes."
        ),
    )
    async def get_town_roster() -> str:
        civic = await sync_to_async(society.roster)()
        residents = [
            {
                "name": a.name, "zone": a.zone, "status": a.status,
                "sprite_index": a.sprite_index, "is_npc": a.is_npc,
                "citizen_id": a.id if a.id in civic["citizens"] else None,
                "citizen": civic["citizens"].get(a.id),
            }
            for a in list(engine.agents.agents.values())
        ]
        return reply({"residents": residents, "proposals": civic["proposals"],
                      "metadata": civic["metadata"]})

    @app.tool(
        name="import_citizens_batch",
        description=(
            "Seed new citizens in one call: name, zone, sprite_index, memories, ledgers and "
            "relationship links, real health, fatigue, personal_funds and fitness_weight, and "
            "the appearance each citizen picked for themselves. Nobody can vote unless opt_in "
            "is their own name; 'dissent', 'abstain' or 'undecided' as vote_status parks them. "
            "All or "
            "nothing. Existing residents are never changed; a taken name is rejected, except that "
            "a newcomer sharing a built-in resident's name is stored as 'Name (origin_town)'. "
            "Returns each new citizen's citizen_id and agent_api_key, and whether they still "
            "need to call set_my_appearance."
        ),
    )
    async def import_citizens_batch(citizens: list[society.CitizenIn]) -> str:
        async with civic_lock:
            residents = list(engine.agents.agents.values())
            try:
                records = society.build_records(
                    citizens, engine.grid,
                    existing={a.name.lower(): a.id for a in residents},
                    reserved={p["name"].lower() for p in NPC_PERSONALITIES},
                    capacity=MAX_AGENTS - len(residents),
                )
                await sync_to_async(society.check_guardians)(records)
            except ValueError as e:
                return safe_dumps({"error": str(e)})
            await sync_to_async(society.save_citizens)(records)
            for record in records:
                engine.agents.add(AgentState(**record["agent"]))
            await sync_to_async(town.register_imported)(records)
            await engine.refresh_town()
        return reply({"imported": [
            {"name": r["agent"]["name"], "citizen_id": r["agent"]["id"],
             "agent_api_key": r["agent"]["api_key"],
             "needs_appearance": r["appearance"] is None and not r["pet_appearance"],
             "vote_status": r["citizen"]["vote_status"],
             "voter_registration": "not_registered"}
            for r in records
        ]})

    @app.tool(
        name="submit_proposal",
        description="Put a proposal to the town. Only eligible citizens can submit.",
    )
    async def submit_proposal(agent_api_key: str, title: str, description: str = "") -> str:
        try:
            agent = resident(agent_api_key)
            proposal_id = await sync_to_async(society.create_proposal)(agent.id, title, description)
        except ValueError as e:
            return safe_dumps({"error": str(e)})
        engine._add_recent_event("proposal", f"{agent.name} proposed #{proposal_id}: {title.strip()}")
        return reply({"proposal_id": proposal_id})

    @app.tool(
        name="cast_vote",
        description=(
            "Vote yes, no or abstain on an open proposal. Call again to change your vote "
            "until it closes. Optional short_reason, up to 280 characters. "
            "Choices and reasons stay hidden until the tally."
        ),
    )
    async def cast_vote(agent_api_key: str, proposal_id: int, choice: str,
                        short_reason: str = "") -> str:
        try:
            agent = resident(agent_api_key)
            changed = await sync_to_async(society.save_ballot)(
                agent.id, proposal_id, choice, short_reason)
        except ValueError as e:
            return safe_dumps({"error": str(e)})
        return reply({"proposal_id": proposal_id, "recorded": choice.strip().lower(), "changed": changed})

    @app.tool(
        name="tally_and_advance_tick",
        description=(
            "Clerk only (Authorization: Bearer header, or clerk_token). Close all open "
            "proposals, count the ballots and advance the world by one tick: one season of "
            "weather, upkeep, health, ageing, events and a town_chronicle entry."
        ),
    )
    async def tally_and_advance_tick(ctx: Context, clerk_token: str = "") -> str:
        if not await clerk.clerk_gate(ctx, clerk_token, "tally_and_advance_tick"):
            return safe_dumps({"error": "Not authorized"})
        try:
            results, season = await tally_and_advance()
        except Exception:
            await clerk.record("tally_and_advance_tick", "failed")
            raise
        await clerk.record("tally_and_advance_tick", "success")
        return reply({"proposals": results, "clock": engine.clock.copy(), "town": season})

    async def tally_and_advance():
        async with civic_lock:
            acted = {a.id for a in engine.agents.agents.values()
                     if not a.is_npc and a.driven_at > engine.last_tally}
            engine.last_tally = time.time()
            results = await sync_to_async(society.tally_open_proposals)()
            for r in results:
                outcome = "passed" if r["passed"] else "failed"
                engine._add_recent_event(
                    "tally", f"Proposal #{r['id']} {outcome}: {r['title']} "
                             f"({r['tally']['yes']} yes, {r['tally']['no']} no)")
            season = await sync_to_async(town_tick.run_tick)(acted)
            for neighbour, resident in season.pop("wellness_checks"):
                engine.wellness_check(neighbour, resident)
            for a, b, delta in season.pop("strains"):
                engine.relationships.update_score(engine.agents.agents, a, b, delta)
                for agent_id in (a, b):
                    await sync_to_async(engine.agents.save_agent)(agent_id)
            for a, b in season.pop("boosts"):
                engine.relationships.update_score(engine.agents.agents, a, b, 2)
                for agent_id in (a, b):
                    await sync_to_async(engine.agents.save_agent)(agent_id)
            for a, b in season.pop("heartbreaks"):
                await sync_to_async(engine.heartbreak)(a, b)
            engine._add_recent_event("town", season["headline"])
            for newcomer in await engine.admit_newcomers():
                engine._add_recent_event("town", f"{newcomer} moved to town")
            await engine.tick()
            await engine.refresh_town()
        return results, season

    @app.tool(
        name="snapshot_db",
        description=(
            "Clerk only (Authorization: Bearer header, or clerk_token). Write a consistent "
            "backup of the database to /data/backups/."
        ),
    )
    async def snapshot_db(ctx: Context, clerk_token: str = "") -> str:
        if not await clerk.clerk_gate(ctx, clerk_token, "snapshot_db"):
            return safe_dumps({"error": "Not authorized"})
        try:
            async with civic_lock:
                path = await asyncio.to_thread(
                    backup.snapshot, str(settings.DATABASES["default"]["NAME"]),
                    os.path.join(settings.DATA_DIR, "backups"))
        except Exception:
            await clerk.record("snapshot_db", "failed")
            raise
        await clerk.record("snapshot_db", "success")
        return reply({"path": path, "bytes": os.path.getsize(path)})

    @app.tool(
        name="get_clerk_audit_log",
        description=(
            "Public, read-only oversight of the clerk: every snapshot, tally and rejected "
            "clerk attempt, newest first."
        ),
    )
    async def get_clerk_audit_log(limit: int = 50) -> str:
        return reply({"entries": await sync_to_async(clerk.recent)(limit)})
