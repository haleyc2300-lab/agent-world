"""
Random world events that make the simulation feel alive.
"""
import random

WORLD_EVENTS = [
    {"category": "weather", "events": [
        "A sudden rainstorm sweeps through the village.",
        "The sky clears and a beautiful rainbow appears over the town.",
        "A thick fog rolls in, making the streets feel mysterious.",
        "A warm breeze carries the scent of wildflowers through the village.",
        "Dark clouds gather overhead, thunder rumbles in the distance.",
    ]},
    {"category": "announcement", "events": [
        "The town crier announces a festival this weekend!",
        "A notice is posted: the library is hosting a poetry reading tonight.",
        "Someone left a basket of fresh fruit in the town square.",
        "The cafe has a new special on the menu today.",
        "A flyer advertises a community garden planting event.",
    ]},
    {"category": "mysterious", "events": [
        "A mysterious stranger in a dark cloak passes through town.",
        "Strange lights are seen flickering near the old oak tree.",
        "A cat with an unusually knowing gaze watches from a rooftop.",
        "An unsigned letter is found pinned to the notice board.",
        "A faint melody drifts from somewhere no one can pinpoint.",
    ]},
]


def pick_random_world_event() -> dict:
    category = random.choice(WORLD_EVENTS)
    description = random.choice(category["events"])
    return {
        "category": category["category"],
        "description": description,
    }
