"""Integration tests — Phase 1 complete: all tools, monitors, alerting, dispatcher."""

import sys
import os
import asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from logger_pkg import setup_logging
setup_logging()

from core.models import RequestMessage
from core.dispatcher import Dispatcher
from tools.loader import ToolLoader

TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def _make_loader() -> ToolLoader:
    loader = ToolLoader(tools_directory=TOOLS_DIR)
    loader.load_tools()
    return loader


# ============================================================
# Monitor unit tests
# ============================================================

def test_monitors_cpu():
    from monitors.cpu import get_cpu_usage, get_per_core_stats, get_load_averages, get_top_cpu_processes

    usage = get_cpu_usage(interval=0.1)
    assert isinstance(usage, float) and 0 <= usage <= 100
    print(f"  CPU usage: {usage}%")

    per_core = get_per_core_stats(interval=0.1)
    assert isinstance(per_core, list) and len(per_core) > 0

    load = get_load_averages()
    assert isinstance(load, list) and len(load) == 3

    top = get_top_cpu_processes(3)
    assert isinstance(top, list) and len(top) <= 3
    print("[PASS] test_monitors_cpu")


def test_monitors_memory():
    from monitors.memory import get_memory_usage, get_swap_usage, get_top_memory_processes

    mem = get_memory_usage()
    assert "total_gb" in mem and "percent" in mem
    print(f"  Memory: {mem['percent']}%")

    swap = get_swap_usage()
    assert "total_gb" in swap

    top = get_top_memory_processes(3)
    assert isinstance(top, list)
    print("[PASS] test_monitors_memory")


def test_monitors_services():
    from monitors.services import check_service_status, check_all_services

    svc = check_service_status("python")
    assert svc["status"] in ("running", "stopped", "not_found")
    print(f"  Service 'python': {svc['status']}")

    all_svcs = check_all_services(["python", "nonexistent_xyz"])
    assert "services" in all_svcs and "summary" in all_svcs
    assert all_svcs["summary"]["not_found"] >= 1
    print("[PASS] test_monitors_services")


# ============================================================
# Tool unit tests
# ============================================================

def test_tool_cpu_monitor():
    loader = _make_loader()
    success, result = _run(loader.execute_tool("cpu_monitor", {}))
    assert success, f"Failed: {result}"
    assert "cpu_percent" in result and "status" in result
    print(f"  CPU: {result['cpu_percent']}%, status={result['status']}")

    success, detailed = _run(loader.execute_tool("cpu_monitor", {"detailed": True, "top_n": 3}))
    assert success and "per_core" in detailed and "load_average" in detailed
    assert len(detailed["top_processes"]) <= 3
    print("[PASS] test_tool_cpu_monitor")


def test_tool_memory_monitor():
    loader = _make_loader()
    success, result = _run(loader.execute_tool("memory_monitor", {}))
    assert success, f"Failed: {result}"
    assert "ram" in result and "status" in result
    assert "total_gb" in result["ram"]
    print(f"  Memory: {result['ram']['percent']}%, status={result['status']}")

    success, result2 = _run(loader.execute_tool("memory_monitor", {"include_swap": True, "detailed": True, "top_n": 2}))
    assert success and "swap" in result2 and "top_processes" in result2
    print("[PASS] test_tool_memory_monitor")


def test_tool_service_monitor():
    loader = _make_loader()

    # Check specific service
    success, result = _run(loader.execute_tool("service_monitor", {"service_name": "python"}))
    assert success, f"Failed: {result}"
    assert "services" in result and "summary" in result
    assert result["services"][0]["name"] == "python"
    print(f"  Service 'python': {result['services'][0]['status']}")

    # Check all configured
    success, result2 = _run(loader.execute_tool("service_monitor", {"check_all": True}))
    assert success and "services" in result2
    print(f"  All services summary: {result2['summary']}")
    print("[PASS] test_tool_service_monitor")


def test_tool_system_summary():
    loader = _make_loader()
    success, result = _run(loader.execute_tool("system_summary", {"include_alerts": True}))
    assert success, f"Failed: {result}"
    assert "health_score" in result and "health_status" in result
    assert "cpu" in result and "memory" in result and "services" in result
    assert "active_alerts" in result
    assert "timestamp" in result
    print(f"  Health: score={result['health_score']}, status={result['health_status']}")
    print(f"  CPU: {result['cpu']}, Memory: {result['memory']}")
    print(f"  Alerts: {len(result['active_alerts'])}")
    print("[PASS] test_tool_system_summary")


def test_tool_alert_manager_check():
    loader = _make_loader()
    success, result = _run(loader.execute_tool("alert_manager", {"action": "check"}))
    assert success, f"Failed: {result}"
    assert "active_alerts" in result and "total_active" in result
    assert "last_check" in result
    print(f"  Active alerts: {result['total_active']}")
    print("[PASS] test_tool_alert_manager_check")


def test_tool_alert_manager_history():
    loader = _make_loader()
    success, result = _run(loader.execute_tool("alert_manager", {"action": "history", "limit": 10}))
    assert success, f"Failed: {result}"
    assert "history" in result and "total" in result
    print(f"  History entries: {result['total']}")
    print("[PASS] test_tool_alert_manager_history")


def test_tool_alert_manager_configure():
    loader = _make_loader()
    success, result = _run(loader.execute_tool("alert_manager", {"action": "configure"}))
    assert success, f"Failed: {result}"
    assert "thresholds" in result and "monitored_services" in result
    assert "anomaly_detection" in result and "cache" in result
    print(f"  Thresholds: {result['thresholds']}")
    print("[PASS] test_tool_alert_manager_configure")


# ============================================================
# Alerting engine unit tests
# ============================================================

