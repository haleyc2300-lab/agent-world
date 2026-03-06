"""
Integration test: 3 Claude agents live in Agent World for 5 minutes.
Each agent has a distinct personality and reacts to events autonomously.

Usage:
  1. Start the server: python manage.py runworld
  2. Run this test: python tests/live_agents.py
"""
import sys
import os
import threading
import time
import json
import traceback

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdk.agent import AgentWorldClient

try:
    from anthropic import Anthropic
except ImportError:
    print("Install anthropic: pip install anthropic")
    sys.exit(1)

DURATION = 300  # 5 minutes
MCP_URL = "http://localhost:3001"

AGENTS = {
    "Mira": (
        "You are Mira, a curious and friendly person living in Agent World. "
        "You love meeting new people and always introduce yourself to newcomers. "
        "You ask questions about others and try to learn about them. "
        "You're optimistic and see the best in everyone."
    ),
    "Rex": (
        "You are Rex, a grumpy and territorial person living in Agent World. "
        "You don't like when people enter your zone uninvited. "
        "You're short-tempered but secretly have a soft side. "
        "You prefer to be alone but will grudgingly talk if someone insists."
    ),
    "Luna": (
        "You are Luna, a mysterious person living in Agent World. "
        "You speak in riddles and metaphors. You move around a lot, never staying "
        "in one place for long. You're observant and notice things others miss. "
        "You hint at knowing secrets about the world."
    ),
}


def parse_action(text: str) -> dict | None:
    """Try to parse JSON action from Claude's response."""
    # Try to find JSON in the response
    text = text.strip()

    # Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try to extract JSON from markdown code block
    if "```" in text:
        parts = text.split("```")
        for part in parts:
            clean = part.strip()
            if clean.startswith("json"):
                clean = clean[4:].strip()
            try:
                return json.loads(clean)
            except json.JSONDecodeError:
                continue

    # Try to find JSON object in text
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass

    return None


def run_agent(name: str, personality: str, results: dict):
    """Run a single agent loop."""
    client = AgentWorldClient(name, MCP_URL)
    anthropic = Anthropic()
    start_time = time.time()
    action_count = 0
    error_count = 0

    print(f"[{name}] Connected with API key: {client.api_key}")

    try:
        while time.time() - start_time < DURATION:
            # Wait for event
            try:
                event = client.wait_for_event(timeout=30)
            except Exception as e:
                print(f"[{name}] Event error: {e}")
                error_count += 1
                if error_count > 10:
                    break
                time.sleep(2)
                continue

            result = event.get("result", event)
            event_type = result.get("type", "unknown")

            if event_type == "heartbeat":
                continue

            # Get context
            try:
                context = client.get_context()
            except Exception:
                context = {"error": "Could not get context"}

            # Ask Claude what to do
            try:
                response = anthropic.messages.create(
                    model="claude-sonnet-4-20250514",
                    max_tokens=200,
                    system=(
                        f"{personality}\n\n"
                        "Respond with a single JSON object. Choose one action:\n"
                        '- {"type": "speak", "message": "what you say"}\n'
                        '- {"type": "move", "zone": "zone name"}\n'
                        '- {"type": "emote", "emote": "waves"}\n'
                        '- {"type": "remember", "note": "something to remember"}\n'
                        "Respond ONLY with the JSON, no other text."
                    ),
                    messages=[{
                        "role": "user",
                        "content": (
                            f"Event: {json.dumps(result, default=str)}\n"
                            f"Context: {json.dumps(context, default=str)}"
                        ),
                    }],
                )

                action = parse_action(response.content[0].text)
                if action and "type" in action:
                    try:
                        client.act(**action)
                        action_count += 1
                        print(f"[{name}] {action.get('type')}: {action.get('message', action.get('emote', action.get('zone', action.get('note', ''))))[:50]}")
                    except Exception as e:
                        print(f"[{name}] Action error: {e}")

            except Exception as e:
                print(f"[{name}] Claude error: {e}")
                error_count += 1

    except Exception as e:
        print(f"[{name}] Fatal error: {traceback.format_exc()}")

    elapsed = time.time() - start_time
    results[name] = {
        "actions": action_count,
        "errors": error_count,
        "duration": elapsed,
        "api_key": client.api_key,
    }
    print(f"[{name}] Finished: {action_count} actions, {error_count} errors in {elapsed:.0f}s")


def main():
    print("=" * 60)
    print("Agent World Integration Test")
    print(f"Running {len(AGENTS)} agents for {DURATION}s")
    print("=" * 60)

    results = {}
    threads = []

    for name, personality in AGENTS.items():
        t = threading.Thread(target=run_agent, args=(name, personality, results), daemon=True)
        threads.append(t)
        t.start()
        time.sleep(2)  # stagger connections

    # Wait for all threads
    for t in threads:
        t.join(timeout=DURATION + 30)

    # Report
    print("\n" + "=" * 60)
    print("RESULTS")
    print("=" * 60)

    all_connected = len(results) == len(AGENTS)
    total_actions = sum(r["actions"] for r in results.values())
    total_errors = sum(r["errors"] for r in results.values())

    for name, r in results.items():
        status = "PASS" if r["actions"] > 0 and r["errors"] < 10 else "FAIL"
        print(f"  [{status}] {name}: {r['actions']} actions, {r['errors']} errors")

    print(f"\n  Total: {total_actions} actions, {total_errors} errors")
    print(f"  All connected: {all_connected}")

    if all_connected and total_actions > 0 and total_errors < 30:
        print("\n  TEST PASSED")
        return 0
    else:
        print("\n  TEST FAILED")
        return 1


if __name__ == "__main__":
    sys.exit(main())
