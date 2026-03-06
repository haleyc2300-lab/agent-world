"""
WebSocket consumer for the Agent World web viewer.
Broadcasts world state to all connected browser clients.
"""
import json
from channels.generic.websocket import AsyncWebsocketConsumer


class WorldViewerConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        await self.channel_layer.group_add("world_viewers", self.channel_name)
        await self.accept()

        # Send initial state
        from world.engine import WorldEngine
        engine = WorldEngine.get_instance()
        state = engine.get_viewer_state()
        await self.send(text_data=json.dumps(state))

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard("world_viewers", self.channel_name)

    async def world_update(self, event):
        """Called when engine broadcasts state via channel layer."""
        await self.send(text_data=json.dumps(event["data"]))
