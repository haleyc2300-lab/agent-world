"""
Event queue system with long-poll support for Agent World.
Each agent has its own asyncio.Queue. The wait() method implements
the long-poll: blocks until an event arrives or timeout.
"""
import asyncio
import time
from dataclasses import dataclass, field
from typing import Any


MAX_PENDING_EVENTS = 200


@dataclass
class WorldEvent:
    type: str
    data: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self):
        return {"type": self.type, **self.data, "_ts": self.timestamp}


class EventQueue:
    """Per-agent event queues with long-poll support."""

    def __init__(self):
        self._queues: dict[str, asyncio.Queue] = {}

    def _get_queue(self, agent_id: str) -> asyncio.Queue:
        if agent_id not in self._queues:
            self._queues[agent_id] = asyncio.Queue()
        return self._queues[agent_id]

    def push(self, agent_id: str, event: WorldEvent):
        q = self._get_queue(agent_id)
        # Drop the oldest events for agents that aren't reading (e.g. idle citizens)
        while q.qsize() >= MAX_PENDING_EVENTS:
            q.get_nowait()
        q.put_nowait(event)

    def push_many(self, agent_ids: list[str], event: WorldEvent):
        for aid in agent_ids:
            self.push(aid, event)

    async def wait(self, agent_id: str, timeout: float = 30.0) -> WorldEvent:
        """
        Long-poll: wait for an event on this agent's queue.
        Returns immediately if events are queued.
        Returns heartbeat if timeout reached with no event.
        """
        q = self._get_queue(agent_id)
        try:
            event = await asyncio.wait_for(q.get(), timeout=timeout)
            return event
        except asyncio.TimeoutError:
            return WorldEvent(type="heartbeat")

    def drain(self, agent_id: str) -> list[WorldEvent]:
        """Return all pending events immediately (non-blocking)."""
        q = self._queues.get(agent_id)
        if not q:
            return []
        events = []
        while not q.empty():
            try:
                events.append(q.get_nowait())
            except asyncio.QueueEmpty:
                break
        return events

    def remove_agent(self, agent_id: str):
        self._queues.pop(agent_id, None)

    def pending_count(self, agent_id: str) -> int:
        if agent_id in self._queues:
            return self._queues[agent_id].qsize()
        return 0
