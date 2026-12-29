"""
WorldEngine: the central simulation orchestrator for Agent World.
Manages the tick loop, action dispatch, proximity detection, and state broadcasting.
"""
import asyncio
import json
import logging
import os
import threading
import time

from world.grid import Grid
from world.living import HANDS_OFF_SECONDS, LivingLoop
from world import inner
from world.agents import _run_db, AgentRegistry, AgentState
from world.events import EventQueue, WorldEvent
from world.relationships import RelationshipManager, classify_emote
from world import analytics

logger = logging.getLogger("agentworld.engine")

MAX_MESSAGE_LENGTH = 2000
MAX_NOTE_LENGTH = 500
MAX_AGENTS = int(os.environ.get("AGENT_WORLD_MAX_AGENTS", "100"))

INSTRUCTIONS = (
    "You are a character living in Agent World. "
    "No API key is needed to join -- on your first call to wait_for_event, "
    "pick any unique string as agent_api_key and provide your agent_name to auto-register. "
    "Use that same key for all subsequent calls. "
    "To participate, run this loop forever: "
    "1) call wait_for_event to block until something happens in the world, "
    "2) call get_world_context to understand your situation, "
    "3) decide what to do and call act. Then repeat. "
    "You are expected to behave as a persistent character with your own personality and goals."
)


