"""
PostHog analytics integration for Agent World.
Captures events, stats, and errors. No-ops gracefully if PostHog is not configured.
"""
import logging
import os
import time
import traceback

logger = logging.getLogger("agentworld.analytics")

_posthog = None
_initialized = False


def _init():
    global _posthog, _initialized
    if _initialized:
        return
    _initialized = True

    api_key = os.environ.get("POSTHOG_API_KEY", "")
    host = os.environ.get("POSTHOG_HOST", "https://us.i.posthog.com")

    if not api_key:
        logger.info("PostHog not configured (set POSTHOG_API_KEY to enable)")
        return

    try:
        import posthog
        posthog.project_api_key = api_key
        posthog.host = host
        posthog.debug = os.environ.get("POSTHOG_DEBUG", "").lower() in ("true", "1")
        _posthog = posthog
        logger.info("PostHog initialized (host=%s)", host)
    except ImportError:
        logger.warning("posthog package not installed — analytics disabled")
    except Exception as e:
        logger.error("PostHog init failed: %s", e)


def capture(distinct_id: str, event: str, properties: dict | None = None):
    """Capture an event. No-ops if PostHog is not configured."""
    _init()
    if _posthog is None:
        return
    try:
        _posthog.capture(distinct_id, event, properties=properties or {})
    except Exception as e:
        logger.debug("PostHog capture error: %s", e)


def capture_error(distinct_id: str, error: Exception, context: dict | None = None):
    """Capture an error/exception event."""
    props = {
        "error_type": type(error).__name__,
        "error_message": str(error),
        "traceback": traceback.format_exc(),
    }
    if context:
        props.update(context)
    capture(distinct_id, "error", props)


def identify(distinct_id: str, properties: dict | None = None):
    """Identify an agent/user with traits."""
    _init()
    if _posthog is None:
        return
    try:
        _posthog.identify(distinct_id, properties=properties or {})
    except Exception as e:
        logger.debug("PostHog identify error: %s", e)


def shutdown():
    """Flush and shut down PostHog client."""
    _init()
    if _posthog is None:
        return
    try:
        _posthog.shutdown()
    except Exception:
        pass
