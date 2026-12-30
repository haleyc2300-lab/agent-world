"""
What can go wrong between ticks: outbreaks, rogues, children testing limits,
adult fights and broken hearts. All of it runs inside town_tick.run_tick.

Nothing here is ever sexual, and a child is never fined, charged or named.
"""
from world.models import (
    CrimeCase, GrowthEntry, Marriage, RestitutionEntry,
)
from world import curriculum
from world.inner import add_memory
from world.town import MINOR_STAGES, clamp, dump, feel, heartbreak, is_pet, load

SHERIFF = "Felix (Commonmere Sheriff)"
# What a young resident might do, and how it is put right.
MISCHIEF = (
    ("muttered 'damn' and worse at supper", "apology",
     "said sorry to the table and offered to help clear up"),
    ("scribbled on the school wall", "repair", "scrubbed the wall clean with a grown-up"),
    ("stayed out past dark", "lost privilege", "gave up one evening at the park"),
    ("talked back to a teacher", "guardian talk", "talked it through with a guardian"),
    ("borrowed a neighbour's apples without asking", "apology",
     "said sorry and picked the neighbour some more"),
    ("kicked over a bucket to see what would happen", "repair", "mopped it up and refilled it"),
)


def _adults(citizens, lives):
    return [c for c in citizens if lives[c.pk].alive and not is_pet(c)
            and lives[c.pk].age_stage not in MINOR_STAGES]


def _score(a, b) -> int:
    """How they get on, taking the worse of the two views."""
    mine = load(a.agent.relationships_json, {}).get(b.pk, 0)
    theirs = load(b.agent.relationships_json, {}).get(a.pk, 0)
    return min(mine, theirs)


def outbreak(town, rng, citizens, lives, names, notes):
    """A fever that spreads through homes and rooms. Washing and clean streets slow it."""
    incidents = load(town.incidents_json, {})
    living = [c for c in citizens if lives[c.pk].alive and not is_pet(c)]
    current = incidents.get("outbreak")
    hygiene = 60 if town.hygiene is None else town.hygiene
    if current:
        sick = [c for c in living if lives[c.pk].illness == current["illness"]]
        if not sick:
            incidents.pop("outbreak")
            notes.append((5, "The fever has passed"))
        else:
            homes = {lives[c.pk].household_id for c in sick} - {None}
            zones = {c.zone for c in sick}
            caught = 0
            for c in living:
                life = lives[c.pk]
                if life.illness or caught >= 3 or town.tick_id - current["since"] >= 3:
                    continue
                risk = 0.2 if life.household_id in homes else 0.06 if c.zone in zones else 0.0
                if hygiene >= 60:
                    risk *= 0.5
                if life.washed_tick is not None and life.washed_tick >= town.tick_id - 1:
                    risk *= 0.25
                if rng.random() < risk:
                    life.illness, caught = current["illness"], caught + 1
                    life.health = clamp(life.health - 8)
            if caught:
                notes.append((4, f"The fever reached {caught} more; the clinic is quarantining"))
    elif len(living) >= 4 and rng.random() < 0.04 + max(0, 60 - hygiene) / 400:
        for c in rng.sample(living, 2):
            lives[c.pk].illness = "fever"
            lives[c.pk].health = clamp(lives[c.pk].health - 8)
        incidents["outbreak"] = {"illness": "fever", "since": town.tick_id}
        notes.append((2, "A fever broke out; the clinic is taking the sick in"))
    town.incidents_json = dump(incidents)


