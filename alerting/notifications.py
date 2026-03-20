"""Alert notification channels — log file and webhook placeholder."""

import json
import os
from datetime import datetime, timezone
from typing import Any
from logger_pkg import get_logger
from config.defaults import NOTIFY_LOG_FILE, NOTIFY_WEBHOOK_URL

log = get_logger("sysbot.alerting.notifications")


def notify(alert: dict[str, Any]) -> list[str]:
    """Send alert through all configured notification channels.

    Returns a list of channel names that were notified.
    """
    channels_notified: list[str] = []

    # Always write to alert log file
    _notify_log_file(alert)
    channels_notified.append("log_file")

    # Webhook (if configured)
    if NOTIFY_WEBHOOK_URL:
        _notify_webhook(alert)
        channels_notified.append("webhook")

    log.info(f"Alert notified via: {channels_notified}")
    return channels_notified


def _notify_log_file(alert: dict[str, Any]) -> None:
    """Append alert to a dedicated alert log file (JSON lines)."""
    os.makedirs(os.path.dirname(NOTIFY_LOG_FILE) or ".", exist_ok=True)
    entry = {
        "notified_at": datetime.now(timezone.utc).isoformat(),
        **alert,
    }
    with open(NOTIFY_LOG_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")
    log.debug(f"Alert written to {NOTIFY_LOG_FILE}")


def _notify_webhook(alert: dict[str, Any]) -> None:
    """Send alert to a webhook URL (placeholder — logs intent only).

    In production, replace with an actual HTTP POST (e.g. via httpx or requests).
    """
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": "sysbot",
        "alert": alert,
    }
    # Placeholder: just log what would be sent
    log.info(f"[WEBHOOK PLACEHOLDER] Would POST to {NOTIFY_WEBHOOK_URL}: {json.dumps(payload)[:200]}")
