"""
Consent, child safety, free fashion, adult choices, crime, ripples and inner life.
"""
import asyncio
import json

import pytest
from asgiref.sync import sync_to_async

from test_town import CLERK, LOOKS, arrive, call, world  # noqa: F401
from world import town
from world.models import CitizenLife, CrimeCase, SocietyCitizen, TownResources

SHERIFF = "Felix (Commonmere Sheriff)"
GOTH = {**LOOKS, "outfit_style": "bold goth mesh and leather", "outfit_color": "black",
        "tattoos": ["moth on forearm"], "piercings": ["septum"], "eyeliner": "heavy",
        "waist": "narrow", "micro_details_json": {"left_cuff": "embroidered moth"}}


def life(citizen_id):
    return sync_to_async(CitizenLife.objects.get)(citizen_id=citizen_id)


@pytest.mark.django_db(transaction=True)
def test_consent_values_names_and_roster(world):
    engine, app = world
    engine.initialize_npcs(10)

    async def scenario():
        people = await arrive(
            app, SHERIFF, "Una", "Dee",
            **{SHERIFF: {"health": 41, "fatigue": 33, "personal_funds": 7, "fitness_weight": 81.5,
                         "appearance": GOTH},
               "Una": {"opt_in": ""}, "Dee": {"vote_status": "dissent"}})
        felix = people[SHERIFF]
        assert felix["name"] == SHERIFF
        assert people["Una"]["vote_status"] == "parked_unconsented"
        assert people["Dee"]["vote_status"] == "parked_dissent"
        saved = await life(felix["citizen_id"])
        assert (saved.health, saved.fatigue, saved.personal_funds, saved.fitness_weight) == (41, 33, 7, 81.5)
        assert json.loads(saved.misc_box_json) == {"opened": False, "items": []}
        assert json.loads((await life(people["Una"]["citizen_id"])).wardrobe_json) == []

        roster = await call(app, "get_town_roster")
        me = next(r for r in roster["residents"] if r["name"] == SHERIFF)
        assert me["citizen_id"] == felix["citizen_id"]
        assert me["citizen"]["appearance_chosen_by_self"] is True
        assert me["citizen"]["appearance_json"]["eyeliner"] == "heavy"
        assert "not_registered" in roster["metadata"]["voter_registration"]
        assert "misc_box" not in json.dumps(roster)
        assert "misc_box" not in json.dumps(engine.get_viewer_state())

        key = people["Una"]["agent_api_key"]
        refused = await call(app, "register_voter", citizen_id=people["Una"]["citizen_id"], agent_api_key=key)
        assert "parked_unconsented" in refused["error"]
        await call(app, "set_my_civic_status", agent_api_key=key, action="opt_in")
        ok = await call(app, "register_voter", citizen_id=people["Una"]["citizen_id"], agent_api_key=key)
        assert ok["status"] == "registered"
        paused = await call(app, "set_my_civic_status", agent_api_key=key, action="pause_return")
        assert paused["vote_status"] == "parked_return" and paused["penalty"] == 0
        back = await call(app, "set_my_civic_status", agent_api_key=key, action="resume")
        assert back["vote_status"] == "eligible"

        hook = await call(app, "swap_outfit_from_closet", citizen_id=felix["citizen_id"],
                          agent_api_key=felix["agent_api_key"], action="add", outfit_style="coat_hook")
        assert any(o.get("item") == "coat_hook" for o in hook["wardrobe_json"])

    asyncio.run(scenario())


@pytest.mark.django_db(transaction=True)
def test_minors_are_safeguarded(world):
    engine, app = world

    async def scenario():
        people = await arrive(app, "Mum", "Kid", Kid={"age_years": 9, "guardians": ["Mum"], "opt_in": "Kid"})
        kid, mum = people["Kid"], people["Mum"]
        assert kid["vote_status"] == "ineligible_minor"
        saved = await life(kid["citizen_id"])
        assert json.loads(saved.parent_ids_json) == [mum["citizen_id"]]
        assert saved.household_id == (await life(mum["citizen_id"])).household_id

        for bad in (GOTH, {**LOOKS, "outfit_style": "crop top"}, {**LOOKS, "accessories": ["fishnets"]}):
            result = await call(app, "set_my_appearance", agent_api_key=kid["agent_api_key"], appearance=bad)
            assert "error" in result
        fine = await call(app, "set_my_appearance", agent_api_key=kid["agent_api_key"],
                          appearance={**LOOKS, "outfit_style": "goth hoodie"})
        assert "error" not in fine
        for tool, args in (("register_voter", {"citizen_id": kid["citizen_id"]}),
                           ("cast_vote", {"proposal_id": 1, "choice": "yes"})):
            result = await call(app, tool, agent_api_key=kid["agent_api_key"], **args)
            assert "ineligible_minor" in result["error"]
        for first, second in ((mum, kid), (kid, mum)):
            result = await call(app, "log_adult_intimacy", agent_api_key=first["agent_api_key"],
                                partner_id=second["citizen_id"])
            assert "minor" in result["error"]

    asyncio.run(scenario())


