"""The FastAPI app: its state, the API routes and the built page."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from goldfish import __version__
from goldfish.data.cache import default_cache_dir
from goldfish.data.scryfall import CardIndex
from goldfish.data.spellbook import ComboIndex
from goldfish.server.jobs import Jobs
from goldfish.server.loaders import CardData, ComboData
from goldfish.server.pages import mount_web_page
from goldfish.server.routes import ROUTERS
from goldfish.server.state import AppState

LOCAL_HOSTS = ["127.0.0.1", "localhost"]


def create_app(
    cache_dir: Path | None = None,
    offline: bool = False,
    scripts_dir: str | None = None,
    index: CardIndex | None = None,
    allowed_hosts: list[str] | None = None,
    workers: int | None = None,
    combo_index: ComboIndex | None = None,
    load_combo_data: bool | None = None,
) -> FastAPI:
    """index and combo_index pass data in (tests); otherwise both load in the
    background. load_combo_data defaults to loading combos only when the card
    data loads too, so a test app never downloads them."""
    app = FastAPI(title="mtg-goldfish", version=__version__, docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts or LOCAL_HOSTS)
    if load_combo_data is None:
        load_combo_data = index is None
    cache = Path(cache_dir or default_cache_dir())
    app.state.goldfish = AppState(
        cards=CardData(cache, offline, index),
        combos=ComboData(cache, offline, combo_index, enabled=load_combo_data),
        jobs=Jobs(),
        scripts_dir=scripts_dir,
        workers=workers,
    )
    _start_loading(app.state.goldfish)
    for router in ROUTERS:
        app.include_router(router)
    mount_web_page(app)
    return app


def _start_loading(state: AppState) -> None:
    """Load whatever data was not passed in, in the background, so the server starts at once."""
    state.cards.start()
    state.combos.start()
