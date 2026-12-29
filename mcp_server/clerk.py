"""
The clerk secret, and the public record of what was done or attempted with it.

Token values are never logged or stored.
"""
import hmac
import logging
import os

from asgiref.sync import sync_to_async
from mcp.server.fastmcp import Context

from world import town
from world.models import ClerkAuditLog

logger = logging.getLogger("agentworld.clerk")


def _clean(value: str) -> str:
    """Drop the whitespace and quotes that pasting a secret tends to add."""
    return value.strip().strip("\"'").strip()


def _header(ctx: Context) -> str:
    """The Authorization header of the HTTP request being served."""
    request = ctx.request_context.request
    return request.headers.get("authorization", "") if request is not None else ""


def _token(header: str) -> str | None:
    """The Bearer token, or None when the header is not a Bearer header."""
    value = _clean(header)
    return _clean(value[7:]) if value[:7].lower() == "bearer " else None


def clerk_authorized(ctx: Context, clerk_token: str = "") -> bool:
    """
    Check the clerk secret from `Authorization: Bearer <token>`. The clerk_token
    argument is only used when the request has no Bearer header.
    """
    header = _header(ctx)
    token = _token(header)
    if token is None:
        token = _clean(clerk_token)
    env = os.environ.get("CLERK_TOKEN", "")
    expected = _clean(env)
    match = bool(expected) and hmac.compare_digest(
        token.encode("utf-8", "replace"), expected.encode("utf-8", "replace"))
    logger.info("clerk check header_present=%s header_len=%d env_present=%s env_len=%d match=%s",
                bool(header), len(header), bool(env), len(env), match)
    return match


async def record(action: str, outcome: str, caller_label: str = "clerk"):
    """Append one row to clerk_audit_log."""
    def write():
        ClerkAuditLog.objects.create(
            action=action, tick_id=town.current_tick(),
            caller_label=caller_label[:120], outcome=outcome)
    await sync_to_async(write)()


async def clerk_gate(ctx: Context, clerk_token: str, action: str,
                     caller_label: str = "unknown", required: bool = True) -> bool:
    """
    clerk_authorized, recording a rejected attempt. With required=False the call
    does not need the clerk, so it only counts as an attempt if a secret was sent.
    """
    if not required and _token(_header(ctx)) is None and not clerk_token:
        return False
    allowed = clerk_authorized(ctx, clerk_token)
    if not allowed:
        await record(action, "rejected", caller_label)
    return allowed


def recent(limit: int = 50) -> list[dict]:
    rows = ClerkAuditLog.objects.order_by("-id")[:max(1, min(limit, 200))]
    return [{"id": r.id, "action": r.action, "tick_id": r.tick_id,
             "caller_label": r.caller_label, "outcome": r.outcome,
             "created_at": r.created_at.isoformat()} for r in rows]
