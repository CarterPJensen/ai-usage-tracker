"""Reads LM Studio's models, and its resource use on a Mac. Read-only."""
import ctypes
import json
import os
import subprocess
import urllib.request

API = "http://127.0.0.1:1234/api/v1/models"
# shortcut: finds the desktop app only, add the headless service's process if it is ever used
APP = "/LM Studio.app/Contents/MacOS/LM Studio"


def fetch_models():
    with urllib.request.urlopen(API, timeout=3) as r:
        return json.load(r)["models"]


def process_memory(pid):
    """Bytes of memory a process uses, or 0 if it has exited."""
    # struct rusage_info_v0: a 16-byte uuid, then eleven uint64 fields
    info = (ctypes.c_uint64 * 13)()
    if ctypes.CDLL(None).proc_pid_rusage(pid, 0, ctypes.byref(info)):
        return 0
    resident, footprint = info[8], info[9]
    # GGUF models are mapped files that footprint leaves out; MLX models sit in
    # GPU memory that resident undercounts. The larger one is the real load.
    return max(resident, footprint)


def app_processes(ps_output):
    """LM Studio and its direct children, from `ps -axo pid=,ppid=,%cpu=,comm=`."""
    rows = [line.split(None, 3) for line in ps_output.splitlines()]
    roots = {r[0] for r in rows if r[3].endswith(APP)}
    return [
        {"pid": int(pid), "cpu": float(cpu), "worker": ppid in roots and " Helper" not in name}
        for pid, ppid, cpu, name in rows
        if pid in roots or ppid in roots
    ]


def match_memory(sizes, worker_memory):
    """Memory for each loaded model, given the models' file sizes.

    LM Studio runs one process per loaded model but doesn't say which is which,
    so the biggest model gets the biggest process.
    shortcut: can swap two models of similar size, use process ids if the API adds them
    """
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i])
    result = [None] * len(sizes)
    for i, memory in zip(order, sorted(worker_memory, reverse=True)):
        result[i] = memory
    return result


def measure():
    """LM Studio's processes, and its total memory in bytes and CPU in percent."""
    ps = subprocess.run(
        ["ps", "-axo", "pid=,ppid=,%cpu=,comm="], capture_output=True, text=True, check=True
    ).stdout
    processes = app_processes(ps)
    for p in processes:
        p["memory"] = process_memory(p["pid"])
    return {
        "processes": processes,
        "memory": sum(p["memory"] for p in processes),
        # ps counts 100% per core; this is the share of the whole computer
        "cpu": sum(p["cpu"] for p in processes) / os.cpu_count(),
    }


def snapshot(usage):
    """The models, matched with the readings from measure()."""
    processes = usage["processes"]
    error = None
    try:
        raw = fetch_models()
    except (OSError, ValueError, KeyError) as e:
        raw, error = [], str(e)

    models = []
    for m in raw:
        base = {
            "name": m.get("display_name") or m["key"],
            "type": m.get("type"),
            "format": m.get("format"),
            "quantization": (m.get("quantization") or {}).get("name"),
            "params": m.get("params_string"),
            "disk": m.get("size_bytes") or 0,
            "max_context": m.get("max_context_length"),
            "loaded": False,
        }
        # The same model can be loaded more than once; each copy uses its own memory.
        copies = m.get("loaded_instances") or []
        for copy in copies:
            context = (copy.get("config") or {}).get("context_length")
            models.append({**base, "loaded": True, "context": context})
        if not copies:
            models.append(base)

    loaded = [m for m in models if m["loaded"]]
    memory = match_memory([m["disk"] for m in loaded], [p["memory"] for p in processes if p["worker"]])
    for m, used in zip(loaded, memory):
        m["memory"] = used
    models.sort(key=lambda m: (not m["loaded"], -m["disk"]))

    return {
        "running": bool(processes),
        "error": error,
        "memory": usage["memory"],
        "gpu_memory": usage.get("gpu_memory"),
        "cpu": usage["cpu"],
        "models": models,
    }
