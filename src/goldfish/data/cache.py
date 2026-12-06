"""Where downloaded data is cached, and the download steps Scryfall and
Commander Spellbook share.

Each source keeps one raw file, refreshed at most once a day, and a compact
index built from it. Loading is cache first: a copy of any age is used when a
refresh is not wanted or fails, and the reason is kept so it can be shown."""

from __future__ import annotations

import gzip
import json
import os
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from goldfish import __version__

# Sent with every request. Generic on purpose: it names the tool, never the person using it.
USER_AGENT = f"mtg-goldfish/{__version__} (deck analysis)"
REFRESH_SECONDS = 24 * 60 * 60


def default_cache_dir() -> Path:
    env = os.environ.get("GOLDFISH_CACHE")
    if env:
        return Path(env)
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "mtg-goldfish"
    return Path.home() / ".cache" / "mtg-goldfish"


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def is_fresh(path: Path) -> bool:
    """Downloaded less than a day ago."""
    return path.exists() and time.time() - path.stat().st_mtime < REFRESH_SECONDS


def open_url(url: str, headers: dict | None = None, timeout: float = 60):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    return urllib.request.urlopen(request, timeout=timeout)


def save_stream(resp, dest: Path) -> None:
    """Write a response to dest through a temporary file, so a broken download never replaces a good copy."""
    tmp = dest.with_suffix(dest.suffix + ".part")
    with open(tmp, "wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)
    tmp.replace(dest)


def read_json_gz(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def write_json_gz(path: Path, data: dict) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))


@dataclass
class RawFile:
    """The raw file to build from, and why it is older than wanted, if it is."""

    path: Path
    stale_reason: str | None = None


def raw_file(raw: Path, refresh_fn: Callable[[bool], Path], refresh: bool, force: bool, label: str) -> RawFile:
    """The raw download to use. With refresh off nothing is downloaded and a
    missing file raises FileNotFoundError. With refresh on, a copy less than a
    day old is used as is; otherwise refresh_fn downloads, and if that fails an
    older copy is used and the failure kept as stale_reason."""
    if not refresh:
        if not raw.exists():
            raise FileNotFoundError(f"no {label} data is cached yet, and this run is offline")
        return RawFile(raw)
    if is_fresh(raw) and not force:
        return RawFile(raw)
    try:
        return RawFile(refresh_fn(force))
    except (OSError, ValueError, RuntimeError) as exc:  # network and format problems
        if not raw.exists():
            raise
        when = time.strftime("%d %B %Y", time.localtime(raw.stat().st_mtime))
        reason = f"could not refresh {label} data ({type(exc).__name__}: {exc}); using the copy from {when}"
        log(f"warning: {reason}")
        return RawFile(raw, reason)


def cached_index(raw: Path, index: Path, version: int, build: Callable[[Path, Path], None]) -> dict:
    """The compact index for this raw file, built once per download (a refresh deletes it)."""
    if index.exists():
        data = read_json_gz(index)
        if data.get("version") == version:
            return data
    build(raw, index)
    return read_json_gz(index)
