"""Decklist text parsing.

Handles the text exports of the common deck sites, and bare name lists:

    1x Grand Arbiter Augustin IV (2x2) 183 [Commander{top}]     Archidekt
    1 Grand Arbiter Augustin IV (2X2) 183 *F*                   Moxfield, Arena
    1 [2X2] Grand Arbiter Augustin IV # !Commander              Deckstats
    1x Grand Arbiter Augustin IV *CMDR*                          TappedOut
    SB: 1 Swords to Plowshares                                  MTGO style sideboard
    Grand Arbiter Augustin IV                                   bare name

Section headers ("Commander", "Sideboard", "Lands (38)", "// Maybeboard", ...)
are hints, never errors."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Section headers. Type headings ("Lands", "Creature (15)") come from Deckstats
# and TappedOut and simply mean "main deck".
SECTION_RE = re.compile(
    r"^(?:/{2,}\s*)?(?P<name>commanders?|companions?|deck|main(?:board)?|sideboard|maybeboard|maybe|considering|tokens?|about"
    r"|lands?|creatures?|artifacts?|enchantments?|instants?|sorcery|sorceries|planeswalkers?|battles?|spells?|other spells|nonlands?)"
    r"\s*:?\s*(?:\(\d+\))?$",
    re.IGNORECASE,
)
TYPE_SECTIONS = {
    "land", "lands", "creature", "creatures", "artifact", "artifacts", "enchantment", "enchantments", "instant",
    "instants", "sorcery", "sorceries", "planeswalker", "planeswalkers", "battle", "battles", "spell", "spells",
    "other spells", "nonland", "nonlands",
}
EXCLUDED_SECTIONS = {"sideboard", "maybeboard", "considering", "token", "tokens", "companion", "companions"}
EXCLUDED_CATEGORIES = {"sideboard", "maybeboard", "considering", "tokens & extras", "tokens"}

SB_RE = re.compile(r"^SB:\s*", re.IGNORECASE)
QTY_RE = re.compile(r"^(?P<qty>\d+)\s*[xX]?\s+(?P<rest>.+)$")
LEADING_SET_RE = re.compile(r"^\[(?P<set>[^\]\s]{1,12})\]\s+")
CATEGORY_RE = re.compile(r"\s*\[(?P<cats>[^\[\]]*)\]\s*$")
LABEL_RE = re.compile(r"\s*\^[^^]*\^\s*$")
STAR_RE = re.compile(r"\s*\*(?P<tag>[A-Za-z]+)\*\s*$")
COMMENT_RE = re.compile(r"\s+#\s*(?P<text>.*)$")
SET_RE = re.compile(r"\s+\((?P<set>[A-Za-z0-9]{2,6})\)(?:\s+(?P<num>[^\s\[\]]+))?\s*$")


@dataclass
class DeckLine:
    line_no: int
    raw: str
    qty: int
    name: str
    categories: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    section: str | None = None

    @property
    def is_commander(self) -> bool:
        return any(c.lower() == "commander" for c in self.categories) or (
            self.section is not None and self.section.startswith("commander")
        )

    @property
    def excluded(self) -> bool:
        if self.section in EXCLUDED_SECTIONS:
            return True
        if any(c.lower() in EXCLUDED_CATEGORIES for c in self.categories):
            return True
        # Archidekt marks categories that are not part of the deck with {noDeck}.
        return any(f.lower() == "nodeck" for f in self.flags)


@dataclass
class ParsedDeck:
    lines: list[DeckLine]
    hints: list[str]
    name: str | None = None  # from an Arena style "About / Name ..." block


def _parse_categories(text: str):
    cats, flags = [], []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(?P<cat>[^{]*)(?P<flags>(\{[^}]*\})*)$", part)
        if m:
            cats.append(m["cat"].strip())
            flags.extend(re.findall(r"\{([^}]*)\}", m["flags"]))
        else:
            cats.append(part)
    return cats, flags


def parse_line(raw: str, line_no: int = 0, section: str | None = None) -> DeckLine | None:
    text = raw.strip()
    if not text or text.startswith("//") or text.startswith("#"):
        return None
    sb = SB_RE.match(text)
    if sb:
        text = text[sb.end():]
        section = "sideboard"
    qty = 1
    m = QTY_RE.match(text)
    if m:
        qty = int(m["qty"])
        text = m["rest"].strip()
    lead = LEADING_SET_RE.match(text)
    if lead:
        text = text[lead.end():]
    cats: list[str] = []
    flags: list[str] = []
    # Trailing decorations, in any order: [Category{flag}], ^label^, *F*, *CMDR*.
    changed = True
    while changed:
        changed = False
        cm = CATEGORY_RE.search(text)
        if cm:
            c, f = _parse_categories(cm["cats"])
            cats.extend(c)
            flags.extend(f)
            text = text[: cm.start()]
            changed = True
        lm = LABEL_RE.search(text)
        if lm:
            text = text[: lm.start()]
            changed = True
        sm = STAR_RE.search(text)
        if sm:
            if sm["tag"].upper() == "CMDR":
                cats.append("Commander")
            text = text[: sm.start()]
            changed = True
    # Deckstats comments: "1 [DOM] Name # !Commander"
    cm = COMMENT_RE.search(text)
    if cm:
        if "!commander" in cm["text"].lower():
            cats.append("Commander")
        text = text[: cm.start()]
    sm = SET_RE.search(text)
    if sm:
        text = text[: sm.start()]
    name = text.strip()
    if not name:
        return None
    return DeckLine(line_no, raw.rstrip("\n"), qty, name, cats, flags, section)


def parse_decklist(text: str) -> ParsedDeck:
    lines: list[DeckLine] = []
    hints: list[str] = []
    section: str | None = None
    deck_name: str | None = None
    for no, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        sec = SECTION_RE.match(stripped)
        if sec:
            section = sec["name"].lower()
            if section == "commanders":
                section = "commander"
            elif section == "maybe":
                section = "maybeboard"
            elif section in ("main", "mainboard") or section in TYPE_SECTIONS:
                section = "deck"
            hints.append(f"line {no}: section header '{stripped}'")
            continue
        if section == "about":
            # Arena exports open with "About" then "Name <deck name>".
            if stripped.lower().startswith("name "):
                deck_name = stripped[5:].strip() or deck_name
            if stripped:
                continue
            section = None
            continue
        parsed = parse_line(raw, no, section)
        if parsed is not None:
            lines.append(parsed)
    return ParsedDeck(lines, hints, deck_name)
