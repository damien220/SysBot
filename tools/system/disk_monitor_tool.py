"""Disk Monitor Tool — disk usage and I/O rates via MCP protocol."""

from typing import Any, Dict

from tools.base import BaseTool
from cache_manager import get_cache, cached
from error_handler import ErrorHandler, InternalException
from logger_pkg import get_logger
from config.defaults import CACHE_TTL_DISK
from monitors.disk import get_disk_usage, get_all_partitions, get_disk_io

log = get_logger("sysbot.tools.disk_monitor")

_cache = get_cache("memory", max_size=100, default_ttl=CACHE_TTL_DISK)


class DiskMonitorTool(BaseTool):

    def get_name(self) -> str:
        return "disk_monitor"

    def get_description(self) -> str:
        return "Get disk usage statistics including partition details and I/O rates."

    def get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Mount point to check (default: /)",
                },
                "all_partitions": {
                    "type": "boolean",
                    "description": "Include all mounted partitions",
                },
                "include_io": {
                    "type": "boolean",
                    "description": "Include disk I/O counters",
                },
            },
            "required": [],
        }

    async def execute(self, **kwargs) -> Any:
        path = kwargs.get("path", "/")
        all_parts = kwargs.get("all_partitions", False)
        include_io = kwargs.get("include_io", False)

        log.info(f"Executing disk_monitor (path={path}, all_partitions={all_parts}, include_io={include_io})")

        try:
            result = _collect_disk_metrics(path, all_parts, include_io)
            log.info(f"Disk monitor result: {result.get('usage', {}).get('percent', 'N/A')}% used")
            return result
        except Exception as exc:
            log.error(f"Disk monitor failed: {exc}")
            handler_result = ErrorHandler.handle(
                InternalException(message=f"Failed to collect disk metrics: {exc}", previous=exc)
            )
            return handler_result["body"]


@cached(cache=_cache, ttl=CACHE_TTL_DISK, namespace="disk")
def _collect_disk_metrics(path: str, all_parts: bool, include_io: bool) -> dict:
    result: dict[str, Any] = {
        "usage": get_disk_usage(path),
    }

    if all_parts:
        result["partitions"] = get_all_partitions()

    if include_io:
        io = get_disk_io()
        if io:
            result["io"] = io

    return result
