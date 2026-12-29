"""
A resident's closet: the list of outfits kept in citizen_life.wardrobe_json.

Pure functions with no database access, so the migration can use them too.
An outfit is {outfit_id, name, outfit_style, outfit_color}.
"""
import json

OUTFIT_STYLES = ("shirt", "dress", "coat", "overalls", "robe")
MAX_OUTFITS = 30
# Spare clothes every closet starts with, besides what the resident is wearing.
STARTERS = (("shirt", "cream"), ("coat", "brown"), ("overalls", "blue"))


def key_of(outfit: dict) -> tuple[str, str]:
    return (str(outfit.get("outfit_style", "")).strip().lower(),
            str(outfit.get("outfit_color", "")).strip().lower())


def find(closet: list[dict], outfit: dict) -> dict | None:
    return next((o for o in closet if not o.get("item") and key_of(o) == key_of(outfit)), None)


def add(closet: list[dict], style: str, color: str, name: str = "") -> dict:
    """Append an outfit (or return the one already owned). Changes `closet` in place."""
    owned = find(closet, {"outfit_style": style, "outfit_color": color})
    if owned:
        return owned
    outfit = {
        "outfit_id": max((o.get("outfit_id", 0) for o in closet), default=0) + 1,
        "name": name or f"{color} {style}".strip(),
        "outfit_style": style,
        "outfit_color": color,
    }
    closet.append(outfit)
    return outfit


def add_item(closet: list[dict], item: str, name: str = "") -> dict:
    """A closet fixture that is not an outfit, such as a coat hook or extra socks."""
    owned = next((o for o in closet if o.get("item") == item), None)
    if owned:
        return owned
    entry = {"outfit_id": max((o.get("outfit_id", 0) for o in closet), default=0) + 1,
             "item": item, "name": name or item.replace("_", " ")}
    closet.append(entry)
    return entry


def starting_closet(appearance_json: str) -> list[dict]:
    """The outfit in appearance_json first, then the starter clothes."""
    try:
        look = json.loads(appearance_json or "{}")
    except ValueError:
        look = {}
    closet = []
    if isinstance(look, dict) and look.get("outfit_style") and look.get("outfit_color"):
        add(closet, str(look["outfit_style"]), str(look["outfit_color"]))
    for style, color in STARTERS:
        add(closet, style, color)
    return closet
