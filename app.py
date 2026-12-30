"""AI Usage Tracker: a local dashboard. Run it, and it opens in your browser."""
import json
import re
import subprocess
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import lmstudio

PORT = 8765
URL = f"http://127.0.0.1:{PORT}"
PAGE = Path(__file__).with_name("index.html")


def run(*command):
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


def gpu_percent(ioreg_output):
    """GPU use of the whole Mac; macOS gives no per-app figure without admin rights."""
    match = re.search(r'"Device Utilization %"=(\d+)', ioreg_output)
    return int(match[1]) if match else None


def snapshot():
    return {
        "computer": {
            "memory": int(run("sysctl", "-n", "hw.memsize")),
            "gpu": gpu_percent(run("ioreg", "-r", "-d", "1", "-c", "IOAccelerator")),
        },
        "lmstudio": lmstudio.snapshot(),
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        # Stops other websites from reading this through a rebound domain name
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return self.send_error(403)
        if self.path == "/":
            self.reply("text/html; charset=utf-8", PAGE.read_bytes())
        elif self.path == "/api/usage":
            self.reply("application/json", json.dumps(snapshot()).encode())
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


if __name__ == "__main__":
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"Port {PORT} is in use, so the tracker is probably already open: {URL}")
        webbrowser.open(URL)
    else:
        print(f"AI Usage Tracker is running at {URL}\nPress Control-C to stop it.")
        webbrowser.open(URL)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
