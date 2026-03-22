"""WebSocket URL routing for projects app."""
from django.urls import path
from . import consumers

websocket_urlpatterns = [
    path('ws/projects/', consumers.ProjectListConsumer.as_asgi()),
]
