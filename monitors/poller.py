"""Periodic polling scheduler — collects metrics at configurable intervals."""

import threading
import schedule
import time
from logger_pkg import get_logger
from config.defaults import POLLING_INTERVAL
from monitors.cpu import get_cpu_usage
from monitors.memory import get_memory_usage
from monitors.metric_store import record_snapshot
from alerting.rules import evaluate_cpu, evaluate_memory
from alerting.notifications import notify
from alerting.history import record_alert

log = get_logger("sysbot.monitors.poller")

_stop_event = threading.Event()
_thread: threading.Thread | None = None


def _poll_once() -> None:
    """Collect metrics, persist them, and check alert rules."""
    try:
        cpu_percent = get_cpu_usage(interval=0.5)
        mem = get_memory_usage()

        # Persist to SQLite
        record_snapshot(cpu_percent, mem["percent"])

        # Evaluate alerts
        alerts = evaluate_cpu(cpu_percent) + evaluate_memory(mem["percent"])
        for alert in alerts:
            record_alert(alert)
            notify(alert)

        log.debug(f"Poll: cpu={cpu_percent}%, mem={mem['percent']}%, alerts={len(alerts)}")
    except Exception as exc:
        log.error(f"Polling error: {exc}")


def _scheduler_loop() -> None:
    """Run the schedule loop until stop event is set."""
    while not _stop_event.is_set():
        schedule.run_pending()
        time.sleep(1)


def start(interval: int | None = None) -> None:
    """Start the background polling thread."""
    global _thread
    if _thread is not None and _thread.is_alive():
        log.warning("Poller already running")
        return

    interval = interval or POLLING_INTERVAL
    _stop_event.clear()
    schedule.every(interval).seconds.do(_poll_once)

    # Run one immediate poll
    _poll_once()

    _thread = threading.Thread(target=_scheduler_loop, daemon=True, name="sysbot-poller")
    _thread.start()
    log.info(f"Poller started: interval={interval}s")


def stop() -> None:
    """Stop the background polling thread."""
    global _thread
    _stop_event.set()
    schedule.clear()
    if _thread is not None:
        _thread.join(timeout=5)
        _thread = None
    log.info("Poller stopped")


def is_running() -> bool:
    return _thread is not None and _thread.is_alive()
