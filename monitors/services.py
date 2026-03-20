"""Service status checker using psutil and subprocess."""

import time
import psutil
from logger_pkg import get_logger
from config.defaults import MONITORED_SERVICES

log = get_logger("sysbot.monitors.services")


def check_service_status(service_name: str) -> dict:
    """Check whether a named service/process is running.

    Searches running processes by name. Returns status, PID, uptime, and
    resource usage for the first match.
    """
    service_name_lower = service_name.lower()
    now = time.time()

    for proc in psutil.process_iter(["pid", "name", "create_time", "cpu_percent", "memory_info"]):
        try:
            info = proc.info
            pname = (info["name"] or "").lower()
            if service_name_lower in pname:
                mem_info = info.get("memory_info")
                result = {
                    "name": service_name,
                    "status": "running",
                    "pid": info["pid"],
                    "uptime_seconds": int(now - (info.get("create_time") or now)),
                    "memory_mb": round(mem_info.rss / (1024 ** 2), 1) if mem_info else 0.0,
                    "cpu_percent": info.get("cpu_percent", 0.0) or 0.0,
                }
                log.debug(f"Service '{service_name}' is running (pid={result['pid']})")
                return result
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    log.debug(f"Service '{service_name}' not found")
    return {
        "name": service_name,
        "status": "not_found",
        "pid": None,
        "uptime_seconds": 0,
        "memory_mb": 0.0,
        "cpu_percent": 0.0,
    }


def check_all_services(services: list[str] | None = None) -> dict:
    """Check status of all configured (or provided) services.

    Returns per-service status and a summary count.
    """
    services = services or MONITORED_SERVICES
    results = []
    summary = {"running": 0, "stopped": 0, "not_found": 0}

    for svc in services:
        status = check_service_status(svc)
        results.append(status)
        summary[status["status"]] = summary.get(status["status"], 0) + 1

    log.info(f"Service check: {summary}")
    return {"services": results, "summary": summary}
