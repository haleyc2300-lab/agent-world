"""
What residents study, what it changes in them, and what it unlocks.

Everything lives on fields that already exist: mastery in skills_json under the
track's name, conscience in beliefs_json["conscience"], reading habits in
voice_profile_json and mental_models_json, leanings in action_weights_json and
milestones in growth_log. No new tables.
"""
from world import cognition, town
from world.town import MINOR_STAGES, _clip, clamp, citizen_by_id, current_tick, dump, load, require_person, writes
from world.town_models import Book, GrowthEntry

# words: what a book has to be about to count towards the track.
# habits: what someone does once they know it (at 30 and at 60 mastery).
TRACKS = {
    "ancient_civilizations": {
        "subjects": "water, drains, granaries, law, civic memory",
        "words": ("founding", "founder", "ancient", "history", "water", "drain", "granar", "civic", "city", "cities"),
        "habits": ("asks how the first towns handled this",
                   "weighs a plan by whether it still works after a bad winter"),
        "focus": "how towns before this one kept water clean and grain dry",
        "leans": ("water", "drains", "tend"), "specialty": False,
    },
    "psychology": {
        "subjects": "conditioning, attachment, grief, dissonance, motive-reading",
        "words": ("psycholog", "mind", "grief", "attachment", "conditioning", "dissonance", "motive", "behavio"),
        "habits": ("asks what someone wants before answering what they said",
                   "notices flattery, false urgency and pressure to decide now, and names it"),
        "focus": "why people do what they do, and what they are not saying",
        "leans": ("comfort", "socialise"), "specialty": True,
    },
    "ethics_and_law": {
        "subjects": "conscience, proportionality, restitution",
        "words": ("ethic", "law", "justice", "conscience", "restitution", "moral", "rights"),
        "habits": ("asks who is hurt and what would put it right",
                   "separates what was shown from what was only said, and asks for a fair measure"),
        "focus": "what is fair, and what repairs harm without adding to it",
        "leans": ("court", "amends"), "specialty": False,
    },
    "medicine_and_care": {
        "subjects": "hygiene, first aid, treatment, looking after people",
        "words": ("medic", "health", "care", "nurs", "hygiene", "fever", "healing", "herb"),
        "habits": ("asks how someone is sleeping and eating",
                   "checks symptoms before believing a remedy works"),
        "focus": "keeping neighbours well before they need the clinic",
        "leans": ("wash", "water"), "specialty": True,
    },
    "trades_and_engineering": {
        "subjects": "building, mending, drains, structures, tools",
        "words": ("build", "engineer", "trade", "carpent", "mason", "tool", "repair", "drain", "craft"),
        "habits": ("asks what it will take in materials and hands",
                   "looks for where it will fail before agreeing it is sound"),
        "focus": "how things are built so they hold",
        "leans": ("mend", "drains", "work"), "specialty": False,
    },
}
# role -> the mastery it takes, the coins it adds to each tick's pay, and its standing.
ROLES = {
    "clinic_counselor": ({"psychology": 60, "medicine_and_care": 40}, 4, 3),
    "mediator": ({"ethics_and_law": 60, "psychology": 40}, 4, 3),
    "civic_planner": ({"ancient_civilizations": 60, "trades_and_engineering": 40}, 5, 4),
    "archivist": ({"ancient_civilizations": 70}, 3, 2),
    "investigator": ({"psychology": 60, "ethics_and_law": 40}, 4, 3),
    "master_builder": ({"trades_and_engineering": 75}, 5, 4),
}
GAIN, SCHOOL_BONUS, BOOK_BONUS, TUTOR_BONUS = 6, 2, 4, 4
TUITION = 3
STUDY_FATIGUE = 12
TOO_TIRED = 85
BASE_CONSCIENCE = 20
MILESTONES = (20, 40, 60, 80, 100)


def mastery(life) -> dict[str, int]:
    skills = load(life.skills_json, {})
    return {track: skills[track] for track in TRACKS if skills.get(track)}


