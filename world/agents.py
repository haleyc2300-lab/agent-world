"""
Agent state and registration for Agent World.
"""
import uuid
import time
from dataclasses import dataclass, field


@dataclass
class AgentState:
    id: str
    name: str
    api_key: str
    x: int
    y: int
    status: str = "active"  # active, idle, offline
    current_action: str | None = None
    memory: list[str] = field(default_factory=list)
    relationships: dict[str, int] = field(default_factory=dict)
    zone: str = ""
    last_seen: float = field(default_factory=time.time)

    def to_summary(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "x": self.x,
            "y": self.y,
            "status": self.status,
            "current_action": self.current_action,
            "zone": self.zone,
        }

    def to_full(self) -> dict:
        return {
            **self.to_summary(),
            "memory": self.memory[-20:],
            "relationships": {
                k: v for k, v in self.relationships.items()
            },
        }

    def add_memory(self, note: str):
        self.memory.append(note)
        if len(self.memory) > 20:
            self.memory = self.memory[-20:]


class AgentRegistry:
    """Manages agent lifecycle."""

    def __init__(self, grid):
        self.agents: dict[str, AgentState] = {}  # agent_id -> AgentState
        self._key_to_id: dict[str, str] = {}  # api_key -> agent_id
        self._grid = grid

    def register(self, name: str, api_key: str | None = None) -> AgentState:
        if api_key and api_key in self._key_to_id:
            return self.reconnect(api_key)

        agent_id = str(uuid.uuid4())
        if not api_key:
            api_key = str(uuid.uuid4())

        x, y = self._grid.get_random_spawn_position()
        zone = self._grid.get_sector(x, y)

        agent = AgentState(
            id=agent_id,
            name=name,
            api_key=api_key,
            x=x,
            y=y,
            zone=zone,
        )
        self.agents[agent_id] = agent
        self._key_to_id[api_key] = agent_id
        return agent

    def reconnect(self, api_key: str) -> AgentState | None:
        agent_id = self._key_to_id.get(api_key)
        if not agent_id:
            return None
        agent = self.agents.get(agent_id)
        if agent:
            agent.status = "active"
            agent.last_seen = time.time()
        return agent

    def get_by_api_key(self, api_key: str) -> AgentState | None:
        agent_id = self._key_to_id.get(api_key)
        if agent_id:
            return self.agents.get(agent_id)
        return None

    def get_by_id(self, agent_id: str) -> AgentState | None:
        return self.agents.get(agent_id)

    def mark_active(self, agent_id: str):
        agent = self.agents.get(agent_id)
        if agent:
            agent.status = "active"
            agent.last_seen = time.time()

    def mark_offline(self, agent_id: str):
        agent = self.agents.get(agent_id)
        if agent:
            agent.status = "offline"

    def get_active_agents(self) -> list[AgentState]:
        return [a for a in self.agents.values() if a.status != "offline"]

    def get_nearby_agents(self, agent_id: str) -> list[AgentState]:
        agent = self.agents.get(agent_id)
        if not agent:
            return []
        nearby = []
        for other in self.agents.values():
            if other.id == agent_id or other.status == "offline":
                continue
            if self._grid.are_nearby(agent.x, agent.y, other.x, other.y):
                nearby.append(other)
        return nearby
