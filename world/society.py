"""
Civic data: citizens, ledgers, proposals and ballots.

The database functions here are synchronous; call them through sync_to_async.
"""
import json
import secrets
import uuid

from django.db import close_old_connections, transaction
from django.db.models import F
from django.utils import timezone
from pydantic import BaseModel, ConfigDict, Field

from world.models import AgentRecord, Ballot, CitizenLife, Ledger, Proposal, SocietyCitizen
from world import looks
from world.town import MINOR_STAGES, MINOR_STATUS, PET_STATUS, AppearanceIn, load

ELIGIBLE = "eligible"
CHOICES = ("yes", "no", "abstain")
MAX_REASON = 280
ARRIVAL_NOTES = {
    "voter_registration": "Arrival sets voter_registration='not_registered' until you register yourself.",
    "ambient_bonds": "Being near others creates gentle ambient bonds (+1 every few ticks).",
    "care_labels": "Genetics and allergies are care labels only; they never score or rank anyone.",
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class LedgerIn(_Strict):
    votes: int = Field(0, ge=0, le=1_000_000_000)
    donations: int = Field(0, ge=0, le=1_000_000_000)
    hygiene: int = Field(0, ge=0, le=1_000_000_000)
    soup: int = Field(0, ge=0, le=1_000_000_000)


class RelationshipIn(_Strict):
    target: str = Field(description="Name of another citizen in this batch or an existing resident")
    score: int = Field(0, ge=-100, le=100)
    trust: int | None = Field(None, ge=-100, le=100)
    attachment: int | None = Field(None, ge=-100, le=100)
    reason: str | None = Field(None, max_length=500)


class CitizenIn(_Strict):
    name: str = Field(min_length=1, max_length=50)
    zone: str
    sprite_index: int = Field(ge=0, le=10_000)
    origin_town: str = Field("", max_length=100)
    vote_status: str = Field(ELIGIBLE, max_length=30, description="Only 'eligible' citizens can vote or propose")
    personality: str = Field("", max_length=2000)
    memories: list[str] = Field(default_factory=list, max_length=20)
    ledgers: LedgerIn = Field(default_factory=LedgerIn)
    relationships: list[RelationshipIn] = Field(
        default_factory=list,
        description="One-way links: this citizen's view of the target. The target is not changed.",
    )
    appearance: AppearanceIn | None = Field(
        None, description="The looks this citizen picked for themselves. Leave out if they "
                          "have not chosen; they can call set_my_appearance after arriving.")
    age_years: int | None = Field(None, ge=0, le=120)
    opt_in: str = Field("", max_length=50, description="The citizen's own name, only if they "
                        "explicitly agreed to vote here. Otherwise they arrive parked.")
    health: int | None = Field(None, ge=0, le=100, description="Real ledger value, if known")
    fatigue: int | None = Field(None, ge=0, le=100)
    personal_funds: int | None = Field(None, ge=0, le=1_000_000_000)
    fitness_weight: float | None = Field(None, ge=1, le=500)
    guardians: list[str] = Field(default_factory=list, max_length=2,
                                 description="For a minor: names of their parents or guardians")
    pet_appearance: dict[str, str] | None = Field(None, description="For a pet: species, coat, ...")


# What a citizen said about voting here, when it was not yes.
PARKED_BY_CHOICE = {s: f"parked_{s}" for s in ("dissent", "abstain", "undecided")}


def consented_status(c: CitizenIn) -> str:
    """'eligible' only for someone who opted in by name. Undecided is still a citizen."""
    status = c.vote_status.strip()
    if status == PET_STATUS:
        return status
    if status == MINOR_STATUS or (c.age_years is not None and c.age_years < 18):
        return MINOR_STATUS
    if status.lower() in PARKED_BY_CHOICE:
        return PARKED_BY_CHOICE[status.lower()]
    if status == ELIGIBLE and c.opt_in.strip().lower() != c.name.lower():
        return "parked_unconsented"
    return status


def build_records(citizens: list[CitizenIn], grid, existing: dict[str, str],
                  reserved: set[str], capacity: int) -> list[dict]:
    """
    Validate a batch and turn it into agent/citizen data. Raises ValueError.
    `existing` maps lower-cased resident names to agent ids.
    """
    if not citizens:
        raise ValueError("No citizens provided")
    if len(citizens) > capacity:
        raise ValueError(f"Batch of {len(citizens)} exceeds remaining capacity of {max(capacity, 0)}")

    new_ids: dict[str, str] = {}
    names: dict[str, str] = {}  # batch key -> the name the citizen is stored under
    for c in citizens:
        key = c.name.lower()
        name = c.name
        # A transferring citizen who shares a built-in resident's name keeps their own
        # record, told apart by where they come from: "Felix (Commonmere)".
        if key in reserved and c.origin_town:
            name = f"{c.name} ({c.origin_town})"
        if name.lower() in existing or name.lower() in reserved:
            raise ValueError(f"Name already taken: {name}")
        if key in new_ids:
            raise ValueError(f"Duplicate name in batch: {c.name}")
        new_ids[key] = str(uuid.uuid4())
        names[key] = name

    ids = {**existing, **{n.lower(): new_ids[k] for k, n in names.items()}, **new_ids}
    sectors = {s.lower(): s for s in grid.sector_names}
    records = []
    for c in citizens:
        sector = sectors.get(c.zone.lower())
        if not sector:
            raise ValueError(f"Unknown zone: {c.zone}. Available: {grid.sector_names}")
        if any(len(m) > 500 for m in c.memories):
            raise ValueError(f"{c.name}: memories are limited to 500 characters each")

        scores, details = {}, {}
        for link in c.relationships:
            target_id = ids.get(link.target.lower())
            if not target_id or target_id == new_ids[c.name.lower()]:
                raise ValueError(f"{c.name}: invalid relationship target '{link.target}'")
            scores[target_id] = link.score
            extra = link.model_dump(include={"trust", "attachment", "reason"}, exclude_none=True)
            if extra:
                details[target_id] = extra

        status = consented_status(c)
        if c.appearance and status == MINOR_STATUS:
            looks.check_minor_look(c.appearance.model_dump())
        if c.guardians and status != MINOR_STATUS:
            raise ValueError(f"{c.name}: only a minor has guardians")
        guardians = []
        for guardian in c.guardians:
            guardian_id = ids.get(guardian.lower())
            if not guardian_id or guardian_id == new_ids[c.name.lower()]:
                raise ValueError(f"{c.name}: unknown guardian '{guardian}'")
            sibling = next((o for o in citizens if new_ids[o.name.lower()] == guardian_id), None)
            if sibling and consented_status(sibling) in (MINOR_STATUS, PET_STATUS):
                raise ValueError(f"{c.name}: a guardian must be an adult")
            guardians.append(guardian_id)

        x, y = grid.get_random_position_in_sector(sector)
        life = c.model_dump(include={"health", "fatigue", "personal_funds", "fitness_weight"},
                            exclude_none=True)
        life["vote_opt_in"] = status == ELIGIBLE and c.opt_in.strip().lower() == c.name.lower()
        records.append({
            "life": life,
            "guardians": guardians,
            "pet_appearance": c.pet_appearance,
            "agent": {
                "id": new_ids[c.name.lower()], "name": names[c.name.lower()], "api_key": secrets.token_urlsafe(24),
                "x": x, "y": y, "zone": sector, "sprite_index": c.sprite_index,
                "status": "offline", "memory": list(c.memories),
                "relationships": scores, "relationship_details": details,
            },
            "citizen": {**c.model_dump(include={"origin_town", "personality"}),
                        "vote_status": status},
            "ledgers": c.ledgers.model_dump(),
            "appearance": c.appearance.model_dump() if c.appearance else None,
            "age_years": c.age_years,
        })
    return records


def check_guardians(records: list[dict]):
    """Guardians who already live here must be living adults. Run before saving."""
    close_old_connections()
    new = {r["agent"]["id"] for r in records}
    for r in records:
        for guardian in r["guardians"]:
            if guardian in new:
                continue
            life = CitizenLife.objects.filter(citizen_id=guardian).first()
            citizen = SocietyCitizen.objects.filter(pk=guardian).first()
            if not citizen or citizen.vote_status in (MINOR_STATUS, PET_STATUS) or (
                    life and (not life.alive or life.age_stage in MINOR_STAGES)):
                raise ValueError("A guardian must be a living adult citizen")


def save_citizens(records: list[dict]):
    close_old_connections()
    with transaction.atomic():
        for r in records:
            a = r["agent"]
            record = AgentRecord.objects.create(
                agent_id=a["id"], api_key=a["api_key"], name=a["name"], x=a["x"], y=a["y"],
                status=a["status"], sprite_index=a["sprite_index"],
                memory_json=json.dumps(a["memory"]),
                relationships_json=json.dumps(a["relationships"]),
                relationship_details_json=json.dumps(a["relationship_details"]),
            )
            citizen = SocietyCitizen.objects.create(
                agent=record, zone=a["zone"], sprite_index=a["sprite_index"], **r["citizen"])
            Ledger.objects.create(citizen=citizen, **r["ledgers"])


def _ballot_box(proposal: Proposal, voters: list[SocietyCitizen]) -> list[dict]:
    """
    One entry per voter, keyed by citizen_id. Choice and reason stay out until the
    proposal is closed.
    """
    cast = {b.citizen_id: b for b in proposal.ballots.all()}
    entries = []
    for c in voters:
        ballot = cast.get(c.pk)
        closed = proposal.status == Proposal.CLOSED
        if not ballot and (closed or c.vote_status != ELIGIBLE):
            continue
        entry = {"citizen_id": c.pk, "name": c.agent.name, "has_voted": ballot is not None}
        if closed:
            entry["choice"] = ballot.choice
            entry["short_reason"] = ballot.short_reason or ""
        entries.append(entry)
    return entries


def roster() -> dict:
    """
    Citizen records keyed by citizen_id (the agent id), plus proposals. An open
    proposal only says who has voted.
    """
    close_old_connections()
    citizens = {
        c.agent_id: {
            "origin_town": c.origin_town,
            "vote_status": c.vote_status,
            "personality": c.personality,
            "home_zone": c.zone,
            "ledgers": {k: getattr(c.ledger, k) for k in ("votes", "donations", "hygiene", "soup")},
            "appearance_json": load(c.life.appearance_json, {}) if hasattr(c, "life") else {},
            "appearance_chosen_by_self":
                bool(c.life.appearance_chosen_by_self) if hasattr(c, "life") else False,
        }
        for c in SocietyCitizen.objects.select_related("ledger", "life")
    }
    voters = list(SocietyCitizen.objects.select_related("agent").order_by("agent__name", "pk"))
    proposals = []
    for p in Proposal.objects.prefetch_related("ballots").order_by("id"):
        item = {"id": p.id, "title": p.title, "description": p.description, "status": p.status,
                "proposer_citizen_id": p.proposer_id, "ballots": _ballot_box(p, voters)}
        if p.status == Proposal.CLOSED:
            item["tally"] = {"yes": p.yes, "no": p.no, "abstain": p.abstain}
            item["passed"] = p.yes > p.no
        proposals.append(item)
    return {"citizens": citizens, "proposals": proposals, "metadata": ARRIVAL_NOTES}


def _eligible_citizen(agent_id: str) -> SocietyCitizen:
    citizen = SocietyCitizen.objects.filter(agent_id=agent_id).first()
    if not citizen:
        raise ValueError("Only society citizens with a voter record can do this")
    life = CitizenLife.objects.filter(citizen=citizen).first()
    if citizen.vote_status == MINOR_STATUS or (life and life.age_stage in MINOR_STAGES):
        raise ValueError(f"{MINOR_STATUS}: only living adults can vote or propose")
    if citizen.vote_status != ELIGIBLE:
        raise ValueError(f"Your vote_status is '{citizen.vote_status}', not '{ELIGIBLE}'")
    if life and not life.alive:
        raise ValueError("Only living adults can vote or propose")
    return citizen


def create_proposal(agent_id: str, title: str, description: str) -> int:
    close_old_connections()
    title, description = title.strip(), description.strip()
    if not title or len(title) > 200:
        raise ValueError("Title must be 1-200 characters")
    if len(description) > 2000:
        raise ValueError("Description is limited to 2000 characters")
    return Proposal.objects.create(
        proposer=_eligible_citizen(agent_id), title=title, description=description).id


def save_ballot(citizen_id: str, proposal_id: int, choice: str, short_reason: str = "") -> bool:
    """Cast or change a ballot. Returns True if an earlier ballot was replaced."""
    close_old_connections()
    choice = choice.strip().lower()
    if choice not in CHOICES:
        raise ValueError(f"Choice must be one of {CHOICES}")
    short_reason = short_reason.strip()
    if len(short_reason) > MAX_REASON:
        raise ValueError(f"short_reason is limited to {MAX_REASON} characters")
    with transaction.atomic():
        # Requires a voter record with vote_status 'eligible', so pets, unconsented or
        # parked residents and NPCs without a record are all refused.
        citizen = _eligible_citizen(citizen_id)
        proposal = Proposal.objects.filter(id=proposal_id).first()
        if not proposal:
            raise ValueError("Proposal not found")
        if proposal.status != Proposal.OPEN:
            raise ValueError("Voting on this proposal has closed")
        _, created = Ballot.objects.update_or_create(
            proposal=proposal, citizen=citizen, defaults={"choice": choice, "short_reason": short_reason})
    return not created


def tally_open_proposals() -> list[dict]:
    """Close every open proposal, count its ballots and credit voters' ledgers."""
    close_old_connections()
    results = []
    with transaction.atomic():
        for p in Proposal.objects.filter(status=Proposal.OPEN).order_by("id"):
            ballots = list(p.ballots.select_related("citizen__agent"))
            for choice in CHOICES:
                setattr(p, choice, sum(b.choice == choice for b in ballots))
            p.status = Proposal.CLOSED
            p.closed_at = timezone.now()
            p.save()
            Ledger.objects.filter(citizen_id__in=[b.citizen_id for b in ballots]).update(votes=F("votes") + 1)
            results.append({
                "id": p.id, "title": p.title, "passed": p.yes > p.no,
                "tally": {c: getattr(p, c) for c in CHOICES},
                "ballots": _ballot_box(p, [b.citizen for b in ballots]),
            })
    return results
