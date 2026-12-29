"""
Town life, driven through the real MCP tools.
"""
import asyncio
import json
from types import SimpleNamespace

import pytest
from asgiref.sync import sync_to_async
from django.db import connection

from mcp.server.fastmcp import FastMCP
from mcp_server.tools import register_tools
from world.engine import WorldEngine
from world.models import CitizenLife, Household, SocietyCitizen, TownResources

CLERK = "test-clerk-token"
LOOKS = {"hair_style": "long", "hair_color": "black", "skin_tone": "#c89060", "eye_color": "brown",
         "outfit_style": "dress", "outfit_color": "green", "build": "slim",
         "accessories": ["flower"], "self_description": "A gardener"}


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setenv("CLERK_TOKEN", CLERK)
    WorldEngine._instance = None
    engine = WorldEngine.get_instance()
    app = FastMCP("test")
    register_tools(app)
    yield engine, app
    WorldEngine._instance = None


async def call(app, tool, _bearer="", **arguments):
    function = app._tool_manager.get_tool(tool)
    if function.context_kwarg:
        headers = {"authorization": f"Bearer {_bearer}"} if _bearer else {}
        arguments[function.context_kwarg] = SimpleNamespace(
            request_context=SimpleNamespace(request=SimpleNamespace(headers=headers)))
    data = json.loads(await function.fn(**{
        k: (town_models(k, v)) for k, v in arguments.items()}))
    return data.get("result", data)


def town_models(key, value):
    from world.society import CitizenIn
    from world.town import AppearanceIn
    if key == "citizens":
        return [CitizenIn(**c) for c in value]
    if key == "appearance" and value:
        return AppearanceIn(**value)
    return value


async def arrive(app, *names, **extra):
    result = await call(app, "import_citizens_batch", citizens=[
        {"name": n, "zone": "Oak Hill College", "sprite_index": i, "origin_town": "Commonmere", "opt_in": n,
         **extra.get(n, {})} for i, n in enumerate(names)])
    return {n: r for n, r in zip(names, result["imported"])}


@pytest.mark.django_db(transaction=True)
def test_tables_exist():
    tables = set(connection.introspection.table_names())
    assert {"town_resources", "citizen_life", "marriages", "households", "contracts",
            "shop_inventory", "books", "wildlife", "structures", "town_events",
            "institutions", "newcomer_queue", "town_chronicle"} <= tables


@pytest.mark.django_db(transaction=True)
def test_import_keeps_looks_and_a_distinct_felix(world):
    engine, app = world
    engine.initialize_npcs(10)

    async def scenario():
        people = await arrive(app, "Felix", "Akme", Akme={"appearance": LOOKS})
        assert people["Felix"]["needs_appearance"] and not people["Akme"]["needs_appearance"]
        names = [a.name for a in engine.agents.agents.values()]
        assert "Felix" in names and "Felix (Commonmere)" in names

        felix = people["Felix"]
        other = await call(app, "set_my_appearance", agent_api_key=felix["agent_api_key"],
                           citizen_id=people["Akme"]["citizen_id"], appearance=LOOKS)
        assert "does not match" in other["error"]
        mine = await call(app, "set_my_appearance", agent_api_key=felix["agent_api_key"],
                          appearance=LOOKS)
        assert mine["appearance_chosen_by_self"] is True
        npc = await call(app, "set_my_appearance", agent_api_key="npc-felix", appearance=LOOKS)
        assert "No society citizen" in npc["error"]

    asyncio.run(scenario())


