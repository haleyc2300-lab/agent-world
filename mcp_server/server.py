"""
MCP Server entrypoint for Agent World.
Runs on port 3001 using Streamable HTTP transport.
"""
import asyncio
import logging
import os
import sys

logger = logging.getLogger("agentworld.mcp")

# Ensure Django is set up before importing tools
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

FRONTEND_DIR = os.path.join(PROJECT_ROOT, "environment", "frontend_server")
if FRONTEND_DIR not in sys.path:
    sys.path.insert(0, FRONTEND_DIR)


def create_app(host: str = "0.0.0.0", port: int = 3001):
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "frontend_server.settings.base")
    import django
    django.setup()

    from mcp.server.fastmcp import FastMCP
    from world.engine import INSTRUCTIONS

    app = FastMCP(
        "agent-world",
        instructions=INSTRUCTIONS,
        host=host,
        port=port,
        stateless_http=True,
    )

    from mcp_server.tools import register_tools
    register_tools(app)
    return app


async def run_mcp_server(host: str = "0.0.0.0", port: int = 3001):
    app = create_app(host=host, port=port)
    logger.info(f"MCP server starting on {host}:{port}")
    await app.run_streamable_http_async()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_mcp_server())
