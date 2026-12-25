"""Figures of the machine the server runs on, for the Hardware tab of the dashboard. Read from
/proc and /sys, so it needs no package; what a system does not offer is left out."""
from __future__ import annotations

import os
import platform
import shutil
import sys


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip("\x00\n ")
    except OSError:
        return ""


def collect(data_dir: str) -> dict:
    out: dict = {"host": platform.node(), "machine": platform.machine(), "kernel": platform.release(),
                 "python": sys.version.split()[0], "cpus": os.cpu_count() or 0}
    out["model"] = _read("/proc/device-tree/model") or _read("/sys/devices/virtual/dmi/id/product_name")
    for line in _read("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            out["os"] = line.split("=", 1)[1].strip('"')
    try:
        out["load"] = [round(x, 2) for x in os.getloadavg()]
    except OSError:
        pass
    temp = _read("/sys/class/thermal/thermal_zone0/temp")
    if temp.lstrip("-").isdigit():
        out["cpu_temp"] = round(int(temp) / 1000, 1)
    mem = {}
    for line in _read("/proc/meminfo").splitlines():
        key, _, value = line.partition(":")
        if key in ("MemTotal", "MemAvailable") and value.split():
            mem[key] = int(value.split()[0]) * 1024
    if len(mem) == 2:
        out["memory"] = {"total": mem["MemTotal"], "available": mem["MemAvailable"]}
    for line in _read("/proc/self/status").splitlines():
        if line.startswith("VmRSS:"):
            out["server_memory"] = int(line.split()[1]) * 1024
    uptime = _read("/proc/uptime").split()
    if uptime:
        out["uptime"] = int(float(uptime[0]))
    try:
        disk = shutil.disk_usage(data_dir)
        out["disk"] = {"total": disk.total, "free": disk.free}
    except OSError:
        pass
    throttled = _read("/sys/devices/platform/soc/soc:firmware/get_throttled")      # Raspberry Pi: under-voltage
    if throttled:
        try:
            out["undervoltage"] = bool(int(throttled, 16) & 0x1)
        except ValueError:
            pass
    return out
