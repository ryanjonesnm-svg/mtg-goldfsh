"""Scryfall bulk data: download, cache, compact index and name lookup.

Only the bulk `oracle_cards` file is used. The per card API is never looped.
Two metadata requests at most per refresh, with a pause between them as
Scryfall asks. The raw file is refreshed at most once a day."""

from __future__ import annotations

import difflib
import gzip
import json
import re
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from goldfish.data.cache import cached_index, default_cache_dir, log, open_url, raw_file, save_stream, write_json_gz

BULK_INDEX_URL = "https://api.scryfall.com/bulk-data"
REQUEST_GAP_SECONDS = 0.1

# Bump when the compact record shape changes, to force a rebuild of the index.
INDEX_VERSION = 7  # 5: power, toughness and keywords; 6: loyalty; 7: edhrec_rank

RAW_NAME = "oracle-cards.raw"
META_NAME = "oracle-cards.meta.json"
INDEX_NAME = "cards-index.json.gz"

# Layouts that are not real deck cards.
SKIP_LAYOUTS = {"token", "double_faced_token", "emblem", "art_series", "vanguard", "scheme", "planar", "augment", "host"}

CARD_FIELDS = (
    "name",
    "layout",
    "mana_cost",
    "cmc",
    "type_line",
    "oracle_text",
    "colors",
    "color_identity",
    "produced_mana",
    "game_changer",  # Wizards' Game Changers list, kept current by Scryfall
    "oracle_id",
    "power",
    "toughness",
    "keywords",
    "loyalty",
    "edhrec_rank",  # how widely EDHREC sees a card played (1 is the most): orders lists of cards to add
)
FACE_FIELDS = ("name", "mana_cost", "type_line", "oracle_text", "colors", "power", "toughness", "loyalty")


def refresh_bulk(cache_dir: Path | None = None, force: bool = False) -> Path:
    """Make sure a raw oracle_cards file is cached. Returns its path.

    Downloads only when Scryfall has published a newer file than the cached
    one, or when `force` is set."""
    cache_dir = cache_dir or default_cache_dir()
    cache_dir.mkdir(parents=True, exist_ok=True)
    raw = cache_dir / RAW_NAME
    meta_path = cache_dir / META_NAME

    with open_url(BULK_INDEX_URL, {"Accept": "application/json;q=0.9,*/*;q=0.8"}) as resp:
        listing = json.load(resp)
    time.sleep(REQUEST_GAP_SECONDS)
    entry = next((e for e in listing["data"] if e.get("type") == "oracle_cards"), None)
    if entry is None:
        raise RuntimeError("Scryfall bulk-data listing has no oracle_cards entry")

    old_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    if raw.exists() and not force and old_meta.get("updated_at") == entry.get("updated_at"):
        raw.touch()  # Scryfall has nothing newer; check again tomorrow.
        return raw

    # Scryfall used to publish one JSON array at `download_uri`. It now publishes
    # gzipped JSON Lines at `jsonl_download_uri`. Accept either.
    if entry.get("download_uri"):
        uri, fmt = entry["download_uri"], "json"
        size = entry.get("size", 0)
    elif entry.get("jsonl_download_uri"):
        uri, fmt = entry["jsonl_download_uri"], "jsonl.gz"
        size = entry.get("compressed_size", 0)
    else:
        raise RuntimeError(f"oracle_cards entry has no download URI: {sorted(entry)}")

    log(f"Downloading Scryfall oracle_cards ({size / 1e6:.0f} MB, {fmt})...")
    with open_url(uri) as resp:
        save_stream(resp, raw)
    meta_path.write_text(json.dumps({"updated_at": entry.get("updated_at"), "uri": uri, "format": fmt}), encoding="utf-8")
    (cache_dir / INDEX_NAME).unlink(missing_ok=True)
    return raw


def compact_record(card: dict) -> dict:
    rec = {k: card[k] for k in CARD_FIELDS if k in card}
    rec["legal_commander"] = card.get("legalities", {}).get("commander", "unknown")
    if "card_faces" in card:
        rec["card_faces"] = [
            {k: face[k] for k in FACE_FIELDS if k in face} for face in card["card_faces"]
        ]
    return rec


