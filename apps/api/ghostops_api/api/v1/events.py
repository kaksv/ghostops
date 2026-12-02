import asyncio

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from ... import events as bus
from ...security import CurrentAuth

router = APIRouter(prefix="/events", tags=["events"])


@router.get("/stream")
async def stream(auth: CurrentAuth):
    org_id = str(auth.org.id)

    async def generator():
        q = await bus.subscribe(org_id)
        try:
            while True:
                try:
                    event = await asyncio.wait_for(q.get(), timeout=25)
                    yield f"data: {bus.encode(event)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            bus.unsubscribe(org_id, q)

    return StreamingResponse(generator(), media_type="text/event-stream",
                              headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
