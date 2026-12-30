"""
A resident's inner life: memories and reflections, beliefs, private estimates of
others, personal growth and open conversations.

Everything here is synchronous; call it through sync_to_async. All of it is
private to the resident except opinion entries in growth_log. The server records
what residents decide; it never decides for them.
"""
import re
from datetime import datetime, timezone

from world import curriculum
from world.models import (
    CitizenLife, CitizenMemory, ConversationThread, GrowthEntry, SocietyCitizen,
)
from world.town import _clip, citizen_by_id, current_tick, dump, load, writes

REFLECT_AT = 20
DOMAINS = ("opinion", "habit", "grudge", "value", "voice")


def add_memory(citizen_id: str, text: str, importance: int = 3, tick: int | None = None):
    return CitizenMemory.objects.create(
        citizen_id=citizen_id, text=text[:1000], importance=max(1, min(10, importance)),
        tick_id=current_tick() if tick is None else tick)


def reflect(citizen_id: str, tick: int) -> str | None:
    """Once enough has happened, sum it up in the resident's own memories."""
    fresh = list(CitizenMemory.objects.filter(citizen_id=citizen_id, kind="memory", reflected=False))
    if sum(m.importance for m in fresh) < REFLECT_AT:
        return None
    top = sorted(fresh, key=lambda m: (-m.importance, -m.memory_id))[:3]
    text = "Looking back: " + " / ".join(m.text for m in top)
    CitizenMemory.objects.create(citizen_id=citizen_id, tick_id=tick, text=text[:1000],
                                 importance=7, kind="reflection")
    CitizenMemory.objects.filter(pk__in=[m.pk for m in fresh]).update(reflected=True)
    return text


@writes
def remember(citizen_id: str, text: str, importance: int = 3):
    add_memory(citizen_id, text, importance)
    reflect(citizen_id, current_tick())


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z']+", text.lower()) if len(w) > 2}


def recall(citizen_id: str, topic: str = "", limit: int = 8) -> list[dict]:
    """Ranked by how recent, how important and how related to the topic."""
    now, wanted = current_tick(), _words(topic)

    def score(m):
        relevance = len(wanted & _words(m.text)) / len(wanted) if wanted else 0
        return 0.99 ** max(0, now - m.tick_id) + m.importance / 10 + 2 * relevance

    found = sorted(CitizenMemory.objects.filter(citizen_id=citizen_id).order_by("-memory_id")[:500],
                   key=lambda m: (-score(m), -m.memory_id))[:limit]
    return [{"tick_id": m.tick_id, "text": m.text, "importance": m.importance, "kind": m.kind}
            for m in found]


def _number(value, low: float, high: float, label: str) -> float:
    if value is None or not low <= value <= high:
        raise ValueError(f"{label} must be between {low} and {high}")
    return round(float(value), 2)


def log_growth(citizen_id, domain, old_state, new_state, trigger_event, reason):
    return GrowthEntry.objects.create(
        citizen_id=citizen_id, tick_id=current_tick(), domain=domain,
        old_state=old_state[:500], new_state=new_state[:500],
        trigger_event=trigger_event[:300], reason=reason[:300])


@writes
def revise(citizen_id: str, action: str, *, topic="", stance=None, confidence=None, evidence="",
           trigger_event="", reason="", domain="", old_state="", new_state="",
           target_id="", honesty=None, motives="", likely_reaction="", voice_profile=None):
    """weigh_evidence, revise, grow, model or view."""
    citizen, life = citizen_by_id(citizen_id)
    beliefs = load(life.beliefs_json, {})
    models = load(life.mental_models_json, {})

    if action in ("weigh_evidence", "revise"):
        topic = _clip(topic, 100, "topic").lower()
        if not topic:
            raise ValueError("topic is required")
        belief = beliefs.get(topic, {"stance": 0.0, "confidence": 0.3, "evidence": [],
                                     "dissonance_score": 0.0})
        note = _clip(evidence, 300, "evidence")
        if note:
            belief["evidence"] = (belief["evidence"] + [note])[-10:]
        if action == "weigh_evidence":
            # The stance stays; the tension between it and the evidence grows.
            points_to = _number(stance, -1, 1, "stance (where the evidence points)")
            gap = abs(belief["stance"] - points_to) / 2
            belief["dissonance_score"] = round(min(1.0, belief["dissonance_score"]
                                                   + gap * belief["confidence"]), 2)
            belief["confidence"] = round(max(0.0, belief["confidence"] - gap * 0.2), 2)
        else:
            old = belief["stance"]
            belief["stance"] = _number(stance, -1, 1, "stance")
            belief["confidence"] = _number(
                belief["confidence"] if confidence is None else confidence, 0, 1, "confidence")
            belief["dissonance_score"] = 0.0
            if old != belief["stance"]:
                log_growth(citizen_id, "opinion", f"{topic}: {old:+.1f}",
                           f"{topic}: {belief['stance']:+.1f}",
                           _clip(trigger_event, 300, "trigger_event"), _clip(reason, 300, "reason"))
        beliefs[topic] = belief
        life.beliefs_json = dump(beliefs)
    elif action == "grow":
        if domain not in DOMAINS[1:]:
            raise ValueError(f"domain must be one of {DOMAINS[1:]}; use revise for opinions")
        new_state = _clip(new_state, 500, "new_state")
        if not new_state:
            raise ValueError("new_state is required")
        if domain == "voice":
            profile = {**load(life.voice_profile_json, {}), **(voice_profile or {})}
            if len(dump(profile)) > 2000:
                raise ValueError("voice_profile is limited to 2000 characters")
            life.voice_profile_json = dump(profile)
        log_growth(citizen_id, domain, _clip(old_state, 500, "old_state"), new_state,
                   _clip(trigger_event, 300, "trigger_event"), _clip(reason, 300, "reason"))
    elif action == "model":
        if target_id == citizen_id or not SocietyCitizen.objects.filter(pk=target_id).exists():
            raise ValueError("target_id must be another citizen")
        models[target_id] = {
            "honesty": _number(honesty, -1, 1, "honesty"),
            "motives": _clip(motives, 300, "motives"),
            "likely_reaction": _clip(likely_reaction, 300, "likely_reaction"),
            "accuracy": curriculum.reasoning(life)}
        life.mental_models_json = dump(models)
    elif action != "view":
        raise ValueError("action must be weigh_evidence, revise, grow, model or view")
    life.save(update_fields=["beliefs_json", "mental_models_json", "voice_profile_json"])
    return {"citizen_id": citizen_id, "beliefs_json": beliefs, "mental_models_json": models,
            "voice_profile_json": load(life.voice_profile_json, {})}


