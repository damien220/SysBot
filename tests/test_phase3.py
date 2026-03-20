"""Phase 3 tests — HTTP API, RBAC, rate limiting, multi-host, Docker config."""

import sys
import os
import asyncio
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from logger_pkg import setup_logging
setup_logging()


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ============================================================
# RBAC
# ============================================================

def test_rbac_authentication():
    import sysbot_core.rbac as rbac

    # RBAC enabled by default
    original = rbac.RBAC_ENABLED
    rbac.RBAC_ENABLED = True

    # No key → default role
    ok, role = rbac.authenticate(None)
    assert ok and role == rbac.RBAC_DEFAULT_ROLE
    print(f"  No key → role={role}")

    # Unknown key → rejected
    ok, role = rbac.authenticate("bad_key_12345")
    assert not ok
    print("  Unknown key → rejected")

    # Inject a test key
    rbac._api_keys["test_admin_key"] = "admin"
    rbac._api_keys["test_viewer_key"] = "viewer"

    ok, role = rbac.authenticate("test_admin_key")
    assert ok and role == "admin"
    print("  Admin key → admin")

    ok, role = rbac.authenticate("test_viewer_key")
    assert ok and role == "viewer"
    print("  Viewer key → viewer")

    # Cleanup
    del rbac._api_keys["test_admin_key"]
    del rbac._api_keys["test_viewer_key"]
    rbac.RBAC_ENABLED = original
    print("[PASS] test_rbac_authentication")


def test_rbac_authorization():
    import sysbot_core.rbac as rbac

    original = rbac.RBAC_ENABLED
    rbac.RBAC_ENABLED = True

    # Viewer can access cpu_monitor
    assert rbac.authorize("viewer", "cpu_monitor")
    # Viewer cannot access alert_manager
    assert not rbac.authorize("viewer", "alert_manager")
    # Operator can access alert_manager
    assert rbac.authorize("operator", "alert_manager")
    # Viewer can check alerts but not configure
    assert rbac.authorize("viewer", "alert_manager", "check")
    assert not rbac.authorize("viewer", "alert_manager", "configure")
    # Admin can do everything
    assert rbac.authorize("admin", "alert_manager", "configure")

    print("  Permission matrix verified")

    # get_allowed_tools
    viewer_tools = rbac.get_allowed_tools("viewer")
    admin_tools = rbac.get_allowed_tools("admin")
    assert "cpu_monitor" in viewer_tools
    assert "alert_manager" not in viewer_tools
    assert "alert_manager" in admin_tools
    print(f"  Viewer: {len(viewer_tools)} tools, Admin: {len(admin_tools)} tools")

    rbac.RBAC_ENABLED = original
    print("[PASS] test_rbac_authorization")


def test_rbac_disabled():
    import sysbot_core.rbac as rbac

    original = rbac.RBAC_ENABLED
    rbac.RBAC_ENABLED = False

    ok, role = rbac.authenticate(None)
    assert ok and role == "admin"
    assert rbac.authorize("viewer", "alert_manager", "configure")
    assert len(rbac.get_allowed_tools("viewer")) == len(rbac.TOOL_PERMISSIONS)

    rbac.RBAC_ENABLED = original
    print("[PASS] test_rbac_disabled")


# ============================================================
# Rate limiting
# ============================================================

def test_rate_limiter():
    from sysbot_core.rate_limiter import RateLimiter

    limiter = RateLimiter(max_requests=3, window=2)

    # First 3 should pass
    assert limiter.allow("client_a")
    assert limiter.allow("client_a")
    assert limiter.allow("client_a")
    # 4th should be blocked
    assert not limiter.allow("client_a")
    print("  Rate limit enforced after 3 requests")

    # Different client is independent
    assert limiter.allow("client_b")
    print("  Different clients are independent")

    # Check remaining
    assert limiter.remaining("client_a") == 0
    assert limiter.remaining("client_b") == 2
    print("  Remaining counts correct")

    # Reset
    limiter.reset("client_a")
    assert limiter.allow("client_a")
    print("  Reset works")

    print("[PASS] test_rate_limiter")


def test_rate_limiter_window_expiry():
    import time
    from sysbot_core.rate_limiter import RateLimiter

    limiter = RateLimiter(max_requests=2, window=1)

    assert limiter.allow("c1")
    assert limiter.allow("c1")
    assert not limiter.allow("c1")

    # Wait for window to expire
    time.sleep(1.1)
    assert limiter.allow("c1")
    print("  Window expiry works")
    print("[PASS] test_rate_limiter_window_expiry")


# ============================================================
# Remote host config
# ============================================================

def test_remote_host_parsing():
    import sysbot_core.remote as remote

    original = remote.REMOTE_HOSTS
    remote.REMOTE_HOSTS = "server1.example.com:22:admin,server2.local:2222:deploy"

    hosts = remote._parse_hosts()
    assert len(hosts) == 2
    assert hosts[0]["hostname"] == "server1.example.com"
    assert hosts[0]["port"] == 22
    assert hosts[0]["user"] == "admin"
    assert hosts[1]["hostname"] == "server2.local"
    assert hosts[1]["port"] == 2222
    assert hosts[1]["user"] == "deploy"
    print(f"  Parsed {len(hosts)} hosts: {[h['hostname'] for h in hosts]}")

    # Empty config
    remote.REMOTE_HOSTS = ""
    assert remote._parse_hosts() == []
    print("  Empty config → empty list")

    remote.REMOTE_HOSTS = original
    print("[PASS] test_remote_host_parsing")


# ============================================================
# FastAPI HTTP API
# ============================================================

