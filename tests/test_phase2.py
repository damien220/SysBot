"""Phase 2 integration tests — new monitors, tools, metric store, poller, dispatcher, notifications."""

import sys
import os
import asyncio
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from logger_pkg import setup_logging
setup_logging()

from core.models import RequestMessage
from sysbot_core.sysbot_dispatcher import SysBotDispatcher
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
# New monitors
# ============================================================

def test_monitor_disk():
    from monitors.disk import get_disk_usage, get_all_partitions, get_disk_io

    usage = get_disk_usage("/")
    assert "total_gb" in usage and "percent" in usage
    print(f"  Disk /: {usage['percent']}% used ({usage['used_gb']}/{usage['total_gb']} GB)")

    parts = get_all_partitions()
    assert isinstance(parts, list)
    print(f"  Partitions: {len(parts)}")

    io = get_disk_io()
    # io can be None in some environments
    if io:
        assert "read_mb" in io and "write_mb" in io
        print(f"  Disk I/O: read={io['read_mb']}MB, write={io['write_mb']}MB")
    else:
        print("  Disk I/O: not available")
    print("[PASS] test_monitor_disk")


def test_monitor_network():
    from monitors.network import get_network_io, get_per_interface_io, get_connections_count, get_interface_addresses

    io = get_network_io()
    assert "sent_mb" in io and "recv_mb" in io
    print(f"  Network I/O: sent={io['sent_mb']}MB, recv={io['recv_mb']}MB")

    interfaces = get_per_interface_io()
    assert isinstance(interfaces, list) and len(interfaces) > 0
    print(f"  Interfaces: {[i['interface'] for i in interfaces]}")

    conns = get_connections_count()
    assert "total" in conns
    print(f"  Connections: {conns['total']}")

    addrs = get_interface_addresses()
    assert isinstance(addrs, list)
    print(f"  Addresses: {len(addrs)}")
    print("[PASS] test_monitor_network")


# ============================================================
# Metric store (db-accessor)
# ============================================================

def test_metric_store():
    from monitors.metric_store import record_metric, record_snapshot, get_metric_history, compute_trend, close

    # Record some metrics
    id1 = record_metric("cpu", "cpu_percent", 45.2)
    id2 = record_metric("cpu", "cpu_percent", 50.1)
    id3 = record_metric("cpu", "cpu_percent", 48.3)
    id4 = record_metric("memory", "memory_percent", 65.0)
    assert all(isinstance(i, int) for i in [id1, id2, id3, id4])
    print(f"  Recorded metrics: ids={[id1, id2, id3, id4]}")

    # Read history
    cpu_history = get_metric_history("cpu", "cpu_percent")
    assert len(cpu_history) >= 3
    print(f"  CPU history entries: {len(cpu_history)}")

    mem_history = get_metric_history("memory", "memory_percent")
    assert len(mem_history) >= 1
    print(f"  Memory history entries: {len(mem_history)}")

    # Snapshot
    record_snapshot(55.0, 70.0)
    cpu_after = get_metric_history("cpu", "cpu_percent")
    assert len(cpu_after) > len(cpu_history)

    # Trend
    trend = compute_trend("cpu", "cpu_percent")
    assert trend["samples"] >= 4
    assert trend["min"] is not None and trend["max"] is not None
    assert trend["avg"] is not None
    print(f"  CPU trend: avg={trend['avg']}, min={trend['min']}, max={trend['max']}, trend={trend['trend']}")

    close()
    print("[PASS] test_metric_store")


# ============================================================
# New tools
# ============================================================

def test_all_phase2_tools_discovered():
    loader = _make_loader()
    tools = sorted(loader.list_tools())
    expected = sorted([
        "alert_manager", "cpu_monitor", "disk_monitor", "memory_monitor",
        "network_monitor", "service_monitor", "system_summary", "trend_analysis",
    ])
    assert tools == expected, f"Expected {expected}, got {tools}"
    print(f"  All 8 tools loaded: {tools}")
    print("[PASS] test_all_phase2_tools_discovered")


def test_tool_disk_monitor():
    loader = _make_loader()
    success, result = _run(loader.execute_tool("disk_monitor", {}))
    assert success, f"Failed: {result}"
    assert "usage" in result
    assert "percent" in result["usage"]
    print(f"  Disk: {result['usage']['percent']}% used")

    success, detailed = _run(loader.execute_tool("disk_monitor", {"all_partitions": True, "include_io": True}))
    assert success
    assert "partitions" in detailed
    print(f"  Partitions: {len(detailed.get('partitions', []))}")
    print("[PASS] test_tool_disk_monitor")


def test_tool_network_monitor():
    loader = _make_loader()
    success, result = _run(loader.execute_tool("network_monitor", {}))
    assert success, f"Failed: {result}"
    assert "io" in result
    print(f"  Network: sent={result['io']['sent_mb']}MB, recv={result['io']['recv_mb']}MB")

    success, detailed = _run(loader.execute_tool("network_monitor", {"detailed": True, "include_connections": True}))
    assert success
    assert "interfaces" in detailed
    assert "connections" in detailed
    print(f"  Interfaces: {len(detailed['interfaces'])}, Connections: {detailed['connections']['total']}")
    print("[PASS] test_tool_network_monitor")


