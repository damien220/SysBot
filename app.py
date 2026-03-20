"""SysBot — System Monitoring MCP Application.

CLI entry point supporting three modes:
  - stdio  : MCP stdio protocol (default)
  - api    : FastAPI HTTP server
  - dashboard : launch info only (run via streamlit directly)
"""

import sys
import os
import asyncio

from logger_pkg import setup_logging, get_logger, bind_context
from logger_pkg.config import build_config
from config.defaults import LOG_LEVEL, LOG_FORMAT, POLLING_ENABLED, API_HOST, API_PORT

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------
_log_cfg = build_config(
    format=LOG_FORMAT,
    level=LOG_LEVEL,
    file_enabled=True,
    file_path="logs/sysbot.log",
    async_queue_enabled=False,
)
_listener = setup_logging(config=_log_cfg, logger_name="sysbot")
log = get_logger("sysbot.app")

# ---------------------------------------------------------------------------
# MCP core imports
# ---------------------------------------------------------------------------
from core.server import MCPServer  # noqa: E402
from sysbot_core.sysbot_dispatcher import SysBotDispatcher  # noqa: E402
from tools.loader import ToolLoader  # noqa: E402
from monitors import poller  # noqa: E402
from monitors.metric_store import close as close_metric_store  # noqa: E402

APP_NAME = "SysBot"
APP_VERSION = "3.0.0"
APP_DESCRIPTION = "System Monitoring MCP Application"


def _make_loader() -> ToolLoader:
    tools_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools")
    loader = ToolLoader(tools_directory=tools_dir)
    loader.load_tools()
    log.info(f"Loaded {len(loader.list_tools())} tools: {loader.list_tools()}")
    return loader


def _run_stdio() -> None:
    """Run in MCP stdio mode."""
    loader = _make_loader()

    if POLLING_ENABLED:
        poller.start()

    try:
        server = MCPServer()
        server.dispatcher = SysBotDispatcher(tool_loader=loader)
        log.info("MCP server initialised with SysBotDispatcher — entering stdio loop")
        asyncio.run(server.run())
    except KeyboardInterrupt:
        log.info("Shutdown requested via keyboard interrupt")
    except Exception as exc:
        log.critical(f"Fatal error: {exc}", exc_info=True)
        sys.exit(1)
    finally:
        if POLLING_ENABLED:
            poller.stop()
        close_metric_store()


def _run_api() -> None:
    """Run the FastAPI HTTP server."""
    import uvicorn

    if POLLING_ENABLED:
        poller.start()

    try:
        log.info(f"Starting HTTP API on {API_HOST}:{API_PORT}")
        uvicorn.run(
            "api.server:app",
            host=API_HOST,
            port=API_PORT,
            log_level="info",
        )
    except KeyboardInterrupt:
        log.info("API shutdown requested")
    finally:
        if POLLING_ENABLED:
            poller.stop()
        close_metric_store()


def main() -> None:
    """Parse CLI args and run the appropriate mode."""
    if "--version" in sys.argv:
        print(f"{APP_NAME} v{APP_VERSION}")
        return

    if "--help" in sys.argv:
        print(f"{APP_NAME} v{APP_VERSION} — {APP_DESCRIPTION}")
        print("\nUsage: sysbot [--mode stdio|api] [--version] [--help]")
        print("\nModes:")
        print("  stdio      MCP stdio protocol (default)")
        print("  api        FastAPI HTTP server on SYSBOT_API_HOST:SYSBOT_API_PORT")
        print("\nDashboard:")
        print("  streamlit run dashboard/app.py")
        print("\nDocker:")
        print("  docker-compose up")
        return

    # Determine mode
    mode = "stdio"
    if "--mode" in sys.argv:
        idx = sys.argv.index("--mode")
        if idx + 1 < len(sys.argv):
            mode = sys.argv[idx + 1]

    log.info(f"Starting {APP_NAME} v{APP_VERSION} (mode={mode})")
    bind_context(service=APP_NAME, version=APP_VERSION)

    if mode == "api":
        _run_api()
    else:
        _run_stdio()

    if _listener:
        _listener.stop()
    log.info("SysBot stopped")


if __name__ == "__main__":
    main()
