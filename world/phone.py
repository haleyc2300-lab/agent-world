"""
Phones, the social feed, closets and voter registration.

Everything here is synchronous; call it through sync_to_async. Functions raise
ValueError with a message safe to show the caller.
"""
import re

from django.db import close_old_connections

from world import commons, curriculum, looks, society, town, wardrobe
from world.models import (
    ChronicleEntry, CitizenLife, PhoneMessage, SocialPost, SocietyCitizen, VoterRegistration,
)
from world.society import ELIGIBLE

MESSAGE_KINDS = ("text", "call")
MAX_TEXT = 1000
MAX_POST = 500
MAX_CALL_SECONDS = 24 * 60 * 60
HISTORY_LIMIT = 50


def _phone_user(citizen_id: str):
    citizen, life = town.citizen_by_id(citizen_id)
    town.require_person(citizen, life)
    if life.age_stage == "infant":
        raise ValueError(f"{citizen.agent.name} is too young to use a phone")
    return citizen, life


# --- Texts and calls ---

@town.writes
def send(from_id: str, to_id: str, kind: str, body: str = "", duration_sec: int = 0) -> dict:
    if kind not in MESSAGE_KINDS:
        raise ValueError(f"kind must be one of {MESSAGE_KINDS}")
    if from_id == to_id:
        raise ValueError("You cannot text or call yourself")
    sender, _ = _phone_user(from_id)
    receiver, _ = _phone_user(to_id)
    body = town._clip(body, MAX_TEXT, "body")
    if kind == "text":
        if not body:
            raise ValueError("A text needs a body")
        if duration_sec:
            raise ValueError("duration_sec is only for calls")
    elif not 0 <= duration_sec <= MAX_CALL_SECONDS:
        raise ValueError(f"duration_sec must be 0-{MAX_CALL_SECONDS}")
    message = PhoneMessage.objects.create(
        tick_id=town.current_tick(), kind=kind, from_id=from_id, to_id=to_id, body=body,
        duration_sec=duration_sec)
    return _message_view(message, {from_id: sender.agent.name, to_id: receiver.agent.name})


def _message_view(m: PhoneMessage, names: dict) -> dict:
    return {"msg_id": m.msg_id, "tick_id": m.tick_id, "kind": m.kind, "from_id": m.from_id,
            "from_name": names.get(m.from_id, "?"), "to_id": m.to_id,
            "to_name": names.get(m.to_id, "?"), "body": m.body, "duration_sec": m.duration_sec,
            "created_at": m.created_at.isoformat()}


# --- Social feed ---

@town.writes
def post(citizen_id: str, action: str, *, body: str = "", post_id: int | None = None) -> dict:
    citizen, _ = _phone_user(citizen_id)
    if action == "create":
        body = town._clip(body, MAX_POST, "body")
        if not body:
            raise ValueError("A post needs a body")
        item = SocialPost.objects.create(
            tick_id=town.current_tick(), author_id=citizen_id, body=body)
    elif action == "like":
        item = SocialPost.objects.filter(pk=post_id).first()
        if not item:
            raise ValueError("Post not found")
        likes = town.load(item.likes_json, [])
        if citizen_id not in likes:
            item.likes_json = town.dump(likes + [citizen_id])
            item.save(update_fields=["likes_json"])
    else:
        raise ValueError("action must be create or like")
    return _post_view(item, _names())


def _post_view(p: SocialPost, names: dict) -> dict:
    likes = town.load(p.likes_json, [])
    return {"post_id": p.post_id, "tick_id": p.tick_id, "author_id": p.author_id,
            "author_name": names.get(p.author_id, "?"), "body": p.body, "likes_json": likes,
            "liked_by": [names.get(i, "?") for i in likes], "created_at": p.created_at.isoformat()}


# --- Closet ---

def closet_of(life: CitizenLife, pet: bool = False) -> list[dict]:
    """The stored closet, or the starting one for a resident who has none saved yet."""
    if life.wardrobe_json is None:
        return town.own_closet(life, pet)
    return town.load(life.wardrobe_json, [])


def _active_outfit(life: CitizenLife, closet: list[dict]) -> dict | None:
    look = town.load(life.appearance_json, {})
    return wardrobe.find(closet, look) if look.get("outfit_style") else None


@town.writes
def swap_outfit(citizen_id: str, action: str, *, outfit_id: int | None = None,
                outfit_style: str = "", outfit_color: str = "", name: str = "") -> dict:
    citizen, life = town.citizen_by_id(citizen_id)
    town.require_person(citizen, life)
    closet = closet_of(life)
    minor = life.age_stage in town.MINOR_STAGES
    item = outfit_style.strip().lower()
    if action == "add" and item in ("coat_hook", "extra_socks"):
        label = town._clip(name, 60, "name")
        if minor:
            looks.check_minor_text(label)
        wardrobe.add_item(closet, item, label)
    elif action == "add":
        style = outfit_style.strip().lower()
        style = town._clip(style, 80, "outfit_style")
        color = town._clip(outfit_color, 40, "outfit_color").lower()
        if not style:
            raise ValueError("outfit_style is required")
        if minor:
            looks.check_minor_outfit(style)
            looks.check_minor_text(color, name)
        if not wardrobe.find(closet, {"outfit_style": style, "outfit_color": color}) \
                and len(closet) >= wardrobe.MAX_OUTFITS:
            raise ValueError(f"A closet holds {wardrobe.MAX_OUTFITS} outfits")
        wardrobe.add(closet, style, color, town._clip(name, 60, "name"))
    elif action == "equip":
        outfit = next((o for o in closet if o.get("outfit_id") == outfit_id), None)
        if not outfit or outfit.get("item"):
            raise ValueError("You do not own an outfit with that outfit_id")
        if minor:
            looks.check_minor_outfit(outfit["outfit_style"])
        look = town.load(life.appearance_json, {})
        look.update(outfit_style=outfit["outfit_style"], outfit_color=outfit["outfit_color"])
        life.appearance_json = town.dump(look)
    else:
        raise ValueError("action must be add or equip")
    life.wardrobe_json = town.dump(closet)
    life.save(update_fields=["wardrobe_json", "appearance_json"])
    return {"citizen_id": citizen_id, "action": action, "wardrobe_json": closet,
            "active_outfit": _active_outfit(life, closet)}


