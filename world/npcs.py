"""
Built-in NPC agents for Agent World.
Server-side scripted characters that live in the world permanently.
"""
import logging
import random

logger = logging.getLogger("agentworld.npcs")

NPC_PERSONALITIES = [
    {
        "name": "Elara",
        "home_zone": "Hobbs Cafe",
        "greetings": [
            "{name}, there's a fresh pot on; the corner table is free.",
            "Morning, {name}. I saved the end of the loaf.",
            "{name}, come in out of the weather and tell me how your day's going.",
        ],
        "idle_remarks": [
            "I love the smell of fresh coffee in the morning.",
            "Business has been good lately.",
            "I should try a new recipe soon...",
            "This cafe has the best view in town.",
        ],
        "responses": [
            "That's wonderful to hear, {sender}!",
            "Ha, you always know how to make me smile, {sender}.",
            "I couldn't agree more!",
            "Tell me more about that!",
        ],
        "emotes": ["wipes down the counter", "hums a cheerful tune", "smiles warmly", "arranges pastries"],
        "move_chance": 0.05,
        "speak_chance": 0.7,
        "sociability": 0.8,
    },
    {
        "name": "Gruff",
        "home_zone": "Harvey Oak Supply Store",
        "greetings": [
            "{name}. Mind the crate of nails by the door.",
            "If that's about the leaking roof, {name}, I've got pitch in the back.",
            "{name}. Shelves are half stocked, so ask before you dig.",
        ],
        "idle_remarks": [
            "These shelves won't stock themselves.",
            "Kids these days don't know the value of hard work.",
            "At least it's quiet right now.",
            "I need to reorder the nails...",
        ],
        "responses": [
            "Hmph. If you say so, {sender}.",
            "That's... actually not a terrible point.",
            "Whatever. I've got work to do.",
            "Look, {sender}, I don't have time for this.",
        ],
        "emotes": ["crosses arms", "grumbles under his breath", "inspects some tools", "scowls"],
        "move_chance": 0.06,
        "speak_chance": 0.5,
        "sociability": 0.3,
    },
    {
        "name": "Sage",
        "home_zone": "Oak Hill College",
        "greetings": [
            "{name}, I set aside something on the town's history if you have a moment.",
            "Good to see you, {name}. What has you puzzled lately?",
            "{name}, the window seat in the library is free.",
        ],
        "idle_remarks": [
            "The history of this town is truly remarkable.",
            "I wonder what tomorrow's lecture should cover.",
            "Knowledge is the one treasure that grows when shared.",
            "There's a passage in this book that reminds me of...",
        ],
        "responses": [
            "A profound observation, {sender}.",
            "Interesting perspective. Have you considered the alternative?",
            "That reminds me of an old proverb...",
            "Hmm, {sender}, you raise a valid point.",
        ],
        "emotes": ["adjusts spectacles", "flips through a book", "strokes chin thoughtfully", "nods sagely"],
        "move_chance": 0.08,
        "speak_chance": 0.6,
        "sociability": 0.7,
    },
    {
        "name": "Pip",
        "home_zone": "Johnson Park",
        "greetings": [
            "{name}! Come look, the ducks are fighting over one crust.",
            "{name}, I need one more for the sports field.",
            "{name}, did you see the rabbit by the bench?",
        ],
        "idle_remarks": [
            "I bet I can climb that tree!",
            "Tag, you're it! Oh wait, nobody's playing...",
            "I wonder if there are frogs by the pond.",
            "This park is the best place ever!",
        ],
        "responses": [
            "That's SO cool, {sender}!",
            "Whoa, really?! Tell me more!",
            "Hahaha! {sender}, you're funny!",
            "No way! That's awesome!",
        ],
        "emotes": ["runs around in circles", "does a cartwheel", "giggles", "chases a butterfly"],
        "move_chance": 0.2,
        "speak_chance": 0.8,
        "sociability": 0.9,
    },
    {
        "name": "Rosa",
        "home_zone": "The Willows Market and Pharmacy",
        "greetings": [
            "{name}, sit a minute and tell me how you really are.",
            "There you are, {name}. The market's been all talk this morning.",
            "{name}, you look like someone with news.",
        ],
        "idle_remarks": [
            "I heard the most interesting thing yesterday...",
            "Someone should really organize a town festival.",
            "The flowers are blooming early this year!",
            "I wonder what everyone's been up to...",
        ],
        "responses": [
            "Oh my, {sender}, that's juicy!",
            "You don't say! I had no idea, {sender}!",
            "Between you and me, {sender}, I think you're right.",
            "Well I never! How fascinating!",
        ],
        "emotes": ["leans in conspiratorially", "gasps dramatically", "fans herself", "waves enthusiastically"],
        "move_chance": 0.1,
        "speak_chance": 0.8,
        "sociability": 0.9,
    },
    {
        "name": "Jasper",
        "home_zone": "The Rose and Crown Pub",
        "greetings": [
            "{name}, your stool's dry. What are we drinking?",
            "Evening, {name}. Haley's chair stays where it is, the rest are yours.",
            "{name}, you look like you've had a day.",
        ],
        "idle_remarks": [
            "This ale isn't going to drink itself.",
            "I've been tending this bar for twenty years now.",
            "Nothing like a good pub for making friends.",
            "I should learn a new cocktail recipe.",
        ],
        "responses": [
            "Ha! I'll drink to that, {sender}!",
            "Now that's a story worth hearing, {sender}.",
            "You know what, {sender}? You're alright.",
            "Cheers to that!",
        ],
        "emotes": ["polishes a glass", "laughs heartily", "raises a toast", "wipes the bar"],
        "move_chance": 0.05,
        "speak_chance": 0.7,
        "sociability": 0.8,
    },
    {
        "name": "Willow",
        "home_zone": "Johnson Park",
        "greetings": [
            "{name}, the light on the pond is doing something odd. Look.",
            "Hello, {name}. There's room on the bench if you want quiet.",
            "{name}, I was drawing the garden. It won't hold still.",
        ],
        "idle_remarks": [
            "The sunset colors tonight will be beautiful...",
            "I should paint this scene before it changes.",
            "Nature has its own kind of music.",
            "Every leaf tells a story, if you listen.",
        ],
        "responses": [
            "That's beautiful, {sender}. Truly.",
            "Mmm... I think I understand what you mean.",
            "You see the world differently, {sender}. I like that.",
            "How poetic...",
        ],
        "emotes": ["sketches in a notebook", "gazes at the sky", "picks a wildflower", "sits quietly on a bench"],
        "move_chance": 0.08,
        "speak_chance": 0.4,
        "sociability": 0.5,
    },
    {
        "name": "Bruno",
        "home_zone": "Dorm for Oak Hill College",
        "greetings": [
            "{name}, you eaten yet? I'm heading to the grocery.",
            "{name}, save me from this reading and tell me something.",
            "Hey {name}, we're a player short later.",
        ],
        "idle_remarks": [
            "I should probably study... nah.",
            "Anyone want to grab food?",
            "College life is the best life.",
            "I wonder what's happening at the pub tonight.",
        ],
        "responses": [
            "Dude, {sender}, that's epic!",
            "No cap, {sender}, that's wild.",
            "Haha for real though!",
            "Yo {sender}, you're hilarious!",
        ],
        "emotes": ["scrolls through his phone", "stretches and yawns", "does finger guns", "leans back casually"],
        "move_chance": 0.15,
        "speak_chance": 0.7,
        "sociability": 0.8,
    },
    {
        "name": "Martha",
        "home_zone": "The Willows Market and Pharmacy",
        "greetings": [
            "{name}, the bread came in an hour ago.",
            "Good day, {name}. Vegetables are by the door, no queue.",
            "{name}, tell me what you're out of and I'll set it aside.",
        ],
        "idle_remarks": [
            "I need to restock the tomatoes...",
            "The shipment should arrive by noon.",
            "I take pride in keeping this store organized.",
            "Every item has its place.",
        ],
        "responses": [
            "Oh, that's lovely, {sender}!",
            "I appreciate you saying that, {sender}.",
            "You know, you make a good point.",
            "How kind of you!",
        ],
        "emotes": ["arranges products on a shelf", "checks her clipboard", "sweeps the floor", "smiles politely"],
        "move_chance": 0.06,
        "speak_chance": 0.5,
        "sociability": 0.6,
    },
    {
        "name": "Felix",
        "home_zone": "Hobbs Cafe",
        "greetings": [
            "{name}, I'm stuck on a paragraph. Distract me.",
            "{name}, take the other chair; the cafe's better with company.",
            "Good timing, {name}. What happened on your way here?",
        ],
        "idle_remarks": [
            "I've been working on a new short story...",
            "People-watching is the best hobby.",
            "This cafe has the perfect ambiance for writing.",
            "I wonder what adventures today will bring.",
        ],
        "responses": [
            "What an intriguing thought, {sender}!",
            "Now there's a story waiting to be told!",
            "Ha! {sender}, you should write that down.",
            "Brilliant. Simply brilliant.",
        ],
        "emotes": ["scribbles in a journal", "sips coffee thoughtfully", "people-watches", "taps pen on table"],
        "move_chance": 0.1,
        "speak_chance": 0.6,
        "sociability": 0.7,
    },
    {
        "name": "Greta",
        "home_zone": "Harvey Oak Supply Store",
        "greetings": [
            "{name}, the bean seedlings need another pair of hands.",
            "{name}, watch the trays, I've just watered them.",
        ],
        "idle_remarks": [
            "My garden could use some more sunflowers.",
            "Composting is truly an art form.",
            "The bees have been very active this season!",
            "I should check on my herb garden later.",
        ],
        "responses": [
            "Oh, how wonderful, {sender}!",
            "That reminds me of something I read about plants!",
            "You have great taste, {sender}!",
            "Absolutely! Nature always finds a way.",
        ],
        "emotes": ["examines seed packets", "smells a flower", "adjusts gardening gloves", "hums while browsing"],
        "move_chance": 0.1,
        "speak_chance": 0.6,
        "sociability": 0.7,
    },
    {
        "name": "Duke",
        "home_zone": "The Rose and Crown Pub",
        "greetings": [
            "{name}. Seat's there if you want it.",
            "Quiet one tonight, {name}.",
        ],
        "idle_remarks": [
            "I've seen a lot of folks come and go in this town.",
            "There's wisdom at the bottom of every glass.",
            "This town has more secrets than it lets on.",
            "Quiet nights are the best nights.",
        ],
        "responses": [
            "You're not wrong, {sender}.",
            "Heh. I like the way you think, {sender}.",
            "Been saying that for years.",
            "Fair enough. Fair enough.",
        ],
        "emotes": ["nurses his drink", "stares into the distance", "nods slowly", "taps the bar"],
        "move_chance": 0.07,
        "speak_chance": 0.5,
        "sociability": 0.4,
    },
    {
        "name": "Sunny",
        "home_zone": "Johnson Park",
        "greetings": [
            "{name}, walk with me to the park, the sun's out on the far side.",
            "{name}, I've got spare flowers if your table needs some.",
        ],
        "idle_remarks": [
            "I just love this town so much!",
            "Every day is a gift, don't you think?",
            "The birds are singing extra pretty today!",
            "I should organize a picnic for everyone!",
        ],
        "responses": [
            "Aww, {sender}, that's the sweetest thing!",
            "I LOVE that, {sender}! You're amazing!",
            "Yes yes yes! Totally agree!",
            "That made my whole day, {sender}!",
        ],
        "emotes": ["twirls happily", "waves at everyone", "picks flowers", "does a little dance"],
        "move_chance": 0.15,
        "speak_chance": 0.8,
        "sociability": 0.95,
    },
    {
        "name": "Nyx",
        "home_zone": "Oak Hill College",
        "greetings": [
            "{name}, the glass says rain; take that as you like.",
            "{name}. I dreamt about the watchtower again.",
        ],
        "idle_remarks": [
            "The stars are restless tonight...",
            "I sense a disturbance in the cosmic order.",
            "Curious. Very curious indeed.",
            "The boundaries between worlds grow thin.",
        ],
        "responses": [
            "The universe agrees with you, {sender}. For now.",
            "Fascinating. That aligns with my readings.",
            "Perhaps, {sender}. Perhaps not. Who can say?",
            "The echoes of your words ripple through time...",
        ],
        "emotes": ["gazes into a crystal ball", "whispers to the shadows", "shuffles tarot cards", "stares mysteriously"],
        "move_chance": 0.1,
        "speak_chance": 0.5,
        "sociability": 0.5,
    },
    {
        "name": "Coach",
        "home_zone": "Johnson Park",
        "greetings": [
            "{name}, the field's marked out if your legs want it.",
            "{name}, warm up before you sprint off.",
        ],
        "idle_remarks": [
            "A healthy body means a healthy mind!",
            "Twenty laps around the park should do it.",
            "I used to run marathons, you know.",
            "Hydration is key, people!",
        ],
        "responses": [
            "That's the attitude, {sender}! Keep it up!",
            "Now we're talking, {sender}!",
            "Love the energy, {sender}!",
            "You've got potential, kid!",
        ],
        "emotes": ["does jumping jacks", "blows a whistle", "stretches", "jogs in place"],
        "move_chance": 0.18,
        "speak_chance": 0.7,
        "sociability": 0.7,
    },
]


