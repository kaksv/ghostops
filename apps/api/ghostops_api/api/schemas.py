from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = ""


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class EnrollRequest(BaseModel):
    enrollment_token: str
    agent_name: str = Field(max_length=200)
    hostname: str = Field(default="", max_length=255)


class EnrollResponse(BaseModel):
    agent_id: str
    agent_token: str  # shown once


class HeartbeatReport(BaseModel):
    """Agent → control plane report. All fields untrusted."""
    agent_version: str = ""
    hostname: str = ""
    os: str = ""
    boot_time: str | None = None
    cpu_percent: float = Field(ge=0, le=100)
    mem_percent: float = Field(ge=0, le=100)
    disk_percent: float = Field(ge=0, le=100)
    cpu_count: int | None = None
    psutil_available: bool = True
    docker_available: bool = True
    net: dict = Field(default_factory=dict)
    containers: list[dict] = Field(default_factory=list)
    http_checks: list[dict] = Field(default_factory=list)


class CommandOut(BaseModel):
    execution_id: str
    idempotency_key: str
    action_type: str
    params: dict


class CommandResult(BaseModel):
    execution_id: str
    exit_status: str  # "ok" | "error" | "timeout"
    output: str = ""
    live_state: dict = Field(default_factory=dict)


class ApproveRequest(BaseModel):
    pass
