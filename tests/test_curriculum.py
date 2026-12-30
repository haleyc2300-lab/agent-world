import asyncio

import pytest

from test_town import arrive, call, world  # noqa: F401  (fixture)
from world import brain, cognition, curriculum, town, town_tick
from world.models import CitizenLife, GrowthEntry


def life_of(resident):
    return CitizenLife.objects.get(citizen_id=resident["citizen_id"])


@pytest.mark.django_db(transaction=True)
def test_study_unlocks_a_role_that_pays_more(world):
    engine, app = world

    async def scenario():
        return await arrive(app, "Ada", "Kit")

    people = asyncio.run(scenario())
    ada, kit = people["Ada"], people["Kit"]
    CitizenLife.objects.filter(citizen_id=kit["citizen_id"]).update(age_stage="child")

    for person in (ada, kit):
        for _ in range(12):
            CitizenLife.objects.filter(citizen_id=person["citizen_id"]).update(fatigue=0)
            curriculum.attend_school_or_study(person["citizen_id"], "ancient_civilizations")

    grown = curriculum.education(life_of(ada))
    assert grown["role"] == "archivist" and grown["pay_bonus"] == 3
    assert grown["reasoning"] > 0.4 and grown["how_they_reason"]
    young = curriculum.education(life_of(kit))
    assert young["tracks"]["ancient_civilizations"] >= 70
    assert young["role"] == "" and young["unlocked_roles"] == []
    assert GrowthEntry.objects.filter(citizen_id=ada["citizen_id"],
                                      new_state="can work as archivist").exists()

    before = life_of(ada).personal_funds
    record = town.resources()
    record.treasury = 100
    life = life_of(ada)
    life.illness = ""
    town_tick._work(record, life, False)
    assert life.personal_funds == before + 8


@pytest.mark.django_db(transaction=True)
def test_skilled_titles_need_study_and_tools_carry_education(world):
    engine, app = world

    async def scenario():
        ada = (await arrive(app, "Ada"))["Ada"]
        mine = {"agent_api_key": ada["agent_api_key"]}
        refused = await call(app, "update_life_and_household", action="set_job",
                             job_title="Mediator", **mine)
        assert "needs study" in refused["error"]
        entry = await call(app, "update_life_and_household", action="set_job",
                           job_title="baker", **mine)
        assert entry["job_title"] == "baker"
        lesson = await call(app, "attend_school_or_study", track="ethics_and_law", **mine)
        assert lesson["gained"] > 0
        assert lesson["education"]["conscience"]["level"] == 26
        file = await call(app, "get_resident_phone_dossier",
                          citizen_id=ada["citizen_id"], **mine)
        assert file["education"]["tracks"]["ethics_and_law"] == lesson["gained"]
        poor = await call(app, "attend_school_or_study", track="ethics_and_law",
                          pay_tuition=True, **mine)
        assert "specialty" in poor["error"]

    asyncio.run(scenario())


def test_guilt_pulls_towards_amends_and_study_steadies_choice():
    world_now = {"hour": 12}
    scores = brain.score({"guilt": 80}, world_now)
    assert scores["amends"][0] > 1
    assert "amends" not in brain.score({}, world_now)
    assert cognition.temperature({}, 1.0) < cognition.temperature({})
