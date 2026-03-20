"""Memory metrics collector using psutil."""

import psutil
from logger_pkg import get_logger

log = get_logger("sysbot.monitors.memory")


def get_memory_usage() -> dict:
    """Return RAM usage statistics."""
    vm = psutil.virtual_memory()
    result = {
        "total_gb": round(vm.total / (1024 ** 3), 2),
        "used_gb": round(vm.used / (1024 ** 3), 2),
        "available_gb": round(vm.available / (1024 ** 3), 2),
        "percent": vm.percent,
    }
    log.debug(f"Memory usage: {result['percent']}%")
    return result


def get_swap_usage() -> dict:
    """Return swap memory statistics."""
    swap = psutil.swap_memory()
    result = {
        "total_gb": round(swap.total / (1024 ** 3), 2),
        "used_gb": round(swap.used / (1024 ** 3), 2),
        "percent": swap.percent,
    }
    log.debug(f"Swap usage: {result['percent']}%")
    return result


def get_top_memory_processes(top_n: int = 5) -> list[dict]:
    """Return top-N processes by memory consumption."""
    procs = []
    for proc in psutil.process_iter(["pid", "name", "memory_info", "memory_percent"]):
        try:
            info = proc.info
            mem_info = info.get("memory_info")
            procs.append({
                "pid": info["pid"],
                "name": info["name"] or "unknown",
                "memory_mb": round(mem_info.rss / (1024 ** 2), 1) if mem_info else 0.0,
                "percent": round(info.get("memory_percent", 0.0) or 0.0, 2),
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    procs.sort(key=lambda p: p["memory_mb"], reverse=True)
    top = procs[:top_n]
    log.debug(f"Top {top_n} memory processes: {[p['name'] for p in top]}")
    return top
