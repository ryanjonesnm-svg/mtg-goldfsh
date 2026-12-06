"""Commander Spellbook combo data: download, cache, and two-card combo lookup.

Only the published bulk file is used
(https://json.commanderspellbook.com/variants.json.gz), as Commander Spellbook
asks for whole-dataset use ("Please do not use this API to export the whole
dataset"). Its API is never called. The file is refreshed at most once a day,
and a compact index of the two-card combos is built once per download.

Combo data from Commander Spellbook (commanderspellbook.com), credited in the
README, the app and every report that uses it.

Each combo's results ("produces") are Spellbook's feature names. Three things
are read from them, by name (see classify_results):
- infinite: any result named "Infinite ...", "Near-infinite ..." or
  "Infinitely ...". Wizards' bracket rules are about two-card infinite combos.
- win: a result that ends the game for every opponent (win the game, each
  opponent loses, infinite damage or life loss or mill aimed at opponents,
  infinite turns), or for one opponent ("Target opponent loses the game").
- mass land denial: a result Spellbook names as land denial.

Spellbook's bracket tag is kept as information. Its syntax guide (checked
6 December 2026) calls the tags "a qualitative association to one or more
brackets, to be used as a search parameter and guideline for users, rather
than a strict classification"."""

from __future__ import annotations

import json
import re
import time
import urllib.error
from dataclasses import dataclass
from pathlib import Path

from goldfish.data.cache import cached_index, log, open_url, raw_file, read_json_gz, save_stream, write_json_gz

BULK_URL = "https://json.commanderspellbook.com/variants.json.gz"
RAW_NAME = "spellbook-variants.json.gz"
META_NAME = "spellbook-variants.meta.json"
INDEX_NAME = "spellbook-two-card.json.gz"
INDEX_VERSION = 2  # 2: results classified, card states and prerequisites kept
CREDIT = "Combo data from Commander Spellbook (commanderspellbook.com). Not produced by or endorsed by Commander Spellbook."
COMBO_URL = "https://commanderspellbook.com/combo/{id}/"
DOWNLOAD_MB = 35  # roughly, for the message shown while it downloads

# Commander Spellbook's bracket tags: name and its own description, from
# https://commanderspellbook.com/syntax-guide/ (information only).
TAG_NAME = {"R": "Ruthless", "S": "Spicy", "P": "Powerful", "O": "Oddball", "C": "Core", "E": "Exhibition", "B": "Banned"}
TAG_MEANING = {
    "R": "for competitive decks at brackets 4+",
    "S": "probably 3 or 4, but hard to classify",
    "P": "for strong decks in bracket 3+",
    "O": "probably 2 or 3, but hard to classify",
    "C": "for unoptimized decks in bracket 2+",
    "E": "for any deck",
    "B": "not legal in Commander",
}
ZONE_NAME = {"H": "hand", "B": "battlefield", "C": "command zone", "E": "exile", "G": "graveyard", "L": "library"}

INFINITE_RE = re.compile(r"^(infinite|near-infinite|infinitely)\b", re.I)
WIN_ALL_RE = re.compile(
    r"^(win the game\b"
    r"|each opponent loses the game"
    r"|(infinite|near-infinite) (damage|lifeloss|combat damage)"
    r"( to (one opponent|target player|any target|all players|each opponent|target opponent))?$"
    r"|(infinite|near-infinite) (lifeloss|mill) for (target opponent|all players|up to two target (opponents|players))$"
    r"|(infinite|near-infinite) turns$)",
    re.I,
)
WIN_ONE_RE = re.compile(r"^target (opponent|player) loses the game$", re.I)
MLD_RE = re.compile(
    r"^(mass land denial|destroy all lands|lands do not untap|opponents can't tap lands for mana"
    r"|opponents can't activate abilities of lands)",
    re.I,
)


