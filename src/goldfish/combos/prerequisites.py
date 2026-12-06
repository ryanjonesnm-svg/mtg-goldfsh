"""Commander Spellbook's card states and prerequisites, read into requirements.

Spellbook writes these as free text. The common sentences are matched by
pattern and become requirements the engine checks. Two other outcomes are
reported, never hidden:
- assumed: true in a goldfish, where nobody blocks and opponents' boards are
  not simulated, so not checked;
- not simulated: everything else (for example "You have a way to draw a
  card"), assumed met, and listed with the combo so the player can judge it."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from goldfish.cards.text import count_word, singular
from goldfish.config.combo import Requirement

NUM = r"(?P<n>\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|twenty)"
WORD_LIST = r"[a-z\-']+(?:(?:, | or | and )[a-z\-']+)*?"  # lazy, so "lands or more" leaves "or more" alone
SENTENCE_SPLIT = re.compile(r"(?<=\.)\s+|\n")

# The goldfish has no blockers and does not simulate opponents' permanents.
ASSUMED_RES = (
    (re.compile(r"^an? opponents? (cannot|can't|is unable to|are unable to|does not|doesn't) block"), "nobody blocks in a goldfish"),
    (re.compile(r"^(cannot|can't) be blocked by an opponent$"), "nobody blocks in a goldfish"),
    (re.compile(r"^there (is|are) (a|an|at least one) (creature|nonland permanent|permanent|artifact)s? on the battlefield$"),
     "opponents' permanents are not simulated, and a real table nearly always has one"),
    (re.compile(r"^(a player|an opponent) controls no [a-z]+s$"), "opponents' permanents are not simulated"),
    (re.compile(r"^tapped$"), "the combo can tap the card itself"),
)


@dataclass
class Reading:
    """What a combo's states and prerequisites became."""

    requirements: list[Requirement] = field(default_factory=list)
    assumed: list[str] = field(default_factory=list)
    unmodelled: list[str] = field(default_factory=list)

    def add(self, other: Reading) -> None:
        self.requirements.extend(other.requirements)
        self.assumed.extend(other.assumed)
        self.unmodelled.extend(other.unmodelled)


def _number(text: str) -> int | None:
    return count_word(text.lower())


def match_piece(text: str, pieces: list[str]) -> str | None:
    """The piece a sentence names, also by a short name ("Selvala" for
    "Selvala, Heart of the Wilds"). None when it names another card."""
    t = text.strip().lower()
    for name in pieces:
        n = name.lower()
        short = n.split(",")[0]
        front = n.split(" // ")[0]
        if t in (n, short, front) or (len(t) >= 4 and (n.startswith(t + " ") or n.startswith(t + ","))):
            return name
    return None


def read_state(piece: str, state: str) -> Reading:
    """A piece's battlefield state ("without summoning sickness and with
    power 5 or greater") as requirements on that piece."""
    out = Reading()
    for part in (p.strip() for p in re.split(r"\s+and\s+", state.strip()) if p.strip()):
        low = part.lower().rstrip(".")
        label = f"{piece}: {part}"
        if low == "without summoning sickness":
            out.requirements.append(Requirement("unsick", card=piece, text=label))
        elif m := re.fullmatch(rf"with power {NUM} or (greater|more)", low):
            out.requirements.append(Requirement("power", card=piece, n=_number(m["n"]) or 0, text=label))
        elif m := re.fullmatch(rf"with (at least )?{NUM} \+1/\+1 counters? on it", low):
            out.requirements.append(Requirement("counters", card=piece, n=_number(m["n"]) or 1, text=label))
        elif low == "untapped":
            out.requirements.append(Requirement("untapped", card=piece, text=label))
        elif reason := _assumed(low):
            out.assumed.append(f"{label} ({reason})")
        else:
            out.unmodelled.append(label)
    return out


def _assumed(sentence: str) -> str | None:
    for rx, reason in ASSUMED_RES:
        if rx.search(sentence):
            return reason
    return None


def read_prerequisites(text: str, pieces: list[str]) -> Reading:
    """Spellbook's easy and notable prerequisites, a sentence at a time."""
    out = Reading()
    for sentence in (s.strip() for s in SENTENCE_SPLIT.split(text or "") if s.strip()):
        req = _requirement(sentence, pieces)
        if req is not None:
            out.requirements.append(req)
        elif reason := _assumed(sentence.lower().rstrip(".")):
            out.assumed.append(f"{sentence} ({reason})")
        else:
            out.unmodelled.append(sentence)
    return out