@pytest.mark.django_db(transaction=True)
def test_family_vote_secrecy_and_inheritance(world):
    engine, app = world

    async def scenario():
        people = await arrive(app, "Ada", "Ben", "Miso", Miso={"vote_status": "ineligible_pet"})
        ada, ben = people["Ada"], people["Ben"]
        a_key, b_key = ada["agent_api_key"], ben["agent_api_key"]

        await call(app, "propose_or_update_marriage", agent_api_key=a_key, action="propose",
                   partner_id=ben["citizen_id"])
        alone = await call(app, "propose_or_update_marriage", agent_api_key=a_key, action="accept")
        assert "error" in alone
        await call(app, "propose_or_update_marriage", agent_api_key=b_key, action="accept")
        half = await call(app, "propose_or_update_marriage", agent_api_key=a_key, action="marry")
        assert half["status"] == "engaged"
        wed = await call(app, "propose_or_update_marriage", agent_api_key=b_key, action="marry")
        assert wed["status"] == "married"

        await call(app, "create_child", agent_api_key=a_key,
                   other_parent_id=ben["citizen_id"], child_name="Cleo")
        born = await call(app, "create_child", agent_api_key=b_key,
                          other_parent_id=ada["citizen_id"], child_name="Cleo")
        assert born["status"] == "born"

        proposal = await call(app, "submit_proposal", agent_api_key=a_key, title="Well")
        refused = await call(app, "cast_vote", agent_api_key=born["agent_api_key"],
                             proposal_id=proposal["proposal_id"], choice="yes")
        assert "ineligible_minor" in refused["error"]
        await call(app, "cast_vote", agent_api_key=a_key,
                   proposal_id=proposal["proposal_id"], choice="no", short_reason="secret")
        state = engine.get_viewer_state()
        assert "secret" not in json.dumps(state)
        assert state["town"]["citizens"][ada["citizen_id"]]["vote"] is None
        assert a_key not in json.dumps(state)

        unauthorized = await call(app, "tally_and_advance_tick")
        assert unauthorized["error"] == "Not authorized"
        ticked = await call(app, "tally_and_advance_tick", _bearer=CLERK)
        assert ticked["town"]["tick_id"] == 1
        people_view = engine.get_viewer_state()["town"]["citizens"]
        assert people_view[ada["citizen_id"]]["vote"] == "no"
        assert people_view[born["citizen_id"]]["vote_status"] == "ineligible_minor"
        assert people_view[people["Miso"]["citizen_id"]]["vote_status"] == "ineligible_pet"
        assert len((await call(app, "get_town_chronicle"))["chronicle"]) == 1

        await sync_to_async(CitizenLife.objects.filter(pk=ada["citizen_id"]).update)(
            health=0, personal_funds=40, illness="fever")
        await sync_to_async(TownResources.objects.update)(medicine=-10)
        before = await sync_to_async(CitizenLife.objects.get)(pk=ben["citizen_id"])
        await call(app, "tally_and_advance_tick", _bearer=CLERK)
        widow = await sync_to_async(CitizenLife.objects.get)(pk=ben["citizen_id"])
        gone = await sync_to_async(SocietyCitizen.objects.get)(pk=ada["citizen_id"])
        assert gone.vote_status == "deceased"
        assert widow.personal_funds >= before.personal_funds + 38

        # A year is four ticks, and only adulthood unlocks the vote.
        await sync_to_async(CitizenLife.objects.filter(pk=born["citizen_id"]).update)(
            birth_tick=3 - 18 * 4)
        await call(app, "tally_and_advance_tick", _bearer=CLERK)
        grown = await sync_to_async(SocietyCitizen.objects.get)(pk=born["citizen_id"])
        assert grown.vote_status == "eligible"

    asyncio.run(scenario())


@pytest.mark.django_db(transaction=True)
def test_building_shopping_and_clerk_actions(world):
    engine, app = world

    async def scenario():
        from world import town
        await sync_to_async(town.prepare)()
        ivy = (await arrive(app, "Ivy"))["Ivy"]
        key = ivy["agent_api_key"]

        site = await call(app, "build_or_repair_structure", agent_api_key=key, action="plan",
                          name="Footbridge", kind="bridge", zone="Johnson Park",
                          placement="outdoor", room_kind="bridge")
        for _ in range(4):
            site = await call(app, "build_or_repair_structure", agent_api_key=key,
                              action="build", structure_id=site["structure_id"])
        assert (site["status"], site["progress_pct"]) == ("built", 100)
        assert (await sync_to_async(TownResources.objects.get)(id=1)).materials == 260

        await call(app, "update_life_and_household", agent_api_key=key,
                   action="set_allergies", allergies=["peanut"])
        items = (await call(app, "shop_or_read_book", agent_api_key=key, action="list"))["items"]
        brittle = next(i for i in items if i["name"] == "Peanut brittle")
        warned = await call(app, "shop_or_read_book", agent_api_key=key, action="buy",
                            item_id=brittle["item_id"])
        assert "Allergy" in warned["error"]

        home = await call(app, "update_life_and_household", agent_api_key=key,
                          action="create_household")
        assert await sync_to_async(Household.objects.filter(pk=home["household_id"]).exists)()

        nobody = await call(app, "update_life_and_household", action="rest",
                            citizen_id=ivy["citizen_id"])
        assert "Not authorized" in nobody["error"]
        clerk = await call(app, "update_life_and_household", _bearer=CLERK, action="rest",
                           citizen_id=ivy["citizen_id"])
        assert clerk["fatigue"] < 100

        applied = await call(app, "apply_or_review_newcomer", action="apply", name="Noor")
        denied = await call(app, "apply_or_review_newcomer", action="approve",
                            applicant_id=applied["applicant_id"])
        assert denied["error"] == "Not authorized"
        joined = await call(app, "apply_or_review_newcomer", _bearer=CLERK, action="approve",
                            applicant_id=applied["applicant_id"])
        assert joined["status"] == "approved" and joined["agent_api_key"]

    asyncio.run(scenario())


