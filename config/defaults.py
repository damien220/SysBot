"""Default configuration values for SysBot."""

import os
from dotenv import load_dotenv

load_dotenv()


def _env(key: str, default: str) -> str:
    return os.getenv(key, default)


def _env_int(key: str, default: int) -> int:
    return int(os.getenv(key, str(default)))


def _env_float(key: str, default: float) -> float:
    return float(os.getenv(key, str(default)))


def _env_list(key: str, default: str) -> list[str]:
    raw = os.getenv(key, default)
    return [s.strip() for s in raw.split(",") if s.strip()]


# Logging
LOG_LEVEL = _env("SYSBOT_LOG_LEVEL", "INFO")
LOG_FORMAT = _env("SYSBOT_LOG_FORMAT", "json")

# Cache
CACHE_BACKEND = _env("SYSBOT_CACHE_BACKEND", "memory")
CACHE_TTL_CPU = _env_int("SYSBOT_CACHE_TTL_CPU", 10)
CACHE_TTL_MEMORY = _env_int("SYSBOT_CACHE_TTL_MEMORY", 10)
CACHE_TTL_SERVICES = _env_int("SYSBOT_CACHE_TTL_SERVICES", 30)

# Alert thresholds
ALERT_CPU_WARNING = _env_int("ALERT_CPU_WARNING", 75)
ALERT_CPU_CRITICAL = _env_int("ALERT_CPU_CRITICAL", 90)
ALERT_MEMORY_WARNING = _env_int("ALERT_MEMORY_WARNING", 85)
ALERT_MEMORY_CRITICAL = _env_int("ALERT_MEMORY_CRITICAL", 95)
ALERT_CPU_DURATION = _env_int("ALERT_CPU_DURATION", 60)
ALERT_MEMORY_DURATION = _env_int("ALERT_MEMORY_DURATION", 30)

# Monitored services
MONITORED_SERVICES = _env_list("MONITORED_SERVICES", "nginx,postgresql,redis,docker")

# Anomaly detection
ANOMALY_WINDOW_SIZE = _env_int("ANOMALY_WINDOW_SIZE", 30)
ANOMALY_STD_MULTIPLIER = _env_float("ANOMALY_STD_MULTIPLIER", 2.0)

# Phase 2 — Persistent storage
DB_FILE = _env("SYSBOT_DB_FILE", "data/sysbot_metrics.db")

# Phase 2 — Polling
POLLING_INTERVAL = _env_int("SYSBOT_POLLING_INTERVAL", 60)
POLLING_ENABLED = _env("SYSBOT_POLLING_ENABLED", "false").lower() == "true"

# Phase 2 — Notifications
NOTIFY_LOG_FILE = _env("SYSBOT_NOTIFY_LOG_FILE", "logs/sysbot_alerts.log")
NOTIFY_WEBHOOK_URL = _env("SYSBOT_NOTIFY_WEBHOOK_URL", "")

# Phase 2 — Cache TTLs for new monitors
CACHE_TTL_DISK = _env_int("SYSBOT_CACHE_TTL_DISK", 30)
CACHE_TTL_NETWORK = _env_int("SYSBOT_CACHE_TTL_NETWORK", 15)

# Phase 3 — HTTP API
API_HOST = _env("SYSBOT_API_HOST", "0.0.0.0")
API_PORT = _env_int("SYSBOT_API_PORT", 8100)

# Phase 3 — RBAC
RBAC_ENABLED = _env("SYSBOT_RBAC_ENABLED", "true").lower() == "true"
RBAC_DEFAULT_ROLE = _env("SYSBOT_RBAC_DEFAULT_ROLE", "viewer")
RBAC_API_KEYS = _env("SYSBOT_RBAC_API_KEYS", "")  # key:role,key:role

# Phase 3 — Rate limiting
RATE_LIMIT_ENABLED = _env("SYSBOT_RATE_LIMIT_ENABLED", "true").lower() == "true"
RATE_LIMIT_REQUESTS = _env_int("SYSBOT_RATE_LIMIT_REQUESTS", 60)
RATE_LIMIT_WINDOW = _env_int("SYSBOT_RATE_LIMIT_WINDOW", 60)

# Phase 3 — Multi-host
REMOTE_HOSTS = _env("SYSBOT_REMOTE_HOSTS", "")  # host:port:user,host:port:user
SSH_KEY_PATH = _env("SYSBOT_SSH_KEY_PATH", "~/.ssh/id_rsa")

# Phase 3 — Dashboard
DASHBOARD_PORT = _env_int("SYSBOT_DASHBOARD_PORT", 8501)
