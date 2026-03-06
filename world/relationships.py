"""
Relationship system for Agent World.
Tracks pairwise scores between agents and emits threshold-crossing events.
"""

THRESHOLDS = [
    (80, "close_friend", "close friend"),
    (50, "friend", "friend"),
    (20, "acquaintance", "acquaintance"),
    (-20, "rival", "rival"),
    (-50, "enemy", "enemy"),
]

POSITIVE_EMOTES = {"waves", "smiles", "nods", "claps", "cheers", "hugs", "winks", "bows", "greets", "applauds"}
NEGATIVE_EMOTES = {"glares", "scoffs", "frowns", "sneers", "growls", "hisses", "mocks", "shoves", "ignores", "scowls"}


def classify_emote(emote_text: str) -> str:
    """Returns 'positive', 'negative', or 'neutral'."""
    lower = emote_text.lower()
    for word in POSITIVE_EMOTES:
        if word in lower:
            return "positive"
    for word in NEGATIVE_EMOTES:
        if word in lower:
            return "negative"
    return "neutral"


def get_relationship_label(score: int) -> str:
    if score >= 80:
        return "close friend"
    elif score >= 50:
        return "friend"
    elif score >= 20:
        return "acquaintance"
    elif score <= -50:
        return "enemy"
    elif score <= -20:
        return "rival"
    return "neutral"


def check_threshold_crossing(old_score: int, new_score: int) -> str | None:
    """Returns the new label if a threshold was crossed, else None."""
    for threshold, key, label in THRESHOLDS:
        if threshold > 0:
            if old_score < threshold <= new_score:
                return label
        else:
            if old_score > threshold >= new_score:
                return label
    return None


class RelationshipManager:
    def __init__(self):
        # (agent_a, agent_b) -> tick count of colocation (sorted pair)
        self._colocation_ticks: dict[tuple[str, str], int] = {}

    @staticmethod
    def _pair(a: str, b: str) -> tuple[str, str]:
        return (min(a, b), max(a, b))

    def update_score(self, agents_dict: dict, agent_a: str, agent_b: str, delta: int) -> list:
        """
        Update relationship score between two agents.
        Returns list of threshold-crossing events (WorldEvent dicts).
        """
        from world.events import WorldEvent

        events = []
        a_state = agents_dict.get(agent_a)
        b_state = agents_dict.get(agent_b)
        if not a_state or not b_state:
            return events

        # Update A's view of B
        old_a = a_state.relationships.get(agent_b, 0)
        new_a = max(-100, min(100, old_a + delta))
        a_state.relationships[agent_b] = new_a

        crossing = check_threshold_crossing(old_a, new_a)
        if crossing:
            events.append(WorldEvent(
                type="relationship_changed",
                data={"with": b_state.name, "with_id": agent_b,
                      "delta": delta, "new_score": new_a, "label": crossing}
            ))

        # Update B's view of A
        old_b = b_state.relationships.get(agent_a, 0)
        new_b = max(-100, min(100, old_b + delta))
        b_state.relationships[agent_a] = new_b

        crossing_b = check_threshold_crossing(old_b, new_b)
        if crossing_b:
            events.append(WorldEvent(
                type="relationship_changed",
                data={"with": a_state.name, "with_id": agent_a,
                      "delta": delta, "new_score": new_b, "label": crossing_b}
            ))

        return events

    def track_colocation(self, agent_a: str, agent_b: str) -> int:
        """Increment colocation counter, return new count."""
        pair = self._pair(agent_a, agent_b)
        self._colocation_ticks[pair] = self._colocation_ticks.get(pair, 0) + 1
        return self._colocation_ticks[pair]

    def reset_colocation(self, agent_a: str, agent_b: str):
        pair = self._pair(agent_a, agent_b)
        self._colocation_ticks.pop(pair, None)
