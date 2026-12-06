"""Doublers: statics that make a triggered ability trigger an additional time
(Panharmonicon, Roaming Throne, Echoes of Eternity, Teysa Karlov, Isshin)
and that make more tokens (Doubling Season, Parallel Lives, Ojer Taq).

A doubler of what causes a trigger names the event ("an artifact or creature
entering", "a creature dying", "a creature attacking", "you casting an
instant or sorcery spell"); a doubler of whose trigger it is names the
permanent ("another creature you control of the chosen type", "a colorless
spell you control or another colorless permanent you control"). Each doubler
on the battlefield adds one more time, so two of them make three.

Token replacements that add other tokens ("those tokens plus an additional
Food token", Chatterfang, Divine Visitation) are noted and not modelled."""

from __future__ import annotations

import re
from dataclasses import dataclass

CAUSES = {"entering": "enters", "entering the battlefield": "enters", "dying": "dies", "attacking": "attacks"}
CAUSE_RE = re.compile(r"^(?:as long as [^,]+, )?if (?:a|an) (?P<what>[a-z ]+?) (?:you control )?(?P<ev>entering the battlefield|entering|dying|"
                      r"attacking) causes a triggered ability of a permanent you control to trigger, that ability triggers an "
                      r"additional time$")
CAST_CAUSE_RE = re.compile(r"^if you casting or copying an? (?P<what>[a-z ]+?) spell causes a triggered ability of a permanent you "
                           r"control to trigger, that ability triggers an additional time$")
SOURCE_RE = re.compile(r"^if a triggered ability of (?P<what>.+?) triggers, (?:that ability|it) triggers an additional time$")
TOKEN_RE = re.compile(r"^if (?:an effect would create one or more (?P<a>creature |artifact )?tokens under your control, it creates|"
                      r"one or more (?P<b>creature |artifact )?tokens would be created(?: under your control)?,) (?P<k>twice|three times) "
                      r"that many (?:of )?those tokens(?: are created)? instead$")
OTHER_TOKEN_RE = re.compile(r"^if (?:an effect would create )?one or more [a-z ]*tokens would be created|^if an effect would create one or more")


@dataclass(frozen=True)
class TriggerDoubler:
    """One more time for each triggered ability that fits.

    cause: what sets the ability off ("enters", "dies", "attacks", "cast"),
    or "" for anything; cause_types: the types of what entered, died,
    attacked or was cast (empty: any). The rest is about the permanent whose
    ability it is: source_types (any of them; empty: any permanent you
    control), another (not the doubler itself), chosen (of the chosen
    creature type), colorless, legendary, max_power (its power is this or
    less; -1: any), equipped (the creature the doubler is attached to), and
    spells (a colorless spell's own "when you cast it" abilities too)."""

    cause: str = ""
    cause_types: frozenset[str] = frozenset()
    source_types: frozenset[str] = frozenset()
    another: bool = False
    chosen: bool = False
    colorless: bool = False
    legendary: bool = False
    max_power: int = -1
    equipped: bool = False
    spells: bool = False

    def describe(self) -> str:
        if self.cause:
            what = " or ".join(sorted(self.cause_types)) or "anything"
            verb = {"enters": "entering", "dies": "dying", "attacks": "attacking", "cast": "being cast"}[self.cause]
            return f"a triggered ability set off by {what} {verb} triggers an additional time"
        parts = []
        if self.equipped:
            parts.append("the equipped creature")
        else:
            words = (["another"] if self.another else []) + (["colorless"] if self.colorless else []) + (
                ["legendary"] if self.legendary else []) + [" or ".join(sorted(self.source_types)) or "permanent"]
            subject = " ".join(words)
            parts.append(("" if self.another else "an " if subject[0] in "aeiou" else "a ") + subject + " you control")
            if self.chosen:
                parts.append("of the chosen type")
            if self.max_power >= 0:
                parts.append(f"with power {self.max_power} or less")
        whose = " ".join(parts) + (" (and colorless spells you cast)" if self.spells else "")
        return f"a triggered ability of {whose} triggers an additional time"


@dataclass(frozen=True)
class TokenDoubler:
    """times: 2 for "twice that many", 3 for "three times"; types: only
    creature or artifact tokens (empty: any token)."""

    times: int
    types: frozenset[str] = frozenset()

    def describe(self) -> str:
        what = " or ".join(sorted(self.types)) + " " if self.types else ""
        many = "twice" if self.times == 2 else f"{self.times} times"
        return f"makes {many} as many {what}tokens"


def _singular(word: str) -> str:
    word = word.strip()
    for a in ("a ", "an "):
        word = word.removeprefix(a)
    return word[:-1] if word.endswith("s") and not word.endswith("ss") else word


def _source(what: str) -> TriggerDoubler | None:
    """"another creature you control of the chosen type" and the like."""
    if what == "equipped creature":
        return TriggerDoubler(equipped=True)
    w = what.replace(" you control", "")
    another = "another " in w
    chosen = " of the chosen type" in w
    power = re.search(r" with power (\d+) or less", w)
    w = re.sub(r" of the chosen type| with power \d+ or less|another ", "", w)
    colorless = "colorless " in w
    legendary = "legendary " in w
    w = w.replace("colorless ", "").replace("legendary ", "")
    nouns = {_singular(n) for n in re.split(r" or |, ", w) if n.strip()}
    if not nouns or any(" " in n or "cardname" in n for n in nouns):
        return None
    spells = "spell" in nouns
    types = frozenset(nouns - {"spell", "permanent"})
    return TriggerDoubler(source_types=types, another=another, chosen=chosen, colorless=colorless, legendary=legendary,
                          max_power=int(power[1]) if power else -1, spells=spells)


def read_doublers(lines: list[str], notes: list[str]) -> tuple[tuple[TriggerDoubler, ...], tuple[TokenDoubler, ...], set[int]]:
    """(trigger doublers, token doublers, lines used)."""
    triggers: list[TriggerDoubler] = []
    tokens: list[TokenDoubler] = []
    used: set[int] = set()
    for i, line in enumerate(lines):
        s = line.rstrip(".")
        if m := CAUSE_RE.match(s):
            types = frozenset(_singular(t) for t in m["what"].split(" or ")) - {"permanent"}
            triggers.append(TriggerDoubler(cause=CAUSES[m["ev"]], cause_types=types))
            used.add(i)
            if s.startswith("as long as"):
                notes.append(f"its condition is not checked: '{s.split(',')[0][:50]}'")
        elif m := CAST_CAUSE_RE.match(s):
            triggers.append(TriggerDoubler(cause="cast", cause_types=frozenset(_singular(t) for t in m["what"].split(" or "))))
            used.add(i)
        elif m := SOURCE_RE.match(s):
            d = _source(m["what"])
            if d is None:
                notes.append(f"trigger doubling not modelled: '{s[:60]}'")
            else:
                triggers.append(d)
            used.add(i)
        elif m := TOKEN_RE.match(s):
            kind = (m["a"] or m["b"] or "").strip()
            tokens.append(TokenDoubler(3 if m["k"] == "three times" else 2, frozenset({kind}) if kind else frozenset()))
            used.add(i)
        elif OTHER_TOKEN_RE.match(s) and "token" in s:
            notes.append(f"token replacement not modelled: '{s[:60]}'")
            used.add(i)
    return tuple(triggers), tuple(tokens), used
