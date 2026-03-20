# SysBot - System Monitoring MCP Application

A production-ready system monitoring application built on the [MCP (Model Context Protocol)](https://github.com/damien220/MCP_Server) server framework. SysBot collects real-time CPU, memory, disk, network, and service metrics, evaluates alert thresholds with anomaly detection, and exposes everything through both the MCP stdio protocol and a REST API with a live dashboard.

## Features

- **Real-Time Monitoring** - CPU, memory, disk, network, and service metrics via psutil
- **Threshold Alerting** - Configurable warning/critical rules with duration-based evaluation
- **Anomaly Detection** - Statistical spike detection using rolling standard deviation
- **Trend Analysis** - Historical metric trends persisted in SQLite
- **HTTP REST API** - FastAPI wrapper with 15+ endpoints, RBAC, and rate limiting
- **Live Dashboard** - Streamlit UI for real-time visualization
- **MCP Protocol** - Native stdio JSON protocol for tool orchestration
- **Multi-Host** - Remote system monitoring via SSH
- **Background Polling** - Continuous metric collection on configurable intervals
- **Docker Support** - Containerized deployment with docker-compose

## Quick Start

### 1. Install Dependencies

```bash
# Install local wheel packages
pip install dependencies/*.whl

# Install remaining dependencies
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your settings (thresholds, API keys, remote hosts, etc.)
```

### 3. Run

```bash
# MCP stdio mode (default)
python app.py

# HTTP API mode
python app.py --mode api

# Dashboard (separate terminal)
streamlit run dashboard/app.py

# Docker (both API + dashboard)
docker-compose up
```

## Architecture

SysBot extends the MCP Server framework by implementing custom monitoring tools that are auto-discovered at startup. Requests flow through the MCP protocol stack and are routed to the appropriate tool by a keyword-matching dispatcher.

```
                    +-----------------+
                    |   Entry Points  |
                    +--------+--------+
                             |
              +--------------+--------------+
              |              |              |
         MCP stdio      FastAPI REST   Streamlit UI
        (app.py)       (api/server)   (dashboard/app)
              |              |              |
              +--------------+--------------+
                             |
                    +--------v--------+
                    | SysBotDispatcher|  Keyword routing (8 routes)
                    +--------+--------+
                             |
                    +--------v--------+
                    |   ToolLoader    |  Auto-discovers *_tool.py files
                    +--------+--------+
                             |
         +-------------------+-------------------+
         |         |         |         |         |
      cpu_mon  mem_mon   disk_mon  net_mon   alert_mgr  ...
         |         |         |         |         |
         +-------------------+-------------------+
                             |
                    +--------v--------+
                    |    Monitors     |  psutil data collection
                    +--------+--------+
                             |
              +--------------+--------------+
              |              |              |
         metric_store    alerting       poller
         (SQLite)       (rules +       (background
                        anomaly)        scheduler)
```

## Project Structure

```
SysBot/
├── app.py                     # CLI entry point (--mode stdio|api)
├── pyproject.toml             # Package configuration
├── requirements.txt           # Python dependencies
├── .env.example               # Configuration template
├── Dockerfile                 # Container build
├── docker-compose.yml         # Multi-service deployment
│
├── tools/                     # MCP tool implementations (auto-discovered)
│   ├── base.py                # BaseTool abstract class
│   ├── loader.py              # ToolLoader (auto-discovery engine)
│   ├── system/                # System monitoring tools
│   │   ├── cpu_monitor_tool.py
│   │   ├── memory_monitor_tool.py
│   │   ├── service_monitor_tool.py
│   │   ├── disk_monitor_tool.py
│   │   ├── network_monitor_tool.py
│   │   ├── system_summary_tool.py
│   │   └── trend_analysis_tool.py
│   └── alerts/
│       └── alert_manager_tool.py
│
├── monitors/                  # Data collection layer (psutil)
│   ├── cpu.py                 # CPU usage, per-core, load averages, top processes
│   ├── memory.py              # RAM/swap usage, top memory consumers
│   ├── disk.py                # Partition usage, I/O rates
│   ├── network.py             # Interface stats, bandwidth, connections
│   ├── services.py            # Process status detection
│   ├── metric_store.py        # SQLite persistence (thread-safe)
│   └── poller.py              # Background scheduler (periodic collection)
│
├── alerting/                  # Alert engine
│   ├── rules.py               # Threshold evaluation (CPU, memory, services)
│   ├── detector.py            # Anomaly detection (rolling std-dev)
│   ├── history.py             # Alert event storage (cache-manager)
│   └── notifications.py       # Log file + webhook channels
│
├── sysbot_core/               # SysBot extensions
│   ├── sysbot_dispatcher.py   # Custom MCP dispatcher (keyword routing)
│   ├── rbac.py                # Role-based access control
│   ├── rate_limiter.py        # Per-client sliding-window limiter
│   └── remote.py              # Multi-host SSH metric collection
│
├── api/                       # HTTP REST API
│   └── server.py              # FastAPI app (15+ endpoints)
│
├── dashboard/                 # Visualization
│   └── app.py                 # Streamlit real-time dashboard
│
├── config/
│   └── defaults.py            # Centralized configuration (env vars)
│
├── tests/                     # Test suite (43 tests total)
│   ├── test_integration.py    # Phase 1 - monitors, tools, alerting (15 tests)
│   ├── test_phase2.py         # Phase 2 - disk, network, trends, poller (10 tests)
│   └── test_phase3.py         # Phase 3 - API, RBAC, rate limiting (18 tests)
│
├── dependencies/              # Local wheel packages (MCP, logger, cache, etc.)
├── data/                      # SQLite database (runtime)
└── logs/                      # Log files (runtime)
```

## Main Components

### Tools (8 MCP Tools)

Each tool inherits from `BaseTool` and implements `get_name()`, `get_parameters_schema()`, and `async execute()`. Tools are auto-discovered by the `ToolLoader` from any `*_tool.py` file under `tools/`.

| Tool | Description | Key Parameters |
|------|-------------|----------------|
| `cpu_monitor` | CPU usage, per-core stats, top processes | `detailed`, `top_n` |
| `memory_monitor` | RAM/swap usage, top memory consumers | `detailed`, `include_swap`, `top_n` |
| `disk_monitor` | Partition usage and I/O rates | `path`, `all_partitions`, `include_io` |
| `network_monitor` | Interface bandwidth, connection counts | `detailed`, `include_connections` |
| `service_monitor` | Process status detection | `service_name`, `check_all` |
| `system_summary` | Unified health score with alert overview | `include_alerts` |
| `trend_analysis` | Historical metric trends from SQLite | `component`, `metric`, `limit` |
| `alert_manager` | Alert evaluation, history, configuration | `action`, `component`, `severity` |

### Monitors Layer

The `monitors/` package handles raw data collection using `psutil`. Each module provides pure functions that return structured dictionaries. Results are cached with configurable TTLs to avoid redundant system calls.

### Alerting Engine

- **Rules** (`alerting/rules.py`) - Evaluates CPU, memory, and service metrics against configurable thresholds (warning at 75%/85%, critical at 90%/95%)
- **Anomaly Detector** (`alerting/detector.py`) - Maintains a rolling window of samples and flags values that deviate beyond a configurable standard deviation multiplier
- **Notifications** (`alerting/notifications.py`) - Writes alert events to a JSON-lines log file; webhook channel available for external integrations

### SysBot Dispatcher

`SysBotDispatcher` subclasses the MCP `Dispatcher` and overrides `_analyze_request()` with regex-based keyword matching. Natural language queries like *"What is the CPU usage?"* or *"Show network bandwidth"* are routed to the correct tool with appropriate default arguments.

### REST API

The FastAPI server at `api/server.py` wraps all MCP tools as HTTP endpoints:

```
GET  /health                          # Health check
GET  /api/v1/tools                    # List available tools (filtered by role)
GET  /api/v1/cpu                      # CPU metrics
GET  /api/v1/memory                   # Memory metrics
GET  /api/v1/disk                     # Disk metrics
GET  /api/v1/network                  # Network metrics
GET  /api/v1/services                 # Service status
GET  /api/v1/summary                  # System health summary
GET  /api/v1/trends/{component}       # Historical trends
POST /api/v1/alerts/{action}          # Alert management
POST /api/v1/tools/{tool_name}        # Generic tool execution
GET  /api/v1/remote/hosts             # Configured remote hosts
GET  /api/v1/remote/metrics           # Remote host metrics
```

**Security**: Requests are authenticated via `X-API-Key` header. Three roles are supported — `viewer` (read-only monitoring), `operator` (alerts + configuration), and `admin` (full access). Rate limiting is enforced per-client with a sliding window.

### Dashboard

The Streamlit dashboard (`dashboard/app.py`) provides a real-time web UI with sections for CPU, memory, disk, network, services, alerts, and historical trends. It communicates with the API server and auto-refreshes on a configurable interval.

## Configuration

All settings are loaded from environment variables (with `.env` file support). See `.env.example` for the full list. Key sections:

| Section | Variables | Description |
|---------|-----------|-------------|
| Logging | `SYSBOT_LOG_LEVEL`, `SYSBOT_LOG_FORMAT` | Log level and format (json/text) |
| Cache | `SYSBOT_CACHE_TTL_CPU`, `_MEMORY`, `_DISK`, etc. | Per-metric cache TTL in seconds |
| Alerts | `ALERT_CPU_WARNING`, `ALERT_CPU_CRITICAL`, etc. | Threshold percentages and durations |
| API | `SYSBOT_API_HOST`, `SYSBOT_API_PORT` | HTTP server bind address |
| RBAC | `SYSBOT_RBAC_ENABLED`, `SYSBOT_RBAC_API_KEYS` | Access control and API keys |
| Rate Limit | `SYSBOT_RATE_LIMIT_REQUESTS`, `_WINDOW` | Requests per window per client |
| Remote | `SYSBOT_REMOTE_HOSTS`, `SYSBOT_SSH_KEY_PATH` | SSH hosts for multi-host monitoring |
| Polling | `SYSBOT_POLLING_INTERVAL`, `_ENABLED` | Background collection interval |

## Running Tests

```bash
# All phases
python tests/test_integration.py   # Phase 1: 15 tests
python tests/test_phase2.py         # Phase 2: 10 tests
python tests/test_phase3.py         # Phase 3: 18 tests

# Or with pytest
pytest tests/
```

## Docker Deployment

```bash
# Build and start both API and dashboard
docker-compose up --build

# API available at http://localhost:8100
# Dashboard available at http://localhost:8501
```

## Dependencies

| Package | Purpose |
|---------|---------|
| `mcp-server` | MCP protocol server framework |
| `psutil` | Cross-platform system metrics |
| `logger-pkg` | Structured logging with PII scrubbing |
| `cache-manager` | Metrics caching with `@cached` decorator |
| `error-exception-handler` | Structured error responses |
| `db-accessor` | SQLite persistence for metric history |
| `fastapi` + `uvicorn` | HTTP REST API |
| `streamlit` | Dashboard UI |
| `paramiko` | SSH for multi-host monitoring |
| `schedule` | Background polling scheduler |
| `pydantic` | Data validation and models |

## Future Enhancements

### LLM Integration

- **Natural Language Query Engine** - Replace the regex-based keyword dispatcher with an LLM-powered query analyzer. Users could ask complex questions like *"Why has CPU been high since yesterday?"* and get synthesized answers combining trend data, alert history, and anomaly context.
- **Intelligent Alert Summarization** - Use an LLM to generate human-readable incident summaries from raw alert data, correlating multi-metric events (e.g., high CPU + disk I/O spike + service restart) into a single root-cause narrative.
- **Predictive Capacity Planning** - Feed historical metric trends to an LLM with function-calling capabilities to forecast resource exhaustion (e.g., *"At current growth rate, disk will be full in 14 days"*) and suggest remediation steps.
- **Conversational Runbook Execution** - Enable multi-turn conversations where the LLM can chain tool calls autonomously: diagnose an issue, check related metrics, look up similar past incidents, and propose or execute remediation actions.
- **Anomaly Explanation** - When the anomaly detector flags a spike, pass the surrounding context (recent metrics, running processes, recent deployments) to an LLM to generate a probable cause explanation.

### Observability and Reliability

- **Prometheus / OpenTelemetry Export** - Expose metrics in Prometheus format (`/metrics` endpoint) and emit OpenTelemetry traces for tool execution latency. Enables integration with Grafana, Datadog, and other monitoring stacks.
- **Persistent Alert State** - Migrate alert history from in-memory cache to a database backend with deduplication, acknowledgment workflows, and escalation policies.
- **Health Check Probes** - Kubernetes-ready liveness and readiness probes that verify internal component health (SQLite connectivity, poller thread alive, cache accessible).

### Scalability

- **Redis-Backed Caching** - Replace the in-memory cache with Redis for multi-instance deployments where API replicas need shared metric cache.
- **Async Metric Collection** - Convert psutil calls to asyncio-compatible wrappers to avoid blocking the event loop during high-concurrency API requests.
- **Horizontal Polling** - Distribute polling across multiple workers with a task queue (Celery/RQ) for monitoring large host fleets.

### Security

- **JWT Authentication** - Replace API key auth with JWT tokens supporting expiration, refresh, and token revocation for production deployments.
- **Audit Logging** - Record all API access, tool executions, and configuration changes to a tamper-evident audit log.
- **Secrets Management** - Integrate with Vault or AWS Secrets Manager for SSH keys and API credentials instead of env vars.

### Data and Analytics

- **Metric Retention Policies** - Configurable data retention with automatic downsampling (e.g., keep 1-minute granularity for 24h, 5-minute for 7d, hourly for 90d).
- **Custom Dashboards** - User-defined dashboard layouts with drag-and-drop widget configuration, saved per user.
- **Report Generation** - Scheduled PDF/HTML reports summarizing system health over a time period, delivered via email or webhook.
- **Cross-Host Correlation** - Aggregate metrics from multiple hosts to detect fleet-wide patterns (e.g., coordinated CPU spikes indicating a deployment rollout issue).

### Developer Experience

- **Plugin System** - Allow third-party tools to be installed as Python packages and auto-discovered alongside built-in tools, enabling community-contributed monitors.
- **WebSocket Streaming** - Real-time metric streaming to the dashboard via WebSocket instead of polling, reducing latency and server load.
- **CI/CD Integration** - GitHub Actions workflows for automated testing, linting, Docker image builds, and release tagging.

## License

MIT
