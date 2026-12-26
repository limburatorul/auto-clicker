"""The updater against a fake release feed on 127.0.0.1:  .venv\\Scripts\\python test_update.py
Nothing real is touched: a temporary %APPDATA%, a temporary "exe", and no process is ever started."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

temp = tempfile.TemporaryDirectory()
os.environ["APPDATA"] = temp.name  # before the import: store reads it there
import autoclicker as app  # noqa: E402

OLD, NEW = b"old exe" * 100, b"new exe" * 200
asked = []
served = {"file": NEW, "sha": hashlib.sha256(NEW).hexdigest(), "status": 200}


class Feed(BaseHTTPRequestHandler):
    def do_GET(self):
        asked.append(self.path)
        if self.path == "/latest":
            status, body = 200, json.dumps({"tag_name": "v9.9.9", "body": "## 9.9.9\n\n- **Faster** `clicks`.\n", "assets": [
                {"name": "Auto Clicker.exe", "size": len(NEW), "digest": "sha256:" + served["sha"],
                 "browser_download_url": url + "/exe"}]}).encode()
        else:
            status, body = served["status"], served["file"]
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Feed)
url = f"http://127.0.0.1:{server.server_port}"
threading.Thread(target=server.serve_forever, daemon=True).start()
app.RELEASES = url + "/latest"
exe = os.path.join(temp.name, "Auto Clicker.exe")
started = []
subprocess.Popen = lambda args, **kw: started.append((args[0], kw["env"]["PYINSTALLER_RESET_ENVIRONMENT"]))


def read(path):
    with open(path, "rb") as f:
        return f.read()


def fresh(**change):
    served.update({"file": NEW, "sha": hashlib.sha256(NEW).hexdigest(), "status": 200}, **change)
    app._waiting = None
    asked.clear()
    for path in (exe, exe + ".old", exe + ".part"):
        app._remove(path)
    with open(exe, "wb") as f:
        f.write(OLD)


# run from source (and so the Store copy): nothing is even asked
fresh()
assert app.update_in_place() is None and not asked
app._exe = lambda: exe

# found: downloaded without a question, checked, swapped in
assert app.update_in_place() == "9.9.9"
assert read(exe) == NEW and read(exe + ".old") == OLD and not os.path.exists(exe + ".part")
assert app._waiting[1] == "Faster clicks."
# a second check downloads nothing
asked.clear()
assert app.update_in_place() == "9.9.9" and not asked
# after a restart the file already there is used, not fetched again
app._waiting = None
assert app.update_in_place() == "9.9.9" and asked == ["/latest"]
# pressing Install starts it, as a new program
assert app.start_new() and started == [(exe, "1")]

# changed after the download: not run, the old one is back
fresh()
assert app.update_in_place() == "9.9.9"
with open(exe, "r+b") as f:
    f.write(b"X")
started.clear()
assert not app.start_new() and not started
assert read(exe) == OLD and app._waiting is None
assert app.update_in_place() == "9.9.9" and read(exe) == NEW  # and downloaded again

# wrong checksum, or cut off: deleted, nothing offered, nothing swapped
for change in ({"sha": "0" * 64}, {"file": NEW[:50]}, {"status": 500}):
    fresh(**change)
    assert app.update_in_place() is None and not app.start_new(), change
    assert read(exe) == OLD and not os.path.exists(exe + ".part"), change
    # tried again at the next check
    served.update({"file": NEW, "sha": hashlib.sha256(NEW).hexdigest(), "status": 200})
    assert app.update_in_place() == "9.9.9", change

# two checks never download at once
fresh()
with app._updating:
    assert app.update_in_place() is None and not asked

# the window: a bar at its bottom, nothing floating; "Later" keeps an entry
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # nothing of this reaches the screen
from PySide6.QtWidgets import QApplication  # noqa: E402

app.winapi.register_hotkey = lambda *a: True
app.winapi.apply_acrylic = lambda *a: None
app.AutoClicker._check_update = lambda self: None
qt = QApplication([])
app._waiting = ("9.9.9", "Faster clicks.", 0, "")


def floating():
    return [w for w in qt.topLevelWidgets() if w.isVisible() and w is not window]


window = app.AutoClicker()
window.show()
window._on_updated("")
assert window.update_bar.isHidden() and window.update_btn.isHidden()
window._on_updated("9.9.9")
window._on_updated("9.9.9")
assert not floating() and window.update_bar.isVisible() and window.update_btn.isHidden()
assert window.update_title.text() == "Version 9.9.9 is ready" and window.update_note.text() == "Faster clicks."
window.update_later.click()
assert window.update_bar.isHidden() and window.update_btn.isVisible()
assert window.update_btn.text() == "Install version 9.9.9"
window._on_updated("9.9.9")  # the next check: still folded
assert window.update_bar.isHidden() and not floating()
window._on_updated("9.9.10")  # a newer version: whole again
assert window.update_bar.isVisible() and window.update_btn.isHidden()
window.close()

window = app.AutoClicker()  # not on screen, as when minimized: still nothing floats, the bar waits in the window
window._on_updated("9.9.9")
assert not floating() and not window.update_bar.isHidden()

# a short screen: the extras make way and the button stays on it
from PySide6.QtCore import QRect  # noqa: E402

short = app.AutoClicker()
short.screen = lambda: type("Screen", (), {"availableGeometry": lambda self: QRect(0, 0, 1280, 720)})()
short.show()
short._on_updated("9.9.9")
assert short.works.isHidden() and short.height() <= 720
assert short.update_bar.geometry().bottom() < short.height()
short.close()

server.shutdown()
temp.cleanup()
print("update tests: all pass")
