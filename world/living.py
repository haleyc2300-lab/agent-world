"""
The living loop: everyone with alive=1 is in town and doing something between
MCP calls. Each world tick they walk towards what they chose (world/brain.py),
stay a while, then choose again.

It only moves residents and writes their focus_goal. Food, health and death are
settled once a season by the clerk's tick.
"""
import random

from django.db import close_old_connections

from world import brain, care, cognition, curriculum, interiors, town
from world.models import (
    Amenity, Book, CitizenLife, CitizenMemory, CrimeCase, Institution, SocietyCitizen, Structure,
)

# Someone who acted through MCP this recently is left where they put themselves.
HANDS_OFF_SECONDS = 120
SEATED = ("bed", "table", "window_seat", "desk", "clinic_bed")
OUTDOOR_SPOTS = {"water": (27, 50), "drains": (70, 47), "garden": (27, 47), "field": (40, 55),
                 "bench": (31, 51), "patrol": (47, 40), "stroll": (60, 45)}


class LivingLoop:
    def __init__(self, grid):
        self.grid = grid
        self.plans: dict[str, dict] = {}  # resident -> what they are doing
        self.rng = random.Random()
        self.ticks = 0

    def step(self, clock: dict, positions: dict, hands_off: set) -> tuple[set, dict]:
        """(ids of everyone alive, {id: move}). positions is {id: (x, y)}."""
        close_old_connections()
        self.ticks += 1
        citizens = [c for c in SocietyCitizen.objects.select_related("agent", "life")
                    if c.pk in positions and getattr(c, "life", None) and c.life.alive]
        alive = {c.pk for c in citizens}
        for gone in set(self.plans) - alive:
            del self.plans[gone]
        if not citizens:
            return alive, {}
        scene = self._scene(clock, citizens)
        moves, active = {}, []
        for citizen in citizens:
            if citizen.pk in hands_off:
                self.plans.pop(citizen.pk, None)
                active.append(citizen)
                continue
            plan = self.plans.get(citizen.pk)
            if plan and self._urgent(citizen.life, plan):
                plan = None
            if not plan or plan["left"] <= 0:
                plan = self._decide(citizen, scene, plan, positions[citizen.pk])
            moves[citizen.pk] = self._move(positions[citizen.pk], plan)
            if plan["activity"] != "withdraw":
                active.append(citizen)
        self._mark_active(active, scene["tick"])
        return alive, moves

    @staticmethod
    def _mark_active(citizens, tick):
        """Note who did something for themselves this tick; that also ends any hold."""
        stale = [c for c in citizens
                 if c.life.acted_tick != tick or c.life.consecutive_frozen_ticks]
        for c in stale:
            if c.life.care_status == care.HOLD:
                care.release(c.pk, c.agent.name, tick)
        CitizenLife.objects.filter(pk__in=[c.pk for c in stale]).update(
            acted_tick=tick, consecutive_frozen_ticks=0, care_status=None, hold_until_tick=None)

    @staticmethod
    def _urgent(life, plan) -> bool:
        return bool(life.illness or life.injury) and plan["activity"] != "clinic"

    def _scene(self, clock, citizens) -> dict:
        res = town.resources()
        structures = list(Structure.objects.all())
        incidents = town.load(res.incidents_json, {})
        memories: dict[str, list] = {}
        for m in CitizenMemory.objects.filter(importance__gte=5).order_by("-memory_id")[:200]:
            memories.setdefault(m.citizen_id, []).append((m.text, m.importance))
        watch = {h for i in Institution.objects.filter(kind="watch")
                 for h in town.load(i.holder_ids_json, [])}
        founders = Book.objects.filter(title=town.FOUNDERS_BOOK[0]).exists()
        return {
            "world": {
                "hour": clock.get("hour", 12), "temperature": res.temperature_c,
                "season": res.season, "weather": res.weather, "food": res.food,
                "hygiene": town.upkeep_level(res, "hygiene"),
                "rogue": incidents.get("rogue"), "outbreak": bool(incidents.get("outbreak")),
                "damaged": any(s.status == "damaged" for s in structures),
                "open_cases": CrimeCase.objects.exclude(status__in=("resolved", "dismissed")).exists(),
            },
            "tick": res.tick_id, "structures": structures, "memories": memories, "watch": watch,
            "founders": founders, "amenities": {a.key: (a.x, a.y) for a in Amenity.objects.all()},
            "homes": dict(town.Household.objects.values_list("pk", "home_zone")),
        }

    def person(self, citizen, scene) -> dict:
        life = citizen.life
        beliefs = town.load(life.beliefs_json, {})
        return {
            "stage": life.age_stage, "hunger": 10 if life.hunger is None else life.hunger,
            "fatigue": life.fatigue, "temp_pref": life.temp_pref_c,
            "loneliness": life.loneliness or 0, "illness": life.illness, "injury": life.injury,
            "mood": town.load(life.mood_json, {}), "school": life.school_enrolled,
            "job": life.job_title or curriculum.role(life).replace("_", " "),
            "watch": citizen.pk in scene["watch"] or "Sheriff" in citizen.agent.name,
            "how_to_live": beliefs.get("how to live"),
            "memories": scene["memories"].get(citizen.pk, [])[:6],
            "read_founders": bool(town.load(life.skills_json, {}).get("founding")),
            "reasoning": curriculum.reasoning(life), "guilt": curriculum.conscience(life)["guilt"],
            "studied": [a for track, level in curriculum.mastery(life).items() if level >= 40
                        for a in curriculum.TRACKS[track]["leans"]],
        }

    def _decide(self, citizen, scene, old, here) -> dict:
        life = citizen.life
        relief = dict(old["relief"]) if old else {}
        relief = {a: v - 0.34 for a, v in relief.items() if v > 0.34}
        if old:
            relief[old["activity"]] = 1.0
        if town.is_pet(citizen):
            activity, why = self.rng.choice((
                ("sit", "the sunbeam is warm"), ("stroll", "something smells interesting"),
                ("sleep", "it is nap time")))
        else:
            activity, why = cognition.decide(
                self.person(citizen, scene), scene["world"],
                town.load(life.action_weights_json, {}), relief, self.rng)
        place, pose, indoors, doing = brain.ACTIVITIES[activity]
        if activity == "withdraw":
            return self._withdrawn(citizen, scene, why, here)
        if town.is_pet(citizen):
            place = ("miso_sunbeam" if activity == "sit" else "stroll",)
            doing = {"sit": "basking", "stroll": "prowling", "sleep": "napping"}[activity]
            pose = "sleep" if activity == "sleep" else ""
        target, name, item = self._place(citizen, place, indoors and not town.is_pet(citizen), scene)
        if item in SEATED and not pose:
            pose = "sit"
        goal = f"{why[0].upper()}{why[1:]}: {doing}" + (f" at {name}" if name else "")
        # A goal the resident set themselves stands until the next town tick.
        if life.own_goal_tick != scene["tick"]:
            CitizenLife.objects.filter(pk=citizen.pk).update(focus_goal=goal[:280])
            if activity == "read" and scene["founders"]:
                skills = town.load(life.skills_json, {})
                if not skills.get("founding"):
                    skills["founding"] = 1
                    CitizenLife.objects.filter(pk=citizen.pk).update(
                        skills_json=town.dump(skills),
                        action_weights_json=town.dump(cognition.plasticity_update(
                            town.load(life.action_weights_json, {}), "book")))
        if activity == "amends":
            curriculum.repaired(life, 20)
            CitizenLife.objects.filter(pk=citizen.pk).update(
                beliefs_json=life.beliefs_json,
                action_weights_json=town.dump(cognition.plasticity_update(
                    town.load(life.action_weights_json, {}), "repair")))
        plan = {"activity": activity, "target": target, "pose": pose, "indoors": indoors,
                "doing": doing, "relief": relief, "left": self.rng.randint(4, 9), "there": False}
        self.plans[citizen.pk] = plan
        return plan

    def _withdrawn(self, citizen, scene, why, here) -> dict:
        """They stay put; after three quiet ticks someone walks them to the clinic."""
        target, name, pose, doing = here, "", "sit", "keeping to themselves"
        if (citizen.life.consecutive_frozen_ticks or 0) >= care.CLINIC_AT:
            target, name, _ = self._place(citizen, (("clinic",), ("clinic_bed",)), True, scene)
            pose, doing = "sleep", "resting in the clinic's care"
        CitizenLife.objects.filter(pk=citizen.pk).update(
            focus_goal=f"{why[0].upper()}{why[1:]}: {doing}"[:280])
        # left=0: weigh it again at every step, so they get up as soon as they can.
        plan = {"activity": "withdraw", "target": target, "pose": pose, "indoors": bool(name),
                "doing": doing, "relief": {}, "left": 0, "there": False}
        self.plans[citizen.pk] = plan
        return plan

    def _place(self, citizen, place, indoors, scene) -> tuple[tuple[int, int], str, str]:
        """(tile, the building's name, the furniture there)."""
        spread = self.rng
        if not indoors:
            key = place[0]
            name, spot = "", scene["amenities"].get(key) or OUTDOOR_SPOTS.get(key)
            if key == "damaged":
                broken = next((s for s in scene["structures"] if s.status == "damaged"), None)
                spot, name = ((broken.x, broken.y + 1), broken.name) if broken else (None, "")
            if key == "patrol" and scene["world"]["rogue"]:
                zone = scene["world"]["rogue"].get("zone")
                if zone in self.grid.sectors:
                    spot = self.grid.get_sector_center(zone)
            if not spot or key == "stroll":
                zone = citizen.zone if citizen.zone in self.grid.sectors else None
                spot = self.grid.get_random_position_in_sector(zone) if zone else OUTDOOR_SPOTS["stroll"]
            x, y = spot[0] + spread.randint(-4, 4), spot[1] + spread.randint(-2, 3)
            return self._outside(x, y), name, ""

        kinds, items = place
        options = [s for s in scene["structures"]
                   if s.kind in kinds and interiors.is_enclosed(s)]
        if citizen.life.age_stage in town.MINOR_STAGES:
            options = [s for s in options if "Rose and Crown" not in s.name] or options
        home_zone = scene["homes"].get(citizen.life.household_id) or citizen.zone
        number = sum(map(ord, citizen.pk))
        if "house" in kinds and kinds[0] == "house":
            at_home = [s for s in options if s.zone == home_zone]
            options = at_home or [s for s in options if "Dorm" in s.name] or options
        if not options:
            return self._outside(*OUTDOOR_SPOTS["stroll"]), "", ""
        options.sort(key=lambda s: (s.kind != kinds[0], s.structure_id))
        preferred = [s for s in options if s.kind == options[0].kind]
        building = preferred[number % len(preferred)]
        plan = interiors.plan_of(building)
        matches = next((m for wanted in items
                        if (m := [p for p in plan if p["item"] == wanted])), [])
        low, high = interiors.span(building.kind)
        if matches:
            spot = matches[number % len(matches)]
            dx, dy, item = spot["dx"], spot["dy"], spot["item"]
            if item in ("table", "desk"):
                dx += spread.choice((-1, 0, 1))
            elif item not in ("bed", "clinic_bed", "window_seat", "shower"):
                dy += 1  # stand in front of it
        else:
            dx, dy, item = spread.randint(low, high), spread.choice((-2, -1)), ""
        dx = max(low, min(high, dx))
        return (building.x + dx, building.y + max(-4, min(-1, dy))), building.name, item

    def _outside(self, x, y) -> tuple[int, int]:
        x = max(1, min(self.grid.maze_width - 2, x))
        y = max(1, min(self.grid.maze_height - 2, y))
        return (x, y) if self.grid.is_walkable(x, y) else \
            self.grid.find_nearest_walkable(x, y) or (x, y)

    def _move(self, here, plan) -> dict:
        """One stride towards the target; stride length varies from person to person."""
        x, y = here
        tx, ty = plan["target"]
        dx, dy = tx - x, ty - y
        distance = max(abs(dx), abs(dy))
        stride = self.rng.randint(5, 10)
        if distance > stride:
            x, y = self._outside(x + round(dx * stride / distance), y + round(dy * stride / distance))
            return {"x": x, "y": y, "pose": "", "action": f"walking ({plan['doing']})"}
        plan["left"] -= 1
        x, y = tx, ty
        # Standing about outdoors, they shift around; seated and indoors they stay put.
        if plan["there"] and not plan["pose"] and not plan["indoors"] and self.rng.random() < 0.6:
            x, y = self._outside(tx + self.rng.randint(-2, 2), ty + self.rng.randint(-1, 1))
        plan["there"] = True
        return {"x": x, "y": y, "pose": plan["pose"], "action": plan["doing"]}
