import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from ...config import get_settings
from ...db import get_session
from ...models import ChaosExperiment
from ...security import OperatorOrAdmin

router = APIRouter(prefix="/chaos", tags=["chaos"])

SCENARIOS = {
    "stop_container": {"description": "Stop the demo API container (Scenario 1)"},
    "unhealthy_api": {"description": "Container keeps running; HTTP health fails (Scenario 2)"},
    "cpu_pressure": {"description": "Bounded CPU pressure on the demo worker (optional)"},
    "reset": {"description": "Restore all chaos resources to healthy baseline"},
}


class TriggerRequest(BaseModel):
    scenario: str
    target: str | None = None

    @field_validator("scenario")
    @classmethod
    def known(cls, v: str) -> str:
        if v not in SCENARIOS:
            raise ValueError(f"unknown scenario {v!r}")
        return v


def _harness_url() -> str:
    import os
    return os.environ.get("GHOSTOPS_CHAOS_HARNESS_URL", "http://chaos-harness:9000")


@router.get("/scenarios")
def scenarios():
    return [{"name": k, "description": v["description"]} for k, v in SCENARIOS.items()]


@router.post("/trigger")
def trigger(body: TriggerRequest, auth: OperatorOrAdmin, session: Session = Depends(get_session)):
    exp = ChaosExperiment(org_id=auth.org.id, scenario=body.scenario,
                          target_resource=body.target or "demo",
                          status="running")
    session.add(exp)
    try:
        with httpx.Client(timeout=20) as client:
            resp = client.post(f"{_harness_url()}/trigger",
                               json={"scenario": body.scenario, "target": body.target})
            resp.raise_for_status()
            result = resp.json()
    except httpx.HTTPError as exc:
        exp.status = "failed"
        exp.result = {"error": str(exc)}
        session.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Chaos harness unavailable: {exc}")
    # Harness enforces label + namespace checks and returns them; if it
    # rejected the target we record rejected.
    if result.get("status") == "rejected":
        exp.status = "rejected"
    else:
        exp.status = "completed"
    exp.result = result
    session.commit()
    return result
