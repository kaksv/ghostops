import os


class AgentConfig:
    def __init__(self) -> None:
        self.control_plane_url = os.environ.get(
            "GHOSTOPS_CONTROL_PLANE_URL", "http://api:8000/api/v1"
        )
        self.enrollment_token = os.environ.get("GHOSTOPS_ENROLLMENT_TOKEN", "")
        if not self.enrollment_token:
            tok_file = os.environ.get("GHOSTOPS_ENROLLMENT_TOKEN_FILE", "")
            if tok_file:
                try:
                    self.enrollment_token = open(tok_file).read().strip()
                except OSError:
                    self.enrollment_token = ""
        self.agent_name = os.environ.get("GHOSTOPS_AGENT_NAME", socket_hostname())
        self.heartbeat_interval = float(os.environ.get("GHOSTOPS_INTERVAL", "5"))
        # Docker socket proxy (scoped) or local socket
        self.docker_host = os.environ.get("GHOSTOPS_DOCKER_HOST", "unix:///var/run/docker.sock")
        # Containers to watch (comma-separated); empty = watch nothing
        self.watch_containers = [
            c.strip() for c in os.environ.get("GHOSTOPS_WATCH_CONTAINERS", "").split(",")
            if c.strip()
        ]
        # HTTP endpoints to check: name=url pairs, comma separated
        self.http_checks = []
        for pair in os.environ.get("GHOSTOPS_HTTP_CHECKS", "").split(","):
            pair = pair.strip()
            if "=" in pair:
                name, url = pair.split("=", 1)
                self.http_checks.append((name.strip(), url.strip()))
        self.buffer_capacity = int(os.environ.get("GHOSTOPS_BUFFER_CAPACITY", "500"))
        self.max_backoff = float(os.environ.get("GHOSTOPS_MAX_BACKOFF", "60"))
        self.token_file = os.environ.get("GHOSTOPS_TOKEN_FILE", "/data/agent-token")


def socket_hostname() -> str:
    import socket
    return socket.gethostname()
