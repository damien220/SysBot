"""Memory Monitor Tool — exposes RAM/swap metrics via MCP protocol."""

from typing import Any, Dict

from tools.base import BaseTool
from cache_manager import get_cache, cached
from error_handler import ErrorHandler, InternalException
from logger_pkg import get_logger
from config.defaults import CACHE_TTL_MEMORY, ALERT_MEMORY_WARNING, ALERT_MEMORY_CRITICAL
from monitors.memory import get_memory_usage, get_swap_usage, get_top_memory_processes

log = get_logger("sysbot.tools.memory_monitor")

_cache = get_cache("memory", max_size=100, default_ttl=CACHE_TTL_MEMORY)


class MemoryMonitorTool(BaseTool):

    def get_name(self) -> str:
        return "memory_monitor"

    def get_description(self) -> str:
        return "Get current memory usage statistics including RAM, swap, and top processes."

    def get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "detailed": {
                    "type": "boolean",
                    "description": "Include per-process memory breakdown",
                },
                "include_swap": {
                    "type": "boolean",
                    "description": "Include swap memory stats",
                },
                "top_n": {
                    "type": "integer",
                    "description": "Number of top memory-consuming processes to return",
                },
            },
            "required": [],
        }

    async def execute(self, **kwargs) -> Any:
        detailed = kwargs.get("detailed", False)
        include_swap = kwargs.get("include_swap", True)
        top_n = kwargs.get("top_n", 5)

        log.info(f"Executing memory_monitor (detailed={detailed}, include_swap={include_swap}, top_n={top_n})")

        try:
            result = _collect_memory_metrics(detailed, include_swap, top_n)
            log.info(f"Memory monitor result: status={result['status']}")
            return result
        except Exception as exc:
            log.error(f"Memory monitor failed: {exc}")
            handler_result = ErrorHandler.handle(
                InternalException(message=f"Failed to collect memory metrics: {exc}", previous=exc)
            )
            return handler_result["body"]


@cached(cache=_cache, ttl=CACHE_TTL_MEMORY, namespace="memory")
def _collect_memory_metrics(detailed: bool, include_swap: bool, top_n: int) -> dict:
    """Collect memory metrics; cached for CACHE_TTL_MEMORY seconds."""
    ram = get_memory_usage()

    result: dict[str, Any] = {
        "ram": ram,
        "status": _evaluate_status(ram["percent"]),
    }

    if include_swap:
        result["swap"] = get_swap_usage()

    if detailed:
        result["top_processes"] = get_top_memory_processes(top_n)
    else:
        result["top_processes"] = get_top_memory_processes(top_n)

    return result


def _evaluate_status(memory_percent: float) -> str:
    if memory_percent >= ALERT_MEMORY_CRITICAL:
        return "critical"
    elif memory_percent >= ALERT_MEMORY_WARNING:
        return "warning"
    return "normal"
