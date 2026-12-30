"""
One town tick, run by the clerk's tally_and_advance_tick. A tick is one season.

Randomness is seeded by the tick number, so a tick can be replayed in tests.
NPCs have no life record and are never touched.
"""
import math
import random


from world.models import (
    RestitutionEntry,
    Book, ChronicleEntry, CitizenLife, Household, Institution, Marriage, ShopItem,
    SocietyCitizen, Structure, TownEvent, Wildlife,
)
from world import care, cognition, curriculum, survival
from world.ripples import ripples
from world.town import (
    EMOTIONS, MINOR_STAGES, age_years, clamp, dump, enforce_eligibility, feel, is_pet, life_of,
    load, resources, seed, stage_for, writes,
)

SEASONS = ("spring", "summer", "autumn", "winter")
# season -> (base temperature, weather choices)
CLIMATE = {
    "spring": (14, ("clear", "clear", "rain", "rain", "wind")),
    "summer": (26, ("clear", "clear", "clear", "heat", "storm")),
    "autumn": (11, ("clear", "rain", "rain", "wind", "fog")),
    "winter": (-1, ("clear", "snow", "snow", "fog", "storm")),
}
HOLIDAYS = {"spring": "Bloom Day", "summer": "Lantern Night",
            "autumn": "Harvest Supper", "winter": "Longnight"}
WEAR = {"storm": 8, "snow": 5, "rain": 3, "wind": 2, "heat": 2}
LIFESPAN_YEARS = 80
# Meals the fields and stores bring in per living resident each season.
HARVEST = {"spring": 1.0, "summer": 1.25, "autumn": 1.35, "winter": 0.8}
STARVING, SPENT = 90, 90


@writes
def run_tick(acted: set = frozenset()) -> dict:
    seed()
    town = resources()
    town.tick_id += 1
    tick = town.tick_id
    rng = random.Random(tick)

    # Seasons and weather
    town.season = SEASONS[tick % 4]
    base, choices = CLIMATE[town.season]
    town.weather = rng.choice(choices)
    town.temperature_c = base + rng.randint(-4, 4) + (6 if town.weather == "heat" else 0)
    town.holiday_name = HOLIDAYS[town.season] if rng.random() < 0.35 else ""

    notes, boosts = [], []
    town.materials += 8

    citizens = list(SocietyCitizen.objects.select_related("agent").order_by("agent__name", "pk"))
    lives = {c.pk: life_of(c) for c in citizens}
    names = {c.pk: c.agent.name for c in citizens}

    _upkeep(town, lives, notes)
    alive = sum(1 for life in lives.values() if life.alive)
    town.food += 12 if town.season in ("summer", "autumn") else 5
    cap = alive * 4 + 200
    if town.food < cap:
        town.food = min(cap, town.food + math.ceil(alive * HARVEST[town.season]))
    town.medicine += 2 + alive // 20
    company = _company(citizens, lives)

    before = {pk: (life.hunger or 0, life.fatigue, life.loneliness or 0) for pk, life in lives.items()}
    for citizen in citizens:
        life = lives[citizen.pk]
        if not life.alive:
            continue
        pet = is_pet(citizen)
        _body(town, rng, life, pet, names[citizen.pk], notes)
        if not pet:
            _loneliness(life, citizen.pk in company)
        _age(life, tick, pet, names[citizen.pk], notes)
        _work(town, life, pet)
        mood = load(life.mood_json, {})
        keys = dict.fromkeys(EMOTIONS + ("stress",) + tuple(mood))
        life.mood_json = dump({e: max(0, mood.get(e, 0) - 5) for e in keys})
        if (life.loneliness or 0) >= 60:
            feel(life, "loneliness", 20)
            feel(life, "sadness", 15)
            feel(life, "stress", 8)
        if town.holiday_name:
            feel(life, "surprise", 10)
            feel(life, "love", 5)

    # Their own random stream, so the older events replay as before.
    wild = random.Random(f"life-{tick}")
    survival.outbreak(town, wild, citizens, lives, names, notes)
    survival.rogues(town, wild, citizens, lives, names, notes)
    survival.mischief(town, wild, citizens, lives, names, notes)
    fought = survival.fights(town, wild, citizens, lives, names, notes)
    heartbroken = survival.breakups(town, wild, citizens, lives, names, notes)

    checks = care.ladder(town, citizens, lives, names, notes, acted)

    for citizen in citizens:
        life = lives[citizen.pk]
        if life.alive and _dies(rng, life, tick):
            _bury(town, citizen, life, lives, names, notes)

    _events(town, lives, boosts, notes)
    strains = ripples(town, rng, citizens, lives, names, notes) + fought
    _restock()
    _wildlife(rng)
    _terms(tick, lives, notes)

    _learn(tick, citizens, lives, before, fought)

    for life in lives.values():
        life.save()
    town.save()
    enforce_eligibility()

    # What happened between ticks belongs in this entry too.
    for m in Marriage.objects.filter(status="married", started_tick=tick - 1):
        notes.append((3, f"{names.get(m.partner_a_id, '?')} and {names.get(m.partner_b_id, '?')} married"))
    for life in lives.values():
        if life.birth_tick == tick - 1 and load(life.parent_ids_json, []):
            notes.append((2, f"{names[life.pk]} was born"))

    weather = f"{town.season.title()}, {town.weather}, {town.temperature_c}°C"
    if town.holiday_name:
        notes.append((5, f"The town kept {town.holiday_name}"))
    notes.sort(key=lambda n: n[0])
    headline = (notes[0][1] if notes else f"A quiet {town.season} day")[:200]
    summary = ". ".join([weather] + [text for _, text in notes]) + "."
    ChronicleEntry.objects.update_or_create(
        tick_id=tick, defaults={"headline": headline, "summary": summary[:4000]})
    return {"tick_id": tick, "headline": headline, "season": town.season,
            "weather": town.weather, "temperature_c": town.temperature_c,
            "holiday_name": town.holiday_name, "boosts": boosts, "strains": strains,
            "heartbreaks": heartbroken, "wellness_checks": checks}


