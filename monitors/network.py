"""Network metrics collector using psutil."""

import psutil
from logger_pkg import get_logger

log = get_logger("sysbot.monitors.network")


def get_network_io() -> dict:
    """Return aggregate network I/O counters."""
    io = psutil.net_io_counters()
    result = {
        "bytes_sent": io.bytes_sent,
        "bytes_recv": io.bytes_recv,
        "packets_sent": io.packets_sent,
        "packets_recv": io.packets_recv,
        "sent_mb": round(io.bytes_sent / (1024 ** 2), 1),
        "recv_mb": round(io.bytes_recv / (1024 ** 2), 1),
        "errin": io.errin,
        "errout": io.errout,
        "dropin": io.dropin,
        "dropout": io.dropout,
    }
    log.debug(f"Network I/O: sent={result['sent_mb']}MB, recv={result['recv_mb']}MB")
    return result


def get_per_interface_io() -> list[dict]:
    """Return network I/O counters per interface."""
    interfaces = []
    per_nic = psutil.net_io_counters(pernic=True)
    for name, io in per_nic.items():
        interfaces.append({
            "interface": name,
            "bytes_sent": io.bytes_sent,
            "bytes_recv": io.bytes_recv,
            "sent_mb": round(io.bytes_sent / (1024 ** 2), 1),
            "recv_mb": round(io.bytes_recv / (1024 ** 2), 1),
            "errin": io.errin,
            "errout": io.errout,
        })
    log.debug(f"Found {len(interfaces)} network interfaces")
    return interfaces


def get_connections_count() -> dict:
    """Return count of network connections by status."""
    try:
        conns = psutil.net_connections(kind="inet")
    except (psutil.AccessDenied, OSError):
        conns = []

    counts: dict[str, int] = {}
    for conn in conns:
        status = conn.status if conn.status else "NONE"
        counts[status] = counts.get(status, 0) + 1

    total = sum(counts.values())
    log.debug(f"Network connections: {total} total")
    return {"total": total, "by_status": counts}


def get_interface_addresses() -> list[dict]:
    """Return IP addresses per interface."""
    addrs = psutil.net_if_addrs()
    result = []
    for iface, addr_list in addrs.items():
        for addr in addr_list:
            if addr.family.name in ("AF_INET", "AF_INET6"):
                result.append({
                    "interface": iface,
                    "family": addr.family.name,
                    "address": addr.address,
                    "netmask": addr.netmask,
                })
    return result
