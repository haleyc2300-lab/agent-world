import asyncio
import time

import pytest
import pytest_asyncio

from world.engine import WorldEngine
from world.agents import AgentRegistry, AgentState
from world.events import EventQueue, WorldEvent
from world.relationships import RelationshipManager
from world.grid import Grid


# ---- Fixtures ----

@pytest.fixture(autouse=True)
def reset_engine_singleton():
    """Reset WorldEngine singleton between tests."""
    WorldEngine._instance = None
    yield
    WorldEngine._instance = None


@pytest.fixture
def grid():
    return Grid()


@pytest.fixture
def registry(grid):
    reg = AgentRegistry(grid)
    return reg


@pytest.fixture
def engine(grid):
    """Create a WorldEngine without loading from DB."""
    eng = WorldEngine.__new__(WorldEngine)
    eng._start_time = time.time()
    eng.clock = {"day": 1, "hour": 6, "minute": 0}
    eng.grid = grid
    eng.agents = AgentRegistry(grid)
    eng.events = EventQueue()
    eng.relationships = RelationshipManager()
    eng._previous_nearby = {}
    eng._recent_events = []
    eng._tick_count = 0
    eng._broadcast_callback = None
    eng._action_timestamps = {}
    return eng


# ---- AgentRegistry Tests ----

@pytest.mark.django_db
class TestAgentRegistry:
    def test_register_creates_agent(self, registry):
        agent = registry.register("Alice")
        assert isinstance(agent, AgentState)
        assert agent.name == "Alice"
        assert agent.api_key
        assert agent.sprite_index >= 0

    def test_register_with_existing_key_reconnects(self, registry):
        agent1 = registry.register("Bob", api_key="test-key-123")
        agent2 = registry.register("Bob", api_key="test-key-123")
        assert agent1.id == agent2.id

    def test_reconnect_sets_active(self, registry):
        agent = registry.register("Carol", api_key="key-carol")
        agent.status = "offline"
        reconnected = registry.reconnect("key-carol")
        assert reconnected.status == "active"

    def test_get_by_api_key(self, registry):
        agent = registry.register("Dave", api_key="key-dave")
        found = registry.get_by_api_key("key-dave")
        assert found is not None
        assert found.id == agent.id
        assert found.name == "Dave"

    def test_save_and_load_from_db(self, grid):
        reg1 = AgentRegistry(grid)
        agent = reg1.register("Eve", api_key="key-eve")
        agent_id = agent.id
        reg1.save_agent(agent_id)

        # Create a fresh registry and load from DB
        reg2 = AgentRegistry(grid)
        reg2.load_from_db()
        loaded = reg2.get_by_api_key("key-eve")
        assert loaded is not None
        assert loaded.name == "Eve"
        assert loaded.id == agent_id
        assert loaded.api_key == "key-eve"


# ---- WorldEngine Tests ----