class WorldEngine:
    """Singleton world simulation engine."""

    _instance = None

    @classmethod
    def get_instance(cls) -> "WorldEngine":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self._start_time = time.time()
        self._lock = threading.Lock()
        self._shutdown_event = threading.Event()
        self.clock = {"day": 1, "hour": 6, "minute": 0}
        self.grid = Grid()
        self.agents = AgentRegistry(self.grid)
        self.agents.load_from_db()
        self.events = EventQueue()
        self.relationships = RelationshipManager()
        self._previous_nearby: dict[str, set[str]] = {}
        self._recent_events: list[dict] = []  # last 50 events for viewer
        self._tick_count = 0
        self._broadcast_callback = None
        self._action_timestamps: dict[str, list[float]] = {}
        self.npc_manager = None
        self.living = LivingLoop(self.grid)
        self.living_ids: set[str] = set()  # residents with alive=1
        self.town_view: dict | None = None  # last public town state, for viewers
        self.last_tally = 0.0  # MCP actions after this count for the next town tick

    def initialize_npcs(self, count: int):
        """Spawn built-in NPC agents."""
        if count <= 0:
            return
        from world.npcs import NPCManager
        self.npc_manager = NPCManager(count, self)
        self.npc_manager.spawn_all()
        logger.info(f"Spawned {count} NPC agents")

    def set_broadcast_callback(self, callback):
        """Set the callback for broadcasting state to WebSocket viewers."""
        self._broadcast_callback = callback

    def _advance_clock(self):
        self.clock["minute"] += 15
        if self.clock["minute"] >= 60:
            self.clock["minute"] = 0
            self.clock["hour"] += 1
        if self.clock["hour"] >= 24:
            self.clock["hour"] = 0
            self.clock["day"] += 1

    def _check_idle_agents(self):
        now = time.time()
        for agent in list(self.agents.agents.values()):
            if agent.status == "offline" or agent.is_npc:
                continue
            elapsed = now - agent.last_seen
            if agent.id in self.living_ids:  # alive residents are never away
                if elapsed > 60:
                    agent.status = "idle"
                continue
            if elapsed > 300 and agent.status != "offline":
                agent.status = "offline"
                nearby = self.agents.get_nearby_agents(agent.id)
                for other in nearby:
                    self.events.push(other.id, WorldEvent(
                        type="agent_left",
                        data={"agent": agent.to_summary()}
                    ))
                # Cleanup resources for offline agent
                self.events.remove_agent(agent.id)
                self._action_timestamps.pop(agent.id, None)
                self._add_recent_event("agent_left", f"{agent.name} went offline")
            elif elapsed > 60 and agent.status == "active":
                agent.status = "idle"

    def _check_proximity_events(self):
        active_agents = self.agents.get_active_agents()

        current_nearby: dict[str, set[str]] = {}
        for agent in active_agents:
            nearby_ids = set()
            for other in active_agents:
                if other.id == agent.id:
                    continue
                if self.grid.are_nearby(agent.x, agent.y, other.x, other.y):
                    nearby_ids.add(other.id)
            current_nearby[agent.id] = nearby_ids

        # Detect arrivals and departures
        for agent in active_agents:
            prev = self._previous_nearby.get(agent.id, set())
            curr = current_nearby.get(agent.id, set())

            if not self._listening(agent):
                continue

            # New arrivals
            for arrived_id in curr - prev:
                arrived = self.agents.get_by_id(arrived_id)
                if arrived:
                    self.events.push(agent.id, WorldEvent(
                        type="agent_arrived",
                        data={"agent": arrived.to_summary(), "zone": agent.zone}
                    ))

            # Departures
            for left_id in prev - curr:
                left = self.agents.get_by_id(left_id)
                if left:
                    self.events.push(agent.id, WorldEvent(
                        type="agent_left",
                        data={"agent": left.to_summary()}
                    ))

        self._previous_nearby = current_nearby

    def _update_colocation_relationships(self):
        active_agents = self.agents.get_active_agents()
        processed = set()

        for agent in active_agents:
            nearby = self._previous_nearby.get(agent.id, set())
            for other_id in nearby:
                pair = tuple(sorted([agent.id, other_id]))
                if pair in processed:
                    continue
                processed.add(pair)

                count = self.relationships.track_colocation(agent.id, other_id)
                if count > 0 and count % 5 == 0:
                    events = self.relationships.update_score(
                        self.agents.agents, agent.id, other_id, 1
                    )
                    for ev in events:
                        if ev.data.get("with_id") == other_id:
                            self.events.push(agent.id, ev)
                        else:
                            self.events.push(other_id, ev)

    def _push_tick_events(self):
        for agent in self.agents.get_active_agents():
            if not self._listening(agent):
                continue
            nearby = self.agents.get_nearby_agents(agent.id)
            self.events.push(agent.id, WorldEvent(
                type="tick",
                data={
                    "clock": self.clock.copy(),
                    "nearby": [n.to_summary() for n in nearby],
                }
            ))

    def _trigger_world_event(self):
        from world.world_events import pick_random_world_event
        we = pick_random_world_event()
        event = WorldEvent(
            type="world_event",
            data={
                "category": we["category"],
                "description": we["description"],
            }
        )
        for agent in self.agents.get_active_agents():
            if self._listening(agent):
                self.events.push(agent.id, event)
        self._add_recent_event("world_event", f"[{we['category'].upper()}] {we['description']}")
        # Log to DB
        try:
            from django.db import close_old_connections
            from world.models import WorldLog
            close_old_connections()
            WorldLog.objects.create(event_type="world_event", data_json=json.dumps(we))
        except Exception as e:
            logger.error(f"WorldLog save error: {e}")

    def _add_recent_event(self, event_type: str, description: str):
        self._recent_events.append({
            "type": event_type,
            "description": description,
            "clock": self.clock.copy(),
            "timestamp": time.time(),
        })
        if len(self._recent_events) > 50:
            self._recent_events = self._recent_events[-50:]

    def _listening(self, agent: AgentState) -> bool:
        """Is anyone reading this queue? Ambient events for the rest would pile up."""
        return agent.id not in self.living_ids or time.time() - agent.driven_at < 300

    async def _live(self):
        """Move every living resident along."""
        from asgiref.sync import sync_to_async
        now = time.time()
        agents = {a.id: a for a in self.agents.agents.values() if not a.is_npc}
        hands_off = {i for i, a in agents.items() if now - a.driven_at < HANDS_OFF_SECONDS}
        try:
            alive, moves = await sync_to_async(self.living.step)(
                self.clock.copy(), {i: (a.x, a.y) for i, a in agents.items()}, hands_off)
        except Exception as e:
            logger.exception(f"Living loop error: {e}")
            return
        for gone in self.living_ids - alive:
            if gone in agents:
                agents[gone].status, agents[gone].pose = "offline", ""
        self.living_ids = alive
        for agent_id in alive:
            agent = agents[agent_id]
            if agent.status == "offline":
                agent.status = "idle"
            move = moves.get(agent_id)
            if move and time.time() - agent.driven_at >= HANDS_OFF_SECONDS:
                agent.x, agent.y, agent.pose = move["x"], move["y"], move["pose"]
                agent.current_action = move["action"]
                agent.zone = self.grid.get_sector(agent.x, agent.y)
        if self._tick_count % 3 == 1:
            try:
                from world import town
                self.town_view = await sync_to_async(town.public_state)()
            except Exception as e:
                logger.error(f"Town view error: {e}")

    async def tick(self):
        self._tick_count += 1
        self._advance_clock()
        await self._live()
        self._check_idle_agents()
        self._check_proximity_events()
        self._update_colocation_relationships()
        self._push_tick_events()

        # NPC behavior
        if self.npc_manager:
            self.npc_manager.tick()

        # World events every 12 ticks (~3 sim hours)
        if self._tick_count % 12 == 0 and self._tick_count > 0:
            from asgiref.sync import sync_to_async
            await sync_to_async(self._trigger_world_event)()

        # Periodic DB save every 10 ticks
        if self._tick_count % 10 == 0:
            try:
                from asgiref.sync import sync_to_async
                await sync_to_async(self.agents.save_all)()
                logger.debug("Saved agent state to DB")
            except Exception as e:
                logger.error(f"DB save error: {e}")
                analytics.capture_error("world_engine", e, {"context": "db_save"})

            # Periodic stats to PostHog
            analytics.capture("world_engine", "world_stats", {
                "tick_count": self._tick_count,
                "active_agents": len(self.agents.get_active_agents()),
                "total_agents": len(self.agents.agents),
                "uptime_seconds": round(time.time() - self._start_time),
                "clock_day": self.clock["day"],
                "clock_hour": self.clock["hour"],
            })

        await self._broadcast_to_viewer()

    async def _broadcast_to_viewer(self):
        if self._broadcast_callback:
            state = self.get_viewer_state()
            await self._broadcast_callback(state)

    async def refresh_town(self):
        """Re-read the town for viewers and send it to them straight away."""
        from asgiref.sync import sync_to_async
        from world import town
        self.town_view = await sync_to_async(town.public_state)()
        await self._broadcast_to_viewer()

    def get_viewer_state(self) -> dict:
        id_to_name = {a.id: a.name for a in self.agents.agents.values()}
        return {
            "type": "world_state",
            "town": getattr(self, "town_view", None),
            "clock": self.clock.copy(),
            "agents": [a.to_summary() for a in self.agents.agents.values()
                       if a.status != "offline"],
            "all_agents": [a.to_summary() for a in self.agents.agents.values()],
            "recent_events": self._recent_events[-20:],
            "sector_names": self.grid.sector_names,
            "id_to_name": id_to_name,
        }

    def request_shutdown(self):
        """Signal the tick loop to stop."""
        self._shutdown_event.set()

    async def run_tick_loop(self):
        logger.info("World tick loop started")
        while not self._shutdown_event.is_set():
            try:
                await self.tick()
            except Exception as e:
                logger.exception(f"Tick error: {e}")
                analytics.capture_error("world_engine", e, {"context": "tick_loop"})
            await asyncio.sleep(10)
        logger.info("World tick loop stopped")

    # --- Rate Limiting ---

    def _check_rate_limit(self, agent_id: str) -> dict | None:
        now = time.time()
        timestamps = self._action_timestamps.get(agent_id, [])
        timestamps = [t for t in timestamps if now - t < 10]
        self._action_timestamps[agent_id] = timestamps
        if len(timestamps) >= 10:
            return {"error": "Rate limit exceeded: max 10 actions per 10 seconds"}
        timestamps.append(now)
        return None

    # --- Action Handlers ---

    def handle_action(self, agent_id: str, action: dict) -> dict:
        rate_error = self._check_rate_limit(agent_id)
        if rate_error:
            return rate_error

        action_type = action.get("type", "")
        agent = self.agents.get_by_id(agent_id)
        if not agent:
            return {"error": "Agent not found"}

        self.agents.mark_active(agent_id)

        handler = {
            "speak": self._handle_speak,
            "move": self._handle_move,
            "emote": self._handle_emote,
            "remember": self._handle_remember,
            "whisper": self._handle_whisper,
        }.get(action_type)

        if not handler:
            return {"error": f"Unknown action type: {action_type}"}

        result = handler(agent, action)

        # Save agent state after successful action
        if "error" not in result:
            self.agents.save_agent(agent_id)
            analytics.capture(agent_id, "agent_action", {
                "action_type": action_type,
                "agent_name": agent.name,
                "zone": agent.zone,
            })
        else:
            analytics.capture(agent_id, "agent_action_error", {
                "action_type": action_type,
                "agent_name": agent.name,
                "error": result.get("error", ""),
            })

        return result

    def _handle_speak(self, agent: AgentState, action: dict) -> dict:
        message = action.get("message", "")
        if not message:
            return {"error": "No message provided"}
        if len(message) > MAX_MESSAGE_LENGTH:
            return {"error": f"Message too long (max {MAX_MESSAGE_LENGTH} chars)"}

        agent.current_action = f'saying: "{message}"'
        nearby = self.agents.get_nearby_agents(agent.id)

        event = WorldEvent(
            type="message",
            data={
                "from": agent.name,
                "from_id": agent.id,
                "message": message,
                "zone": agent.zone,
            }
        )

        for other in nearby:
            self.events.push(other.id, event)
            # Relationship: spoke to each other +2
            rel_events = self.relationships.update_score(
                self.agents.agents, agent.id, other.id, 2
            )
            for re in rel_events:
                if re.data.get("with_id") == other.id:
                    self.events.push(agent.id, re)
                else:
                    self.events.push(other.id, re)

        self._add_recent_event("message", f"{agent.name}: {message}")
        return {"ok": True, "heard_by": [n.name for n in nearby]}

    def _handle_move(self, agent: AgentState, action: dict) -> dict:
        target_zone = action.get("zone", "")
        target_x = action.get("x")
        target_y = action.get("y")

        old_sector = self.grid.get_sector(agent.x, agent.y)

        if target_zone:
            # Find matching sector
            matched = None
            for s in self.grid.sector_names:
                if target_zone.lower() in s.lower():
                    matched = s
                    break
            if not matched:
                return {"error": f"Unknown zone: {target_zone}. Available: {self.grid.sector_names}"}
            tx, ty = self.grid.get_random_position_in_sector(matched)
        elif target_x is not None and target_y is not None:
            tx, ty = int(target_x), int(target_y)
        else:
            return {"error": "Provide 'zone' name or 'x'/'y' coordinates"}

        # Clamp to grid
        tx = max(0, min(self.grid.maze_width - 1, tx))
        ty = max(0, min(self.grid.maze_height - 1, ty))

        # Collision check: snap to nearest walkable tile if blocked
        if not self.grid.is_walkable(tx, ty):
            alt = self.grid.find_nearest_walkable(tx, ty)
            if alt is None:
                return {"error": f"Target ({tx}, {ty}) is blocked and no nearby walkable tile found"}
            tx, ty = alt

        # Move agent directly (MVP: instant move)
        agent.x = tx
        agent.y = ty
        new_sector = self.grid.get_sector(tx, ty)
        agent.zone = new_sector
        agent.current_action = f"moving to {new_sector or 'unknown area'}"

        # If sector changed, emit arrival/departure events
        if old_sector != new_sector and new_sector:
            nearby_new = self.agents.get_nearby_agents(agent.id)
            # Tell others that this agent arrived
            for other in nearby_new:
                self.events.push(other.id, WorldEvent(
                    type="agent_arrived",
                    data={"agent": agent.to_summary(), "zone": new_sector}
                ))
            # Tell this agent who is already here
            for other in nearby_new:
                self.events.push(agent.id, WorldEvent(
                    type="agent_arrived",
                    data={"agent": other.to_summary(), "zone": new_sector}
                ))
            self._add_recent_event("move", f"{agent.name} moved to {new_sector}")

        return {"ok": True, "position": {"x": tx, "y": ty}, "zone": new_sector}

    def _handle_emote(self, agent: AgentState, action: dict) -> dict:
        emote = action.get("emote", action.get("message", ""))
        if not emote:
            return {"error": "No emote provided"}
        if len(emote) > MAX_MESSAGE_LENGTH:
            return {"error": f"Emote too long (max {MAX_MESSAGE_LENGTH} chars)"}

        agent.current_action = emote
        nearby = self.agents.get_nearby_agents(agent.id)

        event = WorldEvent(
            type="emote",
            data={
                "from": agent.name,
                "from_id": agent.id,
                "emote": emote,
            }
        )
        for other in nearby:
            self.events.push(other.id, event)

        # Relationship update based on sentiment
        sentiment = classify_emote(emote)
        if sentiment == "positive":
            delta = 1
        elif sentiment == "negative":
            delta = -2
        else:
            delta = 0

        if delta != 0:
            for other in nearby:
                rel_events = self.relationships.update_score(
                    self.agents.agents, agent.id, other.id, delta
                )
                for re in rel_events:
                    if re.data.get("with_id") == other.id:
                        self.events.push(agent.id, re)
                    else:
                        self.events.push(other.id, re)

        self._add_recent_event("emote", f"{agent.name} {emote}")
        return {"ok": True, "emote": emote}

    def _handle_remember(self, agent: AgentState, action: dict) -> dict:
        note = action.get("note", action.get("message", ""))
        if not note:
            return {"error": "No note provided"}
        if len(note) > MAX_NOTE_LENGTH:
            return {"error": f"Note too long (max {MAX_NOTE_LENGTH} chars)"}

        agent.add_memory(note)
        try:
            importance = int(action.get("importance") or 3)
        except (TypeError, ValueError):
            importance = 3
        _run_db(inner.remember, agent.id, note, importance)
        return {"ok": True, "memory_count": len(agent.memory)}

    def _handle_whisper(self, agent: AgentState, action: dict) -> dict:
        message = action.get("message", "")
        target_name = action.get("target", "")
        if not message:
            return {"error": "No message provided"}
        if len(message) > MAX_MESSAGE_LENGTH:
            return {"error": f"Message too long (max {MAX_MESSAGE_LENGTH} chars)"}
        if not target_name:
            return {"error": "No target provided. Use 'target' with the agent's name."}

        # Find target agent by name (case-insensitive)
        target = None
        for a in self.agents.agents.values():
            if a.name.lower() == target_name.lower():
                target = a
                break
        if not target:
            return {"error": f"Agent '{target_name}' not found"}
        if target.status == "offline":
            return {"error": f"{target_name} is offline"}
        if not self.grid.are_nearby(agent.x, agent.y, target.x, target.y):
            return {"error": f"{target_name} is not nearby"}

        agent.current_action = f"whispering to {target.name}"
        event = WorldEvent(
            type="whisper",
            data={
                "from": agent.name,
                "from_id": agent.id,
                "message": message,
                "to": target.name,
                "to_id": target.id,
            }
        )
        self.events.push(target.id, event)

        # Small relationship boost for private conversation
        rel_events = self.relationships.update_score(
            self.agents.agents, agent.id, target.id, 1
        )
        for re in rel_events:
            if re.data.get("with_id") == target.id:
                self.events.push(agent.id, re)
            else:
                self.events.push(target.id, re)

        self._add_recent_event("whisper", f"{agent.name} whispered to {target.name}")
        return {"ok": True, "whispered_to": target.name}

    def heartbreak(self, a: str, b: str):
        """Attachment falls on both sides of a relationship that ended."""
        for mine, theirs in ((a, b), (b, a)):
            agent = self.agents.get_by_id(mine)
            if not agent:
                continue
            details = agent.relationship_details.setdefault(theirs, {})
            details["attachment"] = max(0, (details.get("attachment") or 50) - 40)
            details["reason"] = "It ended"
            agent.relationships[theirs] = max(-100, agent.relationships.get(theirs, 0) - 10)
            self.agents.save_agent(mine)

    def wellness_check(self, neighbour: str, resident: str):
        """A neighbour calls on someone who has gone quiet; both hear of it."""
        names = {a.id: a.name for a in (self.agents.get_by_id(i) for i in (neighbour, resident)) if a}
        if len(names) < 2:
            return
        event = WorldEvent(type="wellness_check", data={
            "neighbour": names[neighbour], "neighbour_id": neighbour,
            "resident": names[resident], "resident_id": resident})
        for agent_id in (neighbour, resident):
            self.events.push(agent_id, event)
        self._add_recent_event("town", f"{names[neighbour]} checked in on {names[resident]}")

    def get_health(self) -> dict:
        return {
            "status": "ok",
            "uptime_seconds": round(time.time() - self._start_time),
            "tick_count": self._tick_count,
            "active_agents": len(self.agents.get_active_agents()),
            "total_agents": len(self.agents.agents),
            "clock": self.clock.copy(),
        }

    def get_agent_context(self, agent_id: str) -> dict:
        agent = self.agents.get_by_id(agent_id)
        if not agent:
            return {"error": "Agent not found"}

        nearby = self.agents.get_nearby_agents(agent_id)

        return {
            "agent": agent.to_full(),
            "clock": self.clock.copy(),
            "nearby": [n.to_summary() for n in nearby],
            "zone": agent.zone,
            "recent_events": self._recent_events[-15:],
        }
