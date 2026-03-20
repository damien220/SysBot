"""Service Monitor Tool — checks service/process status via MCP protocol."""

from typing import Any, Dict

from tools.base import BaseTool
from cache_manager import get_cache, cached
from error_handler import ErrorHandler, InternalException
from logger_pkg import get_logger
from config.defaults import CACHE_TTL_SERVICES
from monitors.services import check_service_status, check_all_services

log = get_logger("sysbot.tools.service_monitor")

_cache = get_cache("memory", max_size=100, default_ttl=CACHE_TTL_SERVICES)


class ServiceMonitorTool(BaseTool):

    def get_name(self) -> str:
        return "service_monitor"

    def get_description(self) -> str:
        return "Check status of system services/processes including uptime, PID, and resource usage."

    def get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "service_name": {
                    "type": "string",
                    "description": "Specific service to check",
                },
                "check_all": {
                    "type": "boolean",
                    "description": "Check all configured monitored services",
                },
            },
            "required": [],
        }

    async def execute(self, **kwargs) -> Any:
        service_name = kwargs.get("service_name")
        check_all_flag = kwargs.get("check_all", False)

        log.info(f"Executing service_monitor (service_name={service_name}, check_all={check_all_flag})")

        try:
            if service_name:
                result = _check_single_service(service_name)
            elif check_all_flag:
                result = _check_all_configured()
            else:
                result = _check_all_configured()
            log.info(f"Service monitor result: {result.get('summary', {})}")
            return result
        except Exception as exc:
            log.error(f"Service monitor failed: {exc}")
            handler_result = ErrorHandler.handle(
                InternalException(message=f"Failed to check services: {exc}", previous=exc)
            )
            return handler_result["body"]


@cached(cache=_cache, ttl=CACHE_TTL_SERVICES, namespace="svc_single")
def _check_single_service(service_name: str) -> dict:
    svc = check_service_status(service_name)
    return {
        "services": [svc],
        "summary": {
            "running": 1 if svc["status"] == "running" else 0,
            "stopped": 1 if svc["status"] == "stopped" else 0,
            "not_found": 1 if svc["status"] == "not_found" else 0,
        },
    }


@cached(cache=_cache, ttl=CACHE_TTL_SERVICES, namespace="svc_all")
def _check_all_configured() -> dict:
    return check_all_services()
