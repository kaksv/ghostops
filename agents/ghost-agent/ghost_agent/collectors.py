"""Real telemetry collectors: psutil for host, Docker API for containers."""
from __future__ import annotations

import time

import psutil


def collect_host() -> dict:
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    boot = psutil.boot_time()
    net = psutil.net_io_counters()
    return {
        "hostname": __import__("socket").gethostname(),
        "os": f"{__import__('platform').system()} {__import__('platform').release()}",
        "boot_time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(boot)),
        "cpu_percent": psutil.cpu_percent(interval=1),
        "mem_percent": vm.percent,
        "disk_percent": disk.percent,
        "net": {"bytes_sent": net.bytes_sent, "bytes_recv": net.bytes_recv},
    }


def collect_containers(docker_client, watch: list[str], http_checks_for: dict[str, str]) -> list[dict]:
    """Status for watched containers plus HTTP health results."""
    import httpx

    out = []
    try:
        containers = docker_client.containers.list(all=True)
    except Exception:  # noqa: BLE001 — docker daemon may be unreachable
        return []

    for c in containers:
        name = c.name
        if name not in watch:
            continue
        running = c.status in ("running", "restarting")
        http = None
        url = http_checks_for.get(name)
        if url and running:
            http = _check_http(url)
        elif url:
            http = {"ok": False, "status": None, "latency_ms": None, "error": "container not running"}
        out.append({
            "name": name,
            "running": running,
            "status": c.status,
            "restart_count": _restart_count(c),
            "http": http,
        })
    return out


def _restart_count(container) -> int:
    try:
        info = container.attrs.get("RestartCount", 0)
        return int(info or 0)
    except Exception:  # noqa: BLE001
        return 0


def _check_http(url: str) -> dict:
    start = time.monotonic()
    try:
        with httpx.Client(timeout=5, follow_redirects=False) as client:
            resp = client.get(url)
        return {
            "ok": resp.status_code < 400,
            "status": resp.status_code,
            "latency_ms": round((time.monotonic() - start) * 1000, 1),
            "error": None if resp.status_code < 400 else f"status {resp.status_code}",
        }
    except httpx.HTTPError as exc:
        return {"ok": False, "status": None, "latency_ms": None, "error": str(exc)[:200]}


def collect_http_checks(checks: list[tuple[str, str]]) -> list[dict]:
    return [{"url": url, **_check_http(url)} for _, url in checks]
