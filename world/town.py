"""
Town life: citizens' looks, work, families, trade, books, buildings, events and
institutions.

Everything here is synchronous; call it through sync_to_async. Functions raise
ValueError with a message safe to show the caller. Only society citizens have a
life record, so built-in NPCs are never touched.
"""
import functools
import json
import math
import random

from django.db import close_old_connections, connection, transaction
from pydantic import BaseModel, ConfigDict, Field

from world import wardrobe
from world.models import (
    Ballot, Book, ChronicleEntry, CitizenLife, Contract, Household, Institution,
    Marriage, Newcomer, Proposal, ShopItem, SocietyCitizen, Structure, TownEvent,
    TownResources, Wildlife,
)

TICKS_PER_YEAR = 4  # one clerk tick is one season
PET_STATUS = "ineligible_pet"
MINOR_STATUS = "ineligible_minor"
DEAD_STATUS = "deceased"
MINOR_STAGES = ("infant", "child", "teen")
EMOTIONS = ("love", "hate", "anger", "surprise")
ACTIVE_MARRIAGE = ("engaged", "married", "separated")
STRUCTURE_KINDS = ("house", "workshop", "clinic", "grocery", "shop", "school", "library",
                   "market_stall", "watchtower", "bridge", "garden", "monument", "hall_extension")
EVENT_KINDS = ("dinner", "market", "wedding", "memorial", "hearing", "festival", "holiday",
               "school_day", "patrol")
INSTITUTION_KINDS = ("faction", "office", "court", "watch", "military", "school")


def writes(function):
    """One transaction on a fresh connection. Never close a connection inside a transaction."""
    atomic = transaction.atomic(function)

    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        if not connection.in_atomic_block:  # e.g. seed() called from the tick
            close_old_connections()
        return atomic(*args, **kwargs)
    return wrapper


def load(text, default):
    try:
        value = json.loads(text) if text else default
    except ValueError:
        return default
    return value if isinstance(value, type(default)) else default


def dump(value) -> str:
    return json.dumps(value)


def clamp(value, low=0, high=100):
    return max(low, min(high, value))


def _clip(value: str, limit: int, label: str) -> str:
    value = (value or "").strip()
    if len(value) > limit:
        raise ValueError(f"{label} is limited to {limit} characters")
    return value


# --- Appearance ---

class AppearanceIn(BaseModel):
    """A citizen's own choice of looks. Colors are names ('auburn') or '#rrggbb'."""
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    hair_style: str = Field(min_length=1, max_length=30, description="short, long, bun, curly, braids, ponytail or bald")
    hair_color: str = Field(min_length=1, max_length=30)
    skin_tone: str = Field(min_length=1, max_length=30)
    eye_color: str = Field(min_length=1, max_length=30)
    outfit_style: str = Field(min_length=1, max_length=30, description="shirt, dress, coat, overalls or robe")
    outfit_color: str = Field(min_length=1, max_length=30)
    build: str = Field(min_length=1, max_length=30, description="slim, average, athletic, sturdy or heavy")
    accessories: list[str] = Field(default_factory=list, max_length=6,
                                   description="glasses, hat, scarf, flower, apron, satchel")
    self_description: str = Field(min_length=1, max_length=280)


GENETIC_TRAITS = ("hair_color", "skin_tone", "eye_color", "build")
DEFAULT_GENES = {
    "hair_color": ["black", "brown", "auburn", "blonde"],
    "skin_tone": ["#f1c9a5", "#d9a06f", "#a86f45", "#7a4a2b"],
    "eye_color": ["brown", "hazel", "green", "blue"],
    "build": ["slim", "average", "sturdy"],
}


# --- Lookups ---

def resources() -> TownResources:
    return TownResources.objects.get_or_create(id=1)[0]


def current_tick() -> int:
    return resources().tick_id


def is_pet(citizen: SocietyCitizen) -> bool:
    if citizen.vote_status == PET_STATUS:
        return True
    return any(citizen.pk in load(h.pet_ids_json, []) for h in Household.objects.all())


def stage_for(age_years: int) -> str:
    if age_years < 1:
        return "infant"
    if age_years < 13:
        return "child"
    if age_years < 18:
        return "teen"
    if age_years < 65:
        return "adult"
    return "elder"


