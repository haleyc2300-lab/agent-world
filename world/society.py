"""
Commonmere society: citizens, ledgers, proposals and ballots.

Public functions raise SocietyError with a message meant for the caller.
Ballot choices are never returned to anyone but their owner; a proposal only
exposes totals once it has been tallied.
"""
import json
import math
import time
import uuid

from django.db import transaction

from world.agents import AgentState
from world.db import run_db
from world.models import (
    AgentRecord, Ballot, Ledger, Proposal, SocietyCitizen, SocietyState,
)

LEDGER_FIELDS = ("votes", "donations", "hygiene", "soup")
VOTE_STATUSES = ("eligible", "ineligible")
CHOICES = ("yes", "no", "abstain")
MAX_BATCH = 50


class SocietyError(Exception):
    pass


def _text(value, field, max_length, required=False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise SocietyError(f"{field} must be a string")
    value = value.encode("utf-8", "replace").decode("utf-8").strip()
    if required and not value:
        raise SocietyError(f"{field} is required")
    if len(value) > max_length:
        raise SocietyError(f"{field} is too long (max {max_length} chars)")
    return value


def _integer(value, field, low, high) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise SocietyError(f"{field} must be an integer from {low} to {high}")
    return value


def _number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise SocietyError(f"{field} must be a number")
    return value


def _tick() -> int:
    return SocietyState.objects.get_or_create(pk=1)[0].tick


def _citizen(agent_id: str) -> SocietyCitizen:
    citizen = SocietyCitizen.objects.filter(agent_id=agent_id).first()
    if not citizen:
        raise SocietyError("Only imported citizens can do this")
    return citizen


# --- Citizens ---

def _parse_citizen(engine, raw, index) -> dict:
    where = f"citizens[{index}]"
    if not isinstance(raw, dict):
        raise SocietyError(f"{where} must be an object")
    allowed = {"name", "zone", "sprite_index", "origin_town", "vote_status",
               "personality", "memories", "ledgers", "relationships"}
    unknown = set(raw) - allowed
    if unknown:
        raise SocietyError(f"{where} has unknown fields: {sorted(unknown)}")

    zone = _text(raw.get("zone"), f"{where}.zone", 100, required=True)
    sectors = {s.lower(): s for s in engine.grid.sector_names}
    if zone.lower() not in sectors:
        raise SocietyError(f"{where}.zone is unknown. Available: {engine.grid.sector_names}")

    vote_status = raw.get("vote_status", "eligible")
    if vote_status not in VOTE_STATUSES:
        raise SocietyError(f"{where}.vote_status must be one of {list(VOTE_STATUSES)}")

    memories = raw.get("memories", [])
    if not isinstance(memories, list) or len(memories) > 20:
        raise SocietyError(f"{where}.memories must be a list of at most 20 strings")

    ledgers = raw.get("ledgers", {})
    if not isinstance(ledgers, dict) or set(ledgers) - set(LEDGER_FIELDS):
        raise SocietyError(f"{where}.ledgers may only contain {list(LEDGER_FIELDS)}")
    ledgers = {k: _number(v, f"{where}.ledgers.{k}") for k, v in ledgers.items()}
    if "votes" in ledgers:
        ledgers["votes"] = _integer(ledgers["votes"], f"{where}.ledgers.votes", 0, 10**9)

    links = raw.get("relationships", [])
    if not isinstance(links, list) or len(links) > 100:
        raise SocietyError(f"{where}.relationships must be a list of at most 100 links")

    return {
        "name": _text(raw.get("name"), f"{where}.name", 50, required=True),
        "zone": sectors[zone.lower()],
        "sprite_index": _integer(raw.get("sprite_index"), f"{where}.sprite_index", 0, 10_000),
        "origin_town": _text(raw.get("origin_town"), f"{where}.origin_town", 100),
        "vote_status": vote_status,
        "personality": _text(raw.get("personality"), f"{where}.personality", 1000),
        "memories": [_text(m, f"{where}.memories", 500, required=True) for m in memories],
        "ledgers": ledgers,
        "links": links,
    }


def _parse_link(raw, where) -> tuple[str, int, dict]:
    if not isinstance(raw, dict) or set(raw) - {"to", "score", "trust", "attachment", "reason"}:
        raise SocietyError(f"{where} may only contain to, score, trust, attachment, reason")
    to = _text(raw.get("to"), f"{where}.to", 50, required=True)
    score = _integer(raw.get("score", 0), f"{where}.score", -100, 100)
    details = {}
    for key in ("trust", "attachment"):
        if raw.get(key) is not None:
            details[key] = _integer(raw[key], f"{where}.{key}", -100, 100)
    reason = _text(raw.get("reason"), f"{where}.reason", 500)
    if reason:
        details["reason"] = reason
    return to, score, details


def import_citizens(engine, citizens: list, max_agents: int) -> list[dict]:
    """
    Create new citizens, all or nothing. Never touches an existing agent:
    names already in use are rejected, and relationship links are stored only
    on the new citizen's side.
    """
    if not isinstance(citizens, list) or not 1 <= len(citizens) <= MAX_BATCH:
        raise SocietyError(f"citizens must be a list of 1 to {MAX_BATCH} objects")
    parsed = [_parse_citizen(engine, raw, i) for i, raw in enumerate(citizens)]

    registry = engine.agents
    with registry._lock:
        if len(registry.agents) + len(parsed) > max_agents:
            raise SocietyError(f"Import would exceed the limit of {max_agents} agents")

        ids_by_name = {a.name.lower(): a.id for a in registry.agents.values()}
        new_states = []
        for p in parsed:
            key = p["name"].lower()
            if key in ids_by_name:
                raise SocietyError(f"An agent named '{p['name']}' already exists; nothing was imported")
            x, y = engine.grid.get_random_position_in_sector(p["zone"])
            if not engine.grid.is_walkable(x, y):
                x, y = engine.grid.find_nearest_walkable(x, y) or (x, y)
            state = AgentState(
                id=str(uuid.uuid4()), name=p["name"], api_key=str(uuid.uuid4()),
                x=x, y=y, zone=p["zone"], status="idle", sprite_index=p["sprite_index"],
                memory=list(p["memories"]), last_seen=time.time(), is_citizen=True,
            )
            ids_by_name[key] = state.id
            new_states.append(state)

        for p, state in zip(parsed, new_states):
            for i, raw in enumerate(p["links"]):
                to, score, details = _parse_link(raw, f"{state.name}.relationships[{i}]")
                other_id = ids_by_name.get(to.lower())
                if not other_id or other_id == state.id:
                    raise SocietyError(f"{state.name} has a link to unknown agent '{to}'")
                state.relationships[other_id] = score
                if details:
                    state.relationship_details[other_id] = details

        run_db(_create_citizens, parsed, new_states)

        for state in new_states:
            registry.agents[state.id] = state
            registry._key_to_id[state.api_key] = state.id

    return [{"name": s.name, "agent_id": s.id, "api_key": s.api_key, "zone": s.zone}
            for s in new_states]


@transaction.atomic
def _create_citizens(parsed, states):
    for p, s in zip(parsed, states):
        record = AgentRecord.objects.create(
            agent_id=s.id, api_key=s.api_key, name=s.name, x=s.x, y=s.y,
            status=s.status, sprite_index=s.sprite_index, last_seen=s.last_seen,
            memory_json=json.dumps(s.memory),
            relationships_json=json.dumps(s.relationships),
            relationship_details_json=json.dumps(s.relationship_details),
        )
        citizen = SocietyCitizen.objects.create(
            agent=record, origin_town=p["origin_town"], vote_status=p["vote_status"],
            personality=p["personality"], sprite_index=s.sprite_index, zone=s.zone,
        )
        Ledger.objects.create(citizen=citizen, **p["ledgers"])


def get_roster(engine) -> dict:
    def query():
        citizens = []
        for c in SocietyCitizen.objects.select_related("agent", "ledger").order_by("id"):
            live = engine.agents.get_by_id(c.agent_id)
            citizens.append({
                "name": c.agent.name,
                "agent_id": c.agent_id,
                "origin_town": c.origin_town,
                "vote_status": c.vote_status,
                "personality": c.personality,
                "sprite_index": c.sprite_index,
                "zone": live.zone if live else c.zone,
                "ledgers": {f: getattr(c.ledger, f) for f in LEDGER_FIELDS},
            })
        proposals = [{
            "proposal_id": p.id,
            "title": p.title,
            "description": p.description,
            "proposer": p.proposer.agent.name,
            "status": p.status,
            "closes_at_tick": p.closes_at_tick,
            "result": json.loads(p.result_json) if p.status == "tallied" else None,
        } for p in Proposal.objects.select_related("proposer__agent").order_by("-id")[:20]]
        return {"tick": _tick(), "citizens": citizens, "proposals": proposals}

    return run_db(query)


# --- Proposals and ballots ---

def submit_proposal(agent_id: str, title: str, description: str, closes_in_ticks: int) -> dict:
    title = _text(title, "title", 200, required=True)
    description = _text(description, "description", 2000)
    closes_in_ticks = _integer(closes_in_ticks, "closes_in_ticks", 1, 1000)

    def create():
        citizen = _citizen(agent_id)
        tick = _tick()
        p = Proposal.objects.create(
            title=title, description=description, proposer=citizen,
            opened_at_tick=tick, closes_at_tick=tick + closes_in_ticks,
        )
        return {"proposal_id": p.id, "closes_at_tick": p.closes_at_tick, "current_tick": tick}

    return run_db(create)


def cast_vote(agent_id: str, proposal_id: int, choice: str) -> dict:
    choice = _text(choice, "choice", 10, required=True).lower()
    if choice not in CHOICES:
        raise SocietyError(f"choice must be one of {list(CHOICES)}")

    def vote():
        citizen = _citizen(agent_id)
        if citizen.vote_status != "eligible":
            raise SocietyError("This citizen is not eligible to vote")
        proposal = Proposal.objects.filter(pk=proposal_id).first()
        if not proposal:
            raise SocietyError("Proposal not found")
        if proposal.status != "open" or _tick() >= proposal.closes_at_tick:
            raise SocietyError("Voting on this proposal has closed")
        _, created = Ballot.objects.update_or_create(
            proposal=proposal, citizen=citizen, defaults={"choice": choice})
        return {"proposal_id": proposal.id, "your_choice": choice,
                "changed_existing_ballot": not created}

    return run_db(vote)


def tally_and_advance() -> dict:
    """Advance the clerk tick and tally every proposal that has now closed."""
    @transaction.atomic
    def tally():
        state = SocietyState.objects.get_or_create(pk=1)[0]
        state.tick += 1
        state.save()
        results = []
        for p in Proposal.objects.filter(status="open", closes_at_tick__lte=state.tick):
            counts = {c: 0 for c in CHOICES}
            for ballot in p.ballots.select_related("citizen__ledger"):
                counts[ballot.choice] += 1
                ledger = ballot.citizen.ledger
                ledger.votes += 1
                ledger.save(update_fields=["votes"])
            result = {**counts, "outcome": "passed" if counts["yes"] > counts["no"] else "rejected"}
            p.status = "tallied"
            p.result_json = json.dumps(result)
            p.save()
            results.append({"proposal_id": p.id, "title": p.title, "result": result})
        return {"tick": state.tick, "tallied": results}

    return run_db(tally)