def _learn(tick, citizens, lives, before, fought):
    """Each resident draws their own lesson from what the season did to them."""
    brawlers = {pk for a, b, _ in fought for pk in (a, b)}
    menders = {pk for r in RestitutionEntry.objects.filter(kind="repair", tick_id__gte=tick - 1)
               for pk in load(r.citizen_ids_json, [])}
    for citizen in citizens:
        life = lives[citizen.pk]
        if not life.alive or is_pet(citizen):
            continue
        hunger, fatigue, lonely = before[citizen.pk]
        now = life.loneliness or 0
        outcomes = [name for name, happened in (
            ("hunger", (life.hunger or 0) > max(hunger, 40)),
            ("fatigue", life.fatigue > max(fatigue, 60)),
            ("loneliness", now > lonely), ("company", now < lonely),
            ("conflict", citizen.pk in brawlers), ("repair", citizen.pk in menders)) if happened]
        weights = cognition.settle(load(life.action_weights_json, {}))
        for outcome in outcomes:
            weights = cognition.plasticity_update(weights, outcome)
        life.action_weights_json = dump(weights)


def _upkeep(town, lives, notes):
    for home in Household.objects.all():
        adults = [lives[m] for m in load(home.member_ids_json, [])
                  if m in lives and lives[m].alive and lives[m].age_stage not in MINOR_STAGES]
        due = home.rent_per_tick
        for i, life in enumerate(adults):
            share = due // len(adults) + (i < due % len(adults))
            paid = min(share, life.personal_funds)
            life.personal_funds -= paid
            town.treasury += paid
            if paid < share:
                feel(life, "anger", 10)
    for s in Structure.objects.all():
        if s.progress_pct < 100:
            continue
        s.condition_pct = clamp(s.condition_pct - WEAR.get(town.weather, 1))
        if s.condition_pct < 40 and s.status == "built":
            s.status = "damaged"
            notes.append((4, f"{s.name} was damaged by the {town.weather}"))
        s.save()


def _company(citizens, lives) -> set[str]:
    """Who has someone: a friend, a housemate, or a gathering to go to."""
    living = {pk for pk, life in lives.items() if life.alive}
    together = set()
    for home in Household.objects.all():
        members = [m for m in load(home.member_ids_json, []) if m in living]
        if len(members) + len(load(home.pet_ids_json, [])) > 1:
            together.update(members)
    for event in TownEvent.objects.filter(status="scheduled", tick_id__lte=resources().tick_id):
        together.update(load(event.rsvp_ids_json, []))
    for c in citizens:
        scores = load(c.agent.relationships_json, {})
        if any(score >= 10 and other in living for other, score in scores.items()):
            together.add(c.pk)
    return together