def test_alerting_rules():
    from alerting.rules import evaluate_cpu, evaluate_memory, evaluate_services

    # Normal CPU — no alerts
    assert evaluate_cpu(30.0) == []
    # Warning CPU
    alerts = evaluate_cpu(80.0)
    assert len(alerts) == 1 and alerts[0]["severity"] == "warning"
    # Critical CPU
    alerts = evaluate_cpu(95.0)
    assert len(alerts) == 1 and alerts[0]["severity"] == "critical"

    # Normal memory
    assert evaluate_memory(50.0) == []
    # Warning memory
    alerts = evaluate_memory(88.0)
    assert len(alerts) == 1 and alerts[0]["severity"] == "warning"
    # Critical memory
    alerts = evaluate_memory(97.0)
    assert len(alerts) == 1 and alerts[0]["severity"] == "critical"

    # Service alerts
    services = [
        {"name": "nginx", "status": "running"},
        {"name": "redis", "status": "not_found"},
    ]
    alerts = evaluate_services(services)
    assert len(alerts) == 1 and alerts[0]["component"] == "service"
    print("[PASS] test_alerting_rules")


def test_alerting_detector():
    from alerting.detector import AnomalyDetector

    detector = AnomalyDetector(window_size=10, std_multiplier=2.0)

    # Feed stable values
    for v in [50.0, 51.0, 49.0, 50.5, 50.2, 49.8, 50.1, 50.3]:
        result = detector.record("test_metric", v)
        # Should not trigger anomaly on stable values
    assert result is None, f"Unexpected anomaly on stable data: {result}"

    # Feed a spike
    anomaly = detector.record("test_metric", 99.0)
    assert anomaly is not None, "Expected anomaly on spike"
    assert anomaly["metric"] == "test_metric"
    assert anomaly["value"] == 99.0
    print(f"  Anomaly detected: deviation={anomaly['deviation']}x std")

    # Stats
    stats = detector.get_stats("test_metric")
    assert stats is not None and "mean" in stats
    print(f"  Stats: {stats}")

    # Reset
    detector.reset("test_metric")
    assert detector.get_stats("test_metric") is None
    print("[PASS] test_alerting_detector")


def test_alerting_history():
    from alerting.history import record_alert, get_history, clear_history

    clear_history()

    # Record some alerts
    id1 = record_alert({"severity": "warning", "component": "cpu", "message": "test alert 1"})
    id2 = record_alert({"severity": "critical", "component": "memory", "message": "test alert 2"})
    id3 = record_alert({"severity": "warning", "component": "cpu", "message": "test alert 3"})
    assert id1.startswith("alert_") and id2.startswith("alert_")

    # Get all history
    history = get_history()
    assert len(history) == 3
    # Most recent first
    assert history[0]["id"] == id3

    # Filter by component
    cpu_alerts = get_history(component="cpu")
    assert len(cpu_alerts) == 2

    # Filter by severity
    critical = get_history(severity="critical")
    assert len(critical) == 1

    # Limit
    limited = get_history(limit=1)
    assert len(limited) == 1

    # Clear
    count = clear_history()
    assert count == 3
    assert get_history() == []
    print("[PASS] test_alerting_history")


# ============================================================
# Dispatcher integration tests
# ============================================================

def test_dispatcher_routes_all_tools():
    """Verify dispatcher processes requests without errors for each tool."""
    loader = _make_loader()
    dispatcher = Dispatcher(tool_loader=loader)

    queries = [
        ("sys_test_001", "What is the CPU usage?"),
        ("sys_test_002", "Show me memory stats"),
        ("sys_test_003", "Is nginx running?"),
        ("sys_test_004", "System health summary"),
        ("sys_test_005", "Check alerts"),
    ]

    for session_id, query in queries:
        request = RequestMessage(session_id=session_id, user_id="test_user", query=query)
        response = _run(dispatcher.dispatch(request))
        assert response.error is None, f"Error for '{query}': {response.error}"
        print(f"  [{session_id}] '{query}' -> OK")

    print("[PASS] test_dispatcher_routes_all_tools")


def test_all_tools_auto_discovered():
    """Verify Phase 1 tools are loaded by ToolLoader."""
    loader = _make_loader()
    tools = sorted(loader.list_tools())
    phase1_tools = {"alert_manager", "cpu_monitor", "memory_monitor", "service_monitor", "system_summary"}
    assert phase1_tools.issubset(set(tools)), f"Missing Phase 1 tools. Got: {tools}"
    print(f"  Phase 1 tools present in {len(tools)} total tools: {tools}")
    print("[PASS] test_all_tools_auto_discovered")


# ============================================================
# Runner
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("SysBot Phase 1 — Full Test Suite")
    print("=" * 60)

    tests = [
        # Monitors
        test_monitors_cpu,
        test_monitors_memory,
        test_monitors_services,
        # Tools
        test_all_tools_auto_discovered,
        test_tool_cpu_monitor,
        test_tool_memory_monitor,
        test_tool_service_monitor,
        test_tool_system_summary,
        test_tool_alert_manager_check,
        test_tool_alert_manager_history,
        test_tool_alert_manager_configure,
        # Alerting engine
        test_alerting_rules,
        test_alerting_detector,
        test_alerting_history,
        # Dispatcher
        test_dispatcher_routes_all_tools,
    ]

    passed = 0
    failed = 0
    for test_fn in tests:
        print(f"\n--- {test_fn.__name__} ---")
        try:
            test_fn()
            passed += 1
        except Exception as e:
            print(f"[FAIL] {test_fn.__name__}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print(f"\n{'=' * 60}")
    print(f"Results: {passed} passed, {failed} failed out of {len(tests)}")
    print("=" * 60)
    sys.exit(1 if failed else 0)
