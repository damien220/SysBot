"""Alert Manager Tool — check, query history, and configure alert thresholds."""

from datetime import datetime, timezone
from typing import Any, Dict

from tools.base import BaseTool
from error_handler import ErrorHandler, InternalException, ValidationException
from logger_pkg import get_logger
from monitors.cpu import get_cpu_usage
from monitors.memory import get_memory_usage
from monitors.services import check_all_services
from alerting.rules import evaluate_all
from alerting.detector import anomaly_detector
from alerting.history import record_alert, get_history
from config import defaults

log = get_logger("sysbot.tools.alert_manager")


class AlertManagerTool(BaseTool):

    def get_name(self) -> str:
        return "alert_manager"

    def get_description(self) -> str:
        return "Manage system monitoring alerts — check active alerts, view history, or inspect configuration."

    def get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": 'Action to perform: "check", "history", or "configure"',
                },
                "component": {
                    "type": "string",
                    "description": "Filter by component (cpu, memory, service)",
                },
                "severity": {
                    "type": "string",
                    "description": "Filter by severity (warning, critical)",
                },
                "limit": {
                    "type": "integer",
                    "description": "Max number of history entries to return",
                },
            },
            "required": ["action"],
        }

    async def execute(self, **kwargs) -> Any:
        action = kwargs.get("action", "check")
        component = kwargs.get("component")
        severity = kwargs.get("severity")
        limit = kwargs.get("limit", 20)

        log.info(f"Executing alert_manager (action={action}, component={component})")

        try:
            if action == "check":
                return self._action_check(component, severity)
            elif action == "history":
                return self._action_history(component, severity, limit)
            elif action == "configure":
                return self._action_configure()
            else:
                raise ValidationException(
                    message=f"Unknown action '{action}'. Valid actions: check, history, configure",
                    details={"action": action},
                )
        except ValidationException:
            raise
        except Exception as exc:
            log.error(f"Alert manager failed: {exc}")
            handler_result = ErrorHandler.handle(
                InternalException(message=f"Alert manager error: {exc}", previous=exc)
            )
            return handler_result["body"]

    def _action_check(self, component: str | None, severity: str | None) -> dict:
        """Evaluate current metrics against thresholds and return active alerts."""
        cpu_percent = get_cpu_usage(interval=0.5)
        mem = get_memory_usage()
        svc_result = check_all_services()

        # Run threshold rules
        alerts = evaluate_all(cpu_percent, mem["percent"], svc_result.get("services", []))

        # Run anomaly detection
        cpu_anomaly = anomaly_detector.record("cpu_percent", cpu_percent)
        mem_anomaly = anomaly_detector.record("memory_percent", mem["percent"])
        for anomaly in [cpu_anomaly, mem_anomaly]:
            if anomaly:
                alerts.append({
                    "severity": "warning",
                    "component": anomaly["metric"].replace("_percent", ""),
                    "message": f"Anomaly detected: {anomaly['metric']} = {anomaly['value']} "
                               f"(mean={anomaly['mean']}, {anomaly['deviation']}x std dev)",
                    "value": anomaly["value"],
                    "threshold": f"{anomaly['mean']} +/- {anomaly['threshold_multiplier']}*{anomaly['stdev']}",
                    "since": datetime.now(timezone.utc).isoformat(),
                })

        # Apply filters
        if component:
            alerts = [a for a in alerts if a.get("component") == component]
        if severity:
            alerts = [a for a in alerts if a.get("severity") == severity]

        # Record alerts to history
        for alert in alerts:
            record_alert(alert)

        return {
            "active_alerts": alerts,
            "total_active": len(alerts),
            "last_check": datetime.now(timezone.utc).isoformat(),
        }

    def _action_history(
        self, component: str | None, severity: str | None, limit: int
    ) -> dict:
        """Return recent alert history."""
        entries = get_history(component=component, severity=severity, limit=limit)
        return {
            "history": entries,
            "total": len(entries),
            "filters": {"component": component, "severity": severity, "limit": limit},
        }

    def _action_configure(self) -> dict:
        """Return current alert configuration."""
        return {
            "thresholds": {
                "cpu_warning": defaults.ALERT_CPU_WARNING,
                "cpu_critical": defaults.ALERT_CPU_CRITICAL,
                "memory_warning": defaults.ALERT_MEMORY_WARNING,
                "memory_critical": defaults.ALERT_MEMORY_CRITICAL,
                "cpu_duration": defaults.ALERT_CPU_DURATION,
                "memory_duration": defaults.ALERT_MEMORY_DURATION,
            },
            "monitored_services": defaults.MONITORED_SERVICES,
            "anomaly_detection": {
                "window_size": defaults.ANOMALY_WINDOW_SIZE,
                "std_multiplier": defaults.ANOMALY_STD_MULTIPLIER,
            },
            "cache": {
                "backend": defaults.CACHE_BACKEND,
                "ttl_cpu": defaults.CACHE_TTL_CPU,
                "ttl_memory": defaults.CACHE_TTL_MEMORY,
                "ttl_services": defaults.CACHE_TTL_SERVICES,
            },
        }
