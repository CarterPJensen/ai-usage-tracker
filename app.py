"""AI Usage Tracker: a local dashboard. Run it, and it opens in your browser."""
import errno
import json
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import history
import lmstudio
import windows

PORT = 8765
URL = f"http://127.0.0.1:{PORT}"
PAGE = Path(__file__).with_name("index.html")
ICON = Path(__file__).with_name("icon.png")
RANGES = {"300", "3600", "86400", "604800", "2592000"}  # seconds: 5 minutes to 30 days
WINDOWS = sys.platform == "win32"
save_error = None
latest = 0, None  # when it was measured, and the readings
measuring = threading.Lock()


def run(*command):
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


def gpu_percent(ioreg_output):
    """GPU use of the whole Mac; macOS gives no per-app figure without admin rights."""
    match = re.search(r'"Device Utilization %"=(\d+)', ioreg_output)
    return int(match[1]) if match else None


def allowed_host(host):
    """This computer, or its private name when Tailscale passes on a request from your other devices.

    Checking stops other websites from reading this through a rebound domain name.
    """
    return host in (f"127.0.0.1:{PORT}", f"localhost:{PORT}") or host.split(":")[0].endswith(".ts.net")


def computer():
    return {
        "name": "Mac",
        "memory": int(run("sysctl", "-n", "hw.memsize")),
        "gpu": gpu_percent(run("ioreg", "-r", "-d", "1", "-c", "IOAccelerator")),
    }


def measure():
    """{"computer": ..., "lmstudio": ...}, shared for a second: Windows needs time between two readings."""
    global latest
    with measuring:
        if time.monotonic() - latest[0] > 1 or latest[1] is None:
            readings = windows.measure() if WINDOWS else {"computer": computer(), "lmstudio": lmstudio.measure()}
            latest = time.monotonic(), readings
        return latest[1]


def snapshot():
    now = measure()
    return {"computer": now["computer"], "lmstudio": lmstudio.snapshot(now["lmstudio"]), "save_error": save_error}


def record_forever():
    global save_error
    while True:
        try:
            now = measure()
            machine, lm = now["computer"], now["lmstudio"]
            gpu_memory = machine.get("gpu_memory")
            history.save({
                ("computer", "gpu"): machine["gpu"],
                ("lmstudio", "memory"): lm["memory"] / machine["memory"] * 100,
                ("lmstudio", "gpu_memory"): lm["gpu_memory"] / gpu_memory * 100 if gpu_memory else None,
                ("lmstudio", "cpu"): lm["cpu"],
            })
            save_error = None
        except Exception as e:  # keep recording after a passing failure; the page shows it
            save_error = str(e)
        time.sleep(history.INTERVAL)


class Server(ThreadingHTTPServer):
    allow_reuse_address = not WINDOWS  # on Windows this would let two trackers share the port


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not allowed_host(self.headers.get("Host", "")):
            return self.send_error(403)
        if self.path == "/":
            self.reply("text/html; charset=utf-8", PAGE.read_bytes())
        elif self.path == "/icon.png":
            self.reply("image/png", ICON.read_bytes())
        elif self.path == "/api/usage":
            self.reply("application/json", json.dumps(snapshot()).encode())
        elif self.path.startswith("/api/history/") and self.path[13:] in RANGES:
            self.reply("application/json", json.dumps(history.read(int(self.path[13:]))).encode())
        else:
            self.send_error(404)

    def reply(self, content_type, body):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def stop_with_app(server):
    """The Mac app holds our input open, so its end means the app has quit."""
    sys.stdin.read()
    server.shutdown()


def windows_window():
    """Shows the dashboard in a window of its own, and returns when it is closed."""
    edge = Path(os.environ["ProgramFiles(x86)"], "Microsoft/Edge/Application/msedge.exe")
    # A separate profile keeps this apart from open Edge windows, so Edge ends with the window
    subprocess.run([edge, f"--app={URL}", f"--user-data-dir={history.FOLDER / 'window'}",
                    "--no-first-run", "--disable-background-mode"])


if __name__ == "__main__":
    in_app = "--app" in sys.argv  # started by the Mac app, which has its own window
    packaged = getattr(sys, "frozen", False)  # the Windows app
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError as e:
        if e.errno != errno.EADDRINUSE:
            raise
        print(f"Port {PORT} is in use, so the tracker is probably already open: {URL}")
        if packaged:
            windows_window()
        elif not in_app:
            webbrowser.open(URL)
    else:
        print(f"AI Usage Tracker is running at {URL}\nPress Control-C to stop it.")
        if in_app:
            threading.Thread(target=stop_with_app, args=(server,), daemon=True).start()
        elif not packaged:
            webbrowser.open(URL)
        threading.Thread(target=record_forever, daemon=True).start()
        if packaged:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            windows_window()
            sys.exit()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
