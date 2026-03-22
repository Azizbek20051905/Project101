"""
WebSocket consumer for real-time project list updates.
Clients connect with ?workspace=<workspace_id> and receive refresh events.
"""
import json
from urllib.parse import parse_qs

from channels.generic.websocket import AsyncWebsocketConsumer


class ProjectListConsumer(AsyncWebsocketConsumer):
    """Subscribe to project list updates for current workspace."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.group_name = None

    async def connect(self):
        user = self.scope.get('user')
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return
        query = parse_qs(self.scope.get('query_string', b'').decode())
        workspace_ids = query.get('workspace', [])
        if not workspace_ids:
            await self.close(code=4400)
            return
        try:
            wid = int(workspace_ids[0])
            self.group_name = f'projects_workspace_{wid}'
        except (ValueError, TypeError):
            await self.close(code=4400)
            return
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if self.group_name:
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def project_refresh(self, event):
        """Broadcast to client: refetch project list."""
        await self.send(text_data=json.dumps({'type': 'project_refresh'}))

    async def project_update(self, event):
        """Broadcast project update so clients can update the Kanban in place."""
        data = event.get('data', {})
        await self.send(text_data=json.dumps({'type': 'project_update', 'data': data}))