@pytest.mark.django_db
class TestWorldEngine:
    def test_advance_clock(self, engine):
        engine._advance_clock()
        assert engine.clock == {"day": 1, "hour": 6, "minute": 15}

    def test_advance_clock_hour_rollover(self, engine):
        engine.clock = {"day": 1, "hour": 6, "minute": 45}
        engine._advance_clock()
        assert engine.clock == {"day": 1, "hour": 7, "minute": 0}

    def test_advance_clock_day_rollover(self, engine):
        engine.clock = {"day": 1, "hour": 23, "minute": 45}
        engine._advance_clock()
        assert engine.clock == {"day": 2, "hour": 0, "minute": 0}

    def test_handle_speak(self, engine):
        agent = engine.agents.register("Speaker", api_key="key-speaker")
        result = engine.handle_action(agent.id, {"type": "speak", "message": "Hello!"})
        assert result.get("ok") is True
        assert len(engine._recent_events) > 0
        assert "Speaker" in engine._recent_events[-1]["description"]

    def test_handle_move(self, engine):
        agent = engine.agents.register("Mover", api_key="key-mover")
        sector = engine.grid.sector_names[0]
        result = engine.handle_action(agent.id, {"type": "move", "zone": sector})
        assert result.get("ok") is True
        assert result.get("zone") is not None
        assert "position" in result

    def test_handle_whisper(self, engine):
        agent_a = engine.agents.register("Whisperer", api_key="key-whisper-a")
        agent_b = engine.agents.register("Listener", api_key="key-whisper-b")
        # Put both in same sector
        sector = engine.grid.sector_names[0]
        pos = engine.grid.get_random_position_in_sector(sector)
        agent_a.x, agent_a.y = pos
        agent_a.zone = sector
        agent_b.x, agent_b.y = pos
        agent_b.zone = sector

        result = engine.handle_action(agent_a.id, {
            "type": "whisper",
            "message": "secret",
            "target": "Listener",
        })
        assert result.get("ok") is True
        assert result.get("whispered_to") == "Listener"
        assert engine.events.pending_count(agent_b.id) >= 1

    def test_handle_remember(self, engine):
        agent = engine.agents.register("Thinker", api_key="key-thinker")
        result = engine.handle_action(agent.id, {
            "type": "remember",
            "note": "I like pizza",
        })
        assert result.get("ok") is True
        assert result.get("memory_count") == 1
        assert "I like pizza" in agent.memory

    def test_rate_limiting(self, engine):
        agent = engine.agents.register("Spammer", api_key="key-spammer")
        for i in range(10):
            result = engine.handle_action(agent.id, {"type": "speak", "message": f"msg {i}"})
            assert "error" not in result, f"Action {i} should succeed"
        # 11th should be rate limited
        result = engine.handle_action(agent.id, {"type": "speak", "message": "too many"})
        assert "error" in result
        assert "Rate limit" in result["error"]

    def test_get_health(self, engine):
        health = engine.get_health()
        assert health["status"] == "ok"
        assert "uptime_seconds" in health
        assert "tick_count" in health
        assert "active_agents" in health
        assert "total_agents" in health
        assert "clock" in health


# ---- EventQueue Tests ----

class TestEventQueue:
    @pytest.mark.asyncio
    async def test_push_and_wait(self):
        eq = EventQueue()
        event = WorldEvent(type="test", data={"msg": "hi"})
        eq.push("agent-1", event)

        result = await eq.wait("agent-1", timeout=1.0)
        assert result.type == "test"
        assert result.data["msg"] == "hi"

    @pytest.mark.asyncio
    async def test_wait_timeout_returns_heartbeat(self):
        eq = EventQueue()
        result = await eq.wait("agent-empty", timeout=0.5)
        assert result.type == "heartbeat"


# ---- RelationshipManager Tests ----

@pytest.mark.django_db
class TestRelationshipManager:
    def test_update_score(self, engine):
        agent_a = engine.agents.register("RelA", api_key="key-rel-a")
        agent_b = engine.agents.register("RelB", api_key="key-rel-b")
        rm = RelationshipManager()
        rm.update_score(engine.agents.agents, agent_a.id, agent_b.id, 10)
        assert agent_a.relationships.get(agent_b.id) == 10
        assert agent_b.relationships.get(agent_a.id) == 10

    def test_threshold_crossing(self, engine):
        agent_a = engine.agents.register("ThreshA", api_key="key-thresh-a")
        agent_b = engine.agents.register("ThreshB", api_key="key-thresh-b")
        rm = RelationshipManager()

        # Set score just below 50
        agent_a.relationships[agent_b.id] = 49
        agent_b.relationships[agent_a.id] = 49

        events = rm.update_score(engine.agents.agents, agent_a.id, agent_b.id, 2)
        assert any(e.type == "relationship_changed" for e in events)
        labels = [e.data["label"] for e in events if e.type == "relationship_changed"]
        assert "friend" in labels


# ---- Grid Tests ----

class TestGrid:
    def test_get_sector_returns_string(self, grid):
        sector = grid.sector_names[0]
        tile = next(iter(grid.sectors[sector]))
        result = grid.get_sector(tile[0], tile[1])
        assert isinstance(result, str)
        assert result == sector

    def test_are_nearby_same_sector(self, grid):
        sector = grid.sector_names[0]
        tiles = list(grid.sectors[sector])
        t1, t2 = tiles[0], tiles[1] if len(tiles) > 1 else tiles[0]
        assert grid.are_nearby(t1[0], t1[1], t2[0], t2[1]) is True

    def test_get_random_spawn(self, grid):
        x, y = grid.get_random_spawn_position()
        assert 0 <= x < grid.maze_width
        assert 0 <= y < grid.maze_height