def classify_results(results: list[str]) -> dict:
    """What a combo's results mean for brackets and speed."""
    win = None
    if any(WIN_ALL_RE.search(r) for r in results):
        win = "all"
    elif any(WIN_ONE_RE.search(r) for r in results):
        win = "one"
    return {
        "infinite": any(INFINITE_RE.search(r) for r in results),
        "win": win,
        "mld": [r for r in results if MLD_RE.search(r)],
    }


@dataclass(frozen=True)
class Piece:
    """One card of a combo, where it may start and what state it must be in."""

    name: str
    oracle_id: str
    zones: str  # letters of ZONE_NAME, e.g. "B" or "HBC"
    must_be_commander: bool
    battlefield_state: str  # e.g. "without summoning sickness"
    exile_state: str  # e.g. "exiled by Isochron Scepter"


@dataclass(frozen=True)
class Combo:
    id: str
    pieces: tuple[Piece, ...]
    mana_needed: str  # Spellbook's manaNeeded, e.g. "{U}{U}{B}"
    tag: str
    results: tuple[str, ...]
    infinite: bool
    win: str | None  # "all" (every opponent), "one" (a single opponent) or None
    mld: tuple[str, ...]  # results that are mass land denial
    easy_prerequisites: str
    notable_prerequisites: str
    popularity: int

    @property
    def cards(self) -> tuple[str, ...]:
        return tuple(p.name for p in self.pieces)

    @property
    def url(self) -> str:
        return COMBO_URL.format(id=self.id)

    def wins(self, opponents: int) -> bool:
        """Does this combo win the game against this many opponents?"""
        return self.win == "all" or (self.win == "one" and opponents == 1)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "cards": list(self.cards),
            "zones": [", ".join(ZONE_NAME.get(z, z) for z in p.zones) for p in self.pieces],
            "states": [p.battlefield_state or p.exile_state for p in self.pieces],
            "mana_needed": self.mana_needed,
            "tag": self.tag,
            "tag_name": TAG_NAME.get(self.tag, self.tag),
            "tag_meaning": TAG_MEANING.get(self.tag, ""),
            "results": list(self.results),
            "infinite": self.infinite,
            "win": self.win,
            "mass_land_denial": list(self.mld),
            "prerequisites": "\n".join(x for x in (self.easy_prerequisites, self.notable_prerequisites) if x),
            "url": self.url,
        }