def test_api_health():
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "timestamp" in data
    print(f"  /health → {data}")
    print("[PASS] test_api_health")


def test_api_tools_list():
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.get("/api/v1/tools")
    assert resp.status_code == 200
    data = resp.json()
    assert "tools" in data
    # Default role is viewer which sees 7 tools (alert_manager excluded)
    assert len(data["tools"]) >= 7
    print(f"  /api/v1/tools → {len(data['tools'])} tools, role={data['role']}")
    print("[PASS] test_api_tools_list")


def test_api_cpu():
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.get("/api/v1/cpu?detailed=true&top_n=3")
    assert resp.status_code == 200
    data = resp.json()
    assert "cpu_percent" in data
    assert "per_core" in data
    print(f"  /api/v1/cpu → {data['cpu_percent']}%")
    print("[PASS] test_api_cpu")


def test_api_memory():
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.get("/api/v1/memory")
    assert resp.status_code == 200
    data = resp.json()
    assert "ram" in data
    print(f"  /api/v1/memory → {data['ram']['percent']}%")
    print("[PASS] test_api_memory")


def test_api_disk():
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.get("/api/v1/disk?all_partitions=true&include_io=true")
    assert resp.status_code == 200
    data = resp.json()
    assert "usage" in data
    print(f"  /api/v1/disk → {data['usage']['percent']}%")
    print("[PASS] test_api_disk")


def test_api_network():
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.get("/api/v1/network?detailed=true&include_connections=true")
    assert resp.status_code == 200
    data = resp.json()
    assert "io" in data
    print(f"  /api/v1/network → sent={data['io']['sent_mb']}MB")
    print("[PASS] test_api_network")


def test_api_services():
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.get("/api/v1/services?service_name=python")
    assert resp.status_code == 200
    data = resp.json()
    assert "services" in data
    print(f"  /api/v1/services → {data['services'][0]['status']}")
    print("[PASS] test_api_services")


def test_api_summary():
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.get("/api/v1/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert "health_score" in data
    print(f"  /api/v1/summary → score={data['health_score']}")
    print("[PASS] test_api_summary")


def test_api_alerts():
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)

    # Check
    resp = client.post("/api/v1/alerts/check")
    assert resp.status_code == 200
    data = resp.json()
    assert "active_alerts" in data
    print(f"  /api/v1/alerts/check → {data['total_active']} alerts")

    # History
    resp = client.post("/api/v1/alerts/history")
    assert resp.status_code == 200

    # Configure — default role is viewer, which cannot configure → 403
    resp = client.post("/api/v1/alerts/configure")
    assert resp.status_code == 403
    print("  /api/v1/alerts/configure → 403 (viewer denied, correct)")

    # Configure with admin key
    import sysbot_core.rbac as rbac
    rbac._api_keys["test_admin_key_api"] = "admin"
    resp = client.post("/api/v1/alerts/configure", headers={"X-API-Key": "test_admin_key_api"})
    assert resp.status_code == 200
    data = resp.json()
    assert "thresholds" in data
    print("  /api/v1/alerts/configure (admin) → OK")
    del rbac._api_keys["test_admin_key_api"]

    print("[PASS] test_api_alerts")


def test_api_generic_tool_execution():
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.post("/api/v1/tools/cpu_monitor", json={"detailed": True, "top_n": 2})
    assert resp.status_code == 200
    data = resp.json()
    assert "cpu_percent" in data
    print(f"  POST /api/v1/tools/cpu_monitor → {data['cpu_percent']}%")

    # Unknown tool → 404
    resp = client.post("/api/v1/tools/nonexistent_tool", json={})
    assert resp.status_code == 404
    print("  Unknown tool → 404")

    print("[PASS] test_api_generic_tool_execution")


def test_api_rate_limiting():
    from fastapi.testclient import TestClient
    from api.server import app
    from sysbot_core.rate_limiter import rate_limiter
    from config import defaults

    # Enable rate limiting with very low limit
    orig_enabled = defaults.RATE_LIMIT_ENABLED
    orig_max = rate_limiter._max
    defaults.RATE_LIMIT_ENABLED = True
    rate_limiter._max = 3
    rate_limiter.reset()

    client = TestClient(app)
    for i in range(3):
        resp = client.get("/health")
        assert resp.status_code == 200

    resp = client.get("/health")
    assert resp.status_code == 429
    print("  Rate limit enforced on API")

    # Restore
    rate_limiter._max = orig_max
    rate_limiter.reset()
    defaults.RATE_LIMIT_ENABLED = orig_enabled
    print("[PASS] test_api_rate_limiting")


# ============================================================
# Docker config files exist
# ============================================================

def test_docker_files_exist():
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert os.path.exists(os.path.join(base, "Dockerfile")), "Dockerfile missing"
    assert os.path.exists(os.path.join(base, "docker-compose.yml")), "docker-compose.yml missing"
    print("  Dockerfile and docker-compose.yml present")
    print("[PASS] test_docker_files_exist")


# ============================================================
# Runner
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("SysBot Phase 3 — Full Test Suite")
    print("=" * 60)

    tests = [
        # RBAC
        test_rbac_authentication,
        test_rbac_authorization,
        test_rbac_disabled,
        # Rate limiting
        test_rate_limiter,
        test_rate_limiter_window_expiry,
        # Remote
        test_remote_host_parsing,
        # API endpoints
        test_api_health,
        test_api_tools_list,
        test_api_cpu,
        test_api_memory,
        test_api_disk,
        test_api_network,
        test_api_services,
        test_api_summary,
        test_api_alerts,
        test_api_generic_tool_execution,
        test_api_rate_limiting,
        # Docker
        test_docker_files_exist,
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
