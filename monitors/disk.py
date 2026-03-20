"""Disk metrics collector using psutil."""

import psutil
from logger_pkg import get_logger

log = get_logger("sysbot.monitors.disk")


def get_disk_usage(path: str = "/") -> dict:
    """Return disk usage for a given mount point."""
    usage = psutil.disk_usage(path)
    result = {
        "path": path,
        "total_gb": round(usage.total / (1024 ** 3), 2),
        "used_gb": round(usage.used / (1024 ** 3), 2),
        "free_gb": round(usage.free / (1024 ** 3), 2),
        "percent": usage.percent,
    }
    log.debug(f"Disk usage ({path}): {result['percent']}%")
    return result


def get_all_partitions() -> list[dict]:
    """Return disk usage for all mounted partitions."""
    partitions = []
    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
            partitions.append({
                "device": part.device,
                "mountpoint": part.mountpoint,
                "fstype": part.fstype,
                "total_gb": round(usage.total / (1024 ** 3), 2),
                "used_gb": round(usage.used / (1024 ** 3), 2),
                "free_gb": round(usage.free / (1024 ** 3), 2),
                "percent": usage.percent,
            })
        except (PermissionError, OSError):
            continue
    log.debug(f"Found {len(partitions)} partitions")
    return partitions


def get_disk_io() -> dict | None:
    """Return disk I/O counters (read/write bytes and counts)."""
    try:
        io = psutil.disk_io_counters()
        if io is None:
            return None
        result = {
            "read_bytes": io.read_bytes,
            "write_bytes": io.write_bytes,
            "read_count": io.read_count,
            "write_count": io.write_count,
            "read_mb": round(io.read_bytes / (1024 ** 2), 1),
            "write_mb": round(io.write_bytes / (1024 ** 2), 1),
        }
        log.debug(f"Disk I/O: read={result['read_mb']}MB, write={result['write_mb']}MB")
        return result
    except (AttributeError, OSError):
        return None
