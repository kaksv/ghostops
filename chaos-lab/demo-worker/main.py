"""Demo background worker: idles, optionally applies bounded CPU pressure
(Scenario 3). Pressure is a busy-loop slice bounded by PRESSURE_SLICE so it can
never starve the host; container also carries memory/cpu limits in compose.
"""
import os
import threading
import time

from fastapi import FastAPI
from pydantic import BaseModel

PRESSURE_FILE = os.environ.get("PRESSURE_FILE", "/tmp/pressure.flag")
SLICE = float(os.environ.get("PRESSURE_SLICE", "0.15"))

app = FastAPI(title="GhostOps Demo Worker")


class ModeRequest(BaseModel):
    mode: str


def _loop():
    while True:
        if os.path.exists(PRESSURE_FILE):
            end = time.monotonic() + SLICE
            while time.monotonic() < end:
                sum(i * i for i in range(1000))
        time.sleep(1)


@app.on_event("startup")
def start():
    threading.Thread(target=_loop, daemon=True).start()


@app.get("/health")
def health():
    return {"status": "ok", "pressure": os.path.exists(PRESSURE_FILE)}


@app.post("/admin/pressure")
def pressure(req: ModeRequest):
    if req.mode == "on":
        open(PRESSURE_FILE, "w").write("1")
    else:
        try:
            os.remove(PRESSURE_FILE)
        except FileNotFoundError:
            pass
    return {"mode": req.mode}
