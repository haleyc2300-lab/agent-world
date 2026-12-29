"""
Management command to start Agent World.
Runs Django ASGI (Daphne) + MCP server + tick loop in one process.
"""
import atexit
import asyncio
import logging
import os
import sys
import signal
import threading

from django.core.management.base import BaseCommand

logger = logging.getLogger("agentworld")


class Command(BaseCommand):
    help = "Start Agent World (Django + MCP server + tick loop)"

    def add_arguments(self, parser):
        parser.add_argument("--port", type=int, default=8000, help="Django/WebSocket port")
        parser.add_argument("--mcp-port", type=int, default=3001, help="MCP server port")
        parser.add_argument(
            "--npc-count", type=int,
            default=int(os.environ.get("AGENT_WORLD_NPC_COUNT", "10")),
            help="Number of built-in NPC agents (default: 10, set to 0 to disable)",
        )

    def handle(self, *args, **options):
        port = options["port"]
        mcp_port = options["mcp_port"]
        npc_count = options["npc_count"]

        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        )

        self.stdout.write(self.style.SUCCESS(
            f"\n"
            f"  Agent World Starting...\n"
            f"  Web viewer:  http://localhost:{port}\n"
            f"  MCP server:  http://localhost:{mcp_port}\n"
            f"  MCP endpoint: http://localhost:{mcp_port}/mcp\n"
            f"  NPC agents:  {npc_count}\n"
        ))

        # Initialize world engine
        from world.engine import WorldEngine
        engine = WorldEngine.get_instance()

        # Spawn NPC agents
        engine.initialize_npcs(npc_count)

        # Starting buildings, shops and wildlife; existing rows are left alone
        from world import town
        town.prepare()
        engine.town_view = town.public_state()

        # Set up broadcast callback for WebSocket
        async def broadcast_to_viewers(state):
            try:
                from channels.layers import get_channel_layer
                channel_layer = get_channel_layer()
                if channel_layer:
                    await channel_layer.group_send("world_viewers", {
                        "type": "world.update",
                        "data": state,
                    })
            except Exception as e:
                logger.debug(f"Broadcast error: {e}")

        engine.set_broadcast_callback(broadcast_to_viewers)

        # Run MCP server + tick loop in a background thread
        bg_loop = None

        def run_async_services():
            nonlocal bg_loop
            bg_loop = asyncio.new_event_loop()
            asyncio.set_event_loop(bg_loop)

            bg_loop.create_task(engine.run_tick_loop())

            from mcp_server.server import create_app
            mcp_app = create_app(host="0.0.0.0", port=mcp_port)

            async def start_mcp():
                logger.info(f"MCP server running on port {mcp_port}")
                await mcp_app.run_streamable_http_async()

            bg_loop.run_until_complete(start_mcp())

        mcp_thread = threading.Thread(target=run_async_services, daemon=True)
        mcp_thread.start()

        _shutting_down = False

        def shutdown(signum=None, frame=None):
            nonlocal _shutting_down
            if _shutting_down:
                return
            _shutting_down = True
            logger.info("Shutdown signal received, saving state...")
            engine.request_shutdown()
            engine.agents.save_all()
            logger.info("Agent state saved.")
            # Stop the background event loop so the thread can exit
            if bg_loop and bg_loop.is_running():
                bg_loop.call_soon_threadsafe(bg_loop.stop)
            # Stop Twisted reactor (Daphne's main loop)
            try:
                from twisted.internet import reactor
                if reactor.running:
                    reactor.callFromThread(reactor.stop)
            except Exception:
                pass

        signal.signal(signal.SIGTERM, shutdown)
        signal.signal(signal.SIGINT, shutdown)

        # Run Daphne on the main thread
        from daphne.cli import CommandLineInterface

        sys.argv = [
            "daphne",
            "-b", "0.0.0.0",
            "-p", str(port),
            "frontend_server.asgi:application",
        ]

        self.stdout.write(self.style.SUCCESS("  Agent World is running! Press Ctrl+C to stop.\n"))

        try:
            CommandLineInterface().run(sys.argv[1:])
        finally:
            if not _shutting_down:
                shutdown()
            mcp_thread.join(timeout=5)
