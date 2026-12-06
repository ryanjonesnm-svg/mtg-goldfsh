"""Deck site importers, against small fixtures shaped like each site's real reply. No network."""

import io
import json
import urllib.error

import pytest

from goldfish.deck.decklist import parse_decklist
from goldfish.deck.importers import (
    Imported,
    ImportFailed,
    PasteNeeded,
    import_url,
    looks_like_url,
    parse_archidekt,
    parse_deckstats,
    parse_tappedout,
)


def _arch_card(name, qty=1, cats=(), companion=False):
    return {"quantity": qty, "categories": list(cats), "companion": companion, "card": {"oracleCard": {"name": name}}}


ARCHIDEKT = {
    "id": 42,
    "name": "Azorius Test",
    "categories": [
        {"name": "Commander", "includedInDeck": True, "isPremier": True},
        {"name": "Land", "includedInDeck": True, "isPremier": False},
        {"name": "Ramp", "includedInDeck": True, "isPremier": False},
        {"name": "Maybeboard", "includedInDeck": False, "isPremier": False},
    ],
    "cards": [
        _arch_card("Azorius Boss", cats=["Commander"]),
        _arch_card("Island", 10, ["Land"]),
        _arch_card("Sol Ring", cats=["Ramp"]),
        _arch_card("Rest in Peace", cats=["Maybeboard", "Removal"]),
        _arch_card("Lurrus of the Dream-Den", companion=True),
        _arch_card("Plains", 0, ["Land"]),
    ],
}

TAPPEDOUT = {
    "title": "Kynaios &amp; Friends",
    "url": "http://tappedout.net/mtg-decks/test-deck/",
    "board": """
    <h3>Land (11)</h3>
    <ul class="tappedout-boardlist">
      <li class="tappedout-member" id="a">
        10x
        <span class="card-type-land"><a rel="popover" class="card-link" href="x">Island</a><span class="screen"></span></span>
      </li>
      <li class="tappedout-member" id="b">1x <span><a class="card-link" href="y">Glacial Fortress</a></span></li>
    </ul>
    <h3>Commander</h3>
    <ul><li class="tappedout-member" id="c">1x <span><a href="z">Azorius Boss</a></span></li></ul>
    <h3 class="tappedout-margin;">Creature (1)</h3>
    <ul><li class="tappedout-member" id="d">1x <span><a href="w">Delver of Secrets</a></span></li></ul>
    """,
}

DECKSTATS = """Commander
1 [DOM] Azorius Boss

Lands
1 [C14] Command Tower
10 Island
1 Fire // Ice

Spells
1 [3ED] Demonic Tutor # a comment
1 [C21] Sol Ring

Sideboard
1 [M21] Rest in Peace
"""


def test_archidekt_sections_and_exclusions():
    imp = parse_archidekt(ARCHIDEKT)
    assert imp.site == "Archidekt" and imp.name == "Azorius Test"
    assert imp.commanders == ["Azorius Boss"]
    parsed = parse_decklist(imp.text)
    by = {ln.name: ln for ln in parsed.lines}
    assert by["Azorius Boss"].is_commander
    assert by["Island"].qty == 10 and not by["Island"].excluded
    assert by["Rest in Peace"].excluded  # any not-in-deck category excludes the card
    assert by["Lurrus of the Dream-Den"].excluded  # companion sits outside the 100
    assert "Plains" not in by  # zero quantity is dropped
    assert any("companion" in n for n in imp.notes)


def test_archidekt_bad_reply():
    with pytest.raises(ImportFailed):
        parse_archidekt({"detail": "Not found."})


def test_tappedout_widget():
    imp = parse_tappedout(TAPPEDOUT)
    assert imp.name == "Kynaios & Friends"
    assert imp.commanders == ["Azorius Boss"]
    parsed = parse_decklist(imp.text)
    qty = {ln.name: ln.qty for ln in parsed.lines if not ln.excluded}
    assert qty == {"Azorius Boss": 1, "Island": 10, "Glacial Fortress": 1, "Delver of Secrets": 1}


def test_deckstats_export():
    imp = parse_deckstats(DECKSTATS, name="test")
    assert imp.commanders == ["Azorius Boss"]
    parsed = parse_decklist(imp.text)
    by = {ln.name: ln for ln in parsed.lines}
    assert by["Command Tower"].qty == 1 and not by["Command Tower"].excluded
    assert by["Island"].qty == 10
    assert "Fire // Ice" in by and "Demonic Tutor" in by
    assert by["Rest in Peace"].excluded
    assert "Lands" not in by and "Spells" not in by


def test_deckstats_html_is_refused():
    with pytest.raises(ImportFailed):
        parse_deckstats("<!DOCTYPE html><html><body>login</body></html>")


def _fake_fetch(responses):
    calls = []

    def fetch(url):
        calls.append(url)
        for key, body in responses.items():
            if key in url:
                if isinstance(body, Exception):
                    raise body
                return body
        raise AssertionError(f"unexpected fetch {url}")

    fetch.calls = calls
    return fetch


def test_import_url_routes_to_the_right_endpoint():
    fetch = _fake_fetch(
        {
            "archidekt.com/api/decks/42/": json.dumps(ARCHIDEKT).encode(),
            "tappedout.net/api/deck/widget/?deck=test-deck": json.dumps(TAPPEDOUT).encode(),
            "deckstats.net/decks/1/2-my-deck/en?export_txt=1": DECKSTATS.encode(),
        }
    )
    assert isinstance(import_url("https://archidekt.com/decks/42/azorius-test", fetch), Imported)
    assert isinstance(import_url("archidekt.com/decks/42", fetch), Imported)
    assert isinstance(import_url("https://tappedout.net/mtg-decks/test-deck/", fetch), Imported)
    imp = import_url("https://deckstats.net/decks/1/2-my-deck/en", fetch)
    assert imp.name == "my deck"
    assert all(any(h in u for h in ("archidekt.com", "tappedout.net", "deckstats.net")) for u in fetch.calls)


def test_moxfield_and_unknown_sites_ask_for_a_paste_without_fetching():
    fetch = _fake_fetch({})
    res = import_url("https://moxfield.com/decks/abc123", fetch)
    assert isinstance(res, PasteNeeded) and res.site == "Moxfield" and res.steps
    res = import_url("https://www.mtggoldfish.com/deck/123", fetch)
    assert isinstance(res, PasteNeeded) and res.site == "MTGGoldfish"
    res = import_url("https://example.org/deck/1", fetch)
    assert isinstance(res, PasteNeeded)
    assert fetch.calls == []


def test_errors_are_explained():
    def http_error(code):
        return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(b""))

    for code, word in ((404, "does not exist"), (403, "private"), (429, "rate limiting")):
        fetch = _fake_fetch({"archidekt.com": http_error(code)})
        with pytest.raises(ImportFailed, match=word):
            import_url("https://archidekt.com/decks/1", fetch)
    with pytest.raises(ImportFailed, match="not a deck link"):
        import_url("https://archidekt.com/search/decks", _fake_fetch({}))


def test_looks_like_url():
    assert looks_like_url("https://archidekt.com/decks/1")
    assert looks_like_url("moxfield.com/decks/abc")
    assert not looks_like_url("1 Sol Ring\n1 Island")
    assert not looks_like_url("Sol Ring")
