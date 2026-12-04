"""Read-only notification socket. All authoritative reads/writes stay in HTTP."""
import asyncio
from contextlib import suppress
from importlib import import_module

from channels.auth import get_user
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.conf import settings

from accounts.policies import customer
from .models import ChatConversation


@database_sync_to_async
def revision(user_id, conversation_id):
    updated = (ChatConversation.objects.filter(pk=conversation_id, customer_id=user_id)
               .values_list("updated_at", flat=True).first())
    return updated.isoformat() if updated else None


class ConversationUpdatesConsumer(AsyncJsonWebsocketConsumer):
    watcher = None

    async def connect(self):
        user = self.scope["user"]
        if not customer(user):
            await self.close(code=4401)
            return
        self.conversation_id = self.scope["url_route"]["kwargs"]["conversation_id"]
        current = await revision(user.pk, self.conversation_id)
        if current is None:
            await self.close(code=4404)
            return
        await self.accept()
        await self.send_json({"type": "conversation.changed", "revision": current})
        self.watcher = asyncio.create_task(self.watch(user.pk, current))

    async def watch(self, user_id, last):
        # Development-friendly bridge across WSGI and ASGI processes: poll a
        # single owner-scoped revision, not transcripts. Move to Redis push
        # before exposing higher traffic, and keep this socket time-limited.
        for _ in range(120):
            await asyncio.sleep(2.5)
            engine = import_module(settings.SESSION_ENGINE)
            fresh = engine.SessionStore(session_key=self.scope["session"].session_key)
            user = await get_user({"session": fresh})
            if not customer(user) or user.pk != user_id:
                await self.close(code=4401)
                return
            current = await revision(user_id, self.conversation_id)
            if current is None:
                await self.close(code=4404)
                return
            if current != last:
                await self.send_json({"type": "conversation.changed", "revision": current})
                last = current
        await self.close()

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        # Reject client messages: HTTP is where session + CSRF validate writes.
        await self.close(code=1008)

    async def disconnect(self, code):
        if self.watcher:
            self.watcher.cancel()
            with suppress(asyncio.CancelledError):
                await self.watcher
