"""Simple anomaly detection — rolling average and standard-deviation spike detection."""

import statistics
from collections import deque
from typing import Any
from logger_pkg import get_logger
from config.defaults import ANOMALY_WINDOW_SIZE, ANOMALY_STD_MULTIPLIER

log = get_logger("sysbot.alerting.detector")


class AnomalyDetector:
    """Maintains a rolling window per metric and detects spikes."""

    def __init__(
        self,
        window_size: int = ANOMALY_WINDOW_SIZE,
        std_multiplier: float = ANOMALY_STD_MULTIPLIER,
    ):
        self._window_size = window_size
        self._std_multiplier = std_multiplier
        self._windows: dict[str, deque[float]] = {}

    def record(self, metric_name: str, value: float) -> dict[str, Any] | None:
        """Record a value and return an anomaly dict if a spike is detected.

        Returns ``None`` when the value is within the expected range.
        """
        if metric_name not in self._windows:
            self._windows[metric_name] = deque(maxlen=self._window_size)

        window = self._windows[metric_name]

        # Need at least 3 samples before flagging anomalies
        if len(window) >= 3:
            mean = statistics.mean(window)
            stdev = statistics.stdev(window)

            if stdev > 0 and abs(value - mean) > self._std_multiplier * stdev:
                anomaly = {
                    "metric": metric_name,
                    "value": value,
                    "mean": round(mean, 2),
                    "stdev": round(stdev, 2),
                    "deviation": round(abs(value - mean) / stdev, 2),
                    "threshold_multiplier": self._std_multiplier,
                }
                log.warning(f"Anomaly detected: {anomaly}")
                window.append(value)
                return anomaly

        window.append(value)
        return None

    def get_stats(self, metric_name: str) -> dict[str, Any] | None:
        """Return rolling window statistics for a metric."""
        window = self._windows.get(metric_name)
        if not window or len(window) < 2:
            return None
        return {
            "metric": metric_name,
            "samples": len(window),
            "mean": round(statistics.mean(window), 2),
            "stdev": round(statistics.stdev(window), 2),
            "min": round(min(window), 2),
            "max": round(max(window), 2),
        }

    def reset(self, metric_name: str | None = None) -> None:
        """Clear window(s)."""
        if metric_name:
            self._windows.pop(metric_name, None)
        else:
            self._windows.clear()


# Module-level singleton
anomaly_detector = AnomalyDetector()
