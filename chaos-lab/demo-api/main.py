"""Demo API service for Chaos Lab.

/health returns 200 normally. POST /admin/fault {"mode":"on"} makes /health
return 503 while the container keeps running (Scenario 2: running container,
unhealthy application).
"""
import os

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="GhostOps Demo API")
FAULT_FILE = os.environ.get("FAULT_FILE", "/tmp/fault.flag")


class FaultRequest(BaseModel):
    mode: str  # "on" | "off"


def _fault_on() -> bool:
    try:
        return os.path.exists(FAULT_FILE)
    except OSError:
        return False


@app.get("/health")
def health():
    if _fault_on():
        return {"status": "unhealthy", "reason": "fault flag on"}
    return {"status": "ok"}


@app.get("/api/things")
def things():
    if _fault_on():
        return {"error": "degraded"}
    return {"things": [1, 2, 3]}


@app.post("/admin/fault")
def fault(req: FaultRequest):
    if req.mode == "on":
        open(FAULT_FILE, "w").write("1")
    else:
        try:
            os.remove(FAULT_FILE)
        except FileNotFoundError:
            pass
    return {"mode": req.mode}
