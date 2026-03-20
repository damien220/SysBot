"""Alert rules — threshold evaluation for CPU, memory, and service metrics."""

from datetime import datetime, timezone
from typing import Any
from logger_pkg import get_logger
from config.defaults import (
    ALERT_CPU_WARNING,
    ALERT_CPU_CRITICAL,
    ALERT_MEMORY_WARNING,
    ALERT_MEMORY_CRITICAL,
)

log = get_logger("sysbot.alerting.rules")


def evaluate_cpu(cpu_percent: float) -> list[dict[str, Any]]:
    """Evaluate CPU usage against configured thresholds."""
    alerts: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc).isoformat()

    if cpu_percent >= ALERT_CPU_CRITICAL:
        alerts.append({
            "severity": "critical",
            "component": "cpu",
            "message": f"CPU usage at {cpu_percent}% (threshold: {ALERT_CPU_CRITICAL}%)",
            "value": cpu_percent,
            "threshold": ALERT_CPU_CRITICAL,
            "since": now,
        })
    elif cpu_percent >= ALERT_CPU_WARNING:
        alerts.append({
            "severity": "warning",
            "component": "cpu",
            "message": f"CPU usage at {cpu_percent}% (threshold: {ALERT_CPU_WARNING}%)",
            "value": cpu_percent,
            "threshold": ALERT_CPU_WARNING,
            "since": now,
        })

    return alerts


def evaluate_memory(memory_percent: float) -> list[dict[str, Any]]:
    """Evaluate memory usage against configured thresholds."""
    alerts: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc).isoformat()

    if memory_percent >= ALERT_MEMORY_CRITICAL:
        alerts.append({
            "severity": "critical",
            "component": "memory",
            "message": f"Memory usage at {memory_percent}% (threshold: {ALERT_MEMORY_CRITICAL}%)",
            "value": memory_percent,
            "threshold": ALERT_MEMORY_CRITICAL,
            "since": now,
        })
    elif memory_percent >= ALERT_MEMORY_WARNING:
        alerts.append({
            "severity": "warning",
            "component": "memory",
            "message": f"Memory usage at {memory_percent}% (threshold: {ALERT_MEMORY_WARNING}%)",
            "value": memory_percent,
            "threshold": ALERT_MEMORY_WARNING,
            "since": now,
        })

    return alerts


def evaluate_services(service_results: list[dict]) -> list[dict[str, Any]]:
    """Evaluate service statuses — any non-running service triggers a critical alert."""
    alerts: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc).isoformat()

    for svc in service_results:
        if svc["status"] != "running":
            alerts.append({
                "severity": "critical",
                "component": "service",
                "message": f"Service '{svc['name']}' is {svc['status']}",
                "value": svc["status"],
                "threshold": "running",
                "since": now,
            })

    return alerts


def evaluate_all(cpu_percent: float, memory_percent: float, services: list[dict]) -> list[dict]:
    """Run all alert rules and return combined alerts."""
    alerts = evaluate_cpu(cpu_percent) + evaluate_memory(memory_percent) + evaluate_services(services)
    if alerts:
        log.warning(f"Active alerts: {len(alerts)}")
    return alerts
