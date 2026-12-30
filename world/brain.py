"""
What a resident does next, and why. A plain utility score over what they lack:
every option gets a number from live needs, and the biggest one wins.

No database here, so it is easy to test. Nothing is learned by copying anyone:
a resident's beliefs, memories and reading only tilt the scores.
"""
import random

from world.town import MINOR_STAGES, clamp

# activity -> (places to do it, pose, indoors, what the watcher reads)
# A place is (building kinds, furniture to stand at); outdoor spots use a named key.
ACTIVITIES = {
    "eat": ((("shop", "house"), ("table", "stove")), "sit", True, "having a meal"),
    "sleep": ((("house",), ("bed",)), "sleep", True, "asleep"),
    "warm": ((("house",), ("stove", "table")), "sit", True, "warming up"),
    "wash": ((("house", "clinic"), ("basin", "shower")), "", True, "washing hands"),
    "clinic": ((("clinic",), ("clinic_bed",)), "sleep", True, "being treated"),
    "shelter": ((("house",), ("table", "bed")), "sit", True, "staying in"),
    "socialise": ((("shop",), ("table",)), "sit", True, "catching up with neighbours"),
    "comfort": ((("library",), ("window_seat",)), "sit", True, "sitting quietly"),
    "read": ((("library",), ("table", "window_seat")), "sit", True, "reading"),
    "school": ((("school",), ("desk",)), "sit", True, "in class"),
    "work": ((("workshop", "shop", "grocery"), ("workshop_bench", "counter")), "", True, "working"),
    "story": ((("shop",), ("table",)), "sit", True, "swapping stories"),
    "court": ((("hall_extension", "library"), ("table",)), "sit", True, "hearing a dispute out"),
    "amends": ((("shop", "house"), ("table",)), "sit", True, "making amends"),
    "patrol": (("patrol",), "", False, "on watch"),
    "water": (("water",), "", False, "fetching clean water"),
    "drains": (("drains",), "", False, "clearing the drains"),
    "tend": (("garden",), "", False, "tending food"),
    "mend": (("damaged",), "", False, "mending a roof"),
    "play": (("field",), "", False, "playing"),
    "sit": (("bench",), "sit", False, "sitting outside"),
    "stroll": (("stroll",), "", False, "out for a walk"),
    # Not a choice anyone acts on: it is what being too low to do anything looks like.
    "withdraw": ((), "sit", False, "keeping to themselves"),
}
OVERWHELMED = 0.8
FOUNDING = ("water", "drains", "tend", "mend", "court", "story")
# Words in a "how to live" belief that lean a resident towards things.
LEANINGS = {
    ("together", "community", "neighbour", "friend", "kind"): ("socialise", "story"),
    ("work", "build", "make", "useful"): ("work", "mend", "drains"),
    ("quiet", "slow", "rest", "peace"): ("comfort", "sit", "read"),
    ("learn", "read", "know", "curious"): ("read", "school"),
    ("care", "help", "health", "clean"): ("water", "drains", "wash"),
    ("grow", "garden", "food", "land"): ("tend",),
    ("fair", "law", "justice"): ("court", "patrol"),
}
# Remembered words -> (activity, extra weight per unit of importance)
MEMORY_PULL = {"stranger": "shelter", "fever": "wash", "blows": "comfort", "apolog": "sit",
               "friend": "socialise", "book": "read"}
FOUNDING_WHY = {
    "water": "the first towns lasted on clean water",
    "drains": "good drains keep sickness away",
    "tend": "food has to be grown before winter",
    "mend": "shelter is mended early",
    "court": "quarrels are settled in the open",
    "story": "a town holds together on its stories",
}


def drives(person: dict, world: dict) -> dict:
    """Every need as 0..1."""
    hour = world.get("hour", 12)
    night = hour >= 22 or hour < 6
    mood = person.get("mood", {})
    return {
        "hunger": person.get("hunger", 0) / 100,
        "fatigue": person.get("fatigue", 0) / 100,
        "night": 1.0 if night else 0.0,
        "cold": clamp((person.get("temp_pref", 18) - world.get("temperature", 15)) / 14, 0, 1),
        "lonely": person.get("loneliness", 0) / 100,
        "ill": 1.0 if person.get("illness") or person.get("injury") else 0.0,
        "grief": max(mood.get("grief", 0), mood.get("sadness", 0) * 0.6) / 100,
        "threat": 1.0 if world.get("rogue") else 0.0,
        "curiosity": 0.3 + (0.1 if person.get("school") else 0),
    }