def test_tool_trend_analysis():
    # Seed some data first
    from monitors.metric_store import record_metric, close
    for v in [40, 42, 45, 50, 48, 55, 60, 58, 62, 65]:
        record_metric("cpu", "cpu_percent", float(v))

    loader = _make_loader()
    success, result = _run(loader.execute_tool("trend_analysis", {"component": "cpu"}))
    assert success, f"Failed: {result}"
    assert "trend" in result
    trend = result["trend"]
    assert trend["samples"] > 0
    print(f"  Trend: {trend['trend']} (avg={trend['avg']}, samples={trend['samples']})")

    # With history
    success, result2 = _run(loader.execute_tool("trend_analysis", {"component": "cpu", "include_history": True}))
    assert success and "history" in result2
    print(f"  History points: {len(result2['history'])}")

    close()
    print("[PASS] test_tool_trend_analysis")


# ============================================================
# Alert notifications
# ============================================================

def test_alert_notifications():
    import alerting.notifications as notif_mod
    import tempfile
    import json

    # Patch the module-level constant
    original = notif_mod.NOTIFY_LOG_FILE
    tmp = tempfile.mktemp(suffix=".log")
    notif_mod.NOTIFY_LOG_FILE = tmp

    try:
        alert = {"severity": "warning", "component": "cpu", "message": "Test alert"}
        channels = notif_mod.notify(alert)
        assert "log_file" in channels

        # Verify file content
        with open(tmp) as f:
            line = f.readline()
            entry = json.loads(line)
            assert entry["severity"] == "warning"
            assert "notified_at" in entry
        print(f"  Notification channels: {channels}")
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
        notif_mod.NOTIFY_LOG_FILE = original
    print("[PASS] test_alert_notifications")


# ============================================================
# Periodic poller
# ============================================================

def test_poller():
    from monitors import poller
    from monitors.metric_store import get_metric_history, close

    assert not poller.is_running()

    # Start with very short interval for testing
    poller.start(interval=2)
    assert poller.is_running()
    print("  Poller started")

    # Wait for at least one more poll cycle
    time.sleep(3)

    poller.stop()
    assert not poller.is_running()
    print("  Poller stopped")

    # Verify data was persisted
    history = get_metric_history("cpu", "cpu_percent", limit=5)
    assert len(history) > 0, "Poller should have recorded at least one CPU metric"
    print(f"  Poller recorded {len(history)} CPU data points")

    close()
    print("[PASS] test_poller")


# ============================================================
# SysBot dispatcher keyword routing
# ============================================================

def test_sysbot_dispatcher_routing():
    loader = _make_loader()
    dispatcher = SysBotDispatcher(tool_loader=loader)

    test_cases = [
        ("sys_test_100", "What is the cpu usage right now?", "cpu_monitor"),
        ("sys_test_101", "Show me memory stats with details", "memory_monitor"),
        ("sys_test_102", "Check disk usage on all partitions", "disk_monitor"),
        ("sys_test_103", "Show network bandwidth", "network_monitor"),
        ("sys_test_104", "Is nginx running?", "service_monitor"),
        ("sys_test_105", "Show CPU trend over last hour", "trend_analysis"),
        ("sys_test_106", "Give me system health summary", "system_summary"),
        ("sys_test_107", "Check alerts for cpu", "alert_manager"),
        ("sys_test_108", "Show alert history", "alert_manager"),
    ]

    for session_id, query, expected_tool in test_cases:
        request = RequestMessage(session_id=session_id, user_id="test_user", query=query)
        response = _run(dispatcher.dispatch(request))
        # Check that the expected tool was routed to
        tools_executed = [tr.tool_name for tr in (response.tool_results or [])]
        assert expected_tool in tools_executed, (
            f"Query '{query}' expected tool '{expected_tool}' but got {tools_executed}. "
            f"Error: {response.error}"
        )
        print(f"  '{query}' -> {tools_executed}")

    print("[PASS] test_sysbot_dispatcher_routing")


# ============================================================
# Runner
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("SysBot Phase 2 — Full Test Suite")
    print("=" * 60)

    # Clean up test DB before starting
    test_db = "data/sysbot_metrics.db"
    if os.path.exists(test_db):
        os.remove(test_db)

    tests = [
        # New monitors
        test_monitor_disk,
        test_monitor_network,
        # Metric store
        test_metric_store,
        # Tool discovery
        test_all_phase2_tools_discovered,
        # New tools
        test_tool_disk_monitor,
        test_tool_network_monitor,
        test_tool_trend_analysis,
        # Alerting
        test_alert_notifications,
        # Poller
        test_poller,
        # Dispatcher
        test_sysbot_dispatcher_routing,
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

    # Clean up
    if os.path.exists(test_db):
        os.remove(test_db)

    print(f"\n{'=' * 60}")
    print(f"Results: {passed} passed, {failed} failed out of {len(tests)}")
    print("=" * 60)
    sys.exit(1 if failed else 0)
