"""
Floor plans. The server is the source of truth for what stands where inside a
building; the viewer draws it and residents walk to it.

Offsets are tiles from the building's (x, y). The floor runs from dy -4 to -1.
"""
import json

# kind -> footprint width in px, matching the sprites in town_art.js
WIDTHS = {"house": 208, "grocery": 272, "shop": 240, "school": 288, "library": 272,
          "clinic": 256, "workshop": 224, "hall_extension": 272}
ENCLOSED_KINDS = tuple(WIDTHS)
OUTDOOR_KINDS = ("watchtower", "bridge", "garden", "monument", "market_stall", "porch",
                 "bench", "field")
FIXTURES = ("kitchen", "stove", "clinic_bed", "library_shelf", "shower")
# What each indoor building is for, and the outdoor room kinds.
ROOM_KINDS = {"house": ("home", "dorm"), "clinic": ("clinic",), "library": ("library",),
              "school": ("school",), "shop": ("shop", "cafe", "pub"), "grocery": ("grocery",),
              "workshop": ("workshop",), "hall_extension": ("hall",),
              "watchtower": ("watchtower",), "bridge": ("bridge",), "garden": ("garden",),
              "monument": ("monument",), "market_stall": ("market",), "porch": ("porch",),
              "bench": ("bench",), "field": ("field",)}
# fixture -> buildings that suit it best, and the shell to put up if there is none
AFFINITY = {"kitchen": ("house", "shop"), "stove": ("house", "shop"),
            "clinic_bed": ("clinic",), "library_shelf": ("library",), "shower": ("house",)}
SHELL_KIND = {"kitchen": "house", "stove": "house", "clinic_bed": "clinic",
              "library_shelf": "library", "shower": "house"}
FIXTURE_ITEMS = {"kitchen": ("stove", "counter"), "stove": ("stove",),
                 "clinic_bed": ("clinic_bed",), "library_shelf": ("library_shelf",),
                 "shower": ("shower",)}


def _row(item, dy, *xs):
    return [(item, x, dy) for x in xs]


LAYOUTS = {
    "house": [("stove", -2, -3), ("counter", -1, -3), ("bed", 1, -3), ("bed", 2, -3),
              ("shower", 2, -1), ("basin", -2, -1), ("table", -1, -1)],
    "dorm": _row("bed", -3, -2, -1, 1, 2) + [("shower", 2, -1), ("stove", -2, -1),
                                             ("table", 0, -1)],
    "cafe": [("stove", -3, -3), ("counter", -2, -3)] + _row("table", -1, -2, 0, 2)
            + [("table", 1, -3)],
    "shop": [("counter", -2, -3), ("goods", 0, -3), ("goods", 1, -3), ("table", 1, -1)],
    "grocery": [("counter", -2, -1)] + _row("goods", -3, -3, -2, 0, 1, 2) + [("goods", 2, -1)],
    "clinic": _row("clinic_bed", -3, -3, -1, 1) + [("basin", 3, -3), ("table", 2, -1)],
    "library": _row("library_shelf", -3, -3, -2, -1, 1, 2) + [("window_seat", 3, -2),
                                                              ("table", -1, -1),
                                                              ("table", 1, -1)],
    "school": _row("desk", -3, -2, 0, 2) + _row("desk", -1, -2, 0, 2) + [("counter", -4, -3)],
    "workshop": [("workshop_bench", -1, -3), ("workshop_bench", 1, -3), ("goods", -3, -3),
                 ("table", 2, -1)],
    "hall_extension": _row("table", -2, -2, 0, 2) + [("counter", -3, -3)],
}
SPARE = [(x, -2) for x in (-2, 0, 2, -1, 1)] + [(0, -3), (0, -1)]


def fittings(structure) -> list[str]:
    try:
        value = json.loads(structure.fittings_json or "[]")
    except ValueError:
        return []
    return [f for f in value if f in FIXTURES] if isinstance(value, list) else []


def placement_of(kind: str) -> str:
    return "indoor" if kind in ENCLOSED_KINDS else "outdoor"


def is_enclosed(structure) -> bool:
    """Walls and a roof are up."""
    return structure.kind in ENCLOSED_KINDS and structure.progress_pct >= 100


def layout_of(structure) -> str:
    name = structure.name.lower()
    if structure.kind == "house" and "dorm" in name:
        return "dorm"
    if structure.kind == "shop" and "cafe" in name:
        return "cafe"
    return structure.kind


def plan_of(structure) -> list[dict]:
    """The furniture inside an enclosed building; empty for anything else."""
    if not is_enclosed(structure):
        return []
    items = list(LAYOUTS.get(layout_of(structure), []))
    present = {item for item, _, _ in items}
    taken = {(dx, dy) for _, dx, dy in items}
    spare = [s for s in SPARE if s not in taken]
    for fixture in fittings(structure):
        for item in FIXTURE_ITEMS[fixture]:
            if item not in present and spare:
                dx, dy = spare.pop(0)
                items.append((item, dx, dy))
                present.add(item)
    return [{"item": item, "dx": dx, "dy": dy} for item, dx, dy in items]


def span(kind: str) -> tuple[int, int]:
    """Leftmost and rightmost tile offsets that are under the roof."""
    width = WIDTHS[kind]
    return -((width // 2 + 16) // 32), (width // 2 - 16) // 32


def inside(structure, x: int, y: int) -> bool:
    if not is_enclosed(structure):
        return False
    low, high = span(structure.kind)
    return low <= x - structure.x <= high and -4 <= y - structure.y <= -1
