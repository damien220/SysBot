"""Network Monitor Tool — interface stats and connections via MCP protocol."""

from typing import Any, Dict

from tools.base import BaseTool
from cache_manager import get_cache, cached
from error_handler import ErrorHandler, InternalException
from logger_pkg import get_logger
from config.defaults import CACHE_TTL_NETWORK
from monitors.network import (
    get_network_io,
    get_per_interface_io,
    get_connections_count,
    get_interface_addresses,
)

log = get_logger("sysbot.tools.network_monitor")

_cache = get_cache("memory", max_size=100, default_ttl=CACHE_TTL_NETWORK)


class NetworkMonitorTool(BaseTool):

    def get_name(self) -> str:
        return "network_monitor"

    def get_description(self) -> str:
        return "Get network statistics including I/O counters, per-interface stats, and connection counts."

    def get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "detailed": {
                    "type": "boolean",
                    "description": "Include per-interface breakdown and IP addresses",
                },
                "include_connections": {
                    "type": "boolean",
                    "description": "Include connection count by status",
                },
            },
            "required": [],
        }

    async def execute(self, **kwargs) -> Any:
        detailed = kwargs.get("detailed", False)
        include_connections = kwargs.get("include_connections", False)

        log.info(f"Executing network_monitor (detailed={detailed}, include_connections={include_connections})")

        try:
            result = _collect_network_metrics(detailed, include_connections)
            log.info(f"Network monitor: sent={result['io']['sent_mb']}MB, recv={result['io']['recv_mb']}MB")
            return result
        except Exception as exc:
            log.error(f"Network monitor failed: {exc}")
            handler_result = ErrorHandler.handle(
                InternalException(message=f"Failed to collect network metrics: {exc}", previous=exc)
            )
            return handler_result["body"]


@cached(cache=_cache, ttl=CACHE_TTL_NETWORK, namespace="network")
def _collect_network_metrics(detailed: bool, include_connections: bool) -> dict:
    result: dict[str, Any] = {
        "io": get_network_io(),
    }

    if detailed:
        result["interfaces"] = get_per_interface_io()
        result["addresses"] = get_interface_addresses()

    if include_connections:
        result["connections"] = get_connections_count()

    return result