def _requirement(sentence: str, pieces: list[str]) -> Requirement | None:
    s = sentence.lower().rstrip(".").strip()
    for rx, build in SENTENCE_RULES:
        m = rx.fullmatch(s)
        if m:
            req = build(m, sentence, pieces)
            if req is not None:
                return req
    return None


def _on_piece(kind: str):
    """A requirement on a named piece; None (not simulated) if it names another card."""
    def build(m, sentence, pieces):
        name = match_piece(m["card"], pieces)
        if name is None:
            return None
        n = _number(m["n"]) if "n" in m.groupdict() and m["n"] else 0
        return Requirement(kind, card=name, n=n or (1 if kind == "counters" else 0), text=sentence)
    return build


def _simple(kind: str, n: int = 0):
    def build(m, sentence, pieces):
        value = _number(m["n"]) if "n" in m.groupdict() and m["n"] else n
        return Requirement(kind, n=value or n, text=sentence)
    return build


def _control(m, sentence, pieces):
    words = [singular(w) for w in re.split(r", | or | and ", m["what"])]
    if not words or any(w in ("way", "card", "spell", "copy", "token") for w in words):
        return None
    n = _number(m["n"]) if m["n"] else 1
    if n is None:
        return None
    return Requirement("control", n=n, what=tuple(words), extra=bool(m["extra"]), text=sentence)


def _creature_mana(m, sentence, pieces):
    total = 0
    for sym in re.findall(r"\{([^}]+)\}", m["mana"]):
        total += int(sym) if sym.isdigit() else 1
    return Requirement("creature_mana", n=total, text=sentence) if total else None


SENTENCE_RULES = (
    (re.compile(r"(?P<card>.+?) (?:does not|doesn't) have summoning sickness(?: if it's on the battlefield)?"), _on_piece("unsick")),
    (re.compile(r"your commander is on the battlefield and (?:does not|doesn't) have summoning sickness"), _simple("commander_unsick")),
    (re.compile(rf"(?P<card>.+?) has power {NUM} or (?:greater|more)"), _on_piece("power")),
    (re.compile(rf"(?P<card>.+?) has (?:at least )?{NUM} \+1/\+1 counters? on it"), _on_piece("counters")),
    (re.compile(rf"you control (?:at least )?{NUM} (?:or more )?(?P<extra>additional |other |more )?(?P<what>{WORD_LIST})(?: or more)?"),
     _control),
    (re.compile(rf"you control (?P<extra>another|an additional|one additional|one other) (?P<what>{WORD_LIST})(?P<n>)"), _control),
    (re.compile(rf"you control a creature with power {NUM} or (?:greater|more)"), _simple("creature_power")),
    (re.compile(r"you control a creature that can attack(?: this turn)?"), _simple("attacker")),
    (re.compile(r"creatures you control can tap to produce at least (?P<mana>(?:\{[^}]+\})+)"), _creature_mana),
    (re.compile(rf"your life total is (?:at least {NUM}|{NUM.replace('<n>', '<n2>')} or (?:higher|greater|more))"),
     lambda m, s, p: Requirement("life", n=_number(m["n"] or m["n2"]) or 0, text=s)),
    (re.compile(r"your life total is (?:higher|greater) than or equal to an opponent's"), _simple("life_vs_opponent")),
    (re.compile(r"you have more life than an opponent"), _simple("more_life")),
    (re.compile(r"you have the highest life total(?: or are tied for the highest life total)?"), _simple("highest_life")),
    (re.compile(rf"you have at least {NUM} opponents"), _simple("opponents")),
    (re.compile(r"you have (?:a|at least one|another|an additional) card in hand"), _simple("hand", 1)),
    (re.compile(r"you have (?:a|an|another|an additional) (?P<what>instant or sorcery|instant|sorcery) card in hand"
                r"(?: with valid targets as applicable)?"),
     lambda m, s, p: Requirement("hand", n=1, what=tuple(m["what"].split(" or ")), text=s)),
    (re.compile(r"you have (?:a|an additional|another) land card in hand"), _simple("land_in_hand")),
    (re.compile(r"your library (?:isn't|is not) empty"), _simple("library")),
    (re.compile(r"you (?:are able to|can) play a land this turn"), _simple("land_drop")),
)
