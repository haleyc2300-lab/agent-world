"""
JSON serialization that always produces a complete, strictly valid document.
"""
import json
import logging
import math

logger = logging.getLogger("agentworld.json")


def _clean(value, seen: frozenset = frozenset()):
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        # Lone surrogates can't be encoded as UTF-8
        return value.encode("utf-8", "replace").decode("utf-8")
    if isinstance(value, (dict, list, tuple, set)):
        if id(value) in seen:
            return None
        seen = seen | {id(value)}
        if isinstance(value, dict):
            return {_clean(str(k)): _clean(v, seen) for k, v in list(value.items())}
        return [_clean(v, seen) for v in list(value)]
    return _clean(str(value))


def safe_dumps(payload) -> str:
    try:
        return json.dumps(_clean(payload), allow_nan=False)
    except Exception:
        logger.exception("Could not serialize response")
        return json.dumps({"error": "Response could not be serialized"})