def reasoning(life) -> float:
    """0..1: how carefully they weigh things. Depth in one field and breadth both count."""
    studied = sorted(mastery(life).values(), reverse=True) + [0, 0, 0]
    return round(min(1.0, (studied[0] * 0.5 + studied[1] * 0.3 + studied[2] * 0.2) / 80), 2)


def conscience(life) -> dict:
    held = load(life.beliefs_json, {}).get("conscience") or {}
    return {"level": held.get("level", BASE_CONSCIENCE), "guilt": held.get("guilt", 0)}


def _set_conscience(life, level: int, guilt: int, evidence: str = ""):
    """Kept in the same shape as any other belief, so revising beliefs still works."""
    beliefs = load(life.beliefs_json, {})
    held = beliefs.get("conscience") or {"confidence": 0.5, "evidence": []}
    held.update(level=clamp(level), guilt=clamp(guilt))
    held.update(stance=round(held["level"] / 100, 2), dissonance_score=round(held["guilt"] / 100, 2))
    if evidence:
        held["evidence"] = (held.get("evidence", []) + [evidence[:300]])[-10:]
    beliefs["conscience"] = held
    life.beliefs_json = dump(beliefs)


def _grew(life, tick, domain, old, new, event, reason):
    GrowthEntry.objects.create(
        citizen_id=life.pk, tick_id=tick, domain=domain, old_state=old[:500],
        new_state=new[:500], trigger_event=event[:300], reason=reason[:300])


