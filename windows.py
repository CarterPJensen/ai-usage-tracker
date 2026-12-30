"""Reads this PC's memory, GPU and LM Studio processes on Windows, with nothing to install. Read-only."""
import ctypes
import os
import re
import time
from ctypes import wintypes

LM_STUDIO = "lm studio.exe"
PDH_FMT_DOUBLE = 0x200
PDH_MORE_DATA = 0x800007D2
previous_cpu = {}  # pid: (time read, CPU seconds used so far)
query = None
counters = {}


class ProcessEntry(ctypes.Structure):  # PROCESSENTRY32W
    _fields_ = [
        ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
        ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
        ("ppid", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
        ("name", wintypes.WCHAR * 260),
    ]


class MemoryCounters(ctypes.Structure):  # PROCESS_MEMORY_COUNTERS
    _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in (
            "peak_resident", "resident", "peak_paged", "paged", "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile")
    ]


class MemoryStatus(ctypes.Structure):  # MEMORYSTATUSEX
    _fields_ = [("size", wintypes.DWORD), ("load", wintypes.DWORD)] + [
        (name, ctypes.c_uint64) for name in (
            "total", "free", "total_page", "free_page", "total_virtual", "free_virtual", "extended")
    ]


class CounterItem(ctypes.Structure):  # PDH_FMT_COUNTERVALUE_ITEM_W
    _fields_ = [("name", wintypes.LPWSTR), ("status", wintypes.DWORD), ("value", ctypes.c_double)]


def app_processes(rows):
    """LM Studio and its direct children, from [(pid, parent pid, name)]."""
    roots = {pid for pid, _, name in rows if name.lower() == LM_STUDIO}
    return [
        {"pid": pid, "worker": pid not in roots}
        for pid, ppid, _ in rows
        if pid in roots or ppid in roots
    ]


def busiest_engine(usage):
    """GPU percent as Task Manager counts it: the busiest engine, added up over all processes."""
    engines = {}
    for name, percent in usage.items():
        engine = re.sub(r"^pid_\d+_", "", name)
        engines[engine] = engines.get(engine, 0) + percent
    return min(max(engines.values()), 100) if engines else None


def gpu_memory_by_pid(usage):
    result = {}
    for name, used in usage.items():
        match = re.match(r"pid_(\d+)_", name)
        if match:
            result[int(match[1])] = result.get(int(match[1]), 0) + used
    return result


def kernel():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = k.OpenProcess.restype = wintypes.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
    k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD]
    k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(ctypes.c_uint64)] * 4
    return k


def all_processes(k):
    snapshot = k.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if snapshot == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    entry, rows = ProcessEntry(size=ctypes.sizeof(ProcessEntry)), []
    try:
        more = k.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            rows.append((entry.pid, entry.ppid, entry.name))
            more = k.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        k.CloseHandle(snapshot)
    return rows


def usage_of(k, pid):
    """(bytes of RAM, CPU percent of one core since the last call), or zeros if it has exited."""
    handle = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return 0, 0
    try:
        memory = MemoryCounters(size=ctypes.sizeof(MemoryCounters))
        k.K32GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.size)
        created, ended, system, user = (ctypes.c_uint64() for _ in range(4))
        k.GetProcessTimes(handle, *(ctypes.byref(t) for t in (created, ended, system, user)))
    finally:
        k.CloseHandle(handle)
    now, used = time.monotonic(), (system.value + user.value) / 1e7  # counted in 100 ns
    before, used_before = previous_cpu.get(pid, (now, used))
    previous_cpu[pid] = now, used
    return memory.resident, max(used - used_before, 0) / (now - before) * 100 if now > before else 0


def read_counters():
    """{"engine" or "memory": {instance name: value}} from Windows' own GPU counters."""
    global query
    pdh = ctypes.WinDLL("pdh")
    if query is None:
        opened = wintypes.HANDLE()
        if pdh.PdhOpenQueryW(None, None, ctypes.byref(opened)):
            return {"engine": {}, "memory": {}}
        for key, path in (("engine", r"\GPU Engine(*)\Utilization Percentage"),
                          ("memory", r"\GPU Process Memory(*)\Dedicated Usage")):
            counter = wintypes.HANDLE()
            if not pdh.PdhAddEnglishCounterW(opened, path, None, ctypes.byref(counter)):
                counters[key] = counter
        query = opened
    pdh.PdhCollectQueryData(query)
    return {key: read_counter(pdh, counters.get(key)) for key in ("engine", "memory")}


def read_counter(pdh, counter):
    size, count = wintypes.DWORD(0), wintypes.DWORD(0)
    args = counter, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count)
    if counter is None or pdh.PdhGetFormattedCounterArrayW(*args, None) & 0xFFFFFFFF != PDH_MORE_DATA:
        return {}
    buffer = ctypes.create_string_buffer(size.value)
    if pdh.PdhGetFormattedCounterArrayW(*args, buffer):
        return {}
    items = ctypes.cast(buffer, ctypes.POINTER(CounterItem))
    return {items[i].name: items[i].value for i in range(count.value) if items[i].status in (0, 1)}


def gpu_memory_total():
    """Bytes on the biggest graphics card, or None."""
    import winreg
    sizes = []
    display = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    for i in range(16):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"{display}\{i:04}") as key:
                sizes.append(winreg.QueryValueEx(key, "HardwareInformation.qwMemorySize")[0])
        except OSError:
            pass
    return max(sizes, default=None)


def measure():
    """The same readings as a Mac, plus graphics memory, which a PC keeps apart from RAM."""
    k = kernel()
    status = MemoryStatus(size=ctypes.sizeof(MemoryStatus))
    k.GlobalMemoryStatusEx(ctypes.byref(status))
    gpu = read_counters()
    on_gpu = gpu_memory_by_pid(gpu["memory"])
    found = app_processes(all_processes(k))
    for p in found:
        p["ram"], p["cpu"] = usage_of(k, p["pid"])
        p["memory"] = p["ram"] + on_gpu.get(p["pid"], 0)
    for gone in set(previous_cpu) - {p["pid"] for p in found}:
        del previous_cpu[gone]
    return {
        "computer": {"name": "PC", "memory": status.total, "gpu": busiest_engine(gpu["engine"]),
                     "gpu_memory": gpu_memory_total()},
        "lmstudio": {
            "processes": found,
            "memory": sum(p["ram"] for p in found),
            "gpu_memory": sum(on_gpu.get(p["pid"], 0) for p in found),
            "cpu": sum(p["cpu"] for p in found) / os.cpu_count(),
        },
    }
