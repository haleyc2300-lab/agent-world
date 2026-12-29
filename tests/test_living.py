"""Living loop, placement rules, survival stakes and the decision scorer."""
import asyncio
import random

import pytest
from asgiref.sync import sync_to_async

from test_town import CLERK, arrive, call, world  # noqa: F401  (fixture)
from world import brain, cognition, interiors
from world.models import (
    CitizenLife, CrimeCase, Newcomer, SocietyCitizen, Structure, TownResources,
)


def test_brain_follows_the_strongest_need():
    town = {"hour": 12, "temperature": 18, "hygiene": 80}
    rng = random.Random(1)
    assert brain.choose({"hunger": 90}, town, rng=rng)[0] == "eat"
    assert brain.choose({"fatigue": 95}, town, rng=rng)[0] == "sleep"
    assert brain.choose({"illness": "fever"}, town, rng=rng)[0] == "clinic"
    scores = brain.score({"stage": "child"}, town, rng=rng)
    assert not {"work", "court", "water"} & set(scores)


def run(scenario):
    asyncio.run(scenario())


@pytest.mark.django_db(transaction=True)
def test_everyone_alive_keeps_living(world):  # noqa: F811
    engine, app = world

    async def scenario():
        from world import town
        await sync_to_async(town.prepare)()
        people = await arrive(app, "Ada", "Ben")
        for agent in engine.agents.agents.values():
            agent.status, agent.driven_at = "offline", 0.0
        seen = set()
        for _ in range(6):
            await engine.tick()
            seen.update((a.x, a.y) for a in engine.agents.agents.values())
        assert all(a.status != "offline" for a in engine.agents.agents.values() if not a.is_npc)
        assert len(seen) > 2
        life = await sync_to_async(CitizenLife.objects.get)(pk=people["Ada"]["citizen_id"])
        assert life.focus_goal

    run(scenario)


@pytest.mark.django_db(transaction=True)
def test_indoor_things_need_a_roof(world):  # noqa: F811
    _, app = world

    async def scenario():
        from world import town
        await sync_to_async(town.prepare)()
        key = (await arrive(app, "Ivy"))["Ivy"]["agent_api_key"]

        async def plan(**args):
            return await call(app, "build_or_repair_structure", agent_api_key=key,
                              action="plan", **args)

        assert "placement" in (await plan(name="A", kind="garden", zone="Johnson Park"))["error"]
        refused = await plan(zone="Johnson Park", placement="outdoor", room_kind="stove")
        assert "indoors" in refused["error"]
        shell = await plan(name="Park Kitchen", zone="Johnson Park", placement="indoor",
                           room_kind="kitchen")
        assert shell["kind"] == "house" and not shell["enclosed"] and shell["interior"] == []
        for _ in range(4):
            shell = await call(app, "build_or_repair_structure", agent_api_key=key,
                               action="build", structure_id=shell["structure_id"])
        assert shell["enclosed"] and {"stove", "counter"} <= {f["item"] for f in shell["interior"]}
        attached = await plan(zone="Hobbs Cafe", placement="indoor", room_kind="shower")
        assert "error" in attached or attached["enclosed"]
        clinic = await plan(zone="The Willows Market and Pharmacy", placement="indoor",
                            room_kind="clinic_bed")
        assert clinic["name"] == "Willows Clinic" and clinic["attached"]

    run(scenario)


@pytest.mark.django_db(transaction=True)
def test_hunger_kills_and_newcomers_walk_in(world):  # noqa: F811
    engine, app = world

    async def scenario():
        from world import town
        await sync_to_async(town.prepare)()
        ada = (await arrive(app, "Ada"))["Ada"]["citizen_id"]
        await call(app, "apply_or_review_newcomer", action="apply", name="Nell")
        await sync_to_async(CitizenLife.objects.filter(pk=ada).update)(health=20, hunger=100)
        await sync_to_async(TownResources.objects.update)(food=-1000)
        await call(app, "tally_and_advance_tick", _bearer=CLERK)
        life = await sync_to_async(CitizenLife.objects.get)(pk=ada)
        assert not life.alive and life.cause_of_death == "starvation"
        assert (await sync_to_async(Newcomer.objects.get)(name="Nell")).status == "approved"
        nell = await sync_to_async(SocietyCitizen.objects.get)(agent__name="Nell")
        assert nell.vote_status == "parked_unconsented"
        assert await sync_to_async(Structure.objects.count)()

    run(scenario)