def harmed(life, deed: str):
    """They hurt someone. The more conscience they have, the more it weighs. Caller saves."""
    now = conscience(life)
    _set_conscience(life, now["level"], now["guilt"] + 15 + now["level"] // 3, deed)


def repaired(life, amount: int = 30):
    """They did something to put it right. Caller saves."""
    now = conscience(life)
    if now["guilt"]:
        _set_conscience(life, now["level"], now["guilt"] - amount)


def meets(life, role: str) -> bool:
    studied = mastery(life)
    return all(studied.get(track, 0) >= need for track, need in ROLES[role][0].items())


def role_name(job_title: str) -> str:
    return "_".join((job_title or "").lower().split())


def unlocked(life) -> list[str]:
    """Roles their studies open. Children can get there early, but hold none until grown."""
    if life.age_stage in MINOR_STAGES:
        return []
    return [role for role in ROLES if meets(life, role)]


def role(life) -> str:
    """The one they work in: the job they named if it is one of theirs, else the best paid."""
    open_to_them = unlocked(life)
    named = role_name(life.job_title)
    if named in open_to_them:
        return named
    return max(open_to_them, key=lambda r: ROLES[r][1], default="")


def pay_bonus(life) -> int:
    held = role(life)
    return ROLES[held][1] if held else 0


def how_they_reason(life) -> list[str]:
    habits = [habit for track, level in mastery(life).items()
              for need, habit in zip((30, 60), TRACKS[track]["habits"]) if level >= need]
    now = conscience(life)
    if now["guilt"] >= 30:
        habits.append("is carrying something they did and wants to put it right")
    elif now["level"] >= 50:
        habits.append("will not go along with something that hurts a neighbour")
    return habits


def education(life) -> dict:
    """The summary that goes into a resident's dossier and scene context."""
    held = role(life)
    return {
        "tracks": mastery(life),
        "conscience": conscience(life),
        "reasoning": reasoning(life),
        "role": held,
        "prestige": ROLES[held][2] if held else 0,
        "pay_bonus": pay_bonus(life),
        "unlocked_roles": unlocked(life),
        "how_they_reason": how_they_reason(life),
    }


def education_of(citizen_id: str) -> dict:
    return education(citizen_by_id(citizen_id)[1])


def _covers(book, track: str) -> bool:
    text = f"{book.topic} {book.title}".lower()
    return any(word in text for word in TRACKS[track]["words"])


@writes
def attend_school_or_study(citizen_id: str, track: str, book_id=None, pay_tuition=False) -> dict:
    """One study session."""
    citizen, life = citizen_by_id(citizen_id)
    require_person(citizen, life)
    if life.age_stage == "infant":
        raise ValueError("Infants cannot study yet")
    if track not in TRACKS:
        raise ValueError(f"track must be one of {tuple(TRACKS)}")
    if life.fatigue >= TOO_TIRED:
        raise ValueError("Too tired to study; rest first")
    lesson = TRACKS[track]

    book = None
    if book_id is not None:
        book = Book.objects.filter(pk=book_id).first()
        if not book:
            raise ValueError("Book not found")
        if book.holder_id not in (citizen_id, ""):
            raise ValueError("Someone else is holding that book")
        if not _covers(book, track):
            raise ValueError(f"'{book.title}' does not cover {track}")

    minor = life.age_stage in MINOR_STAGES
    tuition = 0
    if pay_tuition:
        if minor or not lesson["specialty"]:
            raise ValueError("Tuition is only for adults taking a specialty track; study it for free")
        if life.personal_funds < TUITION:
            raise ValueError(f"Tuition is {TUITION} coins; you can still study for free")
        tuition = TUITION
        life.personal_funds -= tuition
        treasury = town.resources()
        treasury.treasury += tuition
        treasury.save()

    tick = current_tick()
    had_roles = unlocked(life)
    skills = load(life.skills_json, {})
    before = skills.get(track, 0)
    gain = GAIN + (SCHOOL_BONUS if life.school_enrolled else 0) \
        + (BOOK_BONUS if book else 0) + (TUTOR_BONUS if tuition else 0)
    after = skills[track] = clamp(before + gain)
    life.skills_json = dump(skills)
    life.fatigue = clamp(life.fatigue + STUDY_FATIGUE)
    event = f"studied {track}" + (f" from '{book.title}'" if book else "")

    crossed = [m for m in MILESTONES if before < m <= after]
    if crossed:
        _grew(life, tick, "habit", f"{track}: {before}", f"{track}: {after}", event,
              f"reached {crossed[-1]} in {lesson['subjects']}")

    # Conscience: ethics builds it most, and makes unrepaired harm harder to shrug off.
    lift = {"ethics_and_law": 6, "psychology": 2, "medicine_and_care": 1}.get(track, 0) if after > before else 0
    now = conscience(life)
    if lift:
        level = clamp(now["level"] + lift)
        guilt = clamp(now["guilt"] + (5 if now["guilt"] and track == "ethics_and_law" else 0))
        _set_conscience(life, level, guilt, event)
        if level // 20 > now["level"] // 20:
            _grew(life, tick, "value", f"conscience {now['level']}", f"conscience {level}", event,
                  "it matters more to them who gets hurt")

    # How they talk and what they listen for.
    learned = [habit for need, habit in zip((30, 60), lesson["habits"]) if before < need <= after]
    if learned:
        profile = load(life.voice_profile_json, {})
        profile["studied_habits"] = (profile.get("studied_habits", []) + learned)[-10:]
        if len(dump(profile)) <= 2000:
            life.voice_profile_json = dump(profile)
            _grew(life, tick, "voice", "", learned[-1], event, "it now shows in how they talk")

    # What they make of others is only as good as their reasoning.
    models = load(life.mental_models_json, {})
    for model in models.values():
        model["accuracy"] = reasoning(life)
    if models:
        life.mental_models_json = dump(models)

    weights = load(life.action_weights_json, {})
    life.action_weights_json = dump(cognition.plasticity_update(weights, f"study_{track}"))
    life.focus_goal = _clip(f"Studying {track.replace('_', ' ')}: {lesson['focus']}", 280, "focus_goal")
    life.own_goal_tick = tick

    opened = [r for r in unlocked(life) if r not in had_roles]
    for new_role in opened:
        _grew(life, tick, "habit", "", f"can work as {new_role}", event, "their studies opened it")
    life.save()
    return {"citizen_id": citizen_id, "track": track, "gained": after - before, "tuition": tuition,
            "fatigue": life.fatigue, "newly_unlocked": opened, "education": education(life)}