@pytest.mark.django_db(transaction=True)
def test_migration_is_idempotent():
    from importlib import import_module
    from django.apps import apps
    migration = import_module("world.migrations.0008_town_life")
    TownResources.objects.create(id=1, food=7)
    with connection.schema_editor() as editor:
        migration.create_missing_tables(apps, editor)
    assert TownResources.objects.get(id=1).food == 7


@pytest.mark.django_db(transaction=True)
def test_phone_closet_and_voter_registration(world):
    engine, app = world

    async def scenario():
        people = await arrive(
            app, "Ada", "Ben", "Kid", "Miso", "Pat", Ada={"appearance": LOOKS},
            Kid={"age_years": 8}, Miso={"vote_status": "ineligible_pet"},
            Pat={"vote_status": "parked_unconsented"})
        ada, ben = people["Ada"], people["Ben"]
        ada_id, ben_id = ada["citizen_id"], ben["citizen_id"]
        a_key, b_key = ada["agent_api_key"], ben["agent_api_key"]

        for bad in ({"citizen_id": ben_id, "agent_api_key": a_key}, {"citizen_id": ada_id}):
            assert "error" in await call(app, "get_resident_phone_dossier", **bad)
        assert "No society citizen" in (await call(
            app, "get_resident_phone_dossier", _bearer=CLERK, citizen_id="npc-felix"))["error"]

        sent = await call(app, "send_text_or_call", citizen_id=ada_id, to_id=ben_id,
                          body="Soup tonight?", agent_api_key=a_key)
        assert sent["to_name"] == "Ben"
        await call(app, "send_text_or_call", citizen_id=ben_id, to_id=ada_id, kind="call",
                   duration_sec=90, agent_api_key=b_key)
        assert "error" in await call(app, "send_text_or_call", citizen_id=ada_id,
                                     to_id=people["Miso"]["citizen_id"], body="hi",
                                     agent_api_key=a_key)

        made = await call(app, "post_social_update", citizen_id=ada_id, body="Garden is up",
                          agent_api_key=a_key)
        for _ in range(2):
            liked = await call(app, "post_social_update", citizen_id=ben_id, action="like",
                               post_id=made["post_id"], agent_api_key=b_key)
        assert liked["likes_json"] == [ben_id]

        added = await call(app, "swap_outfit_from_closet", citizen_id=ben_id, action="add",
                           outfit_style="robe", outfit_color="red", agent_api_key=b_key)
        robe = next(o for o in added["wardrobe_json"] if o["outfit_style"] == "robe")
        worn = await call(app, "swap_outfit_from_closet", citizen_id=ben_id,
                          outfit_id=robe["outfit_id"], agent_api_key=b_key)
        assert worn["active_outfit"] == robe
        assert "do not own" in (await call(
            app, "swap_outfit_from_closet", citizen_id=ben_id, outfit_id=999,
            agent_api_key=b_key))["error"]

        assert (await call(app, "register_voter", citizen_id=ada_id,
                           agent_api_key=a_key))["status"] == "registered"
        for name, reason in (("Miso", "ineligible_pet"), ("Kid", "ineligible_minor"),
                             ("Pat", "parked_unconsented")):
            refused = await call(app, "register_voter", _bearer=CLERK,
                                 citizen_id=people[name]["citizen_id"])
            assert reason in refused["error"]

        proposal = await call(app, "submit_proposal", agent_api_key=a_key, title="Well")
        await call(app, "cast_vote", agent_api_key=a_key, proposal_id=proposal["proposal_id"],
                   choice="abstain", short_reason="hush-hush")
        record = await call(app, "get_resident_phone_dossier", citizen_id=ada_id,
                            agent_api_key=a_key)
        assert [t["body"] for t in record["texts"]] == ["Soup tonight?"]
        assert record["phone_calls"][0]["duration_sec"] == 90
        assert record["social_posts"][0]["body"] == "Garden is up"
        assert record["voter_registration"]["status"] == "registered"
        assert record["active_outfit"]["outfit_style"] == "dress"
        assert {"health", "fitness_weight", "personal_funds", "relationships"} <= set(record)
        assert any("Ben" in e["description"] for e in record["recent_events"])
        assert "hush-hush" not in json.dumps(record) and "abstain" not in json.dumps(record)
        assert a_key not in json.dumps(record)

    asyncio.run(scenario())


