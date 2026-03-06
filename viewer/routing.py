"""
WebSocket URL routing for Agent World viewer.
"""
from django.urls import path
from viewer.consumers import WorldViewerConsumer

websocket_urlpatterns = [
    path("ws/world/", WorldViewerConsumer.as_asgi()),
]
