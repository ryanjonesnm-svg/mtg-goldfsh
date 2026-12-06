"""Static permissions to play cards from somewhere other than your hand:
the top of your library (Courser of Kruphix, Future Sight, Mystic Forge,
Bolas's Citadel) and lands from your graveyard (Crucible of Worlds).

Each permission is a rule: "top:land", "top:spell", "top:<card type>"
(artifact, creature, colorless), "top:life" (a spell cast from the top is
paid with life equal to its mana value, Bolas's Citadel) and
"graveyard:land". Looking at or revealing the top card is read with them: a
goldfish has no one to hide it from."""

from __future__ import annotations

import re

PLAY_RES = (
    (re.compile(r"^you may play lands from the top of your library$"), ("top:land",)),
    (re.compile(r"^you may play lands and cast spells from the top of your library$"), ("top:land", "top:spell")),
    (re.compile(r"^you may cast spells from the top of your library$"), ("top:spell",)),
    (re.compile(r"^you may play lands from your graveyard$"), ("graveyard:land",)),
)
TYPED_RE = re.compile(r"^you may cast (?P<a>artifact|creature|colorless) spells(?: and (?P<b>artifact|creature|colorless) spells)? "
                      r"from the top of your library$")
LIFE_RE = re.compile(r"^if you cast a spell this way, pay life equal to its mana value rather than pay its mana cost$")
LOOK_RE = re.compile(r"^(?:you may look at the top card of your library (?:any time|at any time)|"
                     r"play with the top card of your library revealed)$")


def read_play_from(lines: list[str]) -> tuple[frozenset[str], set[int]]:
    """(rules, lines used). A line is used only when each of its sentences
    is read; looking at the top card only with a rule to play from it."""
    rules: set[str] = set()
    used: set[int] = set()
    look: set[int] = set()
    for i, line in enumerate(lines):
        sentences = [s.strip() for s in re.split(r"(?<=\.)\s+", line) if s.strip()]
        read = 0
        top_spells = False  # a rule in this line to cast spells from the top, which a life payment goes with
        for s in (s.rstrip(".") for s in sentences):
            if LOOK_RE.match(s):
                look.add(i)
                read += 1
                continue
            if m := TYPED_RE.match(s):
                rules |= {f"top:{t}" for t in (m["a"], m["b"]) if t}
                read, top_spells = read + 1, True
                continue
            if LIFE_RE.match(s):
                if top_spells:  # not Valgavoth's, which is for cards it exiled
                    rules.add("top:life")
                    read += 1
                continue
            for rx, found in PLAY_RES:
                if rx.match(s):
                    rules.update(found)
                    read += 1
                    top_spells = top_spells or any(r != "top:land" and r.startswith("top:") for r in found)
                    break
        if read and read == len(sentences) and i not in look:
            used.add(i)
    if any(r.startswith("top:") for r in rules):
        used |= look
    return frozenset(rules), used


def describe_play_from(rules: frozenset[str]) -> list[str]:
    out = []
    top = sorted(r[4:] for r in rules if r.startswith("top:") and r != "top:life")
    if top:
        what = ", ".join("lands" if t == "land" else ("spells" if t == "spell" else f"{t} spells") for t in top)
        out.append(f"you may play {what} from the top of your library")
    if "top:life" in rules:
        out.append("a spell cast from the top is paid with life equal to its mana value (down to 10 life)")
    if "graveyard:land" in rules:
        out.append("you may play lands from your graveyard")
    return out