@pytest.mark.django_db(transaction=True)
def test_closet_migration_is_idempotent_and_touches_only_the_closet():
    from importlib import import_module
    from django.apps import apps
    from world.models import AgentRecord
    migration = import_module("world.migrations.0009_phone_social_wardrobe")
    agent = AgentRecord.objects.create(agent_id="a", api_key="k", name="Akme")
    citizen = SocietyCitizen.objects.create(agent=agent, zone="Johnson Park")
    CitizenLife.objects.create(citizen=citizen, personal_funds=7, appearance_json=json.dumps(LOOKS))
    before = CitizenLife.objects.values().get(pk="a")

    for _ in range(2):
        with connection.schema_editor() as editor:
            migration.create_missing(apps, editor)
            migration.seed_closets(apps, editor)

    after = CitizenLife.objects.values().get(pk="a")
    closet = json.loads(after.pop("wardrobe_json"))
    assert (closet[0]["outfit_style"], closet[0]["outfit_color"]) == ("dress", "green")
    assert len(closet) == 4
    before.pop("wardrobe_json")
    assert after == before


@pytest.mark.django_db(transaction=True)
def test_clerk_secret_is_forgiving_about_pasting_and_every_attempt_is_recorded(
        world, monkeypatch, caplog, tmp_path, settings):
    engine, app = world
    settings.DATA_DIR = str(tmp_path)
    monkeypatch.setattr("world.backup.snapshot", lambda db, folder: __file__)
    monkeypatch.setenv("CLERK_TOKEN", f' "{CLERK}"\n')

    async def send(tool, header, **arguments):
        context = SimpleNamespace(request_context=SimpleNamespace(
            request=SimpleNamespace(headers={"authorization": header})))
        function = app._tool_manager.get_tool(tool)
        arguments[function.context_kwarg] = context
        return json.loads(await function.fn(**arguments))

    async def scenario():
        ada = (await arrive(app, "Ada"))["Ada"]
        for header in (f"Bearer {CLERK}", f"  bEaReR  '{CLERK}' ", f'"Bearer {CLERK}"'):
            assert "result" in await send("snapshot_db", header)
        assert (await send("snapshot_db", "Bearer wrong-secret"))["error"] == "Not authorized"
        await send("tally_and_advance_tick", f"Bearer {CLERK}")
        await send("manage_institution", "Bearer wrong-secret", action="create",
                   agent_api_key=ada["agent_api_key"])
        # Ordinary resident calls are not clerk attempts.
        await call(app, "register_voter", citizen_id=ada["citizen_id"],
                   agent_api_key=ada["agent_api_key"])
        await call(app, "manage_institution", action="list")
        return (await call(app, "get_clerk_audit_log"))["entries"]

    with caplog.at_level("INFO", logger="agentworld.clerk"):
        entries = asyncio.run(scenario())

    assert [(e["action"], e["outcome"], e["caller_label"], e["tick_id"])
            for e in reversed(entries)] == [
        ("snapshot_db", "success", "clerk", 0)] * 3 + [
        ("snapshot_db", "rejected", "unknown", 0),
        ("tally_and_advance_tick", "success", "clerk", 1),
        ("manage_institution.create", "rejected", "resident: Ada", 1)]
    assert "header_present=True" in caplog.text and "match=False" in caplog.text
    assert CLERK not in caplog.text and "wrong-secret" not in caplog.text
    assert CLERK not in json.dumps(entries)
