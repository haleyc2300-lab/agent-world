"""Agent World URL Configuration"""
from django.urls import path, re_path
from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.http import HttpResponse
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
