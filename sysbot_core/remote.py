"""Multi-host monitoring — collect metrics from remote systems via SSH."""

import json
import subprocess
from typing import Any
from logger_pkg import get_logger
from config.defaults import REMOTE_HOSTS, SSH_KEY_PATH

log = get_logger("sysbot.remote")

_REMOTE_SCRIPT = """
import json, psutil
result = {
    "cpu_percent": psutil.cpu_percent(interval=0.5),
    "memory_percent": psutil.virtual_memory().percent,
    "disk_percent": psutil.disk_usage("/").percent,
    "load_average": list(psutil.getloadavg()) if hasattr(psutil, "getloadavg") else [0,0,0],
}
print(json.dumps(result))
"""


def _parse_hosts() -> list[dict[str, Any]]:
    """Parse REMOTE_HOSTS config: 'host:port:user,host:port:user'."""
    hosts = []
    if not REMOTE_HOSTS:
        return hosts
    for entry in REMOTE_HOSTS.split(","):
        parts = entry.strip().split(":")
        if len(parts) >= 1:
            host = {"hostname": parts[0]}
            if len(parts) >= 2:
                host["port"] = int(parts[1])
            else:
                host["port"] = 22
            if len(parts) >= 3:
                host["user"] = parts[2]
            else:
                host["user"] = "root"
            hosts.append(host)
    return hosts


def collect_remote_metrics(hostname: str, port: int = 22, user: str = "root") -> dict[str, Any]:
    """Collect basic metrics from a remote host via SSH subprocess.

    Uses ssh with key-based auth. Requires psutil on the remote host.
    """
    import os
    key_path = os.path.expanduser(SSH_KEY_PATH)

    cmd = [
        "ssh",
        "-o", "StrictHostKeyChecking=no",
        "-o", "ConnectTimeout=5",
        "-i", key_path,
        "-p", str(port),
        f"{user}@{hostname}",
        f"python3 -c '{_REMOTE_SCRIPT.strip()}'",
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if result.returncode != 0:
            log.error(f"SSH to {hostname} failed: {result.stderr.strip()}")
            return {
                "hostname": hostname,
                "status": "error",
                "error": result.stderr.strip()[:200],
            }

        metrics = json.loads(result.stdout.strip())
        metrics["hostname"] = hostname
        metrics["status"] = "ok"
        log.debug(f"Remote metrics from {hostname}: cpu={metrics.get('cpu_percent')}%")
        return metrics

    except subprocess.TimeoutExpired:
        log.error(f"SSH to {hostname} timed out")
        return {"hostname": hostname, "status": "timeout", "error": "Connection timed out"}
    except (json.JSONDecodeError, Exception) as exc:
        log.error(f"Remote metrics from {hostname} failed: {exc}")
        return {"hostname": hostname, "status": "error", "error": str(exc)[:200]}


def collect_all_remote() -> list[dict[str, Any]]:
    """Collect metrics from all configured remote hosts."""
    hosts = _parse_hosts()
    if not hosts:
        return []

    results = []
    for host in hosts:
        metrics = collect_remote_metrics(
            hostname=host["hostname"],
            port=host.get("port", 22),
            user=host.get("user", "root"),
        )
        results.append(metrics)

    return results


def get_configured_hosts() -> list[dict[str, Any]]:
    """Return the list of configured remote hosts."""
    return _parse_hosts()
