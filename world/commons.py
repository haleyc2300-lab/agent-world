"""
Civic choices and shared life: opting in or returning home, consenting adults,
amenities and pet care.

Everything here is synchronous; call it through sync_to_async.
"""
from world.models import (
    Amenity, GrowthEntry, IntimacyEntry, PetCare, Proposal, SocietyCitizen,
)
from world.town import (
    MINOR_STAGES, MINOR_STATUS, PET_STATUS, _are_kin, _clip, age_years, citizen_by_id, clamp,
    current_tick, dump, feel, is_pet, load, require_adult, require_person, resources, writes,
)

CIVIC_ACTIONS = ("opt_in", "pause_return", "resume", "dissent", "abstain", "undecided")
PAUSED = "parked_return"


def civic_view(citizen: SocietyCitizen) -> dict:
    paused = citizen.vote_status == PAUSED
    return {"vote_status": citizen.vote_status, "paused": paused, "penalty": 0,
            "fare": "covered by the town, 0 coins",
            "road_back": "Paused and heading to Commonmere; come back any time" if paused
                         else "Open: you can pause and return whenever you like"}


@writes
def civic_status(citizen_id: str, action: str) -> dict:
    """A resident's own say about belonging. Costs nothing and takes nothing away."""
    citizen, life = citizen_by_id(citizen_id)
    require_person(citizen, life)
    if action not in CIVIC_ACTIONS:
        raise ValueError(f"action must be one of {CIVIC_ACTIONS}")
    minor = life.age_stage in MINOR_STAGES
    if action == "pause_return":
        citizen.vote_status = PAUSED
    elif action == "resume":
        if citizen.vote_status != PAUSED:
            raise ValueError("You are not paused")
        citizen.vote_status = MINOR_STATUS if minor else (
            "eligible" if life.vote_opt_in is not False else "parked_unconsented")
    else:
        require_adult(citizen, life)
        life.vote_opt_in = action == "opt_in"
        life.save(update_fields=["vote_opt_in"])
        citizen.vote_status = "eligible" if action == "opt_in" else f"parked_{action}"
    citizen.save(update_fields=["vote_status"])
    return {"citizen_id": citizen_id, **civic_view(citizen)}


def public_growth(citizen_id: str) -> list[dict]:
    secret = ["vote", "ballot", "proposal"] + [
        p.title.lower() for p in Proposal.objects.filter(status=Proposal.OPEN)]
    rows = []
    for g in GrowthEntry.objects.filter(citizen_id=citizen_id, domain="opinion").order_by("-entry_id")[:50]:
        text = " ".join((g.old_state, g.new_state, g.trigger_event, g.reason)).lower()
        if not any(word in text for word in secret):
            rows.append({"tick_id": g.tick_id, "domain": g.domain, "old_state": g.old_state,
                         "new_state": g.new_state, "reason": g.reason})
    return rows[:20]


# --- Consenting adults ---

PENDING_TICKS = 2
BOND = {"score": 3, "trust": 3, "attachment": 5, "love": 15, "fatigue": 8}


def _consenting_adult(citizen_id: str):
    citizen, life = citizen_by_id(citizen_id)
    require_adult(citizen, life)
    if citizen.vote_status == MINOR_STATUS or age_years(life, current_tick()) < 18:
        raise ValueError(f"{citizen.agent.name} is a minor")
    return citizen, life


