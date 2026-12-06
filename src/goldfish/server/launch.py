"""Starting the server and opening the browser."""

from __future__ import annotations

import socket
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from goldfish import __version__
from goldfish.data.cache import default_cache_dir
from goldfish.server.app import create_app
from goldfish.server.pages import web_page_built

DEFAULT_PORT = 8765


def _port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1" if host in ("0.0.0.0", "") else host, port)) == 0


def serve(
    host: str = "127.0.0.1",
    port: int = DEFAULT_PORT,
    open_browser: bool = True,
    cache_dir: str | None = None,
    offline: bool = False,
    scripts_dir: str | None = None,
    workers: int | None = None,
) -> int:
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '') else host}:{port}/"
    if _port_in_use(host, port):
        print(f"Something is already running at {url} (probably the app). Opening it.", file=sys.stderr)
        if open_browser:
            webbrowser.open(url)
        return 0
    allowed = ["127.0.0.1", "localhost"]
    if host not in ("127.0.0.1", "localhost"):
        print(f"WARNING: listening on {host}: anyone who can reach this machine can use the app.", file=sys.stderr)
        allowed = ["*"]
    app = create_app(Path(cache_dir) if cache_dir else None, offline, scripts_dir, allowed_hosts=allowed, workers=workers)
    if not web_page_built():
        print("note: this copy is missing the built page (src/goldfish/web): get the code again, or build it "
              "(cd web, npm install, npm run build). The API still works.", file=sys.stderr)
    print(f"mtg-goldfish {__version__} at {url}  (Ctrl+C to stop)", file=sys.stderr)
    if open_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0


def launch() -> None:
    """Entry point for the goldfish-app launcher (no console window): log to a file."""
    if sys.stdout is None or sys.stderr is None:
        log_dir = default_cache_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        log = open(log_dir / "app.log", "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - lives as long as the process
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
    serve()
