"""Trend Analysis Tool — CPU/memory trends from persistent metric history."""

from typing import Any, Dict

from tools.base import BaseTool
from error_handler import ErrorHandler, InternalException
from logger_pkg import get_logger
from monitors.metric_store import compute_trend, get_metric_history

log = get_logger("sysbot.tools.trend_analysis")


class TrendAnalysisTool(BaseTool):

    def get_name(self) -> str:
        return "trend_analysis"

    def get_description(self) -> str:
        return "Analyze CPU/memory trends over time with min/max/avg statistics from historical data."

    def get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "component": {
                    "type": "string",
                    "description": 'Component to analyze: "cpu" or "memory"',
                },
                "metric_name": {
                    "type": "string",
                    "description": 'Metric name (e.g. "cpu_percent", "memory_percent")',
                },
                "limit": {
                    "type": "integer",
                    "description": "Number of recent data points to include (default: 60)",
                },
                "include_history": {
                    "type": "boolean",
                    "description": "Include raw data points in response",
                },
            },
            "required": ["component"],
        }

    async def execute(self, **kwargs) -> Any:
        component = kwargs.get("component", "cpu")
        metric_name = kwargs.get("metric_name") or f"{component}_percent"
        limit = kwargs.get("limit", 60)
        include_history = kwargs.get("include_history", False)

        log.info(f"Executing trend_analysis (component={component}, metric={metric_name}, limit={limit})")

        try:
            trend = compute_trend(component, metric_name, limit=limit)

            result: dict[str, Any] = {"trend": trend}

            if include_history:
                history = get_metric_history(component, metric_name, limit=limit)
                result["history"] = [
                    {"timestamp": r.get("timestamp"), "value": r.get("value")}
                    for r in history
                ]

            log.info(f"Trend: {trend['trend']} (samples={trend['samples']}, avg={trend.get('avg')})")
            return result
        except Exception as exc:
            log.error(f"Trend analysis failed: {exc}")
            handler_result = ErrorHandler.handle(
                InternalException(message=f"Failed to compute trends: {exc}", previous=exc)
            )
            return handler_result["body"]
