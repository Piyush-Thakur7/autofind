#!/usr/bin/env python3
"""
Collect non-identifying local hardware and CLI runtime metadata so /autofind
only recommends free tools that fit the user's machine specs.
Writes strictly to ~/.autofind/machine-profile.json.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import pathlib
import platform
import shutil
import subprocess


def detect_ram_gb() -> float | None:
    system = platform.system().lower()
    if system == "windows":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return round(stat.ullTotalPhys / (1024**3), 1)
        except Exception:
            return None
    elif system == "linux":
        try:
            for line in pathlib.Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return round(kb / (1024**2), 1)
        except Exception:
            return None
    elif system == "darwin":
        try:
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip()
            return round(int(out) / (1024**3), 1)
        except Exception:
            return None
    return None


def detect_free_disk_gb() -> float | None:
    try:
        usage = shutil.disk_usage(pathlib.Path.home())
        return round(usage.free / (1024**3), 1)
    except Exception:
        return None


def detect_runtimes() -> list[str]:
    candidates = ["git", "gh", "node", "npm", "npx", "python", "python3", "uv", "rg", "docker"]
    found = [cmd for cmd in candidates if shutil.which(cmd) is not None]
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description="Write local machine spec profile.")
    parser.add_argument(
        "--out",
        type=pathlib.Path,
        default=pathlib.Path.home() / ".autofind" / "machine-profile.json",
        help="Output JSON path (default: ~/.autofind/machine-profile.json).",
    )
    args = parser.parse_args()

    profile = {
        "schemaVersion": 1,
        "os": platform.system().lower(),
        "arch": platform.machine().lower(),
        "cpuCores": os.cpu_count() or 1,
        "ramGB": detect_ram_gb(),
        "freeDiskGB": detect_free_disk_gb(),
        "runtimes": detect_runtimes(),
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(profile, indent=2), encoding="utf-8")
    print(f"Saved machine profile -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
