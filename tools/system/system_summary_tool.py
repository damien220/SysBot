"""System Summary Tool — unified health overview via MCP protocol."""

from datetime import datetime, timezone
from typing import Any, Dict

from tools.base import BaseTool
from error_handler import ErrorHandler, InternalException
from logger_pkg import get_logger
from config.defaults import (
    ALERT_CPU_WARNING,
    ALERT_CPU_CRITICAL,
    ALERT_MEMORY_WARNING,
    ALERT_MEMORY_CRITICAL,
)
from monitors.cpu import get_cpu_usage
from monitors.memory import get_memory_usage
from monitors.services import check_all_services
from alerting.rules import evaluate_all

log = get_logger("sysbot.tools.system_summary")


class SystemSummaryTool(BaseTool):

    def get_name(self) -> str:
        return "system_summary"

    def get_description(self) -> str:
        return "Get unified system health overview including CPU, memory, services, and active alerts."

    def get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "include_alerts": {
                    "type": "boolean",
                    "description": "Include active alerts in summary",
                },
            },
            "required": [],
        }

    async def execute(self, **kwargs) -> Any:
        include_alerts = kwargs.get("include_alerts", True)

        log.info(f"Executing system_summary (include_alerts={include_alerts})")

        try:
            cpu_percent = get_cpu_usage(interval=0.5)
            mem = get_memory_usage()
            svc_result = check_all_services()

            cpu_status = _status_from_value(cpu_percent, ALERT_CPU_WARNING, ALERT_CPU_CRITICAL)
            mem_status = _status_from_value(mem["percent"], ALERT_MEMORY_WARNING, ALERT_MEMORY_CRITICAL)
            svc_summary = svc_result["summary"]
            svc_status = "critical" if svc_summary.get("not_found", 0) + svc_summary.get("stopped", 0) > 0 else "normal"

            health_score = _compute_health_score(cpu_percent, mem["percent"], svc_summary)
            health_status = _score_to_status(health_score)

            result: dict[str, Any] = {
                "health_score": health_score,
                "health_status": health_status,
                "cpu": {"percent": cpu_percent, "status": cpu_status},
                "memory": {"percent": mem["percent"], "status": mem_status},
                "services": {**svc_summary, "status": svc_status},
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

            if include_alerts:
                alerts = evaluate_all(
                    cpu_percent,
                    mem["percent"],
                    svc_result.get("services", []),
                )
                result["active_alerts"] = alerts

            log.info(f"System summary: score={health_score}, status={health_status}")
            return result
        except Exception as exc:
            log.error(f"System summary failed: {exc}")
            handler_result = ErrorHandler.handle(
                InternalException(message=f"Failed to generate system summary: {exc}", previous=exc)
            )
            return handler_result["body"]


def _status_from_value(value: float, warning: float, critical: float) -> str:
    if value >= critical:
        return "critical"
    elif value >= warning:
        return "warning"
    return "normal"


def _compute_health_score(cpu: float, memory: float, svc_summary: dict) -> int:
    """Compute a 0-100 health score.

    Starts at 100, penalised by high CPU/memory usage and down services.
    """
    score = 100.0

    # CPU penalty: lose up to 30 points
    if cpu >= ALERT_CPU_CRITICAL:
        score -= 30
    elif cpu >= ALERT_CPU_WARNING:
        score -= 15
    elif cpu >= 50:
        score -= 5

    # Memory penalty: lose up to 30 points
    if memory >= ALERT_MEMORY_CRITICAL:
        score -= 30
    elif memory >= ALERT_MEMORY_WARNING:
        score -= 15
    elif memory >= 50:
        score -= 5

    # Service penalty: lose up to 40 points
    down = svc_summary.get("stopped", 0) + svc_summary.get("not_found", 0)
    total = sum(svc_summary.values())
    if total > 0 and down > 0:
        score -= min(40, down * 20)

    return max(0, int(score))


def _score_to_status(score: int) -> str:
    if score >= 80:
        return "good"
    elif score >= 50:
        return "degraded"
    return "critical"
