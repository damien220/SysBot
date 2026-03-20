"""CPU metrics collector using psutil."""

import psutil
from logger_pkg import get_logger

log = get_logger("sysbot.monitors.cpu")


def get_cpu_usage(interval: float = 0.5) -> float:
    """Return overall CPU usage percentage."""
    usage = psutil.cpu_percent(interval=interval)
    log.debug(f"CPU usage: {usage}%")
    return usage


def get_per_core_stats(interval: float = 0.5) -> list[float]:
    """Return CPU usage percentage per core."""
    per_core = psutil.cpu_percent(interval=interval, percpu=True)
    log.debug(f"Per-core CPU: {per_core}")
    return per_core


def get_load_averages() -> list[float]:
    """Return system load averages (1, 5, 15 min)."""
    try:
        load = list(psutil.getloadavg())
    except (AttributeError, OSError):
        load = [0.0, 0.0, 0.0]
    log.debug(f"Load averages: {load}")
    return load


def get_top_cpu_processes(top_n: int = 5) -> list[dict]:
    """Return top-N processes by CPU consumption."""
    procs = []
    for proc in psutil.process_iter(["pid", "name", "cpu_percent"]):
        try:
            info = proc.info
            procs.append({
                "pid": info["pid"],
                "name": info["name"] or "unknown",
                "cpu_percent": info["cpu_percent"] or 0.0,
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    procs.sort(key=lambda p: p["cpu_percent"], reverse=True)
    top = procs[:top_n]
    log.debug(f"Top {top_n} CPU processes: {[p['name'] for p in top]}")
    return top
