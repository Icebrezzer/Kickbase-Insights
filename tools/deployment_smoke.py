"""Read-only local deployment probe. Run python tools/deployment_smoke.py 8011 on the host."""
import sys
import time
from http.client import HTTPConnection, HTTPException

port = int(sys.argv[1])
deadline = time.monotonic() + 90
while True:
    try:
        for path in ("/api/health", "/api/ready"):
            conn = HTTPConnection("127.0.0.1", port, timeout=2)
            try:
                conn.request("GET", path)
                response = conn.getresponse()
                if response.status != 200 or response.headers.get_content_type() != "application/json":
                    raise RuntimeError(f"{path}: HTTP {response.status}, expected JSON 200")
            finally:
                conn.close()
        break
    except (OSError, HTTPException, RuntimeError) as error:
        if time.monotonic() >= deadline:
            raise SystemExit(f"Deployment probe failed at {path}: {error}") from error
        time.sleep(0.25)
print("API live and database ready")