def _loneliness(life, has_company: bool):
    now = life.loneliness or 0
    life.loneliness = clamp(now - 20 if has_company else now + 20)


def _body(town, rng, life, pet, name, notes):
    """Food, hunger, weight, sleep, cravings, injury and illness."""
    ate = life.pending_nutrition
    meal = town.food > 0  # the common table
    if meal:
        town.food -= 1
        ate += 2
    hunger = 10 if life.hunger is None else life.hunger
    life.hunger = clamp(hunger + 35 - (45 if meal else 0) - life.pending_nutrition * 8)
    if life.hunger >= STARVING:
        life.health = clamp(life.health - 25)
    elif life.hunger >= 60:
        life.health = clamp(life.health - 12)

    adult_size = life.age_stage in ("adult", "elder")
    if pet:
        change = 0.0
    elif adult_size:
        change = (ate - 3) * 0.3 - life.pending_exercise * 0.5
    else:
        change = {"infant": 4.0, "child": 1.0, "teen": 2.0}[life.age_stage]
    life.fitness_weight = round(clamp(life.fitness_weight + change, 3, 140), 1)

    homed = life.household_id is not None
    gap = abs(town.temperature_c - life.temp_pref_c)
    if homed:
        gap = max(0, gap - 10)  # walls and a hearth
    if gap > 12:
        life.health = clamp(life.health - 3)
        life.fatigue = clamp(life.fatigue + 25)  # too cold or hot to sleep
    else:
        life.fatigue = clamp(life.fatigue - 30)
        if not life.illness and not life.injury and life.hunger < 60:
            life.health = clamp(life.health + 3)
    if life.fatigue >= SPENT:
        life.health = clamp(life.health - 15)

    state = load(life.addiction_state_json, {})
    for substance, habit in list(state.items()):
        habit["withdrawal"] = not habit.get("used") and habit.get("level", 0) >= 3
        if habit["withdrawal"]:
            life.fatigue = clamp(life.fatigue + 8)
            feel(life, "stress", 15)
        if not habit.get("used"):
            habit["tolerance"] = max(0, habit.get("tolerance", 0) - 1)
            if habit.get("level", 0) >= 3:  # withdrawal
                life.health = clamp(life.health - (1 if habit.get("recovering") else 3))
                feel(life, "anger", 10)
            habit["level"] = habit.get("level", 0) - (2 if habit.get("recovering") else 1)
        habit["used"] = False
        if habit["level"] <= 0:
            del state[substance]
    life.addiction_state_json = dump(state)

    if life.injury:
        if town.medicine > 0:
            town.medicine -= 1
            life.health = clamp(life.health + 4)
            life.injury = ""
            notes.append((8, f"{name}'s injury was treated at the clinic"))
        else:
            life.health = clamp(life.health - 3)

    if life.illness:
        if town.medicine > 0:
            town.medicine -= 1
            life.health = clamp(life.health + 4)
            if rng.random() < 0.6:
                life.illness = ""
                notes.append((8, f"{name} recovered"))
        else:
            life.health = clamp(life.health - 6)
            if rng.random() < 0.25:
                life.illness = ""
    elif rng.random() < (0.12 if gap > 12 else 0.03):
        life.illness = "chill" if town.temperature_c < 8 else "fever"
        life.health = clamp(life.health - 8)
        notes.append((7, f"{name} fell ill with a {life.illness}"))

    life.pending_nutrition = 0
    life.pending_exercise = 0


def _age(life, tick, pet, name, notes):
    if pet:
        return
    stage = stage_for(age_years(life, tick))
    if stage != life.age_stage:
        life.age_stage = stage
        if stage == "adult":
            notes.append((3, f"{name} came of age and can now vote"))


def _work(town, life, pet):
    if pet or life.age_stage in MINOR_STAGES or life.illness:
        return
    role = curriculum.role(life)
    if not (life.job_title or role):
        return
    wage = min(5 + curriculum.pay_bonus(life), town.treasury)
    town.treasury -= wage
    life.personal_funds += wage
    town.materials += 2
    town.food += 2
    if role:
        feel(life, "pride", 10)


