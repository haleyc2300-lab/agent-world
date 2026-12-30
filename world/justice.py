"""
Crime reports and oversight. The Town Watch investigates, the Town Court hears
and rules, and the clerk can do either. Nobody judges their own case.

Everything here is synchronous; call it through sync_to_async.
"""
from world import curriculum
from world.models import CitizenLife, CrimeCase, Institution, RestitutionEntry
from world.town import (
    MINOR_STAGES, _clip, citizen_by_id, current_tick, dump, load, name_of, require_person, writes,
)

KINDS = ("theft", "trespass", "fraud", "vandalism", "contraband", "dispute", "assault")
ACTIONS = ("report", "investigate", "hear", "resolve", "dismiss", "complete_restitution", "view")


def _holds(citizen_id: str | None, kind: str) -> bool:
    return any(citizen_id in load(i.holder_ids_json, []) for i in Institution.objects.filter(kind=kind))


def case_record(c: CrimeCase) -> dict:
    return {"case_id": c.case_id, "tick_id": c.tick_id, "kind": c.kind, "accused_id": c.accused_id,
            "reporter_id": c.reporter_id, "evidence_notes": c.evidence_notes,
            "investigator_id": c.investigator_id, "status": c.status, "penalty": c.penalty,
            "restitution_status": c.restitution_status}


@writes
def crime(citizen_id: str | None, action: str, *, case_id=None, kind="", accused_id="",
          evidence_notes="", penalty=0, by_clerk=False) -> dict:
    if action not in ACTIONS:
        raise ValueError(f"action must be one of {ACTIONS}")
    tick = current_tick()
    notes = _clip(evidence_notes, 1000, "evidence_notes")

    if action == "report":
        reporter, life = citizen_by_id(citizen_id)
        require_person(reporter, life)
        accused, other = citizen_by_id(accused_id)
        require_person(accused, other)
        if accused_id == citizen_id:
            raise ValueError("You cannot report yourself")
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        if not notes:
            raise ValueError("evidence_notes are required")
        return case_record(CrimeCase.objects.create(
            tick_id=tick, kind=kind, accused_id=accused_id, reporter_id=citizen_id,
            evidence_notes=notes))

    case = CrimeCase.objects.filter(pk=case_id).first()
    if not case:
        raise ValueError("Case not found")
    party = citizen_id and citizen_id in (case.accused_id, case.reporter_id)
    watch = by_clerk or (_holds(citizen_id, "watch") and not party)
    court = by_clerk or (_holds(citizen_id, "court") and not party)

    if action == "view":
        if not (by_clerk or party or watch or court):
            raise ValueError("Only the parties and officials can read a case file")
        return case_record(case)
    if action == "complete_restitution":
        if citizen_id != case.accused_id or case.restitution_status != "owed":
            raise ValueError("Only the person who owes restitution can complete it")
        _, payer = citizen_by_id(citizen_id)
        if payer.personal_funds < case.penalty:
            raise ValueError("Not enough funds yet; nothing is lost by waiting")
        payer.personal_funds -= case.penalty
        curriculum.repaired(payer, 60)
        payer.save(update_fields=["personal_funds", "beliefs_json"])
        payee = CitizenLife.objects.filter(citizen_id=case.reporter_id).first()
        if payee:
            payee.personal_funds += case.penalty
            payee.save(update_fields=["personal_funds"])
        case.restitution_status = "completed"
        case.save()
        RestitutionEntry.objects.create(
            tick_id=tick, kind="restitution", case_id=case.case_id, amount=case.penalty,
            citizen_ids_json=dump([c for c in (case.accused_id, case.reporter_id) if c]),
            description=f"{name_of(citizen_id)} made restitution for a {case.kind} case"[:300])
        return case_record(case)

    if case.status in ("resolved", "dismissed"):
        raise ValueError(f"This case is already {case.status}")
    if action == "investigate":
        if not watch:
            raise ValueError("Only the Town Watch or the clerk can investigate, and not their own case")
        case.status, case.investigator_id = "investigating", citizen_id or "clerk"
    else:
        if not court:
            raise ValueError("Only the Town Court or the clerk can do this, and not in their own case")
        if action == "dismiss":
            case.status = "dismissed"
        elif action == "hear":
            if case.status != "investigating":
                raise ValueError("A case is investigated before it is heard")
            case.status = "heard"
        else:
            if case.status != "heard":
                raise ValueError("A case is heard before it is resolved")
            if not 0 <= penalty <= 100:
                raise ValueError("penalty must be 0-100 coins")
            life = CitizenLife.objects.filter(citizen_id=case.accused_id).first()
            if not case.accused_id or (life and life.age_stage in MINOR_STAGES):
                penalty = 0  # an outsider cannot pay, and a child is never fined
            case.status, case.penalty = "resolved", penalty
            case.restitution_status = "owed" if penalty else "none"
            if life and case.kind != "assault":  # a fight already weighed on them when it happened
                curriculum.harmed(life, f"a {case.kind} case was proven against me")
                life.save(update_fields=["beliefs_json"])
    if notes:
        case.evidence_notes = f"{case.evidence_notes}\n{notes}"[-4000:]
    case.save()
    return case_record(case)
