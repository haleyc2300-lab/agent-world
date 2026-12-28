"""
JSON serialization for MCP tool results that never raises.
"""
import json
import logging
import math

logger = logging.getLogger("agentworld.serialize")


def _clean(value):
    if isinstance(value, str):
        # Lone surrogates break UTF-8 encoding further down the stream.
        return value.encode("utf-8", "replace").decode("utf-8")
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {_clean(str(k)): _clean(v) for k, v in list(value.items())}
    if isinstance(value, (list, tuple, set)):
        return [_clean(v) for v in list(value)]
    if value is None or isinstance(value, int):
        return value
    return _clean(str(value))


def safe_dumps(payload) -> str:
    """Always return a complete, valid JSON document."""
    try:
        return json.dumps(_clean(payload), allow_nan=False)
    except Exception as e:
        logger.exception("Could not serialize tool result")
        return json.dumps({"error": f"Could not serialize result: {type(e).__name__}"})
