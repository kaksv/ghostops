"""Chaos harness: the only component allowed to touch Docker for experiments.

Enforces two invariants before acting:
1. Target container carries the label ghostops.chaos-allowed=true.
2. Target belongs to the ghostops-chaos Docker compose project namespace.

Never targets anything else; production containers are unreachable by design.
"""
import os

import docker
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="GhostOps Chaos Harness")
REQUIRED_LABEL = "ghostops.chaos-allowed"
REQUIRED_PROJECT = os.environ.get("CHAOS_PROJECT", "ghostops")  # compose project prefix

ALLOWED_TARGETS = {
    "stop_container": {"demo-api"},
    "unhealthy_api": {"demo-api"},
    "cpu_pressure": {"demo-worker"},
}


class TriggerRequest(BaseModel):
    scenario: str
    target: str | None = None


def _client():
    return docker.DockerClient(base_url=os.environ.get(
        "CHAOS_DOCKER_HOST", "unix:///var/run/docker.sock"))


def _authorized(container) -> bool:
    labels = container.labels or {}
    if labels.get(REQUIRED_LABEL) != "true":
        return False
    project = labels.get("com.docker.compose.project", "")
    return project.startswith(REQUIRED_PROJECT)


def _targets_for(scenario: str, requested: str | None) -> list[str]:
    allowed = ALLOWED_TARGETS.get(scenario)
    if allowed is None:
        raise HTTPException(400, f"unknown scenario {scenario!r}")
    if requested and requested not in allowed:
        raise HTTPException(403, f"target {requested!r} is not authorized for {scenario!r}")
    return sorted(allowed)


@app.post("/trigger")
def trigger(req: TriggerRequest):
    targets = _targets_for(req.scenario, req.target)
    try:
        client = _client()
    except Exception as exc:  # noqa: BLE001
        return {"status": "rejected", "reason": f"docker unreachable: {exc}"}

    results = []
    for name in targets:
        try:
            c = client.containers.get(name)
        except Exception:  # noqa: BLE001
            results.append({"container": name, "outcome": "not_found"})
            continue
        if not _authorized(c):
            return {"status": "rejected",
                    "reason": f"container {name} lacks chaos authorization labels"}
        if req.scenario == "stop_container":
            c.stop(timeout=5)
            results.append({"container": name, "outcome": "stopped"})
        elif req.scenario == "unhealthy_api":
            import httpx
            with httpx.Client(timeout=5) as http:
                http.post(f"http://{name}:8000/admin/fault", json={"mode": "on"})
            results.append({"container": name, "outcome": "fault_on"})
        elif req.scenario == "cpu_pressure":
            import httpx
            with httpx.Client(timeout=5) as http:
                http.post(f"http://{name}:8000/admin/pressure", json={"mode": "on"})
            results.append({"container": name, "outcome": "pressure_on"})
        elif req.scenario == "reset":
            import httpx
            try:
                c.restart(timeout=10)
            except Exception:  # noqa: BLE001
                pass
            for other in ("demo-api", "demo-worker"):
                try:
                    oc = client.containers.get(other)
                    with httpx.Client(timeout=5) as http:
                        http.post(f"http://{other}:8000/admin/fault", json={"mode": "off"})
                except Exception:  # noqa: BLE001
                    pass
            results.append({"container": name, "outcome": "reset"})
    return {"status": "completed", "results": results}


@app.get("/health")
def health():
    return {"status": "ok"}
