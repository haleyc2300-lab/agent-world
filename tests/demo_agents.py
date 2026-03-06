"""
Demo: 3 scripted agents living in Agent World.
No API key needed — agents follow simple behavioral rules.

Usage:
  1. Start server: cd environment/frontend_server && python3 manage.py runworld
  2. Open browser: http://localhost:8000
  3. Run this: python3 tests/demo_agents.py
"""
import sys
import os
import threading
import time
import json
import random

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sdk.agent import AgentWorldClient

MCP_URL = "http://localhost:3001"
DURATION = 120  # 2 minutes

ZONES = [
    "Hobbs Cafe", "Johnson Park", "The Rose and Crown Pub",
    "Oak Hill College", "Harvey Oak Supply Store",
    "The Willows Market and Pharmacy",
]

AGENTS = {
    "Mira": {
        "greetings": [
            "Hey there! I'm Mira, nice to meet you!",
            "Oh hello! What brings you here?",
            "Hi! Isn't it a beautiful day in the ville?",
            "Welcome! I love meeting new people!",
        ],
        "idle": [
            "I wonder who I'll meet today...",
            "This place is so lovely!",
            "I should explore more of the town.",
        ],
        "move_chance": 0.1,
        "speak_chance": 0.9,
    },
    "Rex": {
        "greetings": [
            "Hmph. What do you want?",
            "This is MY spot. Find your own.",
            "Great. More people.",
            "*grumbles* Can't a guy get some peace?",
        ],
        "idle": [
            "Finally, some quiet.",
            "People need to learn boundaries.",
            "At least the coffee here is decent.",
        ],
        "move_chance": 0.08,
        "speak_chance": 0.7,
    },
    "Luna": {
        "greetings": [
            "The stars whispered you would come...",
            "Interesting... the shadows shift when you arrive.",
            "Do you hear it too? The world is speaking.",
            "We meet where paths converge. Curious.",
        ],
        "idle": [
            "The wind carries secrets today...",
            "I sense something changing in the world.",
            "Time moves differently here, don't you think?",
        ],
        "move_chance": 0.12,
        "speak_chance": 0.8,
    },
}


def run_agent(name: str, config: dict, results: dict):
    client = AgentWorldClient(name, MCP_URL)
    start_time = time.time()
    action_count = 0

    print(f"[{name}] Connected! API key: {client.api_key[:8]}...")

    # All agents start at the same zone to guarantee interaction
    start_zone = "Hobbs Cafe"
    client.act("move", zone=start_zone)
    print(f"[{name}] Starting at {start_zone}")

    # Initial greeting after arriving
    time.sleep(2)
    msg = random.choice(config["greetings"])
    client.act("speak", message=msg)
    action_count += 1
    print(f"[{name}] says: {msg}")

    try:
        while time.time() - start_time < DURATION:
            try:
                event = client.wait_for_event(timeout=10)
            except Exception as e:
                print(f"[{name}] Connection error: {e}")
                time.sleep(3)
                continue

            result = event.get("result", event)
            event_type = result.get("type", "unknown")

            if event_type == "heartbeat":
                # Occasionally do something on heartbeat
                if random.random() < config["move_chance"]:
                    zone = random.choice(ZONES)
                    client.act("move", zone=zone)
                    action_count += 1
                    print(f"[{name}] Wandered to {zone}")
                continue

            if event_type == "agent_arrived":
                arrived = result.get("agent", {}).get("name", "someone")
                if random.random() < config["speak_chance"]:
                    msg = random.choice(config["greetings"])
                    client.act("speak", message=msg)
                    action_count += 1
                    print(f"[{name}] -> {arrived}: {msg}")

            elif event_type == "message":
                sender = result.get("from", "someone")
                msg = result.get("message", "")
                print(f"[{name}] heard {sender} say: {msg}")

                # Sometimes respond
                if random.random() < config["speak_chance"] * 0.5:
                    responses = {
                        "Mira": [
                            f"That's so interesting, {sender}!",
                            f"I totally agree, {sender}!",
                            "Tell me more!",
                        ],
                        "Rex": [
                            "Whatever.",
                            "Did I ask?",
                            f"Look {sender}, I'm busy.",
                        ],
                        "Luna": [
                            "The echoes of your words ripple through time...",
                            f"Fascinating, {sender}. The universe listens.",
                            "Perhaps. Perhaps not. Who can say?",
                        ],
                    }
                    reply = random.choice(responses.get(name, ["..."]))
                    client.act("speak", message=reply)
                    action_count += 1
                    print(f"[{name}] replied: {reply}")

            elif event_type == "tick":
                nearby = result.get("nearby", [])

                # If people are nearby, chat or emote
                if nearby:
                    roll = random.random()
                    if roll < 0.4:
                        # Say something idle/social
                        msg = random.choice(config["idle"])
                        client.act("speak", message=msg)
                        action_count += 1
                        print(f"[{name}] says: {msg}")
                    elif roll < 0.6:
                        emotes = {
                            "Mira": ["smiles warmly", "waves", "looks around curiously"],
                            "Rex": ["scowls", "crosses arms", "glares"],
                            "Luna": ["gazes at the sky", "whispers to herself", "nods mysteriously"],
                        }
                        emote = random.choice(emotes.get(name, ["stands quietly"]))
                        client.act("emote", emote=emote)
                        action_count += 1
                        print(f"[{name}] *{emote}*")
                else:
                    # Alone — maybe wander
                    if random.random() < config["move_chance"]:
                        zone = random.choice(ZONES)
                        client.act("move", zone=zone)
                        action_count += 1
                        print(f"[{name}] Wandered to {zone}")

            elif event_type == "relationship_changed":
                who = result.get("with", "someone")
                label = result.get("label", "")
                score = result.get("new_score", 0)
                print(f"[{name}] Relationship with {who}: {label} (score: {score})")

                # Remember it
                client.act("remember", note=f"{who} is now my {label}")
                action_count += 1

    except KeyboardInterrupt:
        pass

    elapsed = time.time() - start_time
    results[name] = {"actions": action_count, "duration": elapsed}
    print(f"[{name}] Done: {action_count} actions in {elapsed:.0f}s")


def main():
    print("=" * 50)
    print("  Agent World Demo - 3 Scripted Agents")
    print(f"  Running for {DURATION}s")
    print("  Open http://localhost:8000 to watch!")
    print("=" * 50)
    print()

    results = {}
    threads = []

    for name, config in AGENTS.items():
        t = threading.Thread(target=run_agent, args=(name, config, results), daemon=True)
        threads.append(t)
        t.start()
        time.sleep(3)  # stagger so agents see each other arrive

    try:
        for t in threads:
            t.join(timeout=DURATION + 10)
    except KeyboardInterrupt:
        print("\nStopping agents...")

    print()
    print("=" * 50)
    print("  RESULTS")
    print("=" * 50)
    for name, r in results.items():
        print(f"  {name}: {r['actions']} actions in {r['duration']:.0f}s")

    total = sum(r["actions"] for r in results.values())
    print(f"\n  Total: {total} actions across {len(results)} agents")


if __name__ == "__main__":
    main()
