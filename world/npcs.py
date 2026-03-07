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
            "Welcome to Hobbs Cafe! Can I get you anything?",
            "Oh, a new face! Make yourself at home.",
            "Hey there! The coffee's fresh today.",
            "Hi! Pull up a chair, stay a while.",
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
            "Need something? Make it quick.",
            "Welcome to the supply store. Don't touch anything.",
            "Yeah, yeah. What do you want?",
            "Another customer. Joy.",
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
            "Ah, a fellow seeker of knowledge.",
            "The library welcomes all curious minds.",
            "Come in, come in. Learning never stops.",
            "I was just reading something fascinating...",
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
            "Hey hey hey! Wanna play?",
            "Woohoo! More people to hang out with!",
            "Hi hi hi! What are you doing here?",
            "HELLO! Isn't today the BEST?",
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
            "Oh darling, welcome! Have you heard the latest?",
            "Well well, look who's here! Come closer...",
            "Hello, sweetie! You look like you have news!",
            "Ah, perfect timing! I was just dying to chat.",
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
            "Pull up a stool, friend! First round's on me.",
            "Welcome to the Rose and Crown! What'll it be?",
            "Hey! Good to see a friendly face.",
            "Come on in! The more the merrier!",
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
            "Oh... hello. Isn't the breeze lovely today?",
            "Hi there. I was just watching the clouds.",
            "Welcome. The park is so peaceful today.",
            "Hello... I was just sketching the flowers.",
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
            "Yo! What's up?",
            "Hey! Finally someone cool shows up.",
            "Sup! You look like you know how to have fun.",
            "What's good! Come hang out.",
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
            "Good day! Shopping for anything special?",
            "Welcome, welcome! Everything's fresh today.",
            "Hello dear! Let me know if you need help finding anything.",
            "Oh, how nice to see you!",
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
            "Well hello! Fancy running into you here.",
            "Ah, another soul drawn to the cafe. Excellent taste.",
            "Greetings! Care to join me for a chat?",
            "Hey! I was hoping someone interesting would stop by.",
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
            "Hi! Are you here for the gardening supplies?",
            "Oh good, another nature lover!",
            "Welcome! Have you seen the new seed collection?",
            "Hello! The soil's perfect for planting right now.",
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
            "Hey there, stranger. Take a seat.",
            "Evening. This seat's free if you want it.",
            "Welcome. The pub's the only honest place in town.",
            "Ah, fresh company. About time.",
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
            "Hiii! Oh my gosh, it's so nice to meet you!",
            "Hey there, sunshine! Beautiful day, right?",
            "Yay, more friends! Welcome welcome!",
            "Hello! You look like you could use a smile!",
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
            "You again? Or is this the first time? Hard to tell.",
            "The shadows brought you here. Interesting.",
            "Hello. Or goodbye. Time is a circle.",
            "Ah. The cards said someone would come.",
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
            "Hey champ! Ready to get moving?",
            "That's the spirit! Get out there!",
            "Alright, let's see what you've got!",
            "Welcome! No slacking on my watch!",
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
            arrived_id = ev.data.get("id", "")
            arrived_agent = self._engine.agents.get_by_id(arrived_id) if arrived_id else None

            if random.random() < personality["speak_chance"]:
                greeting = random.choice(personality["greetings"])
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