def age_years(life: CitizenLife, tick: int) -> int:
    return max(0, (tick - life.birth_tick) // TICKS_PER_YEAR)


def life_of(citizen: SocietyCitizen, age: int | None = None) -> CitizenLife:
    """The citizen's life record, created on first use."""
    life = CitizenLife.objects.filter(citizen=citizen).first()
    if life:
        return life
    if age is None:
        age = 8 if citizen.vote_status == MINOR_STATUS else 25
    return CitizenLife.objects.create(
        citizen=citizen, birth_tick=current_tick() - age * TICKS_PER_YEAR,
        age_stage=stage_for(age), mood_json=dump({e: 0 for e in EMOTIONS}))


def citizen_by_id(citizen_id: str, living: bool = True) -> tuple[SocietyCitizen, CitizenLife]:
    citizen = SocietyCitizen.objects.select_related("agent").filter(pk=citizen_id).first()
    if not citizen:
        raise ValueError("No society citizen with that citizen_id")
    life = life_of(citizen)
    if living and not life.alive:
        raise ValueError(f"{citizen.agent.name} has died")
    return citizen, life


def require_person(citizen, life):
    if is_pet(citizen):
        raise ValueError(f"{citizen.agent.name} is a pet and cannot do this")


def require_adult(citizen, life):
    require_person(citizen, life)
    if life.age_stage in MINOR_STAGES:
        raise ValueError(f"{citizen.agent.name} is a minor")


def name_of(citizen_id: str) -> str:
    citizen = SocietyCitizen.objects.select_related("agent").filter(pk=citizen_id).first()
    return citizen.agent.name if citizen else ""


def feel(life: CitizenLife, emotion: str, amount: int):
    mood = load(life.mood_json, {})
    mood[emotion] = clamp(mood.get(emotion, 0) + amount)
    life.mood_json = dump(mood)


def enforce_eligibility():
    """Pets, minors and the dead can never vote; minors gain the vote on becoming adults."""
    pets = {p for h in Household.objects.all() for p in load(h.pet_ids_json, [])}
    for citizen in SocietyCitizen.objects.all():
        life = CitizenLife.objects.filter(citizen=citizen).first()
        status = citizen.vote_status
        if citizen.pk in pets:
            status = PET_STATUS
        elif status == PET_STATUS:
            continue
        elif life and not life.alive:
            status = DEAD_STATUS
        elif life and life.age_stage in MINOR_STAGES and status == "eligible":
            status = MINOR_STATUS
        elif life and life.age_stage not in MINOR_STAGES and status == MINOR_STATUS:
            status = "eligible"
        if status != citizen.vote_status:
            citizen.vote_status = status
            citizen.save(update_fields=["vote_status"])


# --- Seed data ---

SEED_STRUCTURES = [
    ("Willows Grocery", "grocery", "The Willows Market and Pharmacy", 78, 44),
    ("Willows Clinic", "clinic", "The Willows Market and Pharmacy", 90, 44),
    ("Harvey Oak Supply", "shop", "Harvey Oak Supply Store", 63, 44),
    ("Oak Hill School", "school", "Oak Hill College", 112, 21),
    ("Oak Hill Library", "library", "Oak Hill College", 121, 21),
    ("Hobbs Cafe", "shop", "Hobbs Cafe", 77, 20),
    ("Rose and Crown", "shop", "The Rose and Crown Pub", 57, 21),
    ("Watchtower", "watchtower", "The Willows Market and Pharmacy", 47, 39),
    ("College Dorm", "house", "Dorm for Oak Hill College", 119, 36),
    ("Smith House", "house", "Adam Smith's house", 22, 62),
    ("Yuriko's House", "house", "Yuriko Yamamoto's house", 30, 62),
    ("Moore House", "house", "Moore family's house", 38, 62),
    ("Taylor-Ortiz House", "house", "Tamara Taylor and Carmen Ortiz's house", 56, 70),
    ("Moreno House", "house", "Moreno family's house", 74, 70),
    ("Lin House", "house", "Lin family's house", 92, 70),
    ("Studio Lofts", "house", "artist's co-living space", 28, 21),
    ("Park Garden", "garden", "Johnson Park", 27, 46),
]

SEED_ITEMS = [
    # category, name, allergens, nutrition, addiction_risk, price, stock, shop kind
    ("grocery", "Bread", ["gluten"], 3, 0.0, 2, 60, "grocery"),
    ("grocery", "Vegetable basket", [], 4, 0.0, 3, 50, "grocery"),
    ("grocery", "Milk", ["dairy"], 3, 0.0, 2, 40, "grocery"),
    ("grocery", "Peanut brittle", ["peanut"], 5, 0.1, 3, 25, "grocery"),
    ("grocery", "Smoked fish", ["fish"], 4, 0.0, 4, 30, "grocery"),
    ("grocery", "Coffee", [], 0, 0.2, 2, 60, "grocery"),
    ("grocery", "Ale", ["gluten"], 2, 0.5, 4, 40, "grocery"),
    ("medicine", "Willow-bark tonic", [], 0, 0.0, 6, 20, "clinic"),
    ("medicine", "Poppy drops", [], 0, 0.7, 8, 10, "clinic"),
    ("supply", "Blank journal", [], 0, 0.0, 5, 20, "shop"),
    ("book", "Field guide to Oak Hill", [], 0, 0.0, 7, 10, "library"),
    ("gear", "Lantern", [], 0, 0.0, 9, 12, "shop"),
]

SEED_WILDLIFE = [
    ("duck", "Johnson Park", 26, 49, "calm", 4, "feathers"),
    ("rabbit", "Johnson Park", 33, 44, "shy", 3, "fur"),
    ("deer", "artist's co-living space", 12, 40, "shy", 2, ""),
    ("fox", "Moore family's house", 46, 76, "wary", 1, "fur"),
    ("bee", "Johnson Park", 23, 43, "defensive", 6, "bee_sting"),
    ("sparrow", "Oak Hill College", 101, 28, "curious", 5, "feathers"),
]

SEED_INSTITUTIONS = [
    ("office", "Town Council", "Run the town and spend the treasury"),
    ("court", "Town Court", "Hear disputes and record rulings"),
    ("watch", "Town Watch", "Patrol at night and keep the town ready"),
    ("school", "Oak Hill School", "Teach anyone who enrolls"),
]


@writes
def seed():
    """Add the starting town. Each set is only added while its table is empty."""
    resources()
    if not Structure.objects.exists():
        for name, kind, zone, x, y in SEED_STRUCTURES:
            Structure.objects.create(name=name, kind=kind, zone=zone, x=x, y=y,
                                     progress_pct=100, status="built")
    if not ShopItem.objects.exists():
        shops = {s.kind: s.structure_id for s in Structure.objects.order_by("-structure_id")}
        for category, name, tags, nutrition, risk, price, stock, kind in SEED_ITEMS:
            ShopItem.objects.create(
                category=category, name=name, allergen_tags_json=dump(tags),
                nutrition_delta=nutrition, addiction_risk=risk, price=price, stock=stock,
                structure_id=shops.get(kind))
    if not Wildlife.objects.exists():
        for species, zone, x, y, temperament, count, tag in SEED_WILDLIFE:
            Wildlife.objects.create(species=species, zone=zone, x=x, y=y,
                                    temperament=temperament, count=count, allergen_tag=tag)
    if not Institution.objects.exists():
        for kind, name, mandate in SEED_INSTITUTIONS:
            Institution.objects.create(kind=kind, name=name, mandate=mandate)


def prepare():
    """Run at startup: the starting town, and a life record and closet for each citizen."""
    seed()
    for citizen in SocietyCitizen.objects.all():
        stock_closet(citizen, life_of(citizen))


def stock_closet(citizen: SocietyCitizen, life: CitizenLife):
    """Give a resident without a saved closet their starting one. Writes nothing else."""
    if life.wardrobe_json is None:
        life.wardrobe_json = dump([] if is_pet(citizen)
                                  else wardrobe.starting_closet(life.appearance_json))
        life.save(update_fields=["wardrobe_json"])


# --- Appearance ---

@writes
def set_appearance(citizen_id: str, appearance: AppearanceIn):
    citizen, life = citizen_by_id(citizen_id)
    life.appearance_json = dump(appearance.model_dump())
    life.appearance_chosen_by_self = True
    if life.wardrobe_json is not None and not is_pet(citizen):
        closet = load(life.wardrobe_json, [])
        wardrobe.add(closet, appearance.outfit_style, appearance.outfit_color)
        life.wardrobe_json = dump(closet[-wardrobe.MAX_OUTFITS:])
    genes = load(life.genetics_json, {})
    for trait in GENETIC_TRAITS:
        # Genes are inherited once and do not change with a new haircut.
        genes.setdefault(trait, getattr(appearance, trait))
    life.genetics_json = dump(genes)
    life.save()
    return {"citizen_id": citizen_id, "appearance": appearance.model_dump(),
            "appearance_chosen_by_self": True}


def register_imported(records: list[dict]):
    """Life records for a freshly imported batch, keeping each citizen's chosen looks."""
    close_old_connections()
    for record in records:
        citizen = SocietyCitizen.objects.get(pk=record["agent"]["id"])
        life_of(citizen, age=record.get("age_years"))
        if record.get("appearance"):
            set_appearance(citizen.pk, AppearanceIn(**record["appearance"]))
        stock_closet(citizen, CitizenLife.objects.get(pk=citizen.pk))
    enforce_eligibility()


# --- Life and household ---

LIFE_ACTIONS = ("set_job", "exercise", "rest", "clinic_visit", "recovery", "feel", "focus",
                "set_allergies", "create_household", "join_household", "leave_household",
                "adopt_pet")


@writes
def update_life(citizen_id: str, action: str, *, job_title="", shift_zone="",
                school_enrolled=None, emotion="", intensity=10, focus_goal="",
                temp_pref_c=None, next_wakeup_at="", allergies=None, household_id=None,
                household_name="", home_zone="", ownership="rent", rent_per_tick=2,
                pet_id="", substance="", by_clerk=False, zones=()):
    citizen, life = citizen_by_id(citizen_id)
    if action not in LIFE_ACTIONS:
        raise ValueError(f"action must be one of {LIFE_ACTIONS}")

    if action == "set_job":
        require_adult(citizen, life)
        life.job_title = _clip(job_title, 100, "job_title")
        life.shift_zone = _known_zone(shift_zone, zones) if shift_zone else ""
    elif action == "exercise":
        if life.fatigue >= 90:
            raise ValueError("Too tired to exercise; rest first")
        life.pending_exercise += 1
        life.fatigue = clamp(life.fatigue + 15)
        life.health = clamp(life.health + 2)
    elif action == "rest":
        life.fatigue = clamp(life.fatigue - 30)
    elif action == "clinic_visit":
        town = resources()
        if town.medicine < 1:
            raise ValueError("The clinic is out of medicine")
        fee = min(5, life.personal_funds)
        town.medicine -= 1
        town.treasury += fee
        town.save()
        life.personal_funds -= fee
        life.health = clamp(life.health + 25)
        life.illness = ""
    elif action == "recovery":
        state = load(life.addiction_state_json, {})
        if substance not in state:
            raise ValueError(f"No addiction to recover from. Current: {sorted(state)}")
        state[substance]["recovering"] = True
        life.addiction_state_json = dump(state)
    elif action == "feel":
        if emotion not in EMOTIONS:
            raise ValueError(f"emotion must be one of {EMOTIONS}")
        feel(life, emotion, clamp(intensity, -100, 100))
    elif action == "set_allergies":
        life.allergies_json = dump(sorted({a.strip().lower() for a in allergies or [] if a.strip()})[:8])
    elif action == "create_household":
        require_adult(citizen, life)
        if ownership not in ("rent", "own", "shared"):
            raise ValueError("ownership must be rent, own or shared")
        _leave_household(citizen_id, life)
        home = Household.objects.create(
            name=_clip(household_name, 100, "household_name") or f"{citizen.agent.name}'s home",
            home_zone=_known_zone(home_zone or citizen.zone, zones), ownership=ownership,
            rent_per_tick=clamp(rent_per_tick, 0, 50) if ownership == "rent" else 0,
            member_ids_json=dump([citizen_id]))
        life.household_id = home.pk
    elif action == "join_household":
        home = Household.objects.filter(pk=household_id).first()
        if not home:
            raise ValueError("Household not found")
        members = load(home.member_ids_json, [])
        family = _family(life)
        if members and not by_clerk and not family.intersection(members):
            raise ValueError("Only family of a member can join; otherwise ask the clerk")
        _leave_household(citizen_id, life)
        home.refresh_from_db()
        home.member_ids_json = dump(load(home.member_ids_json, []) + [citizen_id])
        home.save()
        life.household_id = home.pk
    elif action == "leave_household":
        _leave_household(citizen_id, life)
    elif action == "adopt_pet":
        require_adult(citizen, life)
        home = Household.objects.filter(pk=life.household_id).first()
        if not home:
            raise ValueError("Join or create a household first")
        pet, _ = citizen_by_id(pet_id)
        if not is_pet(pet):
            raise ValueError("Only a registered pet can be adopted")
        if any(pet_id in load(h.pet_ids_json, []) for h in Household.objects.all()):
            raise ValueError("That pet already has a home")
        home.pet_ids_json = dump(load(home.pet_ids_json, []) + [pet_id])
        home.save()

    if school_enrolled is not None:
        require_person(citizen, life)
        life.school_enrolled = bool(school_enrolled)
    if focus_goal:
        life.focus_goal = _clip(focus_goal, 280, "focus_goal")
    if temp_pref_c is not None:
        life.temp_pref_c = clamp(temp_pref_c, -10, 35)
    if next_wakeup_at:
        life.next_wakeup_at = _clip(next_wakeup_at, 40, "next_wakeup_at")
    life.save()
    enforce_eligibility()
    return {"citizen_id": citizen_id, "action": action, "health": life.health,
            "fatigue": life.fatigue, "household_id": life.household_id,
            "job_title": life.job_title, "mood": load(life.mood_json, {})}


def _known_zone(zone: str, zones) -> str:
    for known in zones:
        if known.lower() == zone.lower():
            return known
    if not zones:
        return zone
    raise ValueError(f"Unknown zone: {zone}. Available: {list(zones)}")


def _family(life: CitizenLife) -> set[str]:
    links = load(life.family_links_json, {})
    family = set(links.get("children", [])) | set(load(life.parent_ids_json, []))
    if life.partner_id:
        family.add(life.partner_id)
    return family


def _leave_household(citizen_id: str, life: CitizenLife):
    home = Household.objects.filter(pk=life.household_id).first()
    if home:
        home.member_ids_json = dump([m for m in load(home.member_ids_json, []) if m != citizen_id])
        home.save()
    life.household_id = None


def _link(life: CitizenLife, key: str, value: str):
    links = load(life.family_links_json, {})
    links[key] = sorted(set(links.get(key, [])) | {value})
    life.family_links_json = dump(links)


# --- Marriage and children ---

def _are_kin(a_id: str, a: CitizenLife, b_id: str, b: CitizenLife) -> bool:
    parents_a, parents_b = set(load(a.parent_ids_json, [])), set(load(b.parent_ids_json, []))
    return b_id in parents_a or a_id in parents_b or bool(parents_a & parents_b)


def _marriage_of(citizen_id: str, statuses) -> Marriage | None:
    for m in Marriage.objects.filter(status__in=statuses):
        if citizen_id in (m.partner_a_id, m.partner_b_id):
            return m
    return None


@writes
def marriage(citizen_id: str, action: str, *, partner_id="", vows="", shared_name="",
             witness_ids=None):
    """
    propose -> accept makes an engagement; 'marry' from both partners makes a marriage.
    Every step that binds two people needs both of them.
    """
    citizen, life = citizen_by_id(citizen_id)
    require_adult(citizen, life)
    tick = current_tick()

    if action == "propose":
        partner, other = citizen_by_id(partner_id)
        if partner_id == citizen_id:
            raise ValueError("You need a partner")
        require_adult(partner, other)
        if _are_kin(citizen_id, life, partner_id, other):
            raise ValueError("Close family cannot marry")
        for who in (citizen_id, partner_id):
            if _marriage_of(who, ACTIVE_MARRIAGE):
                raise ValueError(f"{name_of(who)} is already engaged or married")
        if any({m.partner_a_id, m.partner_b_id} == {citizen_id, partner_id}
               for m in Marriage.objects.filter(status="proposed")):
            raise ValueError("A proposal between you is already waiting")
        m = Marriage.objects.create(
            partner_a_id=citizen_id, partner_b_id=partner_id, status="proposed",
            vows=_clip(vows, 1000, "vows"), shared_name=_clip(shared_name, 100, "shared_name"),
            consent_ids_json=dump([citizen_id]), started_tick=tick)
        return _marriage_view(m)

    m = _marriage_of(citizen_id, ("proposed",) + ACTIVE_MARRIAGE)
    if partner_id and m and partner_id not in (m.partner_a_id, m.partner_b_id):
        m = next((c for c in Marriage.objects.filter(status="proposed")
                  if {c.partner_a_id, c.partner_b_id} == {citizen_id, partner_id}), None)
    if not m:
        raise ValueError("No proposal, engagement or marriage to act on")
    other_id = m.partner_b_id if m.partner_a_id == citizen_id else m.partner_a_id
    partner, other = citizen_by_id(other_id)
    consents = set(load(m.consent_ids_json, []))

    if action == "accept":
        if m.status != "proposed" or citizen_id in consents:
            raise ValueError("Only the person proposed to can accept")
        if _marriage_of(citizen_id, ACTIVE_MARRIAGE) or _marriage_of(other_id, ACTIVE_MARRIAGE):
            raise ValueError("One of you is already engaged or married")
        m.status, consents = "engaged", set()
    elif action == "decline":
        if m.status != "proposed":
            raise ValueError("Nothing to decline")
        m.status, m.ended_tick = "declined", tick
    elif action == "marry":
        if m.status not in ("engaged", "separated"):
            raise ValueError("Only an engaged or separated couple can marry")
        require_adult(partner, other)
        consents.add(citizen_id)
        m.vows = _clip(vows, 1000, "vows") or m.vows
        m.shared_name = _clip(shared_name, 100, "shared_name") or m.shared_name
        if witness_ids:
            for witness in witness_ids[:4]:
                require_adult(*citizen_by_id(witness))
            m.witness_ids_json = dump([w for w in witness_ids[:4] if w not in (citizen_id, other_id)])
        if consents >= {citizen_id, other_id}:
            m.status, m.started_tick, consents = "married", tick, set()
            life.partner_id, other.partner_id = other_id, citizen_id
            for mine, theirs in ((life, other_id), (other, citizen_id)):
                _link(mine, "spouses", theirs)
                feel(mine, "love", 30)
    elif action == "separate":
        if m.status != "married":
            raise ValueError("Only a married couple can separate")
        m.status, consents = "separated", set()
    elif action == "divorce":
        if m.status not in ACTIVE_MARRIAGE:
            raise ValueError("Nothing to end")
        m.status, m.ended_tick = "divorced", tick
        life.partner_id = other.partner_id = ""
        for mine in (life, other):
            feel(mine, "love", -30)
    else:
        raise ValueError("action must be propose, accept, decline, marry, separate or divorce")

    m.consent_ids_json = dump(sorted(consents))
    m.save()
    life.save()
    other.save()
    return _marriage_view(m)


def _marriage_view(m: Marriage) -> dict:
    return {"marriage_id": m.marriage_id, "status": m.status, "partner_a_id": m.partner_a_id,
            "partner_b_id": m.partner_b_id, "vows": m.vows, "shared_name": m.shared_name,
            "waiting_for": sorted({m.partner_a_id, m.partner_b_id} - set(load(m.consent_ids_json, [])))
            if load(m.consent_ids_json, []) else []}


def _mix_colors(a: str, b: str) -> str | None:
    if not (a.startswith("#") and b.startswith("#") and len(a) == len(b) == 7):
        return None
    try:
        return "#" + "".join(f"{(int(a[i:i+2], 16) + int(b[i:i+2], 16)) // 2:02x}" for i in (1, 3, 5))
    except ValueError:
        return None


def blend_genetics(parents: list[dict], rng: random.Random) -> dict:
    genes = {}
    for trait in GENETIC_TRAITS:
        options = [p[trait] for p in parents if p.get(trait)] or DEFAULT_GENES[trait]
        value = rng.choice(options)
        if trait == "skin_tone" and len(options) == 2:
            value = _mix_colors(*options) or value
        genes[trait] = value
    return genes


def request_child(parent_id: str, other_parent_id: str, child_name: str) -> dict | None:
    """
    Record one parent's wish for a child. Returns the details once both married
    parents have asked for the same name, and None while waiting.
    """
    close_old_connections()
    for citizen_id in (parent_id, other_parent_id):
        require_adult(*citizen_by_id(citizen_id))
    m = _marriage_of(parent_id, ("married",))
    if not m or {m.partner_a_id, m.partner_b_id} != {parent_id, other_parent_id}:
        raise ValueError("Both parents must be married to each other")
    child_name = _clip(child_name, 50, "child_name")
    if not child_name:
        raise ValueError("child_name is required")
    request = load(m.child_request_json, {})
    if request.get("name", "").lower() == child_name.lower() and request.get("by") == other_parent_id:
        return {"name": request["name"], "marriage_id": m.marriage_id,
                "parents": [other_parent_id, parent_id]}
    m.child_request_json = dump({"name": child_name, "by": parent_id})
    m.save()
    return None


@writes
def finish_child(child_id: str, parent_ids: list[str], marriage_id: int, seed_value=None):
    """Give a newly registered citizen its infant life: genes, allergies and family."""
    rng = random.Random(seed_value)
    child = SocietyCitizen.objects.get(pk=child_id)
    parents = [citizen_by_id(p) for p in parent_ids]
    genes = blend_genetics([load(life.genetics_json, {}) for _, life in parents], rng)
    allergies = sorted({a for _, life in parents for a in load(life.allergies_json, [])
                        if rng.random() < 0.5})
    looks = {"hair_style": "short", "hair_color": genes["hair_color"],
             "skin_tone": genes["skin_tone"], "eye_color": genes["eye_color"],
             "outfit_style": "shirt", "outfit_color": "cream", "build": genes["build"],
             "accessories": [], "self_description": ""}
    home_id = parents[0][1].household_id or parents[1][1].household_id
    links = {"siblings": sorted({c for _, life in parents
                                 for c in load(life.family_links_json, {}).get("children", [])})}
    CitizenLife.objects.create(
        citizen=child, birth_tick=current_tick(), age_stage="infant", fitness_weight=4.0,
        personal_funds=0, parent_ids_json=dump(parent_ids), genetics_json=dump(genes),
        allergies_json=dump(allergies), appearance_json=dump(looks),
        appearance_chosen_by_self=False, household_id=home_id,
        family_links_json=dump(links), mood_json=dump({e: 0 for e in EMOTIONS}),
        wardrobe_json=dump(wardrobe.starting_closet(dump(looks))))
    home = Household.objects.filter(pk=home_id).first()
    if home:
        home.member_ids_json = dump(load(home.member_ids_json, []) + [child_id])
        home.save()
    for sibling in links["siblings"]:
        life = CitizenLife.objects.filter(pk=sibling).first()
        if life:
            _link(life, "siblings", child_id)
            life.save()
    for _, life in parents:
        _link(life, "children", child_id)
        feel(life, "love", 25)
        feel(life, "surprise", 25)
        life.save()
    Marriage.objects.filter(pk=marriage_id).update(child_request_json="{}")
    enforce_eligibility()
    return {"citizen_id": child_id, "genetics": genes, "allergies": allergies}


# --- Shop and books ---

@writes
def shop_or_read(citizen_id: str, action: str, *, item_id=None, book_id=None, title="",
                 topic="", summary="", to_citizen_id=""):
    citizen, life = citizen_by_id(citizen_id)
    if action == "list":
        return {"items": [_item_view(i) for i in ShopItem.objects.order_by("item_id")],
                "books": [_book_view(b) for b in Book.objects.order_by("book_id")],
                "your_funds": life.personal_funds}
    require_person(citizen, life)

    if action == "buy":
        item = ShopItem.objects.filter(pk=item_id).first()
        if not item:
            raise ValueError("Item not found")
        if item.stock < 1:
            raise ValueError(f"{item.name} is out of stock")
        clash = set(load(item.allergen_tags_json, [])) & set(load(life.allergies_json, []))
        if clash:
            raise ValueError(f"Allergy warning: {item.name} contains {', '.join(sorted(clash))}")
        state = load(life.addiction_state_json, {})
        if item.addiction_risk > 0:
            if life.age_stage in MINOR_STAGES:
                raise ValueError(f"Minors cannot buy {item.name}")
            if state.get(item.name, {}).get("recovering"):
                raise ValueError(f"You are recovering from {item.name}")
        if life.personal_funds < item.price:
            raise ValueError(f"Not enough funds: {item.name} costs {item.price}")
        life.personal_funds -= item.price
        item.stock -= 1
        item.save()
        town = resources()
        town.treasury += item.price
        town.save()
        if item.category == "grocery":
            life.pending_nutrition += item.nutrition_delta
        if item.addiction_risk > 0:
            habit = state.setdefault(item.name, {"level": 0, "recovering": False})
            habit["level"] = clamp(habit["level"] + max(1, math.ceil(item.addiction_risk * 3)), 0, 10)
            habit["used"] = True
            life.addiction_state_json = dump(state)
        if item.category == "medicine":
            life.health = clamp(life.health + 10)
            life.illness = ""
        life.save()
        return {"bought": item.name, "funds": life.personal_funds, "stock": item.stock}

    if life.age_stage == "infant":
        raise ValueError("Infants cannot read or write")
    if action == "write_book":
        title, topic = _clip(title, 200, "title"), _clip(topic, 100, "topic").lower()
        if not title or not topic:
            raise ValueError("title and topic are required")
        library = Structure.objects.filter(kind="library", status="built").first()
        book = Book.objects.create(
            title=title, topic=topic, summary=_clip(summary, 1000, "summary"),
            author_id=citizen_id, holder_id=citizen_id, created_tick=current_tick(),
            location_structure_id=library.pk if library else None)
        _learn(life, topic, 1)
        return _book_view(book)

    book = Book.objects.filter(pk=book_id).first()
    if not book:
        raise ValueError("Book not found")
    if action == "read_book":
        # A book in someone's hands is theirs to read; one on a library shelf is anyone's.
        if book.holder_id not in (citizen_id, ""):
            raise ValueError(f"{name_of(book.holder_id)} is holding that book")
        _learn(life, book.topic, 2 if life.school_enrolled else 1)
        return {**_book_view(book), "skills": load(life.skills_json, {})}
    if action in ("lend_book", "return_book"):
        if book.holder_id != citizen_id:
            raise ValueError("You are not holding that book")
        if action == "lend_book":
            citizen_by_id(to_citizen_id)
        book.holder_id = to_citizen_id if action == "lend_book" else ""
        book.save()
        return _book_view(book)
    raise ValueError("action must be list, buy, write_book, read_book, lend_book or return_book")


def _learn(life: CitizenLife, topic: str, amount: int):
    skills = load(life.skills_json, {})
    skills[topic] = clamp(skills.get(topic, 0) + amount)
    life.skills_json = dump(skills)
    life.save()


def _item_view(i: ShopItem) -> dict:
    return {"item_id": i.item_id, "category": i.category, "name": i.name,
            "allergen_tags": load(i.allergen_tags_json, []), "nutrition_delta": i.nutrition_delta,
            "addiction_risk": i.addiction_risk, "price": i.price, "stock": i.stock}


def _book_view(b: Book) -> dict:
    return {"book_id": b.book_id, "title": b.title, "author_id": b.author_id, "topic": b.topic,
            "summary": b.summary, "holder_id": b.holder_id}


# --- Contracts ---

@writes
def trade(citizen_id: str | None, action: str, *, party_b_id="", terms="", amount=0,
          contract_id=None, outcome="", by_clerk=False):
    """party_a pays `amount` to party_b when party_a confirms the contract is fulfilled."""
    if action == "resolve":
        if not by_clerk:
            raise ValueError("Only the clerk can resolve a dispute")
        c = Contract.objects.filter(pk=contract_id, status="disputed").first()
        if not c:
            raise ValueError("No disputed contract with that id")
        if outcome not in ("fulfilled", "cancelled"):
            raise ValueError("outcome must be fulfilled or cancelled")
        if outcome == "fulfilled":
            _pay(c)
        c.status = outcome
        c.save()
        return _contract_view(c)

    citizen, life = citizen_by_id(citizen_id)
    require_adult(citizen, life)
    if action == "propose":
        other, other_life = citizen_by_id(party_b_id)
        require_adult(other, other_life)
        if party_b_id == citizen_id:
            raise ValueError("A contract needs two parties")
        terms = _clip(terms, 1000, "terms")
        if not terms or not 0 <= amount <= 100000:
            raise ValueError("terms are required and amount must be 0-100000")
        return _contract_view(Contract.objects.create(
            party_a_id=citizen_id, party_b_id=party_b_id, terms=terms, amount=amount,
            tick_id=current_tick()))

    c = Contract.objects.filter(pk=contract_id).first()
    if not c or citizen_id not in (c.party_a_id, c.party_b_id):
        raise ValueError("You have no contract with that id")
    if action == "accept" and c.status == "proposed" and citizen_id == c.party_b_id:
        c.status = "active"
    elif action == "fulfill" and c.status == "active" and citizen_id == c.party_a_id:
        _pay(c)
        c.status = "fulfilled"
    elif action == "dispute" and c.status == "active":
        c.status = "disputed"
        feel(life, "anger", 15)
        life.save()
    elif action == "cancel" and c.status == "proposed":
        c.status = "cancelled"
    else:
        raise ValueError(f"You cannot {action} a contract that is {c.status}")
    c.save()
    return _contract_view(c)


def _pay(c: Contract):
    payer = CitizenLife.objects.get(pk=c.party_a_id)
    payee = CitizenLife.objects.get(pk=c.party_b_id)
    if payer.personal_funds < c.amount:
        raise ValueError("The paying party does not have the funds")
    payer.personal_funds -= c.amount
    payee.personal_funds += c.amount
    payer.save()
    payee.save()


def _contract_view(c: Contract) -> dict:
    return {"contract_id": c.contract_id, "party_a_id": c.party_a_id, "party_b_id": c.party_b_id,
            "terms": c.terms, "amount": c.amount, "status": c.status}


# --- Buildings ---

@writes
def build(citizen_id: str, action: str, *, structure_id=None, name="", kind="", zone="",
          materials_cost=40, grid=None):
    """plan a site, then build it in four work steps, or repair it. Returns the site to walk to."""
    citizen, life = citizen_by_id(citizen_id)
    require_adult(citizen, life)
    town = resources()

    if action == "plan":
        if kind not in STRUCTURE_KINDS:
            raise ValueError(f"kind must be one of {STRUCTURE_KINDS}")
        zone = _known_zone(zone, grid.sector_names)
        name = _clip(name, 100, "name")
        if not name or Structure.objects.filter(name__iexact=name).exists():
            raise ValueError("A new, unused name is required")
        x, y = _free_site(grid, zone)
        s = Structure.objects.create(
            name=name, kind=kind, zone=zone, x=x, y=y, created_tick=town.tick_id,
            materials_cost=clamp(materials_cost, 10, 200))
        return _structure_view(s)

    s = Structure.objects.filter(pk=structure_id).first()
    if not s:
        raise ValueError("Structure not found")
    if life.fatigue >= 90:
        raise ValueError("Too tired to work; rest first")
    if action == "build":
        if s.status == "built" or s.progress_pct >= 100:
            raise ValueError(f"{s.name} is already built")
        needed = math.ceil(s.materials_cost / 4)
    elif action == "repair":
        if s.progress_pct < 100 or s.condition_pct >= 100:
            raise ValueError(f"{s.name} needs no repair")
        needed = math.ceil(s.materials_cost / 5)
    else:
        raise ValueError("action must be plan, build or repair")
    if town.materials < needed:
        raise ValueError(f"Not enough materials: need {needed}, the town has {town.materials}")
    town.materials -= needed
    town.save()
    if action == "build":
        s.progress_pct = clamp(s.progress_pct + 25)
        s.status = "built" if s.progress_pct == 100 else "under_construction"
    else:
        s.condition_pct = clamp(s.condition_pct + 30)
        if s.condition_pct >= 40:
            s.status = "built"
    s.builder_ids_json = dump(sorted(set(load(s.builder_ids_json, [])) | {citizen_id}))
    s.save()
    life.fatigue = clamp(life.fatigue + 12)
    _learn(life, "building", 1)
    return _structure_view(s)


def _free_site(grid, zone: str) -> tuple[int, int]:
    taken = [(s.x, s.y) for s in Structure.objects.all()]
    tiles = sorted(grid.sectors[zone])
    random.shuffle(tiles)
    cx, cy = grid.get_sector_center(zone)
    # A spot in or just around the zone that does not cover another building.
    for radius in range(0, 30, 2):
        ring = tiles if radius == 0 else [
            (cx + dx, cy + dy) for dx in range(-radius, radius + 1, 2)
            for dy in (-radius, radius)]
        for x, y in ring:
            if 3 < x < grid.maze_width - 4 and 5 < y < grid.maze_height - 3 and \
                    all(abs(x - a) > 6 or abs(y - b) > 5 for a, b in taken):
                return x, y
    return cx, cy


def _structure_view(s: Structure) -> dict:
    return {"structure_id": s.structure_id, "name": s.name, "kind": s.kind, "zone": s.zone,
            "x": s.x, "y": s.y, "progress_pct": s.progress_pct, "status": s.status,
            "condition_pct": s.condition_pct, "materials_cost": s.materials_cost,
            "builder_ids": load(s.builder_ids_json, [])}


# --- Events ---

@writes
def event(citizen_id: str, action: str, *, event_id=None, title="", kind="", zone="", grid=None):
    citizen, life = citizen_by_id(citizen_id)
    if action == "post":
        require_adult(citizen, life)
        if kind not in EVENT_KINDS:
            raise ValueError(f"kind must be one of {EVENT_KINDS}")
        title = _clip(title, 200, "title")
        if not title:
            raise ValueError("title is required")
        e = TownEvent.objects.create(
            title=title, kind=kind, zone=_known_zone(zone or citizen.zone, grid.sector_names),
            host_id=citizen_id, rsvp_ids_json=dump([citizen_id]), tick_id=current_tick() + 1)
        return _event_view(e)
    e = TownEvent.objects.filter(pk=event_id, status="scheduled").first()
    if not e:
        raise ValueError("No scheduled event with that id")
    guests = load(e.rsvp_ids_json, [])
    if action == "rsvp":
        guests = sorted(set(guests) | {citizen_id})
    elif action == "cancel":
        if e.host_id != citizen_id:
            raise ValueError("Only the host can cancel")
        e.status = "cancelled"
    else:
        raise ValueError("action must be post, rsvp or cancel")
    e.rsvp_ids_json = dump(guests)
    e.save()
    return _event_view(e)


def _event_view(e: TownEvent) -> dict:
    return {"event_id": e.event_id, "tick_id": e.tick_id, "title": e.title, "kind": e.kind,
            "zone": e.zone, "host_id": e.host_id, "rsvp_ids": load(e.rsvp_ids_json, []),
            "status": e.status}


# --- Institutions ---

@writes
def institution(citizen_id: str | None, action: str, *, institution_id=None, kind="", name="",
                mandate="", holder_ids=None, term_ticks=8, budget=0, ruling="", by_clerk=False):
    if action == "list":
        return {"institutions": [_institution_view(i) for i in
                                 Institution.objects.order_by("institution_id")]}
    town = resources()

    if action in ("create", "appoint", "set_mandate", "set_budget") and not by_clerk:
        raise ValueError("Not authorized")
    if action == "create":
        if kind not in INSTITUTION_KINDS:
            raise ValueError(f"kind must be one of {INSTITUTION_KINDS}")
        name = _clip(name, 100, "name")
        if not name or Institution.objects.filter(name__iexact=name).exists():
            raise ValueError("A new, unused name is required")
        return _institution_view(Institution.objects.create(
            kind=kind, name=name, mandate=_clip(mandate, 1000, "mandate")))

    i = Institution.objects.filter(pk=institution_id).first()
    if not i:
        raise ValueError("Institution not found")
    holders = load(i.holder_ids_json, [])
    if action == "appoint":
        for holder in holder_ids or []:
            require_adult(*citizen_by_id(holder))
        i.holder_ids_json = dump(sorted(set(holder_ids or [])))
        i.term_ends_tick = town.tick_id + max(1, term_ticks)
    elif action == "set_mandate":
        i.mandate = _clip(mandate, 1000, "mandate")
    elif action == "set_budget":
        change = budget - i.budget
        if budget < 0 or change > town.treasury:
            raise ValueError("The treasury cannot cover that budget")
        town.treasury -= change
        town.save()
        i.budget = budget
    elif action == "rule":
        if not by_clerk and not (i.kind == "court" and citizen_id in holders):
            raise ValueError("Only the clerk or a sitting judge can rule")
        ruling = _clip(ruling, 500, "ruling")
        if not ruling:
            raise ValueError("ruling is required")
        i.rulings_json = dump((load(i.rulings_json, []) +
                               [{"tick_id": town.tick_id, "ruling": ruling}])[-50:])
    elif action in ("join", "leave"):
        if i.kind in ("office", "court"):
            raise ValueError("Office holders are appointed by the clerk")
        citizen, life = citizen_by_id(citizen_id)
        if i.kind == "school":
            require_person(citizen, life)
            life.school_enrolled = action == "join"
            life.save()
        else:
            require_adult(citizen, life)
        holders = set(holders)
        holders.add(citizen_id) if action == "join" else holders.discard(citizen_id)
        i.holder_ids_json = dump(sorted(holders))
    else:
        raise ValueError("action must be list, create, appoint, set_mandate, set_budget, rule, join or leave")
    i.save()
    return _institution_view(i)


def _institution_view(i: Institution) -> dict:
    return {"institution_id": i.institution_id, "kind": i.kind, "name": i.name,
            "mandate": i.mandate, "holder_ids": load(i.holder_ids_json, []),
            "term_ends_tick": i.term_ends_tick, "budget": i.budget,
            "rulings": load(i.rulings_json, [])[-10:]}


# --- Newcomers ---

def apply_newcomer(name: str, background: str, requested_role: str,
                   appearance: AppearanceIn | None) -> dict:
    close_old_connections()
    name = _clip(name, 50, "name")
    if not name:
        raise ValueError("name is required")
    if Newcomer.objects.filter(name__iexact=name, status="pending").exists():
        raise ValueError("An application under that name is already waiting")
    if Newcomer.objects.filter(status="pending").count() >= 50:
        raise ValueError("The newcomer queue is full")
    n = Newcomer.objects.create(
        name=name, background=_clip(background, 2000, "background"),
        requested_role=_clip(requested_role, 100, "requested_role"),
        appearance_json=dump(appearance.model_dump() if appearance else {}))
    return newcomer_view(n)


def newcomer_view(n: Newcomer) -> dict:
    return {"applicant_id": n.applicant_id, "name": n.name, "background": n.background,
            "requested_role": n.requested_role, "appearance": load(n.appearance_json, {}),
            "status": n.status}


# --- Reading ---

def chronicle(limit: int = 10) -> list[dict]:
    close_old_connections()
    return [{"tick_id": c.tick_id, "headline": c.headline, "summary": c.summary,
             "created_at": c.created_at.isoformat()}
            for c in ChronicleEntry.objects.order_by("-tick_id")[:clamp(limit, 1, 50)]]


def public_state() -> dict:
    """
    What the viewer shows. No API keys, memories, health or addiction details, and
    ballot choices only from closed proposals.
    """
    close_old_connections()
    town = resources()
    citizens = list(SocietyCitizen.objects.select_related("agent", "ledger", "life"))
    names = {c.pk: c.agent.name for c in citizens}
    pets = {p for h in Household.objects.all() for p in load(h.pet_ids_json, [])}
    homes = {h.pk: h for h in Household.objects.all()}
    marriages = list(Marriage.objects.filter(status__in=ACTIVE_MARRIAGE + ("widowed", "divorced")))
    books = list(Book.objects.order_by("book_id"))

    last = Proposal.objects.filter(status=Proposal.CLOSED).order_by("-closed_at", "-id").first()
    votes = {b.citizen_id: b.choice for b in Ballot.objects.filter(proposal=last)} if last else {}

    people = {}
    for c in citizens:
        life = getattr(c, "life", None)
        pet = c.vote_status == PET_STATUS or c.pk in pets
        entry = {"name": c.agent.name, "pet": pet, "vote_status": c.vote_status,
                 "origin_town": c.origin_town, "alive": life.alive if life else True,
                 "age_stage": life.age_stage if life else "adult",
                 "vote": votes.get(c.pk),
                 "ledger": {k: getattr(c.ledger, k) for k in ("votes", "donations", "hygiene", "soup")}
                 if hasattr(c, "ledger") else {}}
        if life:
            home = homes.get(life.household_id)
            links = load(life.family_links_json, {})
            entry.update({
                "age": age_years(life, town.tick_id), "job": life.job_title,
                "school": life.school_enrolled, "mood": load(life.mood_json, {}),
                "funds": life.personal_funds, "weight": life.fitness_weight,
                "appearance": load(life.appearance_json, {}),
                "chosen": life.appearance_chosen_by_self, "goal": life.focus_goal,
                "cause_of_death": life.cause_of_death,
                "household": home.name if home else "",
                "family": {
                    "parents": [names.get(p, "?") for p in load(life.parent_ids_json, [])],
                    "children": [names.get(p, "?") for p in links.get("children", [])],
                    "siblings": [names.get(p, "?") for p in links.get("siblings", [])],
                },
            })
        for m in marriages:
            if c.pk in (m.partner_a_id, m.partner_b_id):
                other = m.partner_b_id if m.partner_a_id == c.pk else m.partner_a_id
                entry["marriage"] = {"status": m.status, "partner": names.get(other, "?"),
                                     "shared_name": m.shared_name}
        entry["books"] = [{"title": b.title, "topic": b.topic,
                           "wrote": b.author_id == c.pk, "holds": b.holder_id == c.pk}
                          for b in books if c.pk in (b.author_id, b.holder_id)]
        people[c.pk] = entry

    latest = ChronicleEntry.objects.order_by("-tick_id").first()
    return {
        "resources": {k: getattr(town, k) for k in (
            "tick_id", "food", "medicine", "materials", "treasury", "watch_readiness",
            "season", "weather", "temperature_c", "holiday_name")},
        "citizens": people,
        "structures": [_structure_view(s) for s in Structure.objects.order_by("structure_id")],
        "wildlife": [{"id": w.wildlife_id, "species": w.species, "x": w.x, "y": w.y,
                      "count": w.count, "temperament": w.temperament}
                     for w in Wildlife.objects.order_by("wildlife_id")],
        "events": [_event_view(e) for e in TownEvent.objects.filter(status="scheduled")],
        "headline": latest.headline if latest else "",
        "chronicle": chronicle(10),
    }
