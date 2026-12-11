"""Year-end pack on Modal, as a demo that sleeps when nobody is using it.

NOT RUN ON MODAL. This file was written without the modal package or a Modal account to hand.
scripts/test_modal_file.py runs its logic against a stand-in for the modal package, which shows the
code here does what it says and nothing about how Modal itself behaves. Read deploy/README.md first.

    modal deploy deploy/modal_app.py

How it keeps data. The live database sits on the container's own disk, never on the volume: SQLite's
write-ahead files and a network volume are a poor match. A copy is taken to the volume every
CHECKPOINT_SECONDS while the data is changing, and once more when the container stops. A new
container starts from the latest copy. So:
  - a container that dies without warning loses up to CHECKPOINT_SECONDS of changes;
  - two containers at once would each start from the same copy and the last to save would win, which
    is why max_containers is 1 and why you stop the app before deploying a new version.
That is fine for a demo with invented data. It is not a home for real client records.
"""
import os
import pathlib
import shutil
import sqlite3
import subprocess
import threading
import time

import modal

APP_NAME = os.environ.get("YEP_MODAL_APP", "year-end-pack-demo")
PORT = int(os.environ.get("YEP_PORT", "8300"))
CHECKPOINT_SECONDS = int(os.environ.get("YEP_CHECKPOINT_SECONDS", "30"))
REPO = pathlib.Path(__file__).resolve().parent.parent                     # on your machine, where the image is built from
CODE = pathlib.Path(os.environ.get("YEP_CODE_DIR", "/srv"))               # inside the container
VOLUME_DIR = pathlib.Path(os.environ.get("YEP_VOLUME_DIR", "/data"))      # the volume: holds the copies
LIVE_DIR = pathlib.Path(os.environ.get("YEP_LIVE_DIR", "/tmp/year-end-pack"))   # container disk: holds the live database
PARTS = ["lib", "apps", "catalog", "products", "scripts"]                 # what the server reads at run time
PROXY_HOPS = os.environ.get("YEP_PROXY_HOPS", "0")                        # how many proxies Modal puts in front is not known to this file's author; see deploy/README.md
REGION = os.environ.get("YEP_MODAL_REGION")                               # for example "uk"; Modal charges more for a pinned region

app = modal.App(APP_NAME)
volume = modal.Volume.from_name(APP_NAME + "-data", create_if_missing=True)


def skip(path):
    return any(part in {"__pycache__", "dist", "data"} for part in pathlib.Path(path).parts)


image = modal.Image.debian_slim(python_version="3.13").apt_install("poppler-utils", "tesseract-ocr").pip_install("pypdf==6.17.0")
for part in PARTS:
    image = image.add_local_dir(str(REPO / part), str(CODE / part), ignore=skip)


def stamp(path):
    """Changes when the database changes: size and time of the file and of its write-ahead file."""
    out = []
    for p in (path, pathlib.Path(str(path) + "-wal")):
        out.append((p.stat().st_size, p.stat().st_mtime_ns) if p.exists() else None)
    return tuple(out)


def checkpoint(live, saved):
    """Copy the live database to the volume in one consistent piece, check it, then swap it in."""
    part = saved.with_suffix(".part")
    part.unlink(missing_ok=True)
    source, target = sqlite3.connect(str(live), timeout=30), sqlite3.connect(str(part))
    try:
        with target:
            source.backup(target)
        ok = target.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        source.close()
        target.close()
    if ok != "ok":
        part.unlink(missing_ok=True)
        raise RuntimeError("the copy failed its integrity check; the earlier copy is kept")
    os.replace(part, saved)
    volume.commit()


@app.cls(image=image, volumes={str(VOLUME_DIR): volume}, min_containers=0, buffer_containers=0, max_containers=1, scaledown_window=300,
         **({"region": REGION} if REGION else {}))
@modal.concurrent(max_inputs=100)
class Web:
    @modal.enter()
    def restore(self):
        self.live, self.saved = LIVE_DIR / "app.db", VOLUME_DIR / "app.db"
        LIVE_DIR.mkdir(parents=True, exist_ok=True)
        for old in LIVE_DIR.glob("app.db*"):
            old.unlink()
        if self.saved.exists():
            shutil.copyfile(self.saved, self.live)
        self.seen, self.stop, self.proc = (stamp(self.live) if self.live.exists() else None), threading.Event(), None
        threading.Thread(target=self.keep_saving, daemon=True).start()
        print(f"step=modal_restore from_copy={self.saved.exists()} live={self.live}", flush=True)

    def keep_saving(self):
        while not self.stop.wait(CHECKPOINT_SECONDS):
            self.save_if_changed()

    def save_if_changed(self):
        if not self.live.exists():
            return False
        now = stamp(self.live)
        if now == self.seen:
            return False
        try:
            checkpoint(self.live, self.saved)
        except Exception as error:                       # try again next time round; the earlier copy is untouched
            print(f"step=modal_checkpoint status=fail error={error}", flush=True)
            return False
        self.seen = now
        print(f"step=modal_checkpoint status=done bytes={self.saved.stat().st_size}", flush=True)
        return True

    @modal.web_server(PORT, startup_timeout=60)
    def serve(self):
        # --secure-cookies because Modal's address is HTTPS. Email stays as set in products/ai-accountant/product.json (off).
        self.proc = subprocess.Popen(["python3", str(CODE / "apps" / "accountant" / "server.py"), "--host", "0.0.0.0", "--port", str(PORT),
                                      "--db", str(self.live), "--secure-cookies", "--proxy-hops", PROXY_HOPS])

    @modal.exit()
    def save(self):
        self.stop.set()
        if self.proc:                                    # stop taking changes, then take the last copy
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.save_if_changed()