@pytest.mark.django_db(transaction=True)
def test_mutual_consent_crime_and_restitution(world):
    engine, app = world

    async def scenario():
        people = await arrive(app, "Ann", "Bo", "Cy", "Dot", "Miso",
                              Miso={"vote_status": "ineligible_pet"})
        await sync_to_async(town.prepare)()
        ann, bo, cy, dot, miso = (people[n] for n in ("Ann", "Bo", "Cy", "Dot", "Miso"))
        refused = await call(app, "log_adult_intimacy", agent_api_key=ann["agent_api_key"],
                             partner_id=miso["citizen_id"])
        assert "pet" in refused["error"]
        asked = await call(app, "log_adult_intimacy", agent_api_key=ann["agent_api_key"],
                           partner_id=bo["citizen_id"], climax_reached=True, conception_opt_in=True)
        assert asked["status"] == "pending"
        logged = await call(app, "log_adult_intimacy", agent_api_key=bo["agent_api_key"],
                            partner_id=ann["citizen_id"])
        assert logged["status"] == "logged" and not logged["conceived"] and not logged["climax_reached"]

        for who, kind in ((cy, "watch"), (dot, "court")):
            inst = next(i for i in (await call(app, "manage_institution", action="list"))["institutions"]
                        if i["kind"] == kind)
            await call(app, "manage_institution", action="appoint", _bearer=CLERK,
                       institution_id=inst["institution_id"], holder_ids=[who["citizen_id"]])
        case = await call(app, "report_or_resolve_crime", action="report", kind="theft",
                          agent_api_key=ann["agent_api_key"], accused_id=bo["citizen_id"],
                          evidence_notes="secret evidence")
        own = await call(app, "report_or_resolve_crime", action="resolve",
                         agent_api_key=bo["agent_api_key"], case_id=case["case_id"])
        assert "error" in own
        for action, who, extra in (("investigate", cy, {}), ("hear", dot, {}),
                                   ("resolve", dot, {"penalty": 2})):
            await call(app, "report_or_resolve_crime", action=action,
                       agent_api_key=who["agent_api_key"], case_id=case["case_id"], **extra)
        done = await call(app, "report_or_resolve_crime", action="complete_restitution",
                          agent_api_key=bo["agent_api_key"], case_id=case["case_id"])
        assert done["restitution_status"] == "completed"
        view = engine.get_viewer_state()["town"]
        assert view["repairs"][0]["kind"] == "restitution"
        assert "secret evidence" not in json.dumps(view)

        cared = await call(app, "care_for_pet", agent_api_key=ann["agent_api_key"],
                           pet_id=miso["citizen_id"], action="feed")
        assert cared["carers"] == ["Ann"]

    asyncio.run(scenario())


@pytest.mark.django_db(transaction=True)
def test_growth_privacy_substances_and_ripples(world):
    engine, app = world

    async def scenario():
        people = await arrive(app, "Eve", "Fay", Eve={"personal_funds": 20}, Fay={"personal_funds": 20})
        await sync_to_async(town.prepare)()
        eve = people["Eve"]
        key = eve["agent_api_key"]
        items = (await call(app, "shop_or_read_book", action="list", agent_api_key=key))["items"]
        brew = next(i for i in items if i["name"] == "fermented_brew")
        assert {"saucer", "Spirit level", "herbal_leaf"} <= {i["name"] for i in items}
        await call(app, "shop_or_read_book", action="buy", agent_api_key=key, item_id=brew["item_id"])
        state = json.loads((await life(eve["citizen_id"])).addiction_state_json)
        assert state["fermented_brew"]["tolerance"] == 1

        await call(app, "revise_belief_or_grow", agent_api_key=key, action="revise",
                   topic="the new well", stance=0.6, confidence=0.8, reason="saw the water")
        torn = await call(app, "revise_belief_or_grow", agent_api_key=key, action="weigh_evidence",
                          topic="the new well", stance=-1, evidence="it floods")
        belief = torn["beliefs_json"]["the new well"]
        assert belief["stance"] == 0.6 and belief["dissonance_score"] > 0
        await call(app, "revise_belief_or_grow", agent_api_key=key, action="revise",
                   topic="my vote on proposal 1", stance=-0.5, reason="changed my ballot")
        shown = json.dumps(engine.get_viewer_state()["town"]["citizens"][eve["citizen_id"]]["growth"])
        assert "the new well" in shown and "ballot" not in shown

        beat = await call(app, "resident_heartbeat", agent_api_key=key, focus_goal="Mend the fence",
                          next_wakeup_at="2000-01-01T00:00:00Z", topic="soup",
                          subtext="wants to be asked", participant_ids=[people["Fay"]["citizen_id"]])
        assert beat["conversation_threads"][0]["subtext"] == "wants to be asked"
        assert "wants to be asked" not in json.dumps(engine.get_viewer_state())
        woke = await call(app, "wait_for_event", agent_api_key=key, timeout=1)
        assert woke["type"] == "wakeup"

        said = await call(app, "act", agent_api_key=key, action_type="speak", message="Well, fuck.")
        assert said["ok"] and any("fuck" in e["description"] for e in engine._recent_events)

        def famine():
            TownResources.objects.update(food=0)
        for _ in range(6):
            await sync_to_async(famine)()
            assert "error" not in await call(app, "tally_and_advance_tick", _bearer=CLERK)
        context = await call(app, "get_world_context", agent_api_key=key, topic="food")
        assert context["relevant_memories"]
        assert await sync_to_async(CitizenMemoryCount)() > 0

    asyncio.run(scenario())


def CitizenMemoryCount():
    from world.models import CitizenMemory
    return CitizenMemory.objects.count()