def iter_raw_cards(raw: Path):
    """Yield card dicts from either the old JSON array or the new gzipped JSONL."""
    with open(raw, "rb") as probe:
        gz = probe.read(2) == b"\x1f\x8b"
    opener = gzip.open if gz else open
    with opener(raw, "rt", encoding="utf-8") as fh:
        first = fh.read(1)
        while first and first.isspace():
            first = fh.read(1)
        if first == "[":
            yield from json.loads(first + fh.read())
            return
        line = first + fh.readline()
        while line:
            if line.strip():
                yield json.loads(line)
            line = fh.readline()


def build_index(raw: Path, out: Path) -> None:
    log("Building compact card index (one time per download)...")
    records = [compact_record(c) for c in iter_raw_cards(raw) if c.get("layout") not in SKIP_LAYOUTS]
    write_json_gz(out, {"version": INDEX_VERSION, "cards": records})


def normalise_name(name: str) -> str:
    """Case folded, accents and punctuation stripped. Used only as a fallback."""
    decomposed = unicodedata.normalize("NFKD", name)
    no_marks = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^0-9a-z]+", "", no_marks.casefold())


@dataclass
class Lookup:
    record: dict | None
    how: str  # "exact", "face", "normalised", "ambiguous", "missing"
    suggestions: list[str] = field(default_factory=list)


class CardIndex:
    """Name lookup over compact Scryfall records."""

    def __init__(self, records: list[dict], stale_reason: str | None = None):
        self.records = records
        self.stale_reason = stale_reason  # set when a refresh failed and an older copy is in use
        self.by_name: dict[str, dict] = {}
        self.by_face: dict[str, dict] = {}
        self.by_norm: dict[str, list[dict]] = {}
        for rec in records:
            name = rec["name"]
            current = self.by_name.get(name)
            if current is None or _prefer(rec, current):
                self.by_name[name] = rec
        for rec in self.by_name.values():
            for face in rec.get("card_faces", []):
                fname = face.get("name")
                if fname and fname != rec["name"] and fname not in self.by_name:
                    self.by_face.setdefault(fname, rec)
            keys = {normalise_name(rec["name"])}
            for face in rec.get("card_faces", []):
                if face.get("name"):
                    keys.add(normalise_name(face["name"]))
            for key in keys:
                bucket = self.by_norm.setdefault(key, [])
                if rec not in bucket:
                    bucket.append(rec)

    def lookup(self, name: str) -> Lookup:
        name = name.strip()
        if name in self.by_name:
            return Lookup(self.by_name[name], "exact")
        if name in self.by_face:
            return Lookup(self.by_face[name], "face")
        # Some exports write split and double faced names with one slash.
        spaced = re.sub(r"\s*/{1,2}\s*", " // ", name)
        if spaced in self.by_name:
            return Lookup(self.by_name[spaced], "normalised")
        bucket = self.by_norm.get(normalise_name(name), [])
        if len(bucket) == 1:
            return Lookup(bucket[0], "normalised")
        if len(bucket) > 1:
            return Lookup(None, "ambiguous", sorted(r["name"] for r in bucket))
        return Lookup(None, "missing", self.suggest(name))

    def suggest(self, name: str, limit: int = 3) -> list[str]:
        key = normalise_name(name)
        matches = difflib.get_close_matches(key, list(self.by_norm), n=limit, cutoff=0.75)
        out: list[str] = []
        for m in matches:
            for rec in self.by_norm[m]:
                if rec["name"] not in out:
                    out.append(rec["name"])
        return out[:limit]


def _prefer(new: dict, old: dict) -> bool:
    """Choose between two records with the same name: prefer Commander legal ones."""
    rank = {"legal": 0, "banned": 1, "restricted": 1, "not_legal": 2, "unknown": 3}
    return rank.get(new.get("legal_commander"), 3) < rank.get(old.get("legal_commander"), 3)


def has_cache(cache_dir: Path) -> bool:
    return (cache_dir / RAW_NAME).exists()


def load_index(cache_dir: Path | None = None, refresh: bool = True, force: bool = False) -> CardIndex:
    """The card index. Offline (refresh off) uses the cache or raises
    FileNotFoundError. Online, the cache is refreshed when it is a day old; if
    that fails, the older copy is used and the index says why."""
    cache_dir = cache_dir or default_cache_dir()
    raw = raw_file(cache_dir / RAW_NAME, lambda f: refresh_bulk(cache_dir, force=f), refresh, force, "Scryfall card")
    data = cached_index(raw.path, cache_dir / INDEX_NAME, INDEX_VERSION, build_index)
    return CardIndex(data["cards"], raw.stale_reason)
