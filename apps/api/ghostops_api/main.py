import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.v1 import agents, audit, auth, chaos, dashboard, events, incidents, org, recoveries, reports
from .config import get_settings
from .db import init_db

logging.basicConfig(level=logging.INFO,
                    format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}')


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    settings = get_settings()
    if settings.is_production and settings.jwt_secret == "dev-secret-change-me":
        raise RuntimeError("GHOSTOPS_JWT_SECRET must be overridden in production")
    if os.environ.get("GHOSTOPS_BOOTSTRAP") == "1":
        from .bootstrap import run_bootstrap
        run_bootstrap()
    yield


app = FastAPI(
    title="GhostOps Control Plane",
    version="0.1.0",
    description="AI-powered self-healing infrastructure guardian.",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (auth.router, agents.router, incidents.router, recoveries.router,
               dashboard.router, events.router, chaos.router, audit.router,
               reports.router, org.router):
    app.include_router(router, prefix="/api/v1")


@app.get("/api/v1/health")
def health():
    return {"status": "ok"}
