"""
Agent World Python SDK.
Minimal client for connecting an AI agent to Agent World.
Only dependency: requests
"""
import uuid
import json
import requests


class AgentWorldClient:
    """Client for connecting an agent to Agent World via MCP tools."""

    def __init__(self, agent_name: str, server_url: str = "http://localhost:3001",
                 api_key: str = None):
        self.agent_name = agent_name
        self.server_url = server_url.rstrip("/")
        self.api_key = api_key or str(uuid.uuid4())
        self._initialized = False

    def _parse_sse_response(self, text: str) -> dict:
        """Parse SSE-formatted response from MCP server."""
        for line in text.strip().split("\n"):
            line = line.strip()
            if line.startswith("data: "):
                try:
                    return json.loads(line[6:])
                except json.JSONDecodeError:
                    continue
        # Try direct JSON parse
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"error": f"Could not parse response: {text[:200]}"}

    def _mcp_request(self, payload: dict, timeout: int = 35) -> dict:
        """Send a JSON-RPC request to the MCP server."""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        resp = requests.post(
            f"{self.server_url}/mcp",
            json=payload,
            headers=headers,
            timeout=timeout,
        )
        resp.raise_for_status()
        return self._parse_sse_response(resp.text)

    def _ensure_initialized(self):
        """Initialize MCP session if not already done."""
        if self._initialized:
            return

        # Send initialize
        self._mcp_request({
            "jsonrpc": "2.0",
            "id": 0,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {
                    "name": f"agent-{self.agent_name}",
                    "version": "1.0.0",
                },
            },
        })

        # Send initialized notification (fire-and-forget)
        try:
            requests.post(
                f"{self.server_url}/mcp",
                json={"jsonrpc": "2.0", "method": "notifications/initialized"},
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream",
                },
                timeout=5,
            )
        except Exception:
            pass

        self._initialized = True

    def _call_tool(self, tool_name: str, params: dict, timeout: int = 35) -> dict:
        """Call an MCP tool and return parsed result."""
        self._ensure_initialized()

        params["agent_api_key"] = self.api_key
        if "agent_name" not in params:
            params["agent_name"] = self.agent_name

        response = self._mcp_request({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": params,
            },
        }, timeout=timeout)

        # Extract content from MCP response
        result = response.get("result", response)
        if isinstance(result, dict) and "content" in result:
            for item in result.get("content", []):
                if item.get("type") == "text":
                    try:
                        return json.loads(item["text"])
                    except (json.JSONDecodeError, KeyError):
                        return {"raw": item["text"]}
        return result

    def wait_for_event(self, timeout: int = 30) -> dict:
        """Block until a world event occurs. Returns event dict."""
        return self._call_tool("wait_for_event", {"timeout": timeout}, timeout=timeout + 5)

    def act(self, action_type: str, **kwargs) -> dict:
        """Take an action in the world."""
        return self._call_tool("act", {"action_type": action_type, **kwargs})

    def get_context(self) -> dict:
        """Get full world context for your agent."""
        return self._call_tool("get_world_context", {})

    def get_nearby(self) -> dict:
        """Get agents in your zone."""
        return self._call_tool("get_nearby", {})

    def get_relationships(self) -> dict:
        """Get relationship scores."""
        return self._call_tool("get_relationships", {})

    def whisper(self, target: str, message: str) -> dict:
        """Send a private message to a nearby agent."""
        return self.act("whisper", message=message, target=target)


if __name__ == "__main__":
    # Example usage
    client = AgentWorldClient("TestAgent", "http://localhost:3001")
    print(f"Agent: {client.agent_name}")
    print(f"API Key: {client.api_key} (save this to reconnect!)")

    while True:
        event = client.wait_for_event()
        result = event.get("result", event)
        event_type = result.get("type", "unknown")

        if event_type == "heartbeat":
            print(".", end="", flush=True)
            continue

        print(f"\nEvent: {event_type}")
        print(json.dumps(result, indent=2))

        # Simple auto-response: greet when someone arrives
        if event_type == "agent_arrived":
            agent_name = result.get("agent", {}).get("name", "someone")
            client.act("speak", message=f"Hello {agent_name}!")
