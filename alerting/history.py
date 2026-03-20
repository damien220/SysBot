"""Alert history — stores and retrieves past alert events via cache-manager."""

import uuid
from datetime import datetime, timezone
from typing import Any
from cache_manager import get_cache
from logger_pkg import get_logger

log = get_logger("sysbot.alerting.history")

_cache = get_cache("memory", max_size=5000, default_ttl=86400)  # 24h default

# We store a list of alert dicts under a single key and rotate it.
_HISTORY_KEY = "sysbot:alert_history"
_MAX_HISTORY = 500


def record_alert(alert: dict[str, Any]) -> str:
    """Persist an alert event and return its assigned ID."""
    alert_id = f"alert_{uuid.uuid4().hex[:8]}"
    entry = {
        "id": alert_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **alert,
    }

    history: list = _cache.get(_HISTORY_KEY) or []
    history.append(entry)

    # Trim oldest entries
    if len(history) > _MAX_HISTORY:
        history = history[-_MAX_HISTORY:]

    _cache.set(_HISTORY_KEY, history, ttl=86400)
    log.debug(f"Recorded alert {alert_id}")
    return alert_id


def get_history(
    component: str | None = None,
    severity: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Retrieve recent alert history, optionally filtered."""
    history: list = _cache.get(_HISTORY_KEY) or []

    if component:
        history = [a for a in history if a.get("component") == component]
    if severity:
        history = [a for a in history if a.get("severity") == severity]

    # Most recent first
    return list(reversed(history[-limit:]))


def clear_history() -> int:
    """Clear all stored alert history. Returns count of cleared entries."""
    history: list = _cache.get(_HISTORY_KEY) or []
    count = len(history)
    _cache.delete(_HISTORY_KEY)
    log.info(f"Cleared {count} alert history entries")
    return count
