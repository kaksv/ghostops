"""GhostAgent runtime: enrollment, heartbeats, buffered retry, command execution.

The agent NEVER executes arbitrary shell commands. It only performs the
allowlisted operations (container start/restart, HTTP health check) via the
Docker SDK and httpx. Recovery verification uses a separate function from the
executor.
"""
from __future__ import annotations

import json
import os
import random
import time
from collections import deque

import httpx

from . import __version__
from .collectors import collect_containers, collect_host, collect_http_checks, _check_http
from .config import AgentConfig

ALLOWED = {"restart_container", "start_container", "run_health_check", "collect_evidence"}


class AgentRuntime:
    def __init__(self, config: AgentConfig):
        self.config = config
        self.base = config.control_plane_url
        self.token = self._load_token()
        self.buffer: deque[dict] = deque(maxlen=config.buffer_capacity)
        self._docker = None

    # -- persistence ---------------------------------------------------------
    def _load_token(self) -> str:
        try:
            return open(self.config.token_file).read().strip()
        except OSError:
            return ""

    def _save_token(self, token: str) -> None:
        os.makedirs(os.path.dirname(self.config.token_file), exist_ok=True)
        with open(self.config.token_file, "w") as f:
            f.write(token)

    # -- docker ------------------------------------------------------------
    @property
    def docker(self):
        if self._docker is None:
            import docker
            self._docker = docker.DockerClient(base_url=self.config.docker_host)
        return self._docker

    # -- network -------------------------------------------------------------
    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"}

    def enroll(self) -> bool:
        payload = {"enrollment_token": self.config.enrollment_token,
                   "agent_name": self.config.agent_name,
                   "hostname": collect_host()["hostname"]}
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.post(f"{self.base}/agents/enroll", json=payload)
                if resp.status_code == 201:
                    data = resp.json()
                    self.token = data["agent_token"]
                    self._save_token(self.token)
                    return True
                print(f"[ghost-agent] enrollment rejected: {resp.status_code} {resp.text}")
                return False
        except httpx.HTTPError as exc:
            print(f"[ghost-agent] enrollment error: {exc}")
            return False

    def backoff(self, attempt: int) -> float:
        return min(self.config.max_backoff, 2 ** attempt * (1 + random.random()))

    def send_heartbeat(self) -> bool:
        report = self.collect()
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.post(f"{self.base}/agents/me/heartbeat",
                                   headers=self._headers(), json=report)
            if resp.status_code == 200:
                # flush any buffered reports (older states are historical;
                # the control plane only needs the latest)
                self.buffer.clear()
                return True
            if resp.status_code == 401 and self.config.enrollment_token:
                return self.enroll() and self.send_heartbeat()
            return False
        except httpx.HTTPError:
            self.buffer.append(report)  # bounded local buffer during outage
            return False

    def collect(self) -> dict:
        host = collect_host()
        try:
            result = collect_containers(
                self.docker, self.config.watch_containers,
                {name: url for name, url in self.config.http_checks
                 if name in self.config.watch_containers},
            )
            containers = result.get("containers", [])
            docker_available = result.get("docker_available", True)
        except Exception:  # noqa: BLE001 — collection must never crash the agent
            containers = []
            docker_available = False
        http_checks = collect_http_checks(self.config.http_checks)
        return {
            "agent_version": __version__,
            **host,
            "docker_available": docker_available,
            "containers": containers,
            "http_checks": http_checks,
        }

    # -- command execution ----------------------------------------------------
    def poll_commands(self) -> list[dict]:
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.get(f"{self.base}/agents/me/commands",
                                  headers=self._headers())
            if resp.status_code == 200:
                return resp.json()
            return []
        except httpx.HTTPError:
            return []

    def execute(self, command: dict) -> dict:
        """Execute one allowlisted command and return result + live state."""
        ctype = command.get("action_type", "")
        if ctype not in ALLOWED:
            return {"execution_id": command["execution_id"], "exit_status": "error",
                    "output": f"action type {ctype!r} not allowlisted by agent",
                    "live_state": {}}
        params = command.get("params") or {}
        container = params.get("container", "")

        try:
            if ctype in ("restart_container", "start_container"):
                if not container or any(ch in container for ch in ";|&$`/ \n"):
                    return {"execution_id": command["execution_id"], "exit_status": "error",
                            "output": "invalid container name", "live_state": {}}
                target = self.docker.containers.get(container)
                if ctype == "restart_container":
                    target.restart(timeout=15)
                else:
                    target.start()
                time.sleep(3)  # settle before independent verification
                live = self.verify(container, params.get("verify_url"))
                return {"execution_id": command["execution_id"], "exit_status": "ok",
                        "output": f"{ctype} {container} done", "live_state": live}

            if ctype == "run_health_check":
                url = params.get("url", "")
                result = _check_http(url) if url else {"ok": False, "error": "no url"}
                return {"execution_id": command["execution_id"], "exit_status": "ok",
                        "output": json.dumps(result), "live_state": {"http_ok": result.get("ok"),
                                                                     "http_status": result.get("status")}}

            if ctype == "collect_evidence":
                container = params.get("container", "")
                logs = []
                if container:
                    try:
                        logs = self.docker.containers.get(container).logs(tail=50).decode(
                            errors="replace").splitlines()
                    except Exception:  # noqa: BLE001
                        logs = []
                return {"execution_id": command["execution_id"], "exit_status": "ok",
                        "output": json.dumps({"log_lines": len(logs)}),
                        "live_state": {"evidence": [l[:400] for l in logs[:50]]}}
        except Exception as exc:  # noqa: BLE001 — report failure, never crash
            return {"execution_id": command["execution_id"], "exit_status": "error",
                    "output": f"{type(exc).__name__}: {exc}"[:1000], "live_state": {}}

    def verify(self, container: str, verify_url: str | None) -> dict:
        """INDEPENDENT verification path: fresh container state + fresh HTTP check.
        Separate from the executor (no shared result objects)."""
        live: dict = {"agent_reachable": True}
        try:
            c = self.docker.containers.get(container)
            live["container_running"] = c.status in ("running", "restarting")
        except Exception:  # noqa: BLE001
            live["container_running"] = False
        if verify_url:
            result = _check_http(verify_url)
            live["http_ok"] = result.get("ok")
            live["http_status"] = result.get("status")
        return live

    def report_result(self, result: dict) -> None:
        try:
            with httpx.Client(timeout=15) as client:
                client.post(f"{self.base}/agents/me/commands/{result['execution_id']}/result",
                            headers=self._headers(), json=result)
        except httpx.HTTPError:
            # Result could not be delivered; the control plane will treat the
            # execution as timed out via its own timeout handling.
            pass

    # -- main loop ------------------------------------------------------------
    def run(self) -> None:
        # Prime the psutil CPU counter so the first heartbeat is non-blocking.
        from .collectors import prime_cpu
        prime_cpu()
        if not self.token and self.config.enrollment_token:
            while not self.enroll():
                print("[ghost-agent] enrollment failed; retrying with backoff")
                time.sleep(5)
        elif not self.token:
            print("[ghost-agent] no token and no enrollment token; exiting")
            return

        attempt = 0
        print(f"[ghost-agent] running; watching {self.config.watch_containers}")
        while True:
            ok = self.send_heartbeat()
            if ok:
                attempt = 0
            else:
                delay = self.backoff(attempt)
                attempt += 1
                print(f"[ghost-agent] control plane unreachable; backoff {delay:.1f}s")
                time.sleep(delay)
                continue

            for command in self.poll_commands():
                print(f"[ghost-agent] executing {command['action_type']} "
                      f"(idem={command['idempotency_key'][:8]})")
                result = self.execute(command)
                self.report_result(result)

            time.sleep(self.config.heartbeat_interval)


def main() -> None:
    AgentRuntime(AgentConfig()).run()


if __name__ == "__main__":
    main()
