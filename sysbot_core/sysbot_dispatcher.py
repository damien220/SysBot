"""SysBot custom dispatcher — extends MCP Dispatcher with system-monitoring keyword routing."""

import re
from typing import List, Optional
from core.dispatcher import Dispatcher
from core.models import RequestMessage, ToolCall
from tools.loader import ToolLoader
from logger_pkg import get_logger

log = get_logger("sysbot.dispatcher")

# Keyword → tool mapping: each entry is (keywords, tool_name, argument_builder)
# argument_builder receives the query string and returns a dict of arguments.

_KEYWORD_ROUTES: list[tuple[list[str], str, callable]] = [
    # CPU monitoring
    (
        ["cpu usage", "cpu load", "cpu stats", "processor", "cpu percent"],
        "cpu_monitor",
        lambda q: {"detailed": _has_detail(q), "top_n": _extract_top_n(q)},
    ),
    # Memory monitoring
    (
        ["memory usage", "memory stats", "ram usage", "ram stats", "swap", "memory percent"],
        "memory_monitor",
        lambda q: {"detailed": _has_detail(q), "include_swap": True, "top_n": _extract_top_n(q)},
    ),
    # Disk monitoring
    (
        ["disk usage", "disk space", "disk stats", "disk io", "storage", "partition"],
        "disk_monitor",
        lambda q: {"all_partitions": "all" in q or "partition" in q, "include_io": "io" in q},
    ),
    # Network monitoring
    (
        ["network", "bandwidth", "interface", "connections", "network io", "traffic"],
        "network_monitor",
        lambda q: {"detailed": _has_detail(q), "include_connections": "connection" in q},
    ),
    # Service monitoring
    (
        ["service", "process status", "is .* running", "daemon"],
        "service_monitor",
        lambda q: _build_service_args(q),
    ),
    # Trend analysis
    (
        ["trend", "history", "over time", "last hour", "last day"],
        "trend_analysis",
        lambda q: _build_trend_args(q),
    ),
    # System summary
    (
        ["system health", "system summary", "system status", "health score", "overview"],
        "system_summary",
        lambda q: {"include_alerts": True},
    ),
    # Alert manager
    (
        ["alert", "check alert", "alert history", "alert config", "threshold"],
        "alert_manager",
        lambda q: _build_alert_args(q),
    ),
]


def _has_detail(query: str) -> bool:
    return any(w in query for w in ["detail", "verbose", "full", "all", "per-core", "per core", "breakdown"])


def _extract_top_n(query: str) -> int:
    match = re.search(r"top[- ]?(\d+)", query)
    return int(match.group(1)) if match else 5


def _build_service_args(query: str) -> dict:
    """Try to extract a specific service name from the query."""
    # Pattern: "is <service> running" or "check <service>"
    match = re.search(r"(?:is|check|status of)\s+(\w+)", query)
    if match:
        svc = match.group(1).lower()
        # Skip noise words
        if svc not in ("the", "my", "all", "every", "each", "any"):
            return {"service_name": svc}
    if any(w in query for w in ["all service", "all configured", "check all"]):
        return {"check_all": True}
    return {"check_all": True}


def _build_trend_args(query: str) -> dict:
    component = "cpu" if "cpu" in query else "memory" if "mem" in query else "cpu"
    limit = 60
    if "hour" in query:
        limit = 60
    elif "day" in query:
        limit = 1440
    return {"component": component, "limit": limit}


def _build_alert_args(query: str) -> dict:
    if any(w in query for w in ["history", "past", "recent", "previous"]):
        action = "history"
    elif any(w in query for w in ["config", "threshold", "setting"]):
        action = "configure"
    else:
        action = "check"

    args: dict = {"action": action}
    if "cpu" in query:
        args["component"] = "cpu"
    elif "mem" in query:
        args["component"] = "memory"
    elif "service" in query:
        args["component"] = "service"
    return args


class SysBotDispatcher(Dispatcher):
    """Dispatcher with SysBot-specific keyword routing."""

    def __init__(self, tool_loader: Optional[ToolLoader] = None):
        super().__init__(tool_loader=tool_loader)
        log.info(f"SysBotDispatcher initialised with {len(_KEYWORD_ROUTES)} keyword routes")

    def _analyze_request(self, request: RequestMessage) -> List[ToolCall]:
        """Override: route queries to SysBot tools via keyword matching."""
        # If explicit tools are provided, use parent logic
        if request.tools:
            return super()._analyze_request(request)

        query_lower = request.query.lower()
        tool_calls: list[ToolCall] = []
        matched_tools: set[str] = set()

        for keywords, tool_name, arg_builder in _KEYWORD_ROUTES:
            if tool_name in matched_tools:
                continue
            for kw in keywords:
                # Support simple regex patterns in keywords
                if re.search(kw, query_lower):
                    # Only route to tools that are actually loaded
                    if tool_name in self.tool_loader.list_tools():
                        args = arg_builder(query_lower)
                        tool_calls.append(ToolCall(tool_name=tool_name, arguments=args))
                        matched_tools.add(tool_name)
                    break

        self.logger.info(
            f"SysBot analysis: {len(tool_calls)} tool(s) matched | "
            f"Tools: {[tc.tool_name for tc in tool_calls]} | "
            f"Session: {request.session_id}"
        )

        return tool_calls
