"""
How one hard thing leads to the next, once per tick: weather and shortages bring
stress and fatigue, stress brings cravings, arguments or an opportunistic theft,
a theft is investigated and heard, and all of it is remembered.

Nothing private (cravings, evidence) is written to the public chronicle.
"""
from world import inner
from world.models import CrimeCase, Institution
from world.town import MINOR_STAGES, clamp, feel, is_pet, load, upkeep_level

HARSH = ("storm", "snow", "heat")
LOW_FOOD = 50
STRESSED = 40


def _holders(kind: str, exclude: set) -> list[str]:
    return sorted({h for i in Institution.objects.filter(kind=kind)
                   for h in load(i.holder_ids_json, [])} - exclude)


def ripples(town, rng, citizens, lives, names, notes) -> list[tuple[str, str, int]]:
    """Returns relationship changes (a, b, delta) for the caller to apply."""
    strains, remembered = [], set()

    def remember(citizen_id, text, importance):
        inner.add_memory(citizen_id, text, importance, town.tick_id)
        remembered.add(citizen_id)

    harsh, short = town.weather in HARSH, town.food < LOW_FOOD
    trouble = town.weather if harsh else "food shortage"
    people = [c for c in citizens
              if lives[c.pk].alive and not is_pet(c) and c.vote_status != "parked_return"]
    for citizen in people:
        life = lives[citizen.pk]
        if harsh:
            feel(life, "stress", 25)
            life.fatigue = clamp(life.fatigue + 8)
        if short:
            feel(life, "stress", 25)

    adults = [c for c in people if lives[c.pk].age_stage not in MINOR_STAGES]
    stressed = [c for c in adults
                if load(lives[c.pk].mood_json, {}).get("stress", 0)
                + lives[c.pk].fatigue // 4 >= STRESSED]

    for citizen in stressed:
        for substance in load(lives[citizen.pk].addiction_state_json, {}):
            remember(citizen.pk, f"A hard season. I kept craving {substance.replace('_', ' ')}.", 5)

    if len(stressed) >= 2 and rng.random() < 0.5:
        a, b = rng.sample(stressed, 2)
        strains.append((a.pk, b.pk, -4))
        for who, other in ((a, b), (b, a)):
            feel(lives[who.pk], "anger", 15)
            remember(who.pk, f"I argued with {names[other.pk]} during the {trouble}.", 6)
        notes.append((6, f"{names[a.pk]} and {names[b.pk]} argued during the {trouble}"))

    _advance_cases(town, names, remember, strains, notes)

    open_cases = set(CrimeCase.objects.exclude(status__in=("resolved", "dismissed"))
                     .values_list("accused_id", flat=True))
    desperate = [c for c in stressed
                 if lives[c.pk].personal_funds < 3 and c.pk not in open_cases]
    if desperate and rng.random() < 0.35:
        accused = rng.choice(desperate)
        CrimeCase.objects.create(
            tick_id=town.tick_id, kind="theft", accused_id=accused.pk, reporter_id="",
            evidence_notes=f"Bread went missing from Willows Grocery during the {trouble}.")
        remember(accused.pk, "A theft was reported and my name is on it. Nothing is proven.", 8)
        notes.append((4, "A theft was reported to the Town Watch"))

    # Upkeep slips a little each season, faster in bad weather.
    for field, wear in (("hygiene", 3), ("fire_safety", 4 if town.weather in ("storm", "heat") else 2),
                        ("utilities", 6 if town.weather in ("storm", "snow") else 2)):
        setattr(town, field, clamp(upkeep_level(town, field) - wear))

    for citizen_id in remembered:
        inner.reflect(citizen_id, town.tick_id)
    return strains


def _advance_cases(town, names, remember, strains, notes):
    """A report is investigated the next tick, and heard the one after. Judging stays with the court."""
    for case in CrimeCase.objects.filter(status="investigating", tick_id__lt=town.tick_id - 1):
        if not _holders("court", {case.accused_id, case.reporter_id}):
            continue
        case.status = "heard"
        case.save()
        if case.accused_id in names:
            remember(case.accused_id, f"My {case.kind} case was heard. The court has not ruled yet.", 7)
        if case.investigator_id in names and case.accused_id in names:
            strains.append((case.accused_id, case.investigator_id, -2))
        notes.append((5, f"The court heard a {case.kind} case"))
    for case in CrimeCase.objects.filter(status="reported", tick_id__lt=town.tick_id):
        watch = _holders("watch", {case.accused_id, case.reporter_id})
        if not watch:
            continue
        case.status, case.investigator_id = "investigating", watch[0]
        case.save()
        remember(watch[0], f"I am looking into a {case.kind} report.", 5)
        notes.append((5, f"The Watch is investigating a {case.kind} report"))
