"""Windows launcher. Open an existing local instance or serve on loopback."""

from http.client import HTTPConnection
import json
from pathlib import Path
import sys
import threading
import time
import webbrowser

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
PORT = 8765


def running(port):
    conn = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.request("GET", "/v1/version")
        response = conn.getresponse()
        return (
            response.status == 200
            and json.loads(response.read(2048)).get("version") == "0.4.0"
        )
    except (ValueError, AttributeError):
        return False
    except OSError:
        return None
    finally:
        conn.close()


def open_when_ready():
    for _ in range(40):
        if running(PORT):
            webbrowser.open(URL)
            return
        time.sleep(0.25)


if __name__ == "__main__":
    for PORT in (8765, 8766, 8767, 8768):
        status = running(PORT)
        if status is not False:
            break
    else:
        sys.exit("Ports 8765–8768 are occupied. Run taoshield serve --port 8769.")
    URL = f"http://127.0.0.1:{PORT}/"
    if status:
        webbrowser.open(URL)
    else:
        threading.Thread(target=open_when_ready, daemon=True).start()
        uvicorn.run("taoshield.api:app", host="127.0.0.1", port=PORT, access_log=False)
