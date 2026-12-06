"""Serving the built web page, or a short note on how to build it."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from goldfish.data.spellbook import CREDIT as SPELLBOOK_CREDIT
from goldfish.report.build import SCRYFALL_CREDIT

WEB_DIR = Path(__file__).resolve().parent.parent / "web"  # the built page, inside the goldfish package

NOT_BUILT_PAGE = (
    "<!doctype html><meta charset=utf-8><title>mtg-goldfish</title>"
    "<body style='font-family:system-ui;max-width:40rem;margin:3rem auto;line-height:1.5'>"
    "<h1>The app's web pages have not been built yet</h1>"
    "<p>The API is running, but this copy of the project is missing the built page "
    "(<code>src/goldfish/web</code>). Get the code again (<code>git pull</code>, or download it again), "
    "or build the page yourself with Node.js 20 or newer, in the project folder:</p>"
    "<pre>cd web\nnpm install\nnpm run build</pre><p>then restart <code>goldfish serve</code>.</p>"
    f"<p><small>{SCRYFALL_CREDIT} {SPELLBOOK_CREDIT}</small></p></body>"
)


def web_page_built() -> bool:
    return (WEB_DIR / "index.html").exists()


def mount_web_page(app: FastAPI) -> None:
    """Mount last: it serves every path the API routes do not."""
    if web_page_built():
        app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="ui")
        return

    @app.get("/", response_class=HTMLResponse)
    def not_built() -> str:
        return NOT_BUILT_PAGE
