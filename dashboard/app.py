"""Streamlit dashboard for real-time SysBot metrics visualisation."""

import sys
import os
import time

# Add SysBot root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st

from logger_pkg import setup_logging
setup_logging()

from monitors.cpu import get_cpu_usage, get_per_core_stats, get_load_averages, get_top_cpu_processes
from monitors.memory import get_memory_usage, get_swap_usage, get_top_memory_processes
from monitors.disk import get_disk_usage, get_all_partitions
from monitors.network import get_network_io, get_connections_count
from monitors.services import check_all_services
from monitors.metric_store import compute_trend
from alerting.rules import evaluate_all

# ── Page config ────────────────────────────────────────────

st.set_page_config(
    page_title="SysBot Dashboard",
    page_icon="🖥️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("SysBot — System Monitor")

# ── Sidebar ────────────────────────────────────────────────

refresh = st.sidebar.selectbox("Auto-refresh (seconds)", [0, 5, 10, 30, 60], index=0)
if refresh > 0:
    time.sleep(refresh)
    st.rerun()

# ── Collect metrics ────────────────────────────────────────

cpu_pct = get_cpu_usage(interval=0.5)
mem = get_memory_usage()
swap = get_swap_usage()
disk = get_disk_usage("/")
net = get_network_io()
services = check_all_services()

# Alert evaluation
svc_list = services.get("services", [])
alerts = evaluate_all(cpu_pct, mem["percent"], svc_list)

# ── Top-level metrics ─────────────────────────────────────

col1, col2, col3, col4 = st.columns(4)
col1.metric("CPU", f"{cpu_pct:.1f}%")
col2.metric("Memory", f"{mem['percent']:.1f}%")
col3.metric("Disk /", f"{disk['percent']:.1f}%")
col4.metric("Alerts", str(len(alerts)))

st.divider()

# ── CPU section ────────────────────────────────────────────

st.subheader("CPU")
c1, c2 = st.columns(2)

with c1:
    per_core = get_per_core_stats(interval=0.3)
    st.bar_chart({"Core Usage %": per_core})

with c2:
    load = get_load_averages()
    st.write(f"**Load Average**: {load[0]:.2f} / {load[1]:.2f} / {load[2]:.2f}  (1m / 5m / 15m)")
    top_cpu = get_top_cpu_processes(5)
    st.dataframe(
        [{"PID": p["pid"], "Name": p["name"], "CPU %": p["cpu_percent"]} for p in top_cpu],
        hide_index=True,
    )

# ── Memory section ─────────────────────────────────────────

st.subheader("Memory")
m1, m2 = st.columns(2)

with m1:
    st.write(f"**RAM**: {mem['used_gb']:.1f} / {mem['total_gb']:.1f} GB ({mem['percent']:.1f}%)")
    st.progress(mem["percent"] / 100)
    st.write(f"**Swap**: {swap['used_gb']:.1f} / {swap['total_gb']:.1f} GB ({swap['percent']:.1f}%)")
    if swap["total_gb"] > 0:
        st.progress(swap["percent"] / 100)

with m2:
    top_mem = get_top_memory_processes(5)
    st.dataframe(
        [{"PID": p["pid"], "Name": p["name"], "MB": p["memory_mb"], "%": p["percent"]} for p in top_mem],
        hide_index=True,
    )

# ── Disk section ───────────────────────────────────────────

st.subheader("Disk")
parts = get_all_partitions()
st.dataframe(
    [
        {
            "Mount": p["mountpoint"],
            "Device": p["device"],
            "FS": p["fstype"],
            "Used GB": p["used_gb"],
            "Total GB": p["total_gb"],
            "%": p["percent"],
        }
        for p in parts
    ],
    hide_index=True,
)

# ── Network section ────────────────────────────────────────

st.subheader("Network")
n1, n2 = st.columns(2)
with n1:
    st.write(f"**Sent**: {net['sent_mb']:.1f} MB  |  **Received**: {net['recv_mb']:.1f} MB")
    st.write(f"**Packets**: {net['packets_sent']:,} sent / {net['packets_recv']:,} recv")
with n2:
    conns = get_connections_count()
    st.write(f"**Connections**: {conns['total']}")
    if conns["by_status"]:
        st.json(conns["by_status"])

# ── Services section ───────────────────────────────────────

st.subheader("Services")
summary = services.get("summary", {})
st.write(f"Running: **{summary.get('running', 0)}** | "
         f"Stopped: **{summary.get('stopped', 0)}** | "
         f"Not found: **{summary.get('not_found', 0)}**")
st.dataframe(
    [
        {"Name": s["name"], "Status": s["status"], "PID": s.get("pid", "—"), "Uptime (s)": s.get("uptime_seconds", 0)}
        for s in svc_list
    ],
    hide_index=True,
)

# ── Alerts section ─────────────────────────────────────────

st.subheader("Active Alerts")
if alerts:
    for a in alerts:
        severity = a.get("severity", "info")
        icon = "🔴" if severity == "critical" else "🟡"
        st.warning(f"{icon} **[{severity.upper()}]** {a.get('message', '')}")
else:
    st.success("No active alerts")

# ── Trends section ─────────────────────────────────────────

st.subheader("Trends")
t1, t2 = st.columns(2)
with t1:
    cpu_trend = compute_trend("cpu", "cpu_percent", limit=30)
    if cpu_trend["samples"] > 0:
        st.write(f"**CPU**: avg={cpu_trend['avg']}%, min={cpu_trend['min']}%, "
                 f"max={cpu_trend['max']}%, direction={cpu_trend['trend']}")
    else:
        st.write("**CPU**: No trend data (enable polling)")
with t2:
    mem_trend = compute_trend("memory", "memory_percent", limit=30)
    if mem_trend["samples"] > 0:
        st.write(f"**Memory**: avg={mem_trend['avg']}%, min={mem_trend['min']}%, "
                 f"max={mem_trend['max']}%, direction={mem_trend['trend']}")
    else:
        st.write("**Memory**: No trend data (enable polling)")