# --- Voter registration ---

def voter_status(citizen: SocietyCitizen, life: CitizenLife | None) -> dict:
    """registered, not_registered, or the reason this resident cannot register."""
    registration = VoterRegistration.objects.filter(pk=citizen.pk).first()
    if town.is_pet(citizen):
        status = town.PET_STATUS
    elif life and not life.alive:
        status = town.DEAD_STATUS
    elif life and life.age_stage in town.MINOR_STAGES:
        status = town.MINOR_STATUS
    elif citizen.vote_status != ELIGIBLE:
        status = citizen.vote_status  # e.g. parked until they consent
    else:
        status = "registered" if registration else "not_registered"
    return {"status": status, "vote_status": citizen.vote_status,
            "registered_tick": registration.tick_id if status == "registered" else None}


@town.writes
def register_voter(citizen_id: str) -> dict:
    citizen, life = town.citizen_by_id(citizen_id)
    status = voter_status(citizen, life)["status"]
    if status not in ("registered", "not_registered"):
        raise ValueError(f"{citizen.agent.name} cannot register to vote: {status}")
    VoterRegistration.objects.get_or_create(
        citizen_id=citizen_id, defaults={"tick_id": town.current_tick()})
    return {"citizen_id": citizen_id, **voter_status(citizen, life)}


# --- Dossier ---

def _names() -> dict:
    return dict(SocietyCitizen.objects.values_list("agent_id", "agent__name"))


def _mentions(text: str, name: str, all_names: list[str]) -> bool:
    # "Felix" must not match a sentence about "Felix (Commonmere)" or "Felix Jr".
    for other in all_names:
        if other != name and name in other:
            text = text.replace(other, "")
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text) is not None


def dossier(citizen_id: str, engine) -> dict:
    """
    Everything on one resident's phone and record. Read only, and it never reads
    ballots, so open choices cannot leak through it.
    """
    close_old_connections()
    citizen = SocietyCitizen.objects.select_related("agent").filter(pk=citizen_id).first()
    if not citizen:
        raise ValueError("No society citizen with that citizen_id")
    life = CitizenLife.objects.filter(citizen=citizen).first() or CitizenLife(citizen=citizen)
    names = _names()
    closet = closet_of(life, town.is_pet(citizen))

    messages = (PhoneMessage.objects.filter(from_id=citizen_id)
                | PhoneMessage.objects.filter(to_id=citizen_id)).order_by("-msg_id")
    by_kind = {kind: [_message_view(m, names) for m in messages.filter(kind=kind)[:HISTORY_LIMIT]]
               for kind in MESSAGE_KINDS}
    posts = SocialPost.objects.order_by("-post_id")

    agent = engine.agents.get_by_id(citizen_id)
    residents = {a.id: a.name for a in list(engine.agents.agents.values())}
    scores = dict(agent.relationships) if agent else {}
    details = dict(agent.relationship_details) if agent else {}
    relationships = sorted((
        {"citizen_id": other, "name": residents.get(other, other), "score": scores.get(other, 0),
         "trust": details.get(other, {}).get("trust"),
         "attachment": details.get(other, {}).get("attachment"),
         "reason": details.get(other, {}).get("reason")}
        for other in scores.keys() | details.keys()), key=lambda r: (-r["score"], r["name"]))

    name, everyone = citizen.agent.name, list(residents.values())
    events = [e for e in list(engine._recent_events)
              if _mentions(e["description"], name, everyone)]
    history = [{"tick_id": entry.tick_id, "text": sentence.rstrip(".")}
               for entry in ChronicleEntry.objects.order_by("-tick_id")[:200]
               for sentence in entry.summary.split(". ")
               if _mentions(sentence, name, everyone)][:HISTORY_LIMIT]

    return {
        "citizen_id": citizen_id,
        "name": name,
        "metadata": society.ARRIVAL_NOTES,
        "civic": commons.civic_view(citizen),
        "education": curriculum.education(life),
        "appearance_json": town.load(life.appearance_json, {}),
        "appearance_chosen_by_self": bool(life.appearance_chosen_by_self),
        "growth_log": commons.public_growth(citizen_id),
        "health": life.health,
        "illness": life.illness,
        "fitness_weight": life.fitness_weight,
        "personal_funds": life.personal_funds,
        "relationships": relationships,
        "voter_registration": voter_status(citizen, life),
        "wardrobe_json": closet,
        "active_outfit": _active_outfit(life, closet),
        "texts": by_kind["text"],
        "phone_calls": by_kind["call"],
        "social_posts": [_post_view(p, names) for p in posts.filter(author_id=citizen_id)[:HISTORY_LIMIT]],
        "social_feed": [_post_view(p, names) for p in posts[:HISTORY_LIMIT]],
        "recent_events": events,
        "history": history,
    }
