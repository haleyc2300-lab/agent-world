"""
How a resident weighs a choice, and how what happens to them shifts the weighing.

No training data and nobody to copy: each resident keeps one small weight per
activity (citizen_life.action_weights_json), nudged by their own outcomes.
No database here.
"""
import math
import random

from world import brain

SURVIVAL = ("eat", "sleep", "warm", "clinic", "wash", "shelter", "withdraw")
SOCIAL = ("socialise", "comfort", "school", "work", "patrol", "court", "story", "mend",
          "water", "drains", "tend", "amends")
# Anything else is curiosity and projects.
URGENT, PRESSING = 1.0, 0.5
LOW, HIGH, RATE = 0.5, 1.6, 0.08
# outcome -> which activities it teaches them to lean towards (+) or away from (-)
LESSONS = {
    "hunger": {"eat": 1.0, "tend": 0.5},
    "fatigue": {"sleep": 1.0},
    "loneliness": {"socialise": 1.0, "story": 0.5},
    "company": {"socialise": 0.3},
    "conflict": {"socialise": -1.0, "comfort": 0.5, "court": 0.3},
    "repair": {"mend": 1.0},
    "book": {"read": 1.0},
    "study_ancient_civilizations": {"read": 0.5, "water": 0.5, "drains": 0.5},
    "study_psychology": {"read": 0.5, "comfort": 0.5, "socialise": 0.3},
    "study_ethics_and_law": {"read": 0.5, "court": 0.5, "amends": 0.5},
    "study_medicine_and_care": {"read": 0.5, "wash": 0.5},
    "study_trades_and_engineering": {"read": 0.5, "mend": 0.5, "work": 0.5},
}


def observe_environment(person: dict, world: dict) -> dict:
    """What they can tell about themselves and the town right now."""
    return {
        "drives": brain.drives(person, world),
        "threats": [name for name, there in (
            ("rogue", world.get("rogue")), ("fever", world.get("outbreak")),
            ("weather", world.get("weather") in ("rain", "storm", "snow"))) if there],
    }


def temperature(mood: dict, reasoning: float = 0.0) -> float:
    """Calm and well-read people pick the best option; upset ones are less predictable."""
    upset = (mood.get("stress", 0) + max(mood.get("anger", 0), mood.get("fear", 0))) / 200
    return 0.1 * (1 + 2 * upset) * (1 - 0.5 * reasoning)


def softmax(scores: dict[str, float], heat: float, rng: random.Random) -> str:
    top = max(scores.values())
    odds = [math.exp((value - top) / heat) for value in scores.values()]
    return rng.choices(list(scores), weights=odds)[0]


def hierarchical_decision(scored: dict, mood: dict, rng: random.Random,
                          reasoning: float = 0.0) -> tuple[str, str]:
    """Urgent survival first, then duties and people, then curiosity."""
    survival = {a: s for a, (s, _) in scored.items() if a in SURVIVAL and s >= URGENT}
    social = {a: s for a, (s, _) in scored.items() if a in SOCIAL and s >= PRESSING}
    rest = {a: s for a, (s, _) in scored.items() if a not in SURVIVAL + SOCIAL}
    # A mild need still competes with idle hours, it just does not override duty.
    rest.update({a: s for a, (s, _) in scored.items() if a in SURVIVAL and s < URGENT})
    tier = survival or social or rest
    activity = softmax(tier, temperature(mood, reasoning), rng)
    return activity, scored[activity][1]


def decide(person: dict, world: dict, weights: dict, relief=None,
           rng: random.Random | None = None) -> tuple[str, str]:
    rng = rng or random.Random()
    observed = observe_environment(person, world)
    scored = brain.score(person, world, relief, rng)
    for activity, (value, why) in scored.items():
        if activity not in ("clinic", "withdraw"):
            scored[activity] = (value * weights.get(activity, 1.0), why)
    if "rogue" in observed["threats"] and "stroll" in scored:
        scored["stroll"] = (scored["stroll"][0] * 0.5, scored["stroll"][1])
    return hierarchical_decision(scored, person.get("mood", {}), rng, person.get("reasoning", 0.0))


def plasticity_update(weights: dict, outcome: str, rate: float = RATE) -> dict:
    """A new set of weights after one real outcome."""
    updated = dict(weights)
    for activity, direction in LESSONS[outcome].items():
        updated[activity] = round(
            max(LOW, min(HIGH, updated.get(activity, 1.0) + rate * direction)), 3)
    return updated


def settle(weights: dict) -> dict:
    """Old lessons fade a little each season."""
    return {a: round(1 + (w - 1) * 0.9, 3) for a, w in weights.items() if abs(w - 1) > 0.01}
