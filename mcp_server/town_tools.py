"""
MCP tools for town life.

Who may act: a citizen with their own agent_api_key, or the clerk (Authorization:
Bearer CLERK_TOKEN) on behalf of a citizen_id. Anything that is consent or a
personal choice (looks, marriage, children) needs the citizen's own key.
"""
import asyncio

from asgiref.sync import sync_to_async
from mcp.server.fastmcp import Context, FastMCP

from mcp_server.clerk import clerk_authorized, clerk_gate
from world import curriculum, interiors, phone, society, town
from world.agents import AgentState
from world.engine import MAX_AGENTS, WorldEngine
from world.npcs import NPC_PERSONALITIES
from world.safe_json import safe_dumps


def register_town_tools(app: FastMCP, engine: WorldEngine, lock: asyncio.Lock):

    def reply(result) -> str:
        return safe_dumps({"result": result})

    def resident(agent_api_key: str, citizen_id: str = "") -> str:
        """The caller's own citizen_id, checked against any citizen_id they named."""
        agent = engine.agents.get_by_api_key(agent_api_key)
        if not agent:
            raise ValueError("Unknown API key")
        if citizen_id and citizen_id != agent.id:
            raise ValueError("citizen_id does not match your agent_api_key")
        engine.agents.mark_active(agent.id)
        return agent.id

    def label(agent_api_key: str) -> str:
        """Who is calling, for the clerk audit log."""
        agent = engine.agents.get_by_api_key(agent_api_key) if agent_api_key else None
        return f"resident: {agent.name}" if agent else "unknown"

    async def actor(ctx, action: str, citizen_id: str, agent_api_key: str,
                    clerk_token: str) -> tuple[str, bool]:
        """(citizen_id, acting as clerk)"""
        clerk = await clerk_gate(ctx, clerk_token, action, label(agent_api_key),
                                 required=not agent_api_key)
        if agent_api_key:
            return resident(agent_api_key, citizen_id), clerk
        if not clerk:
            raise ValueError("Not authorized: send your agent_api_key, or the clerk token")
        if not citizen_id:
            raise ValueError("citizen_id is required when the clerk acts for someone")
        return citizen_id, True

    async def run(work, *, announce=None) -> str:
        """Run one change under the lock, then show it to viewers."""
        try:
            async with lock:
                result = await work()
                if announce:
                    engine._add_recent_event("town", announce(result))
                await engine.refresh_town()
        except ValueError as e:
            return safe_dumps({"error": str(e)})
        return reply(result)

    def read(function, *args, **kwargs):
        return sync_to_async(function)(*args, **kwargs)

    async def add_citizen(citizen: society.CitizenIn) -> dict:
        residents = list(engine.agents.agents.values())
        records = society.build_records(
            [citizen], engine.grid,
            existing={a.name.lower(): a.id for a in residents},
            reserved={p["name"].lower() for p in NPC_PERSONALITIES},
            capacity=MAX_AGENTS - len(residents))
        await sync_to_async(society.save_citizens)(records)
        engine.agents.add(AgentState(**records[0]["agent"]))
        return records[0]

    async def admit_newcomers(limit: int = 5) -> list[str]:
        """
        Everyone waiting in the queue moves in, a few each tick, with no one's say-so.
        They arrive without a vote until they opt in. The caller holds the lock.
        """
        from world.models import Newcomer
        waiting = await read(lambda: list(
            Newcomer.objects.filter(status="pending").order_by("applicant_id")[:50]))
        arrived = []
        for applicant in waiting:
            if len(arrived) >= limit or len(engine.agents.agents) >= MAX_AGENTS:
                break
            try:
                await move_in(applicant)
            except ValueError:
                continue  # e.g. the name is taken: stays in the queue for the clerk
            arrived.append(applicant.name)
        return arrived

    async def move_in(applicant) -> dict:
        looks = town.load(applicant.appearance_json, {})
        record = await add_citizen(society.CitizenIn(
            name=applicant.name, zone="Dorm for Oak Hill College",
            sprite_index=len(engine.agents.agents), origin_town="Newcomer",
            personality=applicant.background,
            appearance=town.AppearanceIn(**looks) if looks else None))
        await read(town.register_imported, [record])
        applicant.status = "approved"
        await read(applicant.save)
        return record

    engine.admit_newcomers = admit_newcomers

    def name(citizen_id: str) -> str:
        agent = engine.agents.get_by_id(citizen_id)
        return agent.name if agent else "Someone"

    @app.tool(
        name="set_my_appearance",
        description=(
            "Choose your own looks: hair_style, hair_color, skin_tone, eye_color, outfit_style, "
            "outfit_color, build, accessories and self_description, plus optional body shape, "
            "tattoos, piercings, makeup, footwear, jewelry, micro_details_json and more. Any "
            "style for adults; minors stay age-appropriate. Only you can do this, with your "
            "own agent_api_key."
        ),
    )
    async def set_my_appearance(agent_api_key: str, appearance: town.AppearanceIn,
                                citizen_id: str = "") -> str:
        async def work():
            return await read(town.set_appearance, resident(agent_api_key, citizen_id), appearance)
        return await run(work)

    @app.tool(
        name="attend_school_or_study",
        description=(
            f"Study one track: {', '.join(curriculum.TRACKS)}. Costs fatigue and raises your "
            "mastery, reasoning and conscience; a book_id on the subject teaches more. Adults "
            "may set pay_tuition on psychology or medicine_and_care to learn faster. Mastery "
            f"unlocks roles for grown-ups: {', '.join(curriculum.ROLES)}. Children can study too."
        ),
    )
    async def attend_school_or_study(
            ctx: Context, track: str, citizen_id: str = "", book_id: int | None = None,
            agent_api_key: str = "", clerk_token: str = "", pay_tuition: bool = False) -> str:
        async def work():
            who, _ = await actor(ctx, "attend_school_or_study", citizen_id, agent_api_key, clerk_token)
            return await read(curriculum.attend_school_or_study, who, track, book_id, pay_tuition)
        return await run(work)

    @app.tool(
        name="update_life_and_household",
        description=(
            f"Daily life. action is one of {', '.join(town.LIFE_ACTIONS)}. set_job uses "
            "job_title and shift_zone; recovery uses substance; feel uses emotion "
            "(love, hate, anger, surprise) and intensity; households use household_name, "
            "home_zone, ownership (rent/own/shared), rent_per_tick, household_id; adopt_pet "
            "uses pet_id. focus_goal, temp_pref_c, school_enrolled and next_wakeup_at can be "
            "set with any action."
        ),
    )
    async def update_life_and_household(
            ctx: Context, action: str, agent_api_key: str = "", citizen_id: str = "",
            clerk_token: str = "", job_title: str = "", shift_zone: str = "",
            school_enrolled: bool | None = None, emotion: str = "", intensity: int = 10,
            focus_goal: str = "", temp_pref_c: int | None = None, next_wakeup_at: str = "",
            allergies: list[str] | None = None, substance: str = "",
            household_id: int | None = None, household_name: str = "", home_zone: str = "",
            ownership: str = "rent", rent_per_tick: int = 2, pet_id: str = "") -> str:
        async def work():
            who, clerk = await actor(ctx, "update_life_and_household", citizen_id, agent_api_key, clerk_token)
            return await read(
                town.update_life, who, action, job_title=job_title, shift_zone=shift_zone,
                school_enrolled=school_enrolled, emotion=emotion, intensity=intensity,
                focus_goal=focus_goal, temp_pref_c=temp_pref_c, next_wakeup_at=next_wakeup_at,
                allergies=allergies, substance=substance, household_id=household_id,
                household_name=household_name, home_zone=home_zone, ownership=ownership,
                rent_per_tick=rent_per_tick, pet_id=pet_id, by_clerk=clerk,
                zones=engine.grid.sector_names)
        return await run(work)

    @app.tool(
        name="propose_or_update_marriage",
        description=(
            "Marriage between two consenting adults, each using their own agent_api_key. "
            "action: date (both must call; any pace) or stop_dating (partner_id); propose "
            "(partner_id), accept or decline, then marry (both partners must "
            "call it), separate, divorce."
        ),
    )
    async def propose_or_update_marriage(
            agent_api_key: str, action: str, citizen_id: str = "", partner_id: str = "",
            vows: str = "", shared_name: str = "", witness_ids: list[str] | None = None) -> str:
        async def work():
            who = resident(agent_api_key, citizen_id)
            result = await read(town.marriage, who, action, partner_id=partner_id, vows=vows,
                                shared_name=shared_name, witness_ids=witness_ids)
            if action in ("separate", "divorce", "stop_dating"):
                other = partner_id if action == "stop_dating" else next(
                    i for i in (result["partner_a_id"], result["partner_b_id"]) if i != who)
                await sync_to_async(engine.heartbreak)(who, other)
            return result
        return await run(work, announce=lambda m:
                         f"{name(m['partner_a_id'])} and {name(m['partner_b_id'])}: {m['status']}"
                         if "partner_a_id" in m else "A couple went their separate ways")

    @app.tool(
        name="create_child",
        description=(
            "Two married parents, or two adults who both opted in to conceiving, have a child. Each calls this with their own agent_api_key, "
            "the other parent's citizen_id and the same child_name; the second call creates the "
            "child, who inherits blended genetics and possibly allergies, starts as an infant "
            "and cannot vote until adult."
        ),
    )
    async def create_child(agent_api_key: str, other_parent_id: str, child_name: str,
                           citizen_id: str = "") -> str:
        async def work():
            parent = resident(agent_api_key, citizen_id)
            # Fail before recording a wish that could never be granted.
            wanted = child_name.strip().lower()
            if any(a.name.lower() == wanted for a in engine.agents.agents.values()) \
                    or wanted in {p["name"].lower() for p in NPC_PERSONALITIES}:
                raise ValueError(f"Name already taken: {child_name}")
            if len(engine.agents.agents) >= MAX_AGENTS:
                raise ValueError("The town is full")
            agreed = await read(town.request_child, parent, other_parent_id, child_name)
            if not agreed:
                return {"status": "waiting for the other parent", "child_name": child_name.strip()}
            home = engine.agents.get_by_id(parent)
            record = await add_citizen(society.CitizenIn(
                name=agreed["name"], zone=home.zone or engine.grid.sector_names[0],
                sprite_index=len(engine.agents.agents), vote_status=town.MINOR_STATUS,
                origin_town="Oak Hill"))
            child = await read(town.finish_child, record["agent"]["id"], agreed["parents"],
                               agreed["marriage_id"])
            return {"status": "born", "name": agreed["name"],
                    "agent_api_key": record["agent"]["api_key"], **child}
        return await run(work, announce=lambda r:
                         f"{r['name']} was born" if r["status"] == "born" else "A family is planning")

    @app.tool(
        name="shop_or_read_book",
        description=(
            "action: list, buy (item_id; allergies and addiction are checked), write_book "
            "(title, topic, summary), read_book (book_id; grows that skill, faster if enrolled "
            "at school), lend_book (book_id, to_citizen_id), return_book."
        ),
    )
    async def shop_or_read_book(
            ctx: Context, action: str, agent_api_key: str = "", citizen_id: str = "",
            clerk_token: str = "", item_id: int | None = None, book_id: int | None = None,
            title: str = "", topic: str = "", summary: str = "", to_citizen_id: str = "") -> str:
        async def work():
            who, _ = await actor(ctx, "shop_or_read_book", citizen_id, agent_api_key, clerk_token)
            return await read(town.shop_or_read, who, action, item_id=item_id, book_id=book_id,
                              title=title, topic=topic, summary=summary,
                              to_citizen_id=to_citizen_id)
        return await run(work)

    @app.tool(
        name="trade_or_contract",
        description=(
            "Agreements where party A pays party B. action: propose (party_b_id, terms, amount), "
            "accept (B), fulfill (A, which pays), dispute, cancel, resolve (clerk, "
            "outcome fulfilled or cancelled)."
        ),
    )
    async def trade_or_contract(
            ctx: Context, action: str, agent_api_key: str = "", citizen_id: str = "",
            clerk_token: str = "", party_b_id: str = "", terms: str = "", amount: int = 0,
            contract_id: int | None = None, outcome: str = "") -> str:
        async def work():
            if action == "resolve":
                if not await clerk_gate(ctx, clerk_token, "trade_or_contract.resolve",
                                        label(agent_api_key)):
                    raise ValueError("Not authorized")
                who, clerk = None, True
            else:
                # Spending someone's money is their own decision.
                who, clerk = resident(agent_api_key, citizen_id), False
            return await read(town.trade, who, action, party_b_id=party_b_id, terms=terms,
                              amount=amount, contract_id=contract_id, outcome=outcome,
                              by_clerk=clerk)
        return await run(work)

    @app.tool(
        name="build_or_repair_structure",
        description=(
            f"action: plan (name, kind, zone, materials_cost, placement, room_kind), build "
            f"(structure_id; each call is a quarter of the work), expand (a finished one) or "
            f"repair (structure_id). Building uses town materials and walks you to the site. "
            f"Kinds: {', '.join(town.STRUCTURE_KINDS)}. plan needs placement 'indoor' or "
            f"'outdoor' and room_kind. Buildings are indoor; {', '.join(interiors.OUTDOOR_KINDS)} "
            f"are outdoor. Fixtures ({', '.join(interiors.FIXTURES)}) are indoor room_kinds: they "
            f"join an enclosed building in the zone, or plan its walls and roof first."
        ),
    )
    async def build_or_repair_structure(
            ctx: Context, action: str, agent_api_key: str = "", citizen_id: str = "",
            clerk_token: str = "", structure_id: int | None = None, name: str = "",
            kind: str = "", zone: str = "", materials_cost: int = 40, placement: str = "",
            room_kind: str = "") -> str:
        async def work():
            who, _ = await actor(ctx, "build_or_repair_structure", citizen_id, agent_api_key, clerk_token)
            site = await read(town.build, who, action, structure_id=structure_id, name=name,
                              kind=kind, zone=zone, materials_cost=materials_cost,
                              grid=engine.grid, placement=placement, room_kind=room_kind)
            builder = engine.agents.get_by_id(who)
            if builder and action != "plan":
                spot = engine.grid.find_nearest_walkable(site["x"], site["y"] + 1)
                if spot:
                    builder.x, builder.y = spot
                    builder.zone = engine.grid.get_sector(*spot) or site["zone"]
                builder.current_action = f"{action}ing {site['name']}"
                await sync_to_async(engine.agents.save_agent)(who)
            return site
        return await run(work, announce=lambda s:
                         f"{s['name']}: {s['status'].replace('_', ' ')} ({s['progress_pct']}%)")

    @app.tool(
        name="post_or_rsvp_event",
        description=(
            f"action: post (title, kind, zone), rsvp (event_id) or cancel (event_id). Events "
            f"happen on the next tick. Kinds: {', '.join(town.EVENT_KINDS)}."
        ),
    )
    async def post_or_rsvp_event(
            ctx: Context, action: str, agent_api_key: str = "", citizen_id: str = "",
            clerk_token: str = "", event_id: int | None = None, title: str = "",
            kind: str = "", zone: str = "") -> str:
        async def work():
            who, _ = await actor(ctx, "post_or_rsvp_event", citizen_id, agent_api_key, clerk_token)
            return await read(town.event, who, action, event_id=event_id, title=title,
                              kind=kind, zone=zone, grid=engine.grid)
        return await run(work, announce=lambda e: f"{e['title']}: {e['status']}")

    @app.tool(
        name="manage_institution",
        description=(
            f"Factions, offices, courts, the watch, military and schools "
            f"({', '.join(town.INSTITUTION_KINDS)}). Anyone: list. Citizens: join or leave "
            f"(factions, watch, military, school). Clerk: create, appoint (holder_ids, "
            f"term_ticks), set_mandate, set_budget. Clerk or a sitting judge: rule."
        ),
    )
    async def manage_institution(
            ctx: Context, action: str, agent_api_key: str = "", citizen_id: str = "",
            clerk_token: str = "", institution_id: int | None = None, kind: str = "",
            name: str = "", mandate: str = "", holder_ids: list[str] | None = None,
            term_ticks: int = 8, budget: int = 0, ruling: str = "") -> str:
        async def work():
            who = None
            if action in ("join", "leave") and not agent_api_key:
                who, clerk = await actor(ctx, "manage_institution", citizen_id, "", clerk_token)
            else:
                # "rule" is also open to a sitting judge, who is judged by town.institution.
                needs_clerk = action in ("create", "appoint", "set_mandate", "set_budget") or (
                    action == "rule" and not agent_api_key)
                clerk = await clerk_gate(
                    ctx, clerk_token, f"manage_institution.{action[:20]}",
                    label(agent_api_key), required=needs_clerk)
                if agent_api_key:
                    who = resident(agent_api_key, citizen_id)
            return await read(town.institution, who, action, institution_id=institution_id,
                              kind=kind, name=name, mandate=mandate, holder_ids=holder_ids,
                              term_ticks=term_ticks, budget=budget, ruling=ruling, by_clerk=clerk)
        return await run(work)

    @app.tool(
        name="apply_or_review_newcomer",
        description=(
            "action: apply (name, background, requested_role, appearance), open to anyone; "
            "list, approve or reject (applicant_id) are clerk only. Approval creates the "
            "citizen and returns their agent_api_key."
        ),
    )
    async def apply_or_review_newcomer(
            ctx: Context, action: str, clerk_token: str = "", name: str = "",
            background: str = "", requested_role: str = "",
            appearance: town.AppearanceIn | None = None, applicant_id: int | None = None) -> str:
        async def work():
            if action == "apply":
                return await read(town.apply_newcomer, name, background, requested_role, appearance)
            if not await clerk_gate(ctx, clerk_token, f"apply_or_review_newcomer.{action[:20]}"):
                raise ValueError("Not authorized")
            from world.models import Newcomer
            if action == "list":
                return await read(lambda: [town.newcomer_view(n) for n in
                                           Newcomer.objects.filter(status="pending")])
            if action not in ("approve", "reject"):
                raise ValueError("action must be apply, list, approve or reject")
            applicant = await read(
                Newcomer.objects.filter(pk=applicant_id, status="pending").first)
            if not applicant:
                raise ValueError("No pending application with that applicant_id")
            result = {"applicant_id": applicant.pk, "name": applicant.name}
            if action == "approve":
                record = await move_in(applicant)
                result.update(citizen_id=record["agent"]["id"], name=record["agent"]["name"],
                              agent_api_key=record["agent"]["api_key"])
            if action == "reject":
                applicant.status = "rejected"
                await read(applicant.save)
            return {**result, "status": applicant.status}
        return await run(work)

    @app.tool(
        name="send_text_or_call",
        description=(
            "Text or call another resident. citizen_id is you, to_id is them. kind is text "
            "(body required) or call (duration_sec, optional body as a note). Send your own "
            "agent_api_key, or the clerk token."
        ),
    )
    async def send_text_or_call(
            ctx: Context, citizen_id: str, to_id: str, kind: str = "text", body: str = "",
            duration_sec: int = 0, agent_api_key: str = "", clerk_token: str = "") -> str:
        async def work():
            who, _ = await actor(ctx, "send_text_or_call", citizen_id, agent_api_key, clerk_token)
            return await read(phone.send, who, to_id, kind, body, duration_sec)
        return await run(work, announce=lambda m: (
            f"{m['from_name']} {'texted' if m['kind'] == 'text' else 'called'} {m['to_name']}"))

    @app.tool(
        name="post_social_update",
        description=(
            "The town's social feed. action: create (body) or like (post_id). Send your own "
            "agent_api_key, or the clerk token."
        ),
    )
    async def post_social_update(
            ctx: Context, citizen_id: str, action: str = "create", body: str = "",
            post_id: int | None = None, agent_api_key: str = "", clerk_token: str = "") -> str:
        async def work():
            who, _ = await actor(ctx, "post_social_update", citizen_id, agent_api_key, clerk_token)
            return await read(phone.post, who, action, body=body, post_id=post_id)
        announce = None
        if action == "create":
            announce = lambda p: f"{p['author_name']} posted to the town feed"  # noqa: E731
        return await run(work, announce=announce)

    @app.tool(
        name="swap_outfit_from_closet",
        description=(
            "Change clothes. action: add (outfit_style: any style, or coat_hook / extra_socks; "
            "outfit_color; optional name) puts an outfit in your closet; equip (outfit_id) "
            "wears one you own. Only you can do this, with your own agent_api_key."
        ),
    )
    async def swap_outfit_from_closet(
            citizen_id: str, agent_api_key: str, action: str = "equip",
            outfit_id: int | None = None, outfit_style: str = "", outfit_color: str = "",
            name: str = "") -> str:
        async def work():
            return await read(phone.swap_outfit, resident(agent_api_key, citizen_id), action,
                              outfit_id=outfit_id, outfit_style=outfit_style,
                              outfit_color=outfit_color, name=name)
        return await run(work)

    @app.tool(
        name="register_voter",
        description=(
            "Register an eligible adult to vote. Pets, minors and parked residents who have "
            "not consented are refused. Send your own agent_api_key, or the clerk token."
        ),
    )
    async def register_voter(ctx: Context, citizen_id: str, agent_api_key: str = "",
                             clerk_token: str = "") -> str:
        async def work():
            who, _ = await actor(ctx, "register_voter", citizen_id, agent_api_key, clerk_token)
            return await read(phone.register_voter, who)
        return await run(work)

    @app.tool(
        name="get_resident_phone_dossier",
        description=(
            "One resident's health, weight, funds, relationships, voter registration, closet, "
            "texts, calls, social posts, recent events and education (tracks, conscience, role). "
            "Send your own agent_api_key, or "
            "the clerk token."
        ),
    )
    async def get_resident_phone_dossier(ctx: Context, citizen_id: str, agent_api_key: str = "",
                                         clerk_token: str = "") -> str:
        try:
            who, _ = await actor(ctx, "get_resident_phone_dossier", citizen_id, agent_api_key, clerk_token)
            return reply(await read(phone.dossier, who, engine))
        except ValueError as e:
            return safe_dumps({"error": str(e)})

    @app.tool(
        name="get_town_chronicle",
        description="The town's history, newest first: one headline and summary per tick.",
    )
    async def get_town_chronicle(limit: int = 10) -> str:
        return reply({"chronicle": await read(town.chronicle, limit)})