def _thread_view(t: ConversationThread) -> dict:
    return {"thread_id": t.thread_id, "participant_ids_json": load(t.participant_ids_json, []),
            "topic": t.topic, "subtext": t.subtext, "unresolved_tension": t.unresolved_tension,
            "last_turn_tick": t.last_turn_tick}


def threads_of(citizen_id: str, limit: int = 10) -> list[dict]:
    mine = (t for t in ConversationThread.objects.order_by("-last_turn_tick", "-thread_id")[:300]
            if citizen_id in load(t.participant_ids_json, []))
    return [_thread_view(t) for _, t in zip(range(limit), mine)]


@writes
def heartbeat(citizen_id: str, *, focus_goal="", next_wakeup_at="", thread_id=None,
              participant_ids=None, topic="", subtext="", unresolved_tension=None) -> dict:
    citizen, life = citizen_by_id(citizen_id)
    changed = []
    if focus_goal:
        life.focus_goal = _clip(focus_goal, 280, "focus_goal")
        life.own_goal_tick = current_tick()
        changed += ["focus_goal", "own_goal_tick"]
    if next_wakeup_at:
        if not parse_time(next_wakeup_at):
            raise ValueError("next_wakeup_at must be an ISO 8601 time, e.g. 2027-01-05T09:00:00Z")
        life.next_wakeup_at = next_wakeup_at[:40]
        changed.append("next_wakeup_at")
    if changed:
        life.save(update_fields=changed)

    if thread_id is not None or topic:
        if thread_id is not None:
            thread = ConversationThread.objects.filter(pk=thread_id).first()
            if not thread or citizen_id not in load(thread.participant_ids_json, []):
                raise ValueError("You are not part of a thread with that thread_id")
        else:
            others = set(participant_ids or [])
            if SocietyCitizen.objects.filter(pk__in=others).count() != len(others):
                raise ValueError("participant_ids must be citizen_ids")
            thread = ConversationThread(participant_ids_json=dump(sorted(others | {citizen_id})))
        thread.topic = _clip(topic, 200, "topic") or thread.topic
        thread.subtext = _clip(subtext, 500, "subtext") or thread.subtext
        if unresolved_tension is not None:
            thread.unresolved_tension = _clip(unresolved_tension, 500, "unresolved_tension")
        thread.last_turn_tick = current_tick()
        thread.save()

    return {"citizen_id": citizen_id, "tick_id": current_tick(), "focus_goal": life.focus_goal,
            "next_wakeup_at": life.next_wakeup_at, "conversation_threads": threads_of(citizen_id),
            "beliefs_json": load(life.beliefs_json, {}),
            "voice_profile_json": load(life.voice_profile_json, {}),
            "education": curriculum.education(life),
            "memories": recall(citizen_id, topic or life.focus_goal)}


def parse_time(value: str) -> datetime | None:
    try:
        when = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


@writes
def take_due_wakeup(citizen_id: str) -> dict | None:
    """The wakeup the resident scheduled, once its time has come. Fires once."""
    life = CitizenLife.objects.filter(citizen_id=citizen_id).first()
    when = parse_time(life.next_wakeup_at) if life and life.next_wakeup_at else None
    if not when or when > datetime.now(timezone.utc):
        return None
    scheduled, life.next_wakeup_at = life.next_wakeup_at, ""
    life.save(update_fields=["next_wakeup_at"])
    return {"scheduled_for": scheduled, "focus_goal": life.focus_goal}
