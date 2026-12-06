"""Card and combo data, loaded in the background so the server starts at once.

Cache first: a cached copy of any age is loaded immediately, and a copy over a
day old is refreshed in the background and swapped in when ready. Only a first
run with nothing cached waits for a download. A failed download is retried
with growing gaps (RETRY_DELAYS) for as long as the server runs, and the page
can ask for a retry at once."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from fastapi import HTTPException

from goldfish.data import scryfall, spellbook
from goldfish.data.cache import is_fresh
from goldfish.data.scryfall import CardIndex
from goldfish.data.spellbook import CREDIT as SPELLBOOK_CREDIT
from goldfish.data.spellbook import ComboIndex

RETRY_DELAYS = (60, 300, 900, 3600)  # seconds before each retry of a failed download; the last repeats
COMBO_WAIT_SECONDS = 300  # a check waits at most this long for a first download of the combo data


class BackgroundData:
    """One data source loaded in the background.

    state: "ready", "loading" (nothing yet), "refreshing" (a copy is in use
    while a newer one downloads), "error" (nothing, the last attempt failed)
    or "off" (not wanted)."""

    def __init__(self, label: str, cache_dir: Path, offline: bool, load_fn: Callable, raw_path: Path,
                 value=None, enabled: bool = True):
        self.label = label
        self.cache_dir = cache_dir
        self.offline = offline
        self._load_fn = load_fn  # load_fn(cache_dir, refresh, force)
        self._raw_path = raw_path
        self.value = value
        self.error: str | None = None  # the last failure, shown on the page
        self.loaded_at: float | None = time.time() if value is not None else None
        self.loaded = threading.Event()  # set once there is data, or the first attempt failed
        self._lock = threading.Lock()
        self._failures = 0
        self._retry: threading.Timer | None = None
        if value is not None:
            self.state = "ready"
        elif not enabled:
            self.state, self.error = "off", f"this server was started without {label} data"
        else:
            self.state = "loading"
        if self.state != "loading":
            self.loaded.set()

    def start(self) -> None:
        """Load in a background thread: the cached copy first, then a refresh if it is due."""
        if self.state == "loading":
            threading.Thread(target=self._start, daemon=True, name=f"goldfish-{self.label}").start()

    def _start(self) -> None:
        if self._raw_path.exists():
            self._load(refresh=False)
        if not self.offline and (self.value is None or not is_fresh(self._raw_path)):
            self._load(refresh=True)
        self.loaded.set()

    def refresh(self, force: bool = True) -> None:
        """Download now (the refresh button and retries). Blocks until done."""
        if self.state == "off":
            return
        self._load(refresh=not self.offline, force=force)

    def _load(self, refresh: bool, force: bool = False) -> None:
        with self._lock:
            if self.value is not None:
                self.state = "refreshing"
            try:
                value = self._load_fn(self.cache_dir, refresh=refresh, force=force)
            except Exception as exc:  # noqa: BLE001 - reported to the page as is
                self.error = f"{type(exc).__name__}: {exc}"
                self.state = "ready" if self.value is not None else "error"
                self._schedule_retry()
                return
            self.value, self.loaded_at = value, time.time()
            self.error = getattr(value, "stale_reason", None)
            self.state = "ready"
            if self.error and refresh:
                self._schedule_retry()  # the download failed and an older copy is in use
            else:
                self._failures = 0
            self.loaded.set()

    def _schedule_retry(self) -> None:
        if self.offline:
            return
        delay = RETRY_DELAYS[min(self._failures, len(RETRY_DELAYS) - 1)]
        self._failures += 1
        if self._retry is not None:
            self._retry.cancel()
        self._retry = threading.Timer(delay, self._load, kwargs={"refresh": True})
        self._retry.daemon = True
        self._retry.start()

    def public(self, prefix: str) -> dict:
        return {
            prefix: self.state,
            f"{prefix}_error": self.error,
            f"{prefix}_loaded_at": self.loaded_at,
            f"{prefix}_retrying": self._retry is not None and self._retry.is_alive(),
        }


class CardData(BackgroundData):
    """The Scryfall card index."""

    def __init__(self, cache_dir: Path, offline: bool, index: CardIndex | None = None):
        super().__init__("Scryfall card", cache_dir, offline, scryfall.load_index, cache_dir / scryfall.RAW_NAME, index)

    @property
    def index(self) -> CardIndex | None:
        return self.value

    def require(self) -> CardIndex:
        if self.value is None:
            if self.state == "error":
                raise HTTPException(503, f"card data could not be loaded: {self.error}")
            raise HTTPException(503, "card data is still loading; try again in a moment")
        return self.value

    def public(self, prefix: str = "cards") -> dict:
        out = super().public(prefix)
        out["card_count"] = len(self.value.by_name) if self.value is not None else 0
        return out


class ComboData(BackgroundData):
    """Commander Spellbook's two-card combos. Optional: a check without them
    says that combos were not checked."""

    def __init__(self, cache_dir: Path, offline: bool, index: ComboIndex | None = None, enabled: bool = True):
        super().__init__("Commander Spellbook", cache_dir, offline, spellbook.load_combos, cache_dir / spellbook.RAW_NAME,
                         index, enabled)

    @property
    def index(self) -> ComboIndex | None:
        return self.value

    def get(self, wait: float = 0) -> tuple[ComboIndex | None, str | None]:
        """The combo index, or None and why the check goes without it. Waits
        only while a first download is under way."""
        if wait and self.value is None and self.state == "loading":
            self.loaded.wait(wait)
        if self.value is not None:
            return self.value, None
        if self.state == "loading":
            return None, "Two-card combos were not checked: Commander Spellbook data was still downloading."
        return None, f"Two-card combos were not checked: {self.error}."

    def public(self, prefix: str = "combos") -> dict:
        out = super().public(prefix)
        out["combo_count"] = len(self.value) if self.value is not None else 0
        out["combos_credit"] = SPELLBOOK_CREDIT
        return out
