"""In-process pub/sub for SSE. Not durable; clients also poll as fallback."""
from __future__ import annotations

import asyncio
import json
from collections import defaultdict

_subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)


def publish(org_id: str, event: dict) -> None:
    for q in list(_subscribers.get(org_id, ())):
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            pass  # slow consumer drops events; polling fallback covers it


async def subscribe(org_id: str) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers[org_id].add(q)
    return q


def unsubscribe(org_id: str, q: asyncio.Queue) -> None:
    _subscribers[org_id].discard(q)
    if not _subscribers[org_id]:
        _subscribers.pop(org_id, None)


def encode(event: dict) -> str:
    return json.dumps(event, default=str)