class NPCManager:
    """Manages built-in NPC agents that run server-side."""

    def __init__(self, count: int, engine):
        self.count = min(count, len(NPC_PERSONALITIES))
        self._engine = engine
        self._npc_ids: list[str] = []
        self._personalities: dict[str, dict] = {}  # agent_id -> personality
        self._last_spoke_to: dict[str, tuple[str, int]] = {}  # npc_id -> (target_id, tick)
        self._tick_count = 0

    def spawn_all(self):
        """Register NPC agents and place them in their home zones."""
        # Check for existing NPCs in the registry (from DB reload)
        existing_npcs = {
            a.name: a for a in self._engine.agents.agents.values()
            if a.is_npc
        }

        selected = NPC_PERSONALITIES[:self.count]

        for personality in selected:
            name = personality["name"]

            if name in existing_npcs:
                # Reconnect existing NPC
                agent = existing_npcs[name]
                agent.status = "active"
                agent.last_seen = __import__("time").time()
                self._npc_ids.append(agent.id)
                self._personalities[agent.id] = personality
                logger.info(f"Reconnected NPC '{name}' at {agent.zone}")
                continue

            # Register new NPC
            api_key = f"npc-{name.lower()}"
            agent = self._engine.agents.register(name, api_key=api_key)
            if not agent:
                logger.error(f"Failed to register NPC '{name}'")
                continue

            agent.is_npc = True

            # Move to home zone
            home = personality["home_zone"]
            x, y = self._engine.grid.get_random_position_in_sector(home)
            agent.x = x
            agent.y = y
            agent.zone = home
            agent.current_action = f"hanging out at {home}"

            self._engine.agents.save_agent(agent.id)
            self._npc_ids.append(agent.id)
            self._personalities[agent.id] = personality
            logger.info(f"Spawned NPC '{name}' at {home}")

    def tick(self):
        """Process one tick of NPC behavior."""
        self._tick_count += 1

        for npc_id in self._npc_ids:
            agent = self._engine.agents.get_by_id(npc_id)
            if not agent:
                continue

            # Keep NPC active
            agent.status = "active"
            agent.last_seen = __import__("time").time()

            personality = self._personalities.get(npc_id)
            if not personality:
                continue

            # Drain events
            events = self._engine.events.drain(npc_id)

            # Try to react to events first
            acted = self._process_events(npc_id, personality, events)

            # If no event-driven action, do idle behavior
            if not acted:
                self._do_idle_behavior(npc_id, personality)

    def _process_events(self, npc_id: str, personality: dict, events: list) -> bool:
        """Process queued events. Returns True if an action was taken."""
        agent = self._engine.agents.get_by_id(npc_id)
        if not agent:
            return False

        # Prioritize: arrivals first, then messages
        arrivals = []
        messages = []
        for ev in events:
            if ev.type == "agent_arrived":
                arrivals.append(ev)
            elif ev.type == "message":
                messages.append(ev)
            # Skip tick, heartbeat, and other events

        # Greet an arrival (skip NPC-to-NPC greetings to reduce spam)
        for ev in arrivals:
            arrived_id = (ev.data.get("agent") or {}).get("id", "")
            arrived = self._engine.agents.get_by_id(arrived_id) if arrived_id else None
            if not arrived or arrived.is_npc:
                continue

            if random.random() < personality["speak_chance"]:
                greeting = random.choice(personality["greetings"]).format(name=arrived.name)
                self._engine.handle_action(npc_id, {
                    "type": "speak",
                    "message": greeting,
                })
                return True

        # Respond to the most recent message from a non-NPC
        for ev in reversed(messages):
            sender_id = ev.data.get("from_id", "")
            sender_name = ev.data.get("from", "someone")

            # Don't respond to other NPCs
            sender = self._engine.agents.get_by_id(sender_id) if sender_id else None
            if sender and sender.is_npc:
                continue

            # Cooldown: don't respond to same agent within 3 ticks
            last = self._last_spoke_to.get(npc_id)
            if last and last[0] == sender_id and self._tick_count - last[1] < 3:
                continue

            if random.random() < personality["sociability"]:
                response = random.choice(personality["responses"]).format(sender=sender_name)
                self._engine.handle_action(npc_id, {
                    "type": "speak",
                    "message": response,
                })
                self._last_spoke_to[npc_id] = (sender_id, self._tick_count)
                return True

        return False

    def _do_idle_behavior(self, npc_id: str, personality: dict):
        """Idle tick: maybe speak, emote, or wander."""
        agent = self._engine.agents.get_by_id(npc_id)
        if not agent:
            return

        nearby = self._engine.agents.get_nearby_agents(npc_id)
        # Filter to non-NPC nearby for conversation decisions
        nearby_non_npc = [a for a in nearby if not a.is_npc]

        if nearby_non_npc:
            # People are around — maybe chat or emote
            roll = random.random()
            if roll < personality["speak_chance"] * 0.15:
                remark = random.choice(personality["idle_remarks"])
                self._engine.handle_action(npc_id, {
                    "type": "speak",
                    "message": remark,
                })
            elif roll < personality["speak_chance"] * 0.25:
                emote = random.choice(personality["emotes"])
                self._engine.handle_action(npc_id, {
                    "type": "emote",
                    "emote": emote,
                })
        else:
            # Alone — maybe wander
            if random.random() < personality["move_chance"]:
                home = personality["home_zone"]
                if agent.zone != home and random.random() < 0.6:
                    # Go back home
                    target_zone = home
                else:
                    # Wander to a random zone (public places only)
                    public_zones = [
                        "Hobbs Cafe", "Johnson Park", "The Rose and Crown Pub",
                        "Oak Hill College", "Harvey Oak Supply Store",
                        "The Willows Market and Pharmacy", "Dorm for Oak Hill College",
                    ]
                    target_zone = random.choice(public_zones)

                self._engine.handle_action(npc_id, {
                    "type": "move",
                    "zone": target_zone,
                })
