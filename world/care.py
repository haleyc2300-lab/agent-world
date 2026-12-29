"""
When someone stops doing anything for themselves, the town notices: a neighbour
calls at two quiet ticks, the clinic evaluates at three, and from five an adult
who is still unresponsive is held for observation, reviewed by the court, for a
short term that ends the moment they act again.

Children are never held: they stay with their guardians and the clinic.
"""
from world.models import CitizenLife, Household, RestitutionEntry
from world.town import MINOR_STAGES, MINOR_STATUS, dump, feel, is_pet, load
from world.survival import SHERIFF

WELLNESS_AT, CLINIC_AT, HOLD_AT = 2, 3, 5
HOLD_TICKS = 2
HOLD = "observation_hold"


def _log(tick, citizen_id, text):
    """Kept in the restitution log, but never shown by the public viewer (kind 'hold')."""
    RestitutionEntry.objects.create(tick_id=tick, kind="hold", amount=0,
                                    citizen_ids_json=dump([citizen_id]), description=text[:300])


def release(citizen_id: str, name: str, tick: int):
    """They acted for themselves: any hold ends at once."""
    held = CitizenLife.objects.filter(pk=citizen_id, care_status=HOLD)
    if held.update(care_status=None, hold_until_tick=None):
        _log(tick, citizen_id, f"{name} was released from observation on resuming daily life")


def _neighbour(citizen, citizens, lives):
    others = [c for c in citizens if c.pk != citizen.pk and lives[c.pk].alive and not is_pet(c)
              and lives[c.pk].age_stage not in MINOR_STAGES
              and (lives[c.pk].consecutive_frozen_ticks or 0) == 0]
    home = lives[citizen.pk].household_id
    mates = set()
    for h in Household.objects.filter(pk=home):
        mates = set(load(h.member_ids_json, []))
    others.sort(key=lambda c: (c.pk not in mates, c.zone != citizen.zone, c.pk))
    return others[0] if others else None


def _findings(life) -> list[str]:
    mood = load(life.mood_json, {})
    found = [word for word, there in (
        ("fatigue", life.fatigue >= 60), ("loneliness", (life.loneliness or 0) >= 60),
        ("heartbreak", mood.get("grief", 0) >= 40), ("illness", bool(life.illness)),
        ("injury", bool(life.injury))) if there]
    return found or ["withdrawal"]


def _soothe(life, amount: int):
    for emotion in ("grief", "sadness", "loneliness", "stress"):
        feel(life, emotion, -amount)
    life.loneliness = max(0, (life.loneliness or 0) - amount)


def ladder(town, citizens, lives, names, notes, acted: set) -> list[tuple[str, str]]:
    """
    Count quiet ticks and answer them. Returns (neighbour, resident) wellness checks.
    `acted` is who did something through MCP since the last tick; the living loop
    marks everyone else in acted_tick.
    """
    tick, previous = town.tick_id, town.tick_id - 1
    living = [c for c in citizens if lives[c.pk].alive]
    active = {c.pk for c in living if c.pk in acted or lives[c.pk].acted_tick == previous}
    # If nothing was seen of anyone, nobody was watching: judge no one.
    if not active:
        return []
    for c in living:
        life = lives[c.pk]
        life.consecutive_frozen_ticks = 0 if c.pk in active else \
            (life.consecutive_frozen_ticks or 0) + 1

    checks = []
    for c in living:
        life, name = lives[c.pk], names[c.pk]
        quiet = life.consecutive_frozen_ticks
        minor = life.age_stage in MINOR_STAGES or c.vote_status == MINOR_STATUS
        if quiet == 0:
            if life.care_status == HOLD:
                release(c.pk, name, tick)
                life.care_status = life.hold_until_tick = None
            continue
        if quiet == WELLNESS_AT:
            neighbour = _neighbour(c, citizens, lives)
            if neighbour:
                checks.append((neighbour.pk, c.pk))
                _soothe(life, 15)
                notes.append((4, f"{names[neighbour.pk]} called in to check on {name}"))
        if quiet == CLINIC_AT and not is_pet(c):
            findings = _findings(life)
            guardian = " with a guardian" if minor else ""
            life.care_plan_json = dump({
                "tick_id": tick, "evaluated_for": findings,
                "plan": f"Rest, daily visits and company{guardian}; review next season",
            })
            life.care_status = "clinic_care"
            life.fatigue = max(0, life.fatigue - 30)
            _soothe(life, 30)
        if quiet >= HOLD_AT and not minor and not is_pet(c):
            if life.care_status != HOLD or (life.hold_until_tick or 0) <= tick:
                verb = "renewed after review" if life.care_status == HOLD else "ordered"
                life.care_status, life.hold_until_tick = HOLD, tick + HOLD_TICKS
                _log(tick, c.pk, f"Protective observation of {name} {verb} by the Town Court, "
                                 f"overseen by {SHERIFF}; ends by tick {tick + HOLD_TICKS}")
    return checks
