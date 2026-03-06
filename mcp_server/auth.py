"""
Simple API key authentication for Agent World.
"""
from world.engine import WorldEngine


def authenticate(api_key: str, agent_name: str = "") -> dict:
    """
    Authenticate or auto-register an agent.
    Returns agent state dict or error.
    """
    engine = WorldEngine.get_instance()

    if api_key:
        agent = engine.agents.get_by_api_key(api_key)
        if agent:
            engine.agents.mark_active(agent.id)
            return {"agent": agent.to_summary(), "api_key": agent.api_key}

    if agent_name:
        agent = engine.agents.register(name=agent_name, api_key=api_key or None)
        return {"agent": agent.to_summary(), "api_key": agent.api_key, "new": True}

    return {"error": "Provide agent_name to register or valid api_key to reconnect"}
