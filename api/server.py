"""FastAPI HTTP wrapper around SysBot MCP tools.

Provides REST endpoints for all monitoring tools, with RBAC and rate limiting.
"""

import os
import asyncio
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import JSONResponse

from logger_pkg import get_logger
from tools.loader import ToolLoader
from sysbot_core.rbac import authenticate, authorize, get_allowed_tools
from sysbot_core.rate_limiter import rate_limiter
from sysbot_core.remote import collect_all_remote, get_configured_hosts
from monitors.metric_store import compute_trend, get_metric_history
from config.defaults import RATE_LIMIT_ENABLED

log = get_logger("sysbot.api")

app = FastAPI(
    title="SysBot API",
    version="3.0.0",
    description="System Monitoring REST API — CPU, memory, disk, network, services, alerts, trends",
)

# Lazy-initialise the tool loader
_loader: ToolLoader | None = None


def _get_loader() -> ToolLoader:
    global _loader
    if _loader is None:
        tools_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"
        )
        _loader = ToolLoader(tools_directory=tools_dir)
        _loader.load_tools()
        log.info(f"API ToolLoader ready: {_loader.list_tools()}")
    return _loader


# ── Middleware ──────────────────────────────────────────────

@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if RATE_LIMIT_ENABLED:
        client = request.client.host if request.client else "unknown"
        if not rate_limiter.allow(client):
            remaining = rate_limiter.remaining(client)
            return JSONResponse(
                status_code=429,
                content={"error": "Rate limit exceeded", "remaining": remaining},
            )
    return await call_next(request)


def _auth(request: Request) -> str:
    """Dependency: extract API key and return the user's role."""
    api_key = request.headers.get("X-API-Key")
    ok, role = authenticate(api_key)
    if not ok:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return role


# ── Health ─────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


# ── Generic tool execution ─────────────────────────────────

@app.post("/api/v1/tools/{tool_name}")
async def execute_tool(
    tool_name: str,
    body: dict[str, Any] | None = None,
    role: str = Depends(_auth),
):
    """Execute any SysBot tool by name with optional arguments."""
    loader = _get_loader()

    if tool_name not in loader.list_tools():
        raise HTTPException(status_code=404, detail=f"Tool '{tool_name}' not found")

    action = (body or {}).get("action") if body else None
    if not authorize(role, tool_name, action):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    success, result = await loader.execute_tool(tool_name, body or {})
    if not success:
        raise HTTPException(status_code=500, detail=str(result))
    return result


# ── Convenience endpoints ──────────────────────────────────

@app.get("/api/v1/cpu")
async def get_cpu(detailed: bool = False, top_n: int = 5, role: str = Depends(_auth)):
    loader = _get_loader()
    if not authorize(role, "cpu_monitor"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    success, result = await loader.execute_tool("cpu_monitor", {"detailed": detailed, "top_n": top_n})
    if not success:
        raise HTTPException(status_code=500, detail=str(result))
    return result


@app.get("/api/v1/memory")
async def get_memory(detailed: bool = False, include_swap: bool = True, role: str = Depends(_auth)):
    loader = _get_loader()
    if not authorize(role, "memory_monitor"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    success, result = await loader.execute_tool(
        "memory_monitor", {"detailed": detailed, "include_swap": include_swap}
    )
    if not success:
        raise HTTPException(status_code=500, detail=str(result))
    return result


@app.get("/api/v1/disk")
async def get_disk(
    path: str = "/", all_partitions: bool = False, include_io: bool = False,
    role: str = Depends(_auth),
):
    loader = _get_loader()
    if not authorize(role, "disk_monitor"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    success, result = await loader.execute_tool(
        "disk_monitor", {"path": path, "all_partitions": all_partitions, "include_io": include_io}
    )
    if not success:
        raise HTTPException(status_code=500, detail=str(result))
    return result


@app.get("/api/v1/network")
async def get_network(detailed: bool = False, include_connections: bool = False, role: str = Depends(_auth)):
    loader = _get_loader()
    if not authorize(role, "network_monitor"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    success, result = await loader.execute_tool(
        "network_monitor", {"detailed": detailed, "include_connections": include_connections}
    )
    if not success:
        raise HTTPException(status_code=500, detail=str(result))
    return result


@app.get("/api/v1/services")
async def get_services(service_name: str | None = None, check_all: bool = True, role: str = Depends(_auth)):
    loader = _get_loader()
    if not authorize(role, "service_monitor"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    args: dict[str, Any] = {"check_all": check_all}
    if service_name:
        args = {"service_name": service_name}
    success, result = await loader.execute_tool("service_monitor", args)
    if not success:
        raise HTTPException(status_code=500, detail=str(result))
    return result


@app.get("/api/v1/summary")
async def get_summary(include_alerts: bool = True, role: str = Depends(_auth)):
    loader = _get_loader()
    if not authorize(role, "system_summary"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    success, result = await loader.execute_tool("system_summary", {"include_alerts": include_alerts})
    if not success:
        raise HTTPException(status_code=500, detail=str(result))
    return result


@app.get("/api/v1/trends/{component}")
async def get_trends(
    component: str, limit: int = 60, include_history: bool = False,
    role: str = Depends(_auth),
):
    loader = _get_loader()
    if not authorize(role, "trend_analysis"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    success, result = await loader.execute_tool(
        "trend_analysis", {"component": component, "limit": limit, "include_history": include_history}
    )
    if not success:
        raise HTTPException(status_code=500, detail=str(result))
    return result


@app.post("/api/v1/alerts/{action}")
async def manage_alerts(
    action: str,
    body: dict[str, Any] | None = None,
    role: str = Depends(_auth),
):
    loader = _get_loader()
    if not authorize(role, "alert_manager", action):
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    args = {"action": action, **(body or {})}
    success, result = await loader.execute_tool("alert_manager", args)
    if not success:
        raise HTTPException(status_code=500, detail=str(result))
    return result


# ── Multi-host ─────────────────────────────────────────────

@app.get("/api/v1/remote/hosts")
async def list_remote_hosts(role: str = Depends(_auth)):
    if not authorize(role, "system_summary"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    return {"hosts": get_configured_hosts()}


@app.get("/api/v1/remote/metrics")
async def get_remote_metrics(role: str = Depends(_auth)):
    if not authorize(role, "system_summary"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    results = collect_all_remote()
    return {"remote_hosts": results}


# ── Tools listing ──────────────────────────────────────────

@app.get("/api/v1/tools")
async def list_tools(role: str = Depends(_auth)):
    allowed = get_allowed_tools(role)
    loader = _get_loader()
    available = [t for t in loader.list_tools() if t in allowed]
    return {"tools": available, "role": role}
