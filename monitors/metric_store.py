"""Persistent metric history via db-accessor (SQLite)."""

import os
import threading
from datetime import datetime, timezone
from typing import Any
from db_accessor import get_database
from logger_pkg import get_logger
from config.defaults import DB_FILE

log = get_logger("sysbot.monitors.metric_store")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS metric_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    component TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    value REAL NOT NULL,
    metadata TEXT
);
CREATE INDEX IF NOT EXISTS idx_metric_ts ON metric_history(timestamp);
CREATE INDEX IF NOT EXISTS idx_metric_component ON metric_history(component);
"""

_local = threading.local()


def _get_db():
    """Lazy-initialise a per-thread database connection."""
    db = getattr(_local, "db", None)
    if db is not None:
        return db

    os.makedirs(os.path.dirname(DB_FILE) or ".", exist_ok=True)
    db = get_database("sqlite")
    db.connect({"file": DB_FILE})
    db.execute_script(_SCHEMA)
    _local.db = db
    log.info(f"Metric store initialised: {DB_FILE} (thread={threading.current_thread().name})")
    return db


def record_metric(component: str, metric_name: str, value: float, metadata: str | None = None) -> int:
    """Store a single metric data point. Returns the row id."""
    db = _get_db()
    row_id = db.create("metric_history", {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "component": component,
        "metric_name": metric_name,
        "value": value,
        "metadata": metadata,
    })
    return row_id


def record_snapshot(cpu_percent: float, memory_percent: float) -> None:
    """Record a CPU + memory snapshot (called by the poller)."""
    record_metric("cpu", "cpu_percent", cpu_percent)
    record_metric("memory", "memory_percent", memory_percent)


def get_metric_history(
    component: str,
    metric_name: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Read metric history for a component.

    db-accessor's read() only supports equality filters, so we fetch by
    component and post-filter/sort in Python.
    """
    db = _get_db()
    rows = db.read("metric_history", {"component": component})

    if metric_name:
        rows = [r for r in rows if r.get("metric_name") == metric_name]

    # Sort by timestamp descending (most recent first)
    rows.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
    return rows[:limit]


def compute_trend(component: str, metric_name: str, limit: int = 60) -> dict[str, Any]:
    """Compute trend statistics (min/max/avg/current) over recent data points."""
    rows = get_metric_history(component, metric_name, limit=limit)

    if not rows:
        return {
            "component": component,
            "metric_name": metric_name,
            "samples": 0,
            "min": None,
            "max": None,
            "avg": None,
            "current": None,
            "trend": "no_data",
        }

    values = [r["value"] for r in rows]
    current = values[0]
    avg = sum(values) / len(values)

    # Determine trend direction from the last few samples
    if len(values) >= 3:
        recent_avg = sum(values[:3]) / 3
        older_avg = sum(values[3:min(6, len(values))]) / max(1, min(3, len(values) - 3))
        if recent_avg > older_avg * 1.05:
            trend = "rising"
        elif recent_avg < older_avg * 0.95:
            trend = "falling"
        else:
            trend = "stable"
    else:
        trend = "insufficient_data"

    return {
        "component": component,
        "metric_name": metric_name,
        "samples": len(values),
        "min": round(min(values), 2),
        "max": round(max(values), 2),
        "avg": round(avg, 2),
        "current": round(current, 2),
        "first_ts": rows[-1].get("timestamp"),
        "last_ts": rows[0].get("timestamp"),
        "trend": trend,
    }


def close() -> None:
    """Disconnect the current thread's database connection."""
    db = getattr(_local, "db", None)
    if db is not None:
        db.disconnect()
        _local.db = None
        log.info("Metric store closed")