def score(person: dict, world: dict, relief: dict | None = None,
          rng: random.Random | None = None) -> dict[str, tuple[float, str]]:
    """activity -> (score, the main reason in plain words)."""
    rng = rng or random.Random()
    d = drives(person, world)
    minor = person.get("stage", "adult") in MINOR_STAGES
    day = 8 <= world.get("hour", 12) < 17
    cold_words = f"{world.get('temperature', 15)}°C {world.get('season', '')}".strip()
    out = {
        "eat": (d["hunger"] * 2.2 + (0.35 if world.get("hour") in (7, 12, 18) else 0), "hungry"),
        "sleep": (d["fatigue"] * 1.6 + d["night"] * 0.9, "it is night" if d["night"] else "worn out"),
        "warm": (d["cold"] * 0.7, f"chilly at {cold_words}"),
        "wash": (0.1 + (0.6 if world.get("outbreak") else 0), "keeping the fever off"
                 if world.get("outbreak") else "clean hands before anything else"),
        "clinic": (d["ill"] * 3.0, "running a fever" if person.get("illness") else "hurt"),
        "socialise": (0.2 + d["lonely"] * 1.4, "wanting company"),
        "comfort": (d["grief"] * 1.6, "needing somewhere quiet after a hard time"),
        "read": (d["curiosity"], "curious about something"),
        "sit": (0.2 + d["grief"] * 0.4, "wanting a sit-down"),
        "stroll": (0.3, "stretching their legs"),
        "shelter": (d["threat"] * 0.9, "a stranger was seen about"),
    }
    if minor:
        out["school"] = (0.95 if day else 0.0, "it is a school day")
        out["play"] = (0.55 if not d["night"] else 0.0, "there is a game to be had")
        if d["threat"]:
            out["shelter"] = (1.2, "told to stay close to home")
    else:
        if person.get("job"):
            out["work"] = (0.75 if day else 0.05, f"the {person['job']} shift needs doing")
        if person.get("watch"):
            out["patrol"] = (0.7 + d["threat"] * 1.5 + d["night"] * 0.3,
                             "a rogue is about" if d["threat"] else "keeping the watch")
        know = 0.15 if person.get("read_founders") else 0.0
        light = 0.0 if d["night"] else 1.0
        out["water"] = ((0.28 + know) * light, FOUNDING_WHY["water"])
        out["drains"] = ((0.2 + know + (100 - world.get("hygiene", 60)) / 300) * light,
                         FOUNDING_WHY["drains"])
        out["tend"] = ((0.25 + know + (0.4 if world.get("food", 200) < 80 else 0)) * light,
                       FOUNDING_WHY["tend"])
        if world.get("damaged"):
            out["mend"] = ((0.6 + know) * light, FOUNDING_WHY["mend"])
        if world.get("open_cases"):
            out["court"] = ((0.15 + know) * light, FOUNDING_WHY["court"])
        out["story"] = (0.55 if 17 <= world.get("hour", 12) < 22 else 0.1, FOUNDING_WHY["story"])

    if person.get("guilt"):
        out["amends"] = (person["guilt"] / 100 * 1.4, "wanting to put right what they did")

    low = max(mood.get("grief", 0), mood.get("sadness", 0)) / 100 if (mood := person.get("mood", {})) else 0
    if low >= OVERWHELMED:
        out["withdraw"] = (2.6, "too low to face anything")

    tilt = {}
    belief = person.get("how_to_live") or {}
    text = " ".join(str(e) for e in belief.get("evidence", [])).lower()
    weight = 0.5 * float(belief.get("confidence", 0) or 0) * (1 if belief.get("stance", 0) >= 0 else -1)
    for words, leans in LEANINGS.items():
        if any(w in text for w in words):
            for activity in leans:
                tilt[activity] = (weight, "it fits how they mean to live")
    for text, importance in person.get("memories", []):
        for word, activity in MEMORY_PULL.items():
            if word in text.lower() and importance >= 5:
                extra, why = tilt.get(activity, (0.0, "something they remember"))
                tilt[activity] = (max(extra, importance / 30), why)

    # What they have studied well tilts them towards using it.
    for activity in person.get("studied", ()):
        extra, why = tilt.get(activity, (0.0, "they have studied this"))
        tilt[activity] = (extra + 0.15, why)

    wet = world.get("weather") in ("rain", "storm", "snow")
    result = {}
    for activity, (value, why) in out.items():
        extra, because = tilt.get(activity, (0.0, ""))
        if value > 0:
            value += extra
        if not ACTIVITIES[activity][2] and wet and activity != "patrol":
            value *= 0.5
        if activity not in ("clinic", "withdraw"):
            value *= 1 - 0.8 * min(1.0, (relief or {}).get(activity, 0))
        if because and extra > 0:
            why = f"{why}, and {because}"
        # A careful reasoner is less swayed by whim.
        result[activity] = (value + rng.random() * 0.15 * (1 - 0.6 * person.get("reasoning", 0)), why)
    return result


def choose(person: dict, world: dict, relief=None, rng=None) -> tuple[str, str]:
    scores = score(person, world, relief, rng)
    activity = max(scores, key=lambda a: scores[a][0])
    return activity, scores[activity][1]
