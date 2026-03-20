"""Role-Based Access Control for SysBot."""

from typing import Any
from logger_pkg import get_logger
from config.defaults import RBAC_ENABLED, RBAC_DEFAULT_ROLE, RBAC_API_KEYS

log = get_logger("sysbot.rbac")

# Role hierarchy: admin > operator > viewer
ROLE_HIERARCHY = {"admin": 3, "operator": 2, "viewer": 1}

# Tool-level permission matrix: minimum role required
TOOL_PERMISSIONS: dict[str, str] = {
    "cpu_monitor": "viewer",
    "memory_monitor": "viewer",
    "disk_monitor": "viewer",
    "network_monitor": "viewer",
    "service_monitor": "viewer",
    "system_summary": "viewer",
    "trend_analysis": "viewer",
    "alert_manager": "operator",
}

# Action-level permissions (for alert_manager actions)
ACTION_PERMISSIONS: dict[str, str] = {
    "check": "viewer",
    "history": "viewer",
    "configure": "admin",
}


def _parse_api_keys() -> dict[str, str]:
    """Parse API keys from config: 'key1:admin,key2:viewer'."""
    keys: dict[str, str] = {}
    if not RBAC_API_KEYS:
        return keys
    for entry in RBAC_API_KEYS.split(","):
        entry = entry.strip()
        if ":" in entry:
            key, role = entry.rsplit(":", 1)
            keys[key.strip()] = role.strip()
    return keys


_api_keys = _parse_api_keys()


def authenticate(api_key: str | None) -> tuple[bool, str]:
    """Authenticate an API key and return (success, role).

    When RBAC is disabled, all requests get admin role.
    """
    if not RBAC_ENABLED:
        return True, "admin"

    if not api_key:
        return True, RBAC_DEFAULT_ROLE

    role = _api_keys.get(api_key)
    if role and role in ROLE_HIERARCHY:
        return True, role

    if api_key and api_key not in _api_keys:
        log.warning(f"Unknown API key attempted: {api_key[:8]}...")
        return False, ""

    return True, RBAC_DEFAULT_ROLE


def authorize(role: str, tool_name: str, action: str | None = None) -> bool:
    """Check if a role is authorised to use a tool (and optional action)."""
    if not RBAC_ENABLED:
        return True

    required = TOOL_PERMISSIONS.get(tool_name, "viewer")
    if action:
        required = ACTION_PERMISSIONS.get(action, required)

    user_level = ROLE_HIERARCHY.get(role, 0)
    required_level = ROLE_HIERARCHY.get(required, 0)

    allowed = user_level >= required_level
    if not allowed:
        log.warning(f"Denied: role={role} attempting {tool_name}" + (f"/{action}" if action else ""))
    return allowed


def get_allowed_tools(role: str) -> list[str]:
    """Return list of tools accessible by a given role."""
    if not RBAC_ENABLED:
        return list(TOOL_PERMISSIONS.keys())

    user_level = ROLE_HIERARCHY.get(role, 0)
    return [
        tool for tool, req_role in TOOL_PERMISSIONS.items()
        if ROLE_HIERARCHY.get(req_role, 0) <= user_level
    ]