def _dies(rng, life, tick) -> bool:
    if life.health <= 0:
        if (life.hunger or 0) >= STARVING:
            life.cause_of_death = "starvation"
        elif life.fatigue >= SPENT:
            life.cause_of_death = "exhaustion"
        else:
            life.cause_of_death = life.illness or life.injury or "poor health"
        return True
    over = age_years(life, tick) - LIFESPAN_YEARS
    if over > 0 and rng.random() < min(0.9, over * 0.02):
        life.cause_of_death = "old age"
        return True
    return False


def _bury(town, citizen, life, lives, names, notes):
    """Mark the death and pass funds, books and home to the spouse, else the children."""
    life.alive = False
    dead = citizen.pk
    notes.append((1, f"{names[dead]} died of {life.cause_of_death}"))

    spouse = None
    for m in Marriage.objects.filter(status__in=("proposed", "engaged", "married", "separated")):
        if dead not in (m.partner_a_id, m.partner_b_id):
            continue
        other = m.partner_b_id if m.partner_a_id == dead else m.partner_a_id
        if m.status in ("married", "separated") and other in lives and lives[other].alive:
            spouse = other
            lives[other].partner_id = ""
        m.status, m.ended_tick = "widowed", town.tick_id
        m.save()

    children = [c for c in load(life.family_links_json, {}).get("children", [])
                if c in lives and lives[c].alive]
    heirs = [spouse] if spouse else children
    if heirs:
        for i, heir in enumerate(heirs):
            lives[heir].personal_funds += life.personal_funds // len(heirs) + (i < life.personal_funds % len(heirs))
    else:
        town.treasury += life.personal_funds
    life.personal_funds = 0
    for i, book in enumerate(Book.objects.filter(holder_id=dead).order_by("book_id")):
        book.holder_id = heirs[i % len(heirs)] if heirs else ""
        book.save()

    home = Household.objects.filter(pk=life.household_id).first()
    if home:
        members = [m for m in load(home.member_ids_json, []) if m != dead]
        for heir in heirs:
            if heir not in members:
                members.append(heir)
                lives[heir].household_id = home.pk
        home.member_ids_json = dump(members)
        home.save()
    for inst in Institution.objects.all():
        holders = load(inst.holder_ids_json, [])
        if dead in holders:
            inst.holder_ids_json = dump([h for h in holders if h != dead])
            inst.save()
    for other_id, other in lives.items():
        if other.alive and (other_id in heirs or other_id in children):
            feel(other, "love", 15)
            feel(other, "surprise", 20)


def _events(town, lives, boosts, notes):
    for event in TownEvent.objects.filter(status="scheduled", tick_id__lte=town.tick_id):
        guests = [g for g in load(event.rsvp_ids_json, []) if g in lives and lives[g].alive]
        if not guests:
            event.status = "cancelled"
            event.save()
            continue
        for guest in guests:
            life = lives[guest]
            if event.kind == "memorial":
                feel(life, "love", 5)
                feel(life, "anger", -10)
            elif event.kind == "hearing":
                feel(life, "hate", -10)
                feel(life, "anger", 5)
            elif event.kind == "school_day":
                skills = load(life.skills_json, {})
                skills["letters"] = clamp(skills.get("letters", 0) + (2 if life.school_enrolled else 1))
                life.skills_json = dump(skills)
            else:
                feel(life, "love", 10)
                feel(life, "hate", -10)
                feel(life, "anger", -10)
        if event.kind == "patrol":
            town.watch_readiness = clamp(town.watch_readiness + 3 * len(guests) + 2)
        if event.kind in ("dinner", "festival", "holiday", "wedding"):
            town.food = max(0, town.food - len(guests))
        if event.kind not in ("hearing",):
            boosts.extend((a, b) for i, a in enumerate(guests) for b in guests[i + 1:])
        event.status = "held"
        event.save()
        notes.append((6, f"{len(guests)} gathered for {event.title}"))
    town.watch_readiness = clamp(town.watch_readiness - 3)


def _restock():
    for item in ShopItem.objects.all():
        if item.stock < 10:
            item.stock += 5
            item.save()


def _wildlife(rng):
    for animal in Wildlife.objects.all():
        animal.x = clamp(animal.x + rng.randint(-3, 3), 2, 137)
        animal.y = clamp(animal.y + rng.randint(-3, 3), 2, 97)
        animal.save()


def _terms(tick, lives, notes):
    for inst in Institution.objects.filter(term_ends_tick__lte=tick):
        inst.holder_ids_json = "[]"
        inst.term_ends_tick = None
        inst.save()
        notes.append((8, f"The term of the {inst.name} ended"))