def test_footprint_matches_the_sprite():
    for kind, width in interiors.WIDTHS.items():
        low, high = interiors.span(kind)
        assert low * 32 + 16 >= -width / 2 and high * 32 + 16 <= width / 2
    assert all(low <= dx <= high and -4 <= dy <= -1
               for name, items in interiors.LAYOUTS.items()
               for low, high in [interiors.span({"dorm": "house", "cafe": "shop"}.get(name, name))]
               for _, dx, dy in items)
    assert "assault" in __import__("world.justice").justice.KINDS
    assert CrimeCase._meta.get_field("kind").max_length >= len("assault")


@pytest.mark.django_db(transaction=True)
def test_quiet_residents_climb_the_care_ladder(world):  # noqa: F811
    _, app = world

    async def scenario():
        from world import town, town_tick
        from world.models import ChronicleEntry, RestitutionEntry
        await sync_to_async(town.prepare)()
        people = await arrive(app, "Ada", "Ben", "Kit")
        ada, ben, kit = (people[n]["citizen_id"] for n in ("Ada", "Ben", "Kit"))
        await sync_to_async(CitizenLife.objects.filter(pk=kit).update)(
            age_stage="child", birth_tick=-8 * town.TICKS_PER_YEAR)

        def tally(acting):
            previous = TownResources.objects.first().tick_id
            CitizenLife.objects.filter(pk__in=acting).update(acted_tick=previous)
            result = town_tick.run_tick()
            return result, {p: CitizenLife.objects.get(pk=p) for p in (ada, ben, kit)}

        seen = []
        for _ in range(6):
            result, lives = await sync_to_async(tally)([ben])
            seen.append(result["wellness_checks"])
        assert [len(c) for c in seen] == [0, 2, 0, 0, 0, 0]
        assert lives[ben].consecutive_frozen_ticks == 0 and lives[ben].care_status is None
        assert lives[ada].consecutive_frozen_ticks == 6 and lives[ada].care_status == "observation_hold"
        assert lives[ada].hold_until_tick and "company" in lives[ada].care_plan_json
        assert lives[kit].care_status == "clinic_care" and "guardian" in lives[kit].care_plan_json

        holds = await sync_to_async(list)(RestitutionEntry.objects.filter(kind="hold"))
        assert holds and all("Kit" not in h.description for h in holds)
        public = await sync_to_async(town.public_state)()
        assert not any("observation" in r["description"] for r in public["repairs"])
        assert await sync_to_async(ChronicleEntry.objects.filter(summary__contains="check on Ada").exists)()

        _, lives = await sync_to_async(tally)([ada, ben])
        assert lives[ada].consecutive_frozen_ticks == 0 and lives[ada].care_status is None
        released = await sync_to_async(
            RestitutionEntry.objects.filter(kind="hold", description__contains="released").exists)()
        assert released

    run(scenario)


def test_choices_are_tiered_and_learned_from_outcomes():
    rng = random.Random(3)
    town = {"hour": 12, "temperature": 18, "hygiene": 80, "food": 200}
    hungry = {"hunger": 80, "job": "baker"}
    assert {cognition.decide(hungry, town, {}, rng=rng)[0] for _ in range(20)} == {"eat"}
    assert cognition.decide({"job": "baker"}, town, {}, rng=rng)[0] == "work"
    weights = {}
    for _ in range(20):
        weights = cognition.plasticity_update(weights, "conflict")
    assert weights["socialise"] == cognition.LOW and weights["comfort"] == cognition.HIGH
    assert cognition.temperature({"stress": 80}) > cognition.temperature({})
    assert abs(cognition.settle(weights)["comfort"] - 1) < cognition.HIGH - 1
