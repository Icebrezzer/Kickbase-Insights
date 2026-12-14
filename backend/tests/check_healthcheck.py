"""Probe the CLI in a clean Python interpreter, without any installed dependencies."""
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MAIN = Path(__file__).resolve().parents[1] / "main.py"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.server.code == 0:
            time.sleep(3)
            return
        self.send_response(self.server.code if self.path == "/api/health" else 404)
        self.end_headers()


def check():
    env = {k: v for k, v in os.environ.items() if not k.lower().startswith("kbi_")}
    with tempfile.TemporaryDirectory() as folder:
        def run(expected, **settings):
            start = time.monotonic()
            result = subprocess.run([sys.executable, "-S", str(MAIN), "healthcheck"], cwd=folder,
                                    env={**env, **settings}, timeout=5)
            elapsed = time.monotonic() - start
            print(f"exit={result.returncode} wall={elapsed:.3f}s")
            assert result.returncode == expected

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            port = str(server.server_port)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            server.code = 200
            run(0, KBI_API__PORT=port, KBI_SYNC__CRON="invalid")
            run(0, KBI_API='{"port": ' + port + '}')
            Path(folder, ".env").write_text(f"KBI_API__PORT='{port}' # local")
            run(0)
            run(1, KBI_API__PORT="invalid")
            for server.code in [500, 302, 0]:
                run(1)
            server.shutdown()
        run(1)


if __name__ == "__main__":
    check()
