"""CPU Monitor Tool — exposes CPU metrics via MCP protocol."""

from typing import Any, Dict

from tools.base import BaseTool
from cache_manager import get_cache, cached
from error_handler import ErrorHandler, InternalException
from logger_pkg import get_logger
from config.defaults import CACHE_TTL_CPU, ALERT_CPU_WARNING, ALERT_CPU_CRITICAL
from monitors.cpu import (
    get_cpu_usage,
    get_per_core_stats,
    get_load_averages,
    get_top_cpu_processes,
)

log = get_logger("sysbot.tools.cpu_monitor")

_cache = get_cache("memory", max_size=100, default_ttl=CACHE_TTL_CPU)


class CpuMonitorTool(BaseTool):

    def get_name(self) -> str:
        return "cpu_monitor"

    def get_description(self) -> str:
        return "Get current CPU usage statistics including overall usage, per-core stats, load averages, and top processes."

    def get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "detailed": {
                    "type": "boolean",
                    "description": "Include per-core and load average stats",
                },
                "top_n": {
                    "type": "integer",
                    "description": "Number of top CPU-consuming processes to return",
                },
            },
            "required": [],
        }

    async def execute(self, **kwargs) -> Any:
        detailed = kwargs.get("detailed", False)
        top_n = kwargs.get("top_n", 5)

        log.info(f"Executing cpu_monitor (detailed={detailed}, top_n={top_n})")

        try:
            result = _collect_cpu_metrics(detailed, top_n)
            log.info(f"CPU monitor result: status={result['status']}")
            return result
        except Exception as exc:
            log.error(f"CPU monitor failed: {exc}")
            handler_result = ErrorHandler.handle(
                InternalException(
                    message=f"Failed to collect CPU metrics: {exc}",
                    previous=exc,
                )
            )
            return handler_result["body"]


@cached(cache=_cache, ttl=CACHE_TTL_CPU, namespace="cpu")
def _collect_cpu_metrics(detailed: bool, top_n: int) -> dict:
    """Collect CPU metrics; result is cached for CACHE_TTL_CPU seconds."""
    cpu_percent = get_cpu_usage(interval=0.5)
    cpu_count = psutil_cpu_count()
    top_processes = get_top_cpu_processes(top_n)

    result: dict[str, Any] = {
        "cpu_percent": cpu_percent,
        "cpu_count": cpu_count,
        "top_processes": top_processes,
        "status": _evaluate_status(cpu_percent),
    }

    if detailed:
        result["per_core"] = get_per_core_stats(interval=0.5)
        result["load_average"] = get_load_averages()

    return result


def psutil_cpu_count() -> int:
    import psutil
    return psutil.cpu_count(logical=True) or 1


def _evaluate_status(cpu_percent: float) -> str:
    """Evaluate CPU health status against thresholds."""
    if cpu_percent >= ALERT_CPU_CRITICAL:
        return "critical"
    elif cpu_percent >= ALERT_CPU_WARNING:
        return "warning"
    return "normal"
