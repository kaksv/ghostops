"""Real telemetry collectors: psutil for host, Docker API for containers.

Host CPU uses a non-blocking psutil reading (primed once at startup) so the
heartbeat stays under 2s. Container states are classified into
running / restarting / stopped / unhealthy / unknown, and per-container CPU
comes from a one-shot `docker stats` call (no stream).
"""
from __future__ import annotations

import time

import psutil

CONTAINER_STATE_MAP = {
    "running": "running",
    "restarting": "restarting",
    "exited": "stopped",
    "dead": "stopped",
    "removing": "stopped",
    "paused": "stopped",
    "created": "stopped",
}


def prime_cpu() -> None:
    """Call once at agent startup so later non-blocking reads are accurate."""
    psutil.cpu_percent(interval=None)


def collect_host() -> dict:
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    boot = psutil.boot_time()
    net = psutil.net_io_counters()
    cpu_pct = psutil.cpu_percent(interval=None)
    return {
        "hostname": __import__("socket").gethostname(),
        "os": f"{__import__('platform').system()} {__import__('platform').release()}",
        "boot_time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(boot)),
        "cpu_percent": cpu_pct if cpu_pct is not None else 0.0,
        "mem_percent": vm.percent,
        "disk_percent": disk.percent,
        "cpu_count": psutil.cpu_count(logical=True),
        "psutil_available": True,
        "net": {"bytes_sent": net.bytes_sent, "bytes_recv": net.bytes_recv},
    }


def _container_state(container) -> str:
    return CONTAINER_STATE_MAP.get(container.status.lower(), "unknown")


def _container_health(container) -> str | None:
    """Docker healthcheck state: healthy / unhealthy / starting / None."""
    try:
        return container.attrs.get("State", {}).get("Health", {}).get("Status")
    except Exception:  # noqa: BLE001
        return None


def _restart_count(container) -> int:
    try:
        return int(container.attrs.get("RestartCount", 0) or 0)
    except Exception:  # noqa: BLE001
        return 0


def _container_cpu(container) -> float | None:
    """One-shot stats call for per-container CPU % (distinct from host CPU)."""
    try:
        stats = container.stats(stream=False)
        cpu = stats["cpu_stats"]["cpu_usage"]["total_usage"]
        prev = stats["precpu_stats"]["cpu_usage"]["total_usage"]
        sys_cpu = stats["cpu_stats"].get("system_cpu_usage") or 0
        prev_sys = stats["precpu_stats"].get("system_cpu_usage") or 0
        num = (stats["cpu_stats"].get("online_cpus")
               or len(stats["cpu_stats"]["cpu_usage"].get("percpu_usage", [1])))
        delta = cpu - prev
        sys_delta = sys_cpu - prev_sys
        if sys_delta > 0 and delta >= 0:
            return round(delta / sys_delta * num * 100.0, 1)
    except Exception:  # noqa: BLE001
        pass
    return None


def collect_containers(docker_client, watch: list[str], http_checks_for: dict[str, str]) -> dict:
    """Watched containers with state, health, restarts, HTTP check and
    per-container CPU. Returns {"containers": [...], "docker_available": bool}."""
    out: list[dict] = []
    try:
        containers = docker_client.containers.list(all=True)
    except Exception as exc:  # noqa: BLE001 — telemetry unavailability is data
        return {"containers": [], "docker_available": False,
                "docker_error": str(exc)[:200]}

    for c in containers:
        if c.name not in watch:
            continue
        state = _container_state(c)
        health = _container_health(c)
        effective = state  # running | restarting | stopped | unknown
        if state == "running" and health == "unhealthy":
            effective = "unhealthy"  # docker healthcheck says the app is sick
        running = effective in ("running", "restarting")

        http = None
        url = http_checks_for.get(c.name)
        if url and running:
            http = _check_http(url)
        elif url:
            http = {"ok": False, "status": None, "latency_ms": None,
                    "error": f"container not running (state={effective})"}

        cpu = _container_cpu(c) if running else None
        out.append({
            "name": c.name,
            "running": running,
            "state": effective,
            "docker_health": health,
            "restart_count": _restart_count(c),
            "cpu_percent": cpu,           # per-container, not host CPU
            "http": http,
            "telemetry_state": "reported",
        })
    return {"containers": out, "docker_available": True}


def _check_http(url: str) -> dict:
    start = time.monotonic()
    try:
        import httpx
        with httpx.Client(timeout=5, follow_redirects=False) as client:
            resp = client.get(url)
        ok = 200 <= resp.status_code < 300  # health = 2xx only
        return {
            "ok": ok,
            "status": resp.status_code,
            "latency_ms": round((time.monotonic() - start) * 1000, 1),
            "error": None if ok else f"status {resp.status_code}",
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": None, "latency_ms": None, "error": str(exc)[:200]}


def collect_http_checks(checks: list[tuple[str, str]]) -> list[dict]:
    return [{"url": url, **_check_http(url)} for _, url in checks]