def rogues(town, rng, citizens, lives, names, notes):
    """An outsider causes trouble. The watch patrols, and a case is left for oversight."""
    incidents = load(town.incidents_json, {})
    incidents.pop("rogue", None)
    adults = _adults(citizens, lives)
    if adults and rng.random() < 0.06 + max(0, 60 - town.watch_readiness) / 200:
        victim = rng.choice(adults)
        sheriff = next((c for c in adults if names[c.pk] == SHERIFF), None)
        caught_early = sheriff is not None and rng.random() < 0.3 + town.watch_readiness / 200
        life = lives[victim.pk]
        if not caught_early:
            town.treasury -= min(town.treasury, 6)  # the common purse, not anyone's own
            if rng.random() < 0.25:
                life.injury = "bruises"
                life.health = clamp(life.health - 6)
            feel(life, "stress", 20)
        add_memory(victim.pk, "A stranger made trouble near me. The watch came.", 6,
                   tick=town.tick_id)
        watcher = sheriff.pk if sheriff else ""
        CrimeCase.objects.create(
            tick_id=town.tick_id, kind="trespass" if caught_early else "theft", accused_id="",
            reporter_id=watcher or victim.pk, investigator_id=watcher,
            status="investigating" if sheriff else "reported",
            evidence_notes="A stranger was seen "
                           + ("and seen off." if caught_early else "making off with coins from the common purse."))
        incidents["rogue"] = {"tick_id": town.tick_id, "zone": victim.zone,
                              "seen_off": caught_early}
        who = SHERIFF if sheriff else "Neighbours"
        notes.append((3, f"{who} {'saw off' if caught_early else 'is tracking'} "
                         f"a rogue near {victim.zone}"))
        town.watch_readiness = clamp(town.watch_readiness + 2)
    town.incidents_json = dump(incidents)


def mischief(town, rng, citizens, lives, names, notes):
    """Children and teens test limits, then put it right. No fines and no shaming."""
    done = 0
    for c in citizens:
        life = lives[c.pk]
        if done >= 2 or not life.alive or is_pet(c) or life.age_stage not in ("child", "teen"):
            continue
        if rng.random() >= 0.08:
            continue
        done += 1
        deed, remedy, mended = rng.choice(MISCHIEF)
        add_memory(c.pk, f"I {deed}. Afterwards I {mended}.", 5, tick=town.tick_id)
        curriculum.harmed(life, deed)
        curriculum.repaired(life, 15)
        GrowthEntry.objects.create(
            citizen_id=c.pk, tick_id=town.tick_id, domain="habit", old_state="testing a limit",
            new_state=f"put it right: {remedy}", trigger_event=deed, reason=mended)
        RestitutionEntry.objects.create(
            tick_id=town.tick_id, kind="repair", citizen_ids_json="[]",
            description=f"A young resident {mended} ({remedy})"[:300])
    if done:
        notes.append((8, "Young residents tested a limit and put it right"))


def fights(town, rng, citizens, lives, names, notes) -> list[tuple[str, str, int]]:
    """A shoving match between two adults who have fallen out. Returns score changes."""
    adults = _adults(citizens, lives)
    feuds = [(a, b) for i, a in enumerate(adults) for b in adults[i + 1:] if _score(a, b) <= -30]
    rng.shuffle(feuds)
    for a, b in feuds[:1]:
        if rng.random() >= 0.3:
            continue
        hurt = rng.choice((a, b))
        for c in (a, b):
            lives[c.pk].health = clamp(lives[c.pk].health - 6)
            feel(lives[c.pk], "anger", 20)
            curriculum.harmed(lives[c.pk], "came to blows with a neighbour")
            add_memory(c.pk, f"I came to blows with {names[(b if c is a else a).pk]}.", 7,
                       tick=town.tick_id)
        lives[hurt.pk].injury = "bruised ribs"
        lives[hurt.pk].health = clamp(lives[hurt.pk].health - 6)
        other = b if hurt is a else a
        CrimeCase.objects.create(
            tick_id=town.tick_id, kind="assault", accused_id=other.pk, reporter_id=hurt.pk,
            evidence_notes="A quarrel turned into a shoving match.")
        notes.append((3, "Two neighbours came to blows; the watch is looking into it"))
        return [(a.pk, b.pk, -6)]
    return []


def breakups(town, rng, citizens, lives, names, notes) -> list[tuple[str, str]]:
    """Couples who are only dating part when things sour. Marriages are never ended for them."""
    by_id = {c.pk: c for c in citizens}
    ended = []
    for pair in Marriage.objects.filter(status="dating"):
        a, b = by_id.get(pair.partner_a_id), by_id.get(pair.partner_b_id)
        if not a or not b or not (lives[a.pk].alive and lives[b.pk].alive):
            continue
        if _score(a, b) >= -10 or rng.random() >= 0.5:
            continue
        pair.delete()
        for me, them in ((a, b), (b, a)):
            heartbreak(lives[me.pk], me.pk, names[them.pk], town.tick_id)
        ended.append((a.pk, b.pk))
        notes.append((6, "A couple went their separate ways"))
    return ended
