"""
MCP tools for civic choices, consenting adults, justice, shared spots and inner life.

Anything that is consent, a belief or a private record needs the citizen's own
agent_api_key; the clerk cannot do it for them.
"""
import asyncio

from asgiref.sync import sync_to_async
from mcp.server.fastmcp import Context, FastMCP

from mcp_server.clerk import clerk_gate
from world import commons, inner, justice, town
from world.engine import WorldEngine
from world.safe_json import safe_dumps

HEARTBEAT_CHOICES = {
    "propose or vote": "submit_proposal, cast_vote",
    "build or repair": "build_or_repair_structure",
    "shop, read or write": "shop_or_read_book",
    "text or call": "send_text_or_call",
    "post": "post_social_update",
    "hum, rest, sit or visit the memorial bench": "visit_amenity",
    "feed Miso": "care_for_pet",
    "change your mind or grow": "revise_belief_or_grow",
}


def register_story_tools(app: FastMCP, engine: WorldEngine, lock: asyncio.Lock):

    def resident(agent_api_key: str) -> str:
        agent = engine.agents.get_by_api_key(agent_api_key)
        if not agent:
            raise ValueError("Unknown API key")
        engine.agents.mark_active(agent.id)
        return agent.id

    async def run(work, *, announce=None) -> str:
        try:
            async with lock:
                result = await work()
                if announce:
                    engine._add_recent_event("town", announce(result))
                await engine.refresh_town()
        except ValueError as e:
            return safe_dumps({"error": str(e)})
        return safe_dumps({"result": result})

    def read(function, *args, **kwargs):
        return sync_to_async(function)(*args, **kwargs)

    async def bond(a: str, b: str, score: int, trust: int = 0, attachment: int = 0):
        """Both residents' view of each other."""
        engine.relationships.update_score(engine.agents.agents, a, b, score)
        for mine, theirs in ((a, b), (b, a)):
            agent = engine.agents.get_by_id(mine)
            if not agent:
                continue
            if trust or attachment:
                details = dict(agent.relationship_details.get(theirs, {}))
                for key, change in (("trust", trust), ("attachment", attachment)):
                    details[key] = max(-100, min(100, (details.get(key) or 0) + change))
                agent.relationship_details[theirs] = details
            await sync_to_async(engine.agents.save_agent)(mine)

    @app.tool(
        name="set_my_civic_status",
        description=(
            f"Your own say about belonging, with your own agent_api_key. action: "
            f"{', '.join(commons.CIVIC_ACTIONS)}. opt_in lets you vote; pause_return parks you "
            "for the road back to Commonmere (fare covered, no penalty) and resume undoes it."
        ),
    )
    async def set_my_civic_status(agent_api_key: str, action: str) -> str:
        async def work():
            return await read(commons.civic_status, resident(agent_api_key), action)
        return await run(work)

    @app.tool(
        name="log_adult_intimacy",
        description=(
            "Two consenting adults only, each with their own agent_api_key; minors, pets and "
            "kin are refused. The first call asks (partner_id); it happens only when the "
            "partner calls too. State flags only (climax_reached, conception_opt_in); no "
            "descriptions. Conception only if both opt in. decline=true says no."
        ),
    )
    async def log_adult_intimacy(agent_api_key: str, partner_id: str, climax_reached: bool = False,
                                 conception_opt_in: bool = False, decline: bool = False) -> str:
        async def work():
            me = resident(agent_api_key)
            result = await read(commons.adult_intimacy, me, partner_id,
                                climax_reached=climax_reached,
                                conception_opt_in=conception_opt_in, decline=decline)
            if result["status"] == "logged":
                effects = result["effects"]
                await bond(me, partner_id, effects["score"], effects["trust"], effects["attachment"])
            return result
        return await run(work)

    @app.tool(
        name="report_or_resolve_crime",
        description=(
            f"action: report (accused_id, kind: {', '.join(justice.KINDS)}, evidence_notes); "
            "investigate (case_id; Town Watch); hear, resolve (penalty coins) or dismiss "
            "(case_id; Town Court); complete_restitution (the accused); view. The clerk token "
            "can stand in for the Watch or Court."
        ),
    )
    async def report_or_resolve_crime(
            ctx: Context, action: str, agent_api_key: str = "", clerk_token: str = "",
            case_id: int | None = None, kind: str = "", accused_id: str = "",
            evidence_notes: str = "", penalty: int = 0) -> str:
        async def work():
            clerk = await clerk_gate(ctx, clerk_token, f"report_or_resolve_crime.{action[:20]}",
                                     required=not agent_api_key)
            if not agent_api_key and not clerk:
                raise ValueError("Not authorized")
            who = resident(agent_api_key) if agent_api_key else None
            return await read(justice.crime, who, action, case_id=case_id, kind=kind,
                              accused_id=accused_id, evidence_notes=evidence_notes,
                              penalty=penalty, by_clerk=clerk)
        announce = None
        if action not in ("view", "complete_restitution"):
            announce = lambda c: f"A {c['kind']} case is {c['status']}"  # noqa: E731
        return await run(work, announce=announce)

    @app.tool(
        name="visit_amenity",
        description=(
            f"Use a shared spot: key is one of {', '.join(a[0] for a in town.SEED_AMENITIES)}; "
            "action sit, hum, rest, read, visit or add_name (memorial bench). No audience score."
        ),
    )
    async def visit_amenity(agent_api_key: str, key: str, action: str = "visit",
                            name: str = "") -> str:
        async def work():
            me = resident(agent_api_key)
            spot = await read(commons.visit_amenity, me, key, action, name)
            agent = engine.agents.get_by_id(me)
            tile = engine.grid.find_nearest_walkable(spot["x"], spot["y"] + 1)
            if tile:
                agent.x, agent.y = tile
                agent.zone = engine.grid.get_sector(*tile) or spot["zone"]
            doing = {"sit": "sitting at", "hum": "humming at", "rest": "resting at",
                     "read": "reading at"}.get(action, "visiting")
            agent.current_action = f"{doing} {spot['name']}"
            await sync_to_async(engine.agents.save_agent)(me)
            return spot
        return await run(work)

    @app.tool(
        name="care_for_pet",
        description="Care for a pet such as Miso. action: sign_up, feed (uses 1 food), brush, play or roster.",
    )
    async def care_for_pet(agent_api_key: str, pet_id: str, action: str = "roster") -> str:
        async def work():
            return await read(commons.care_for_pet, resident(agent_api_key), pet_id, action)
        return await run(work)

    @app.tool(
        name="revise_belief_or_grow",
        description=(
            "Your private inner life. action: weigh_evidence (topic, evidence, stance = where "
            "it points; builds dissonance), revise (topic, stance -1..1, confidence 0..1, "
            "trigger_event, reason), grow (domain habit, grudge, value or voice; old_state, "
            "new_state; target_id softens a grudge; voice_profile), model (target_id, honesty, "
            "motives, likely_reaction), view. Changing a ballot is still cast_vote."
        ),
    )
    async def revise_belief_or_grow(
            agent_api_key: str, action: str, topic: str = "", stance: float | None = None,
            confidence: float | None = None, evidence: str = "", trigger_event: str = "",
            reason: str = "", domain: str = "", old_state: str = "", new_state: str = "",
            target_id: str = "", honesty: float | None = None, motives: str = "",
            likely_reaction: str = "", voice_profile: dict[str, str] | None = None) -> str:
        async def work():
            me = resident(agent_api_key)
            result = await read(
                inner.revise, me, action, topic=topic, stance=stance, confidence=confidence,
                evidence=evidence, trigger_event=trigger_event, reason=reason, domain=domain,
                old_state=old_state, new_state=new_state, target_id=target_id, honesty=honesty,
                motives=motives, likely_reaction=likely_reaction, voice_profile=voice_profile)
            if action == "grow" and domain == "grudge" and engine.agents.get_by_id(target_id):
                await bond(me, target_id, 5)
            return result
        return await run(work)

    @app.tool(
        name="resident_heartbeat",
        description=(
            "Your own autonomous loop. Returns open conversations, beliefs, memories, open "
            "proposals, shared spots and what you can do. Optionally set focus_goal, "
            "next_wakeup_at (ISO 8601; wait_for_event then sends a wakeup) and record a "
            "conversation thread (participant_ids, topic, subtext, unresolved_tension, "
            "or thread_id to continue one). The town never chooses or votes for you."
        ),
    )
    async def resident_heartbeat(
            agent_api_key: str, focus_goal: str = "", next_wakeup_at: str = "",
            thread_id: int | None = None, participant_ids: list[str] | None = None,
            topic: str = "", subtext: str = "", unresolved_tension: str | None = None) -> str:
        async def work():
            me = resident(agent_api_key)
            state = await read(
                inner.heartbeat, me, focus_goal=focus_goal, next_wakeup_at=next_wakeup_at,
                thread_id=thread_id, participant_ids=participant_ids, topic=topic,
                subtext=subtext, unresolved_tension=unresolved_tension)
            view = engine.town_view or {}
            state.update(
                nearby=[{"name": a.name, "citizen_id": a.id}
                        for a in engine.agents.get_nearby_agents(me)],
                open_proposals=await read(_open_proposals),
                amenities=[{"key": a["key"], "name": a["name"]} for a in view.get("amenities", [])],
                unfinished_sites=[s for s in view.get("structures", []) if s["status"] != "built"],
                you_can=HEARTBEAT_CHOICES)
            return state
        return await run(work)


def _open_proposals() -> list[dict]:
    from world.models import Proposal
    return [{"proposal_id": p.id, "title": p.title, "description": p.description}
            for p in Proposal.objects.filter(status=Proposal.OPEN).order_by("id")]
