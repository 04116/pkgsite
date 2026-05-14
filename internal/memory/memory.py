"""Python port of internal/memory/memory.go.

Collects memory information from /proc, /sys/fs/cgroup, and the Python
process. Mirrors:

- ReadRuntimeStats() -> dict (analogue of runtime.MemStats)
- ReadSystemStats() -> SystemStats / err
- ReadProcessStats() -> ProcessStats / err
- ReadCgroupStats() -> dict / err
- Format(m) -> human-readable string
"""
from __future__ import annotations

import os
import resource
from dataclasses import dataclass
from typing import Dict, Optional, Tuple


@dataclass
class SystemStats:
    Total: int = 0
    Free: int = 0
    Available: int = 0
    Used: int = 0
    Buffers: int = 0
    Cached: int = 0


@dataclass
class ProcessStats:
    VSize: int = 0
    RSS: int = 0


def ReadRuntimeStats() -> Dict[str, int]:
    """Convenience analogue of runtime.ReadMemStats.

    Python doesn't expose a true Go-style MemStats. This returns a dict
    with the fields most callers actually look at: HeapAlloc (process RSS
    as a stand-in), Sys (process VSize), and NumGC (a count from gc).
    """
    import gc
    rss = 0
    vsize = 0
    try:
        ps, _ = ReadProcessStats()
        rss = ps.RSS
        vsize = ps.VSize
    except Exception:
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    return {
        "Alloc": rss,
        "HeapAlloc": rss,
        "Sys": vsize,
        "NumGC": sum(gc.get_count()),
    }


def ReadSystemStats() -> Tuple[SystemStats, Optional[BaseException]]:
    sms = SystemStats()
    try:
        with open("/proc/meminfo", "r") as f:
            for line in f:
                words = line.split()
                if len(words) < 3 or words[2] != "kB":
                    continue
                try:
                    val_b = int(words[1]) * 1024
                except ValueError:
                    continue
                key = words[0]
                if key == "MemTotal:":
                    sms.Total = val_b
                elif key == "MemFree:":
                    sms.Free = val_b
                elif key == "MemAvailable:":
                    sms.Available = val_b
                elif key == "Buffers:":
                    sms.Buffers = val_b
                elif key == "Cached:":
                    sms.Cached = val_b
    except OSError as e:
        return SystemStats(), e
    sms.Used = sms.Total - sms.Free - sms.Buffers - sms.Cached
    return sms, None


def ReadProcessStats() -> Tuple[ProcessStats, Optional[BaseException]]:
    try:
        with open("/proc/self/stat", "r") as f:
            data = f.read()
    except OSError as e:
        return ProcessStats(), e
    # /proc/<pid>/stat: comm field is wrapped in parentheses and may contain
    # spaces, so split by the closing paren first.
    try:
        rparen = data.rfind(")")
        rest = data[rparen + 2:].split()
        # After comm and state, fields per `man proc` start at index 0 of `rest`.
        # vsize is field 23 (1-indexed in the man page, starting AFTER pid+comm).
        # In our `rest`, that maps to index 20; rss is index 21.
        vsize = int(rest[20])
        rss = int(rest[21])
    except (ValueError, IndexError) as e:
        return ProcessStats(), e
    page_size = 4 * 1024
    return ProcessStats(VSize=vsize, RSS=rss * page_size), None


def _read_uint_file(path: str) -> Tuple[int, Optional[BaseException]]:
    try:
        with open(path, "r") as f:
            return int(f.read().strip()), None
    except (OSError, ValueError) as e:
        return 0, e


def ReadCgroupStats() -> Tuple[Dict[str, int], Optional[BaseException]]:
    cgroup_dir = "/sys/fs/cgroup/memory"
    m: Dict[str, int] = {}

    limit, err = _read_uint_file(os.path.join(cgroup_dir, "memory.limit_in_bytes"))
    if err is not None:
        return {}, err
    m["limit"] = limit

    usage, err = _read_uint_file(os.path.join(cgroup_dir, "memory.usage_in_bytes"))
    if err is not None:
        return {}, err
    m["usage"] = usage

    try:
        with open(os.path.join(cgroup_dir, "memory.stat"), "r") as f:
            for line in f:
                fs = line.split()
                if len(fs) != 2:
                    return {}, ValueError(f"memory.stat: {line!r}: not two fields")
                try:
                    m[fs[0]] = int(fs[1])
                except ValueError as e:
                    return {}, e
    except OSError as e:
        return {}, e

    working_set = m.get("usage", 0)
    tif = m.get("total_inactive_file", 0)
    working_set = 0 if tif > working_set else working_set - tif
    m["workingSet"] = working_set
    m["trueRSS"] = m.get("rss", 0) + m.get("mapped_file", 0)
    return m, None


def Format(m: int) -> str:
    Ki = 1024
    if m < Ki:
        return f"{m} B"
    if m < Ki * Ki:
        return f"{m / Ki:.2f} K"
    if m < Ki * Ki * Ki:
        return f"{m / (Ki * Ki):.2f} M"
    return f"{m / (Ki * Ki * Ki):.2f} G"