def refresh_bulk(cache_dir: Path, force: bool = False) -> Path:
    """Download the bulk combo file unless Spellbook reports nothing newer (ETag)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    raw = cache_dir / RAW_NAME
    meta_path = cache_dir / META_NAME
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    etag = None if force or not raw.exists() else meta.get("etag")
    try:
        resp = open_url(BULK_URL, {"If-None-Match": etag} if etag else None, timeout=120)
    except urllib.error.HTTPError as exc:
        if exc.code == 304:  # nothing newer; check again tomorrow
            raw.touch()
            return raw
        raise
    log(f"Downloading Commander Spellbook combo data (about {DOWNLOAD_MB} MB)...")
    with resp:
        etag = resp.headers.get("ETag")
        save_stream(resp, raw)
    meta_path.write_text(json.dumps({"etag": etag, "url": BULK_URL, "downloaded": time.time()}), encoding="utf-8")
    (cache_dir / INDEX_NAME).unlink(missing_ok=True)
    return raw


def two_card_records(payload: dict) -> list[dict]:
    """The two-card combos (no template pieces, commander legal, checked by
    Spellbook's editors) as compact records."""
    out = []
    for v in payload.get("variants", []):
        uses = v.get("uses") or []
        if len(uses) != 2 or v.get("requires") or v.get("status") != "OK":
            continue
        if not (v.get("legalities") or {}).get("commander", False):
            continue
        if any(int(u.get("quantity", 1)) != 1 for u in uses):
            continue
        results = [p["feature"]["name"] for p in v.get("produces") or [] if p.get("feature")]
        out.append({
            "id": str(v["id"]),
            "pieces": [{
                "name": u["card"]["name"],
                "oracle_id": u["card"].get("oracleId") or "",
                "zones": "".join(u.get("zoneLocations") or []),
                "must_be_commander": bool(u.get("mustBeCommander")),
                "battlefield_state": (u.get("battlefieldCardState") or "").strip(),
                "exile_state": (u.get("exileCardState") or "").strip(),
            } for u in uses],
            "mana_needed": v.get("manaNeeded") or "",
            "tag": v.get("bracketTag") or "",
            "results": results,
            **classify_results(results),
            "easy_prerequisites": (v.get("easyPrerequisites") or "").strip(),
            "notable_prerequisites": (v.get("notablePrerequisites") or "").strip(),
            "popularity": int(v.get("popularity") or 0),
        })
    return out


def build_index(raw: Path, out: Path) -> None:
    log("Building the two-card combo index (one time per download)...")
    payload = read_json_gz(raw)
    write_json_gz(out, {"version": INDEX_VERSION, "timestamp": payload.get("timestamp"), "combos": two_card_records(payload)})


def combo_from_record(r: dict) -> Combo:
    return Combo(
        id=r["id"], pieces=tuple(Piece(**p) for p in r["pieces"]), mana_needed=r["mana_needed"], tag=r["tag"],
        results=tuple(r["results"]), infinite=r["infinite"], win=r["win"], mld=tuple(r["mld"]),
        easy_prerequisites=r["easy_prerequisites"], notable_prerequisites=r["notable_prerequisites"],
        popularity=r["popularity"],
    )


class ComboIndex:
    """Two-card combos, looked up by the cards in a deck."""

    def __init__(self, records: list[dict], timestamp: str | None = None, stale_reason: str | None = None):
        self.timestamp = timestamp
        self.stale_reason = stale_reason  # set when a refresh failed and an older copy is in use
        self.combos = [combo_from_record(r) for r in records]
        # under both the oracle id and the name, so a deck card with no oracle id still matches by name
        self.by_key: dict[str, list[Combo]] = {}
        for c in self.combos:
            for p in c.pieces:
                for key in dict.fromkeys(k for k in (p.oracle_id, p.name) if k):
                    self.by_key.setdefault(key, []).append(c)

    def __len__(self) -> int:
        return len(self.combos)

    def find(self, deck) -> list[Combo]:
        """Every two-card combo whose pieces are both in the deck. A piece that
        must be the commander counts only when it is one. Combos that win
        first (infinite ones before the rest), then other infinite combos, then
        the rest; the most popular first within each."""
        keys: dict[str, int] = {}
        for cid, card in enumerate(deck.cards):
            if card.layout == "unmatched":
                continue
            keys[card.oracle_id or card.name] = cid
            keys.setdefault(card.name, cid)
        commanders = set(deck.commanders)
        found: dict[str, Combo] = {}
        for key in keys:
            for combo in self.by_key.get(key, ()):
                if combo.id not in found and _pieces_present(combo, keys, commanders):
                    found[combo.id] = combo
        return sorted(found.values(), key=lambda c: (c.win is None, not c.infinite, -c.popularity, c.id))


def _pieces_present(combo: Combo, keys: dict[str, int], commanders: set[int]) -> bool:
    for p in combo.pieces:
        cid = keys.get(p.oracle_id) if p.oracle_id else None
        if cid is None:
            cid = keys.get(p.name)
        if cid is None or (p.must_be_commander and cid not in commanders):
            return False
    return True


def has_cache(cache_dir: Path) -> bool:
    return (cache_dir / RAW_NAME).exists()


def load_combos(cache_dir: Path, refresh: bool = True, force: bool = False) -> ComboIndex:
    """The two-card combo index. Offline (refresh off) uses the cache or raises
    FileNotFoundError, as combos are optional. Online, the cache is refreshed
    when it is a day old; if that fails, the older copy is used and the index
    says why."""
    raw = raw_file(cache_dir / RAW_NAME, lambda f: refresh_bulk(cache_dir, force=f), refresh, force, "Commander Spellbook")
    data = cached_index(raw.path, cache_dir / INDEX_NAME, INDEX_VERSION, build_index)
    return ComboIndex(data["combos"], data.get("timestamp"), raw.stale_reason)