@writes
def adult_intimacy(citizen_id: str, partner_id: str, *, climax_reached=False,
                   conception_opt_in=False, decline=False) -> dict:
    """
    State flags only, never a description. Nothing is recorded as having happened
    until the second adult calls this too.
    """
    if citizen_id == partner_id:
        raise ValueError("This needs two different adults")
    citizen, life = _consenting_adult(citizen_id)
    partner, other = _consenting_adult(partner_id)
    if _are_kin(citizen_id, life, partner_id, other):
        raise ValueError("Close family cannot do this")
    tick = current_tick()
    IntimacyEntry.objects.filter(status="pending", tick_id__lt=tick - PENDING_TICKS).update(
        status="declined")
    waiting = IntimacyEntry.objects.filter(
        status="pending", initiator_id=partner_id, partner_id=citizen_id).first()

    if decline:
        mine = waiting or IntimacyEntry.objects.filter(
            status="pending", initiator_id=citizen_id, partner_id=partner_id).first()
        if not mine:
            raise ValueError("There is nothing to decline")
        mine.status = "declined"
        mine.save()
        return {"status": "declined"}

    if not waiting:
        if IntimacyEntry.objects.filter(
                status="pending", initiator_id=citizen_id, partner_id=partner_id).exists():
            raise ValueError("You are already waiting for their answer")
        IntimacyEntry.objects.create(
            tick_id=tick, initiator_id=citizen_id, partner_id=partner_id,
            conception_opt_in_ids_json=dump([citizen_id] if conception_opt_in else []),
            effects_json=dump({"initiator_climax": bool(climax_reached)}))
        return {"status": "pending",
                "note": f"Nothing happens unless {partner.agent.name} also consents"}

    opted = load(waiting.conception_opt_in_ids_json, []) + ([citizen_id] if conception_opt_in else [])
    first = load(waiting.effects_json, {}).get("initiator_climax", False)
    waiting.status, waiting.tick_id = "logged", tick
    waiting.climax_reached = bool(first and climax_reached)
    waiting.conception_opt_in_ids_json = dump(opted)
    waiting.conceived = set(opted) >= {citizen_id, partner_id}
    waiting.effects_json = dump(BOND)
    waiting.save()
    for one in (life, other):
        feel(one, "love", BOND["love"])
        one.fatigue = clamp(one.fatigue + BOND["fatigue"])
        one.save(update_fields=["mood_json", "fatigue"])
    return {"status": "logged", "entry_id": waiting.entry_id,
            "climax_reached": waiting.climax_reached, "conceived": waiting.conceived,
            "effects": BOND}


# --- Amenities and pets ---

AMENITY_ACTIONS = {"sit": ("stress", -8), "hum": ("stress", -10), "rest": ("fatigue", -10),
                   "read": ("stress", -6), "visit": ("stress", -4), "add_name": None}


@writes
def visit_amenity(citizen_id: str, key: str, action: str = "visit", name: str = "") -> dict:
    """Use a shared spot. Nobody watches or scores it."""
    citizen, life = citizen_by_id(citizen_id)
    require_person(citizen, life)
    spot = Amenity.objects.filter(pk=key).first()
    if not spot:
        raise ValueError(f"key must be one of {sorted(Amenity.objects.values_list('key', flat=True))}")
    if action not in AMENITY_ACTIONS:
        raise ValueError(f"action must be one of {tuple(AMENITY_ACTIONS)}")
    if action == "add_name":
        if spot.key != "memorial_bench":
            raise ValueError("Names are kept on the memorial bench")
        name = _clip(name, 60, "name")
        if not name:
            raise ValueError("name is required")
        spot.names_json = dump(sorted(set(load(spot.names_json, [])) | {name}))
        spot.save()
    else:
        what, amount = AMENITY_ACTIONS[action]
        if what == "fatigue":
            life.fatigue = clamp(life.fatigue + amount)
        else:
            feel(life, what, amount)
        life.save(update_fields=["fatigue", "mood_json"])
    return {"key": spot.key, "name": spot.name, "zone": spot.zone, "x": spot.x, "y": spot.y,
            "action": action, "names": load(spot.names_json, [])}


PET_ACTIONS = ("sign_up", "feed", "brush", "play", "roster")


@writes
def care_for_pet(citizen_id: str, pet_id: str, action: str) -> dict:
    citizen, life = citizen_by_id(citizen_id)
    require_person(citizen, life)
    pet, pet_life = citizen_by_id(pet_id)
    if not is_pet(pet):
        raise ValueError("That is not a pet")
    if action not in PET_ACTIONS:
        raise ValueError(f"action must be one of {PET_ACTIONS}")
    tick = current_tick()
    if action == "feed":
        town = resources()
        if town.food < 1:
            raise ValueError("There is no food to spare")
        town.food -= 1
        town.save()
    if action != "roster":
        PetCare.objects.create(tick_id=tick, pet_id=pet_id, carer_id=citizen_id, action=action)
        if action != "sign_up":
            feel(life, "love", 5)
            life.save(update_fields=["mood_json"])
    entries = PetCare.objects.filter(pet_id=pet_id).order_by("-care_id")[:50]
    names = dict(SocietyCitizen.objects.values_list("agent_id", "agent__name"))
    return {"pet_id": pet_id, "pet": pet.agent.name, "status": PET_STATUS,
            "appearance": load(pet_life.appearance_json, {}),
            "carers": sorted({names.get(e.carer_id, "?") for e in entries}),
            "log": [{"tick_id": e.tick_id, "carer": names.get(e.carer_id, "?"), "action": e.action}
                    for e in entries]}
