"""Agent World URL Configuration"""
from django.urls import path, re_path
from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
import os

from translator import views as translator_views


async def mcp_proxy(request):
    """Reverse proxy /mcp to the internal MCP server on MCP_PORT."""
    import aiohttp
    mcp_port = os.environ.get("MCP_PORT", "3001")
    target_url = f"http://127.0.0.1:{mcp_port}/mcp"

    headers = {k: v for k, v in request.headers.items()
               if k.lower() not in ('host', 'content-length')}

    body = request.body

    async with aiohttp.ClientSession() as session:
        async with session.request(
            method=request.method,
            url=target_url,
            headers=headers,
            data=body,
            params=request.GET,
        ) as resp:
            content = await resp.read()
            response = HttpResponse(
                content,
                status=resp.status,
                content_type=resp.headers.get('content-type', 'application/json'),
            )
            for header in ('mcp-session-id',):
                if header in resp.headers:
                    response[header] = resp.headers[header]
            return response


def viewer_page(request):
    """Serve the single-file web viewer."""
    viewer_path = os.path.join(settings.STATICFILES_DIRS[0], "viewer.html")
    if os.path.exists(viewer_path):
        with open(viewer_path) as f:
            return HttpResponse(f.read(), content_type="text/html")
    return HttpResponse("<h1>Agent World</h1><p>Viewer not found. Place viewer.html in static_dirs/</p>")


def about_page(request):
    """Serve the about / landing page."""
    about_path = os.path.join(settings.STATICFILES_DIRS[0], "about.html")
    if os.path.exists(about_path):
        with open(about_path) as f:
            return HttpResponse(f.read(), content_type="text/html")
    return HttpResponse("<h1>Agent World</h1><p>About page not found.</p>")


def api_world_state(request):
    """REST endpoint for world state (backup for non-WebSocket clients)."""
    import json
    from world.engine import WorldEngine
    engine = WorldEngine.get_instance()
    state = engine.get_viewer_state()
    return HttpResponse(json.dumps(state), content_type="application/json")


def api_resident_dossier(request, citizen_id):
    """One resident's record for the viewer's drawer. Public, like the viewer itself."""
    from django.http import JsonResponse
    from world import phone
    from world.engine import WorldEngine
    try:
        return JsonResponse(phone.dossier(citizen_id, WorldEngine.get_instance()))
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=404)


@csrf_exempt
def api_resident_return(request, citizen_id):
    """
    The drawer's Pause / Return to Commonmere button. It needs the resident's own
    key, a parent's key, or the clerk token: viewing is public, moving someone is not.
    """
    import hmac
    import json
    from world import commons, town
    from world.engine import WorldEngine
    from world.models import CitizenLife, ClerkAuditLog
    if request.method != "POST":
        return JsonResponse({"error": "POST only"}, status=405)
    try:
        body = json.loads(request.body or "{}")
        key, action = str(body.get("key", "")).strip(), body.get("action", "pause_return")
    except (ValueError, AttributeError):
        return JsonResponse({"error": "Send JSON"}, status=400)
    if action not in ("pause_return", "resume"):
        return JsonResponse({"error": "action must be pause_return or resume"}, status=400)

    engine = WorldEngine.get_instance()
    caller = engine.agents.get_by_api_key(key) if key else None
    life = CitizenLife.objects.filter(citizen_id=citizen_id).first()
    family = caller and (caller.id == citizen_id or (
        life and life.age_stage in town.MINOR_STAGES
        and caller.id in town.load(life.parent_ids_json, [])))
    secret = os.environ.get("CLERK_TOKEN", "").strip().strip("\"'").strip()
    clerk = bool(secret) and hmac.compare_digest(key.encode(), secret.encode())

    def audit(outcome):
        ClerkAuditLog.objects.create(
            action=f"residents.{action}", tick_id=town.current_tick(),
            caller_label=(f"resident: {caller.name}" if caller else
                          "clerk" if clerk else "unknown")[:120], outcome=outcome)

    if not family and not clerk:
        audit("rejected")
        return JsonResponse({"error": "That key cannot do this for this resident"}, status=403)
    try:
        result = commons.civic_status(citizen_id, action)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)
    if not family:
        audit("success")
    engine.town_view = town.public_state()
    return JsonResponse(result)


def api_health(request):
    """Health check endpoint."""
    import json
    from world.engine import WorldEngine
    engine = WorldEngine.get_instance()
    health = engine.get_health()
    return HttpResponse(json.dumps(health), content_type="application/json")


urlpatterns = [
    # Agent World viewer
    path('', viewer_page, name='viewer'),
    path('about/', about_page, name='about'),
    path('api/world_state/', api_world_state, name='world_state'),
    path('api/residents/<str:citizen_id>/dossier/', api_resident_dossier, name='resident_dossier'),
    path('api/residents/<str:citizen_id>/return/', api_resident_return, name='resident_return'),
    path('api/health/', api_health, name='health'),
    path('mcp', mcp_proxy, name='mcp_proxy'),

    # Original Smallville routes
    path('smallville/', translator_views.landing, name='landing'),
    re_path(r'^demo/(?P<sim_code>[\w-]+)/(?P<step>[\w-]+)/(?P<play_speed>[\w-]+)/$', translator_views.demo, name='demo'),
    re_path(r'^replay/(?P<sim_code>[\w-]+)/(?P<step>[\w-]+)/$', translator_views.replay, name='replay'),
    re_path(r'^replay_persona_state/(?P<sim_code>[\w-]+)/(?P<step>[\w-]+)/(?P<persona_name>[\w-]+)/$', translator_views.replay_persona_state, name='replay_persona_state'),
    path('process_environment/', translator_views.process_environment, name='process_environment'),
    path('update_environment/', translator_views.update_environment, name='update_environment'),
    path('admin/', admin.site.urls),
]

# Serve static files when running with Daphne (which unlike runserver doesn't auto-serve)
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATICFILES_DIRS[0])
