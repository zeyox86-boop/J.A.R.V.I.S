"""
J.A.R.V.I.S. AI - Real system indicators
========================================

Every value comes from the operating system. When a metric cannot be read,
it is reported as ``None`` and the UI displays "N/A" - never a made-up number.

Windows:  GlobalMemoryStatusEx (RAM), GetSystemTimes (CPU), GetTickCount64 (uptime)
Other:    /proc/meminfo, /proc/stat, /proc/uptime when available
"""
from __future__ import annotations

import ctypes
import os
import shutil
import socket
import sys
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SystemSnapshot:
    cpu_percent: float | None
    ram_percent: float | None
    ram_used_gb: float | None
    ram_total_gb: float | None
    disk_percent: float | None
    disk_free_gb: float | None
    uptime_s: float | None
    network_online: bool | None
    timestamp: float
    battery_percent: float | None = None
    battery_plugged: bool | None = None
    process_count: int | None = None


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


def _ft_to_int(ft: _FILETIME) -> int:
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


def _windows_ram() -> tuple[float, float, float] | None:
    """Return (percent, used_gb, total_gb)."""
    stat = _MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
    if not ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(stat)):
        return None
    total = stat.ullTotalPhys
    used = total - stat.ullAvailPhys
    return float(stat.dwMemoryLoad), used / 1024**3, total / 1024**3


def _linux_ram() -> tuple[float, float, float] | None:
    try:
        info = {}
        with open("/proc/meminfo", encoding="ascii") as fh:
            for line in fh:
                key, _, rest = line.partition(":")
                info[key] = int(rest.split()[0]) * 1024
        total = info["MemTotal"]
        avail = info.get("MemAvailable", info.get("MemFree", 0))
        used = total - avail
        return used / total * 100, used / 1024**3, total / 1024**3
    except (OSError, KeyError, ValueError):
        return None


class CpuSampler:
    """Computes CPU usage from the delta between two real samples."""

    def __init__(self) -> None:
        self._prev = self._raw()

    @staticmethod
    def _raw() -> tuple[int, int] | None:
        if sys.platform.startswith("win"):
            idle, kern, user = _FILETIME(), _FILETIME(), _FILETIME()
            if not ctypes.WinDLL("kernel32").GetSystemTimes(
                    ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
                return None
            i = _ft_to_int(idle)
            total = _ft_to_int(kern) + _ft_to_int(user)  # kernel includes idle
            return i, total
        try:
            with open("/proc/stat", encoding="ascii") as fh:
                parts = [int(x) for x in fh.readline().split()[1:]]
            idle = parts[3] + parts[4]
            return idle, sum(parts)
        except (OSError, ValueError, IndexError):
            return None

    def sample(self) -> float | None:
        cur = self._raw()
        prev = self._prev
        self._prev = cur
        if cur is None or prev is None:
            return None
        d_idle = cur[0] - prev[0]
        d_total = cur[1] - prev[1]
        if d_total <= 0:
            return None
        return max(0.0, min(100.0, (1 - d_idle / d_total) * 100))


def _uptime() -> float | None:
    if sys.platform.startswith("win"):
        ms = ctypes.WinDLL("kernel32").GetTickCount64()
        return ms / 1000.0
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError):
        return None


def network_online(timeout: float = 1.5) -> bool | None:
    """Real TCP reachability probe to a public DNS resolver (no data sent)."""
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=timeout):
            return True
    except OSError:
        return False


def _battery_and_processes() -> tuple[float | None, bool | None, int | None]:
    """Battery and process count from psutil. None when unavailable (never estimated)."""
    try:
        import psutil  # optional at runtime, listed in requirements
    except ImportError:
        return None, None, None
    battery, plugged = None, None
    try:
        info = psutil.sensors_battery()
        if info is not None:
            battery, plugged = float(info.percent), bool(info.power_plugged)
    except (OSError, AttributeError, NotImplementedError):
        pass
    try:
        procs = len(psutil.pids())
    except OSError:
        procs = None
    return battery, plugged, procs


class SystemMonitor:
    def __init__(self, disk_path: str | None = None) -> None:
        self.cpu = CpuSampler()
        self.disk_path = disk_path or (os.environ.get("SystemDrive", "C:") + "\\"
                                       if sys.platform.startswith("win") else "/")

    def snapshot(self, check_network: bool = False) -> SystemSnapshot:
        ram = _windows_ram() if sys.platform.startswith("win") else _linux_ram()
        disk = None
        try:
            usage = shutil.disk_usage(self.disk_path)
            disk = (usage.used / usage.total * 100, usage.free / 1024**3)
        except OSError:
            disk = None
        battery, plugged, procs = _battery_and_processes()
        return SystemSnapshot(
            battery_percent=battery,
            battery_plugged=plugged,
            process_count=procs,
            cpu_percent=self.cpu.sample(),
            ram_percent=ram[0] if ram else None,
            ram_used_gb=ram[1] if ram else None,
            ram_total_gb=ram[2] if ram else None,
            disk_percent=disk[0] if disk else None,
            disk_free_gb=disk[1] if disk else None,
            uptime_s=_uptime(),
            network_online=network_online() if check_network else None,
            timestamp=time.time(),
        )


def format_value(value: float | None, suffix: str = "%", digits: int = 0) -> str:
    if value is None:
        return "N/A"
    return f"{value:.{digits}f}{suffix}"
