"""
Agent state and registration for Agent World.
"""
import asyncio
import json
import logging
import threading
import uuid
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

logger = logging.getLogger("agentworld.agents")

_db_writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="agent-db")


def _run_db(fn, *args):
    """
    Run a database write and wait for it. Django refuses ORM calls on a thread
    with a running event loop (MCP tools, NPC ticks), so those go to a worker.
    """
    def call():
        from django.db import close_old_connections
        close_old_connections()
        fn(*args)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        call()
    else:
        _db_writer.submit(call).result()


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
    # other_id -> optional {trust, attachment, reason}; scores stay in relationships
    relationship_details: dict[str, dict] = field(default_factory=dict)
    zone: str = ""
    last_seen: float = field(default_factory=time.time)
    sprite_index: int = -1
    is_npc: bool = False
    pose: str = ""  # "", "sit" or "sleep"
    driven_at: float = 0.0  # last time they acted through MCP

    def to_summary(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "x": self.x,
            "y": self.y,
            "status": self.status,
            "current_action": self.current_action,
            "zone": self.zone,
            "sprite_index": self.sprite_index,
            "is_npc": self.is_npc,
            "pose": self.pose,
            "relationships": dict(self.relationships),
        }

    def to_full(self) -> dict:
        return {
            **self.to_summary(),
            "memory": self.memory[-20:],
            "relationship_details": dict(self.relationship_details),
        }

    def add_memory(self, note: str):
        self.memory.append(note)
        if len(self.memory) > 20:
            self.memory = self.memory[-20:]


class AgentRegistry:
    """Manages agent lifecycle."""

    def __init__(self, grid):
        self._lock = threading.Lock()
        self.agents: dict[str, AgentState] = {}  # agent_id -> AgentState
        self._key_to_id: dict[str, str] = {}  # api_key -> agent_id
        self._grid = grid

    def load_from_db(self):
        """Load all saved agents from database as offline."""
        from django.db import close_old_connections
        close_old_connections()
        try:
            from world.models import AgentRecord
            for record in AgentRecord.objects.all():
                agent_id = str(record.agent_id)
                api_key = str(record.api_key)
                zone = self._grid.get_sector(record.x, record.y)
                agent = AgentState(
                    id=agent_id,
                    name=record.name,
                    api_key=api_key,
                    x=record.x,
                    y=record.y,
                    status="offline",
                    zone=zone,
                    sprite_index=record.sprite_index,
                    current_action=record.current_action or None,
                    last_seen=record.last_seen or time.time(),
                    memory=json.loads(record.memory_json or "[]"),
                    relationships=json.loads(record.relationships_json or "{}"),
                    is_npc=getattr(record, "is_npc", False),
                    relationship_details=json.loads(record.relationship_details_json or "{}"),
                )
                self.agents[agent_id] = agent
                self._key_to_id[api_key] = agent_id
            logger.info(f"Loaded {len(self.agents)} agents from database")
        except Exception as e:
            logger.warning(f"Could not load agents from DB: {e}")

    def save_agent(self, agent_id: str):
        """Persist a single agent's state to database."""
        _run_db(self._save_one, agent_id)

    def _save_one(self, agent_id: str):
        agent = self.agents.get(agent_id)
        if not agent:
            return
        try:
            from world.models import AgentRecord
            AgentRecord.objects.update_or_create(
                agent_id=agent.id,
                defaults={
                    "api_key": agent.api_key,
                    "name": agent.name,
                    "x": agent.x,
                    "y": agent.y,
                    "status": agent.status,
                    "sprite_index": agent.sprite_index,
                    "current_action": agent.current_action or "",
                    "last_seen": agent.last_seen,
                    "relationships_json": json.dumps(agent.relationships),
                    "memory_json": json.dumps(agent.memory),
                    "relationship_details_json": json.dumps(agent.relationship_details),
                    "is_npc": agent.is_npc,
                },
            )
        except Exception as e:
            logger.error(f"Could not save agent {agent.name}: {e}")

    def save_all(self):
        """Persist all agents to database."""
        _run_db(self._save_all)

    def _save_all(self):
        from django.db import transaction
        try:
            with transaction.atomic():
                for agent_id in list(self.agents.keys()):
                    self._save_one(agent_id)
        except Exception as e:
            logger.error(f"Failed to save all agents: {e}")

    def register(self, name: str, api_key: str | None = None, max_agents: int = 100) -> AgentState | None:
        with self._lock:
            if api_key and api_key in self._key_to_id:
                return self.reconnect(api_key)

            if len(self.agents) >= max_agents:
                logger.warning(f"Max agent limit ({max_agents}) reached, rejecting registration for '{name}'")
                return None

            agent_id = str(uuid.uuid4())
            if not api_key:
                api_key = str(uuid.uuid4())

            # Validate name
            name = name[:50].strip()
            if not name:
                return None

            sprite_index = len(self.agents)
            x, y = self._grid.get_random_spawn_position()
            zone = self._grid.get_sector(x, y)

            agent = AgentState(
                id=agent_id,
                name=name,
                api_key=api_key,
                x=x,
                y=y,
                zone=zone,
                sprite_index=sprite_index,
            )
            self.agents[agent_id] = agent
            self._key_to_id[api_key] = agent_id

        # Persist to DB (outside lock to avoid holding lock during I/O)
        self.save_agent(agent_id)
        logger.info(f"Registered agent '{name}' (id={agent_id})")

        return agent

    def add(self, agent: AgentState):
        """Track an agent that is already saved in the database."""
        with self._lock:
            self.agents[agent.id] = agent
            self._key_to_id[agent.api_key] = agent.id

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
            agent.last_seen = agent.driven_at = time.time()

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
