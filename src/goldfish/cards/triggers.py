"""Triggered abilities (Tier 2): the opening words of a trigger ("whenever a
creature you control attacks") as a Trigger, with the effects that follow.

A card's own "when this enters" is read as part of resolving it
(goldfish.cards.kill_effects and goldfish.cards.effects), not here. A trigger
whose opening words or effects cannot be read is noted, never guessed."""

from __future__ import annotations

import re
from dataclasses import replace

from goldfish.cards.effect_model import Condition, Trigger
from goldfish.cards.effect_text import read_effects
from goldfish.cards.text import EM_DASH, count_word, singular

# Longest first: a regex alternation takes the first that matches.
PLAYER = (r"(?:a player or planeswalker|an opponent or planeswalker|a player or battle|one or more players|"
          r"one or more opponents|a player|an opponent)")
WHOSE = r"(?P<whose>your|each|each player's|each opponent's|the)"
WHAT = r"(?P<another>another |a |an )(?P<nontoken>nontoken )?(?P<what>[a-z ,]+?)"
WITH = r"(?: with (?P<with>[a-z]+(?: [a-z]+)?))?"

# (pattern, event, source). A pattern's groups set the rest: whose, what
# (the filter), another, nontoken, once, n and counter.
HEADS = (
    (rf"^at the beginning of {WHOSE} (?:upkeep|draw step)", "upkeep", "self"),
    (r"^at the beginning of (?P<whose>your) (?:precombat |first )?main phase", "main", "self"),
    (r"^at the beginning of (?P<whose>your) (?:postcombat|second) main phase", "main2", "self"),
    (r"^at the beginning of combat on (?P<whose>your) turn", "combat", "self"),
    (r"^at the beginning of (?P<whose>each) combat", "combat", "self"),
    (rf"^at the beginning of {WHOSE} end step", "end", "self"),
    (r"^whenever cardname enters or attacks", "attacks", "self"),
    (r"^whenever cardname attacks(?: or blocks)?(?: and isn't blocked)?(?: a player| an opponent| each combat)?", "attacks", "self"),
    (rf"^whenever cardname deals (?:combat )?damage to {PLAYER}(?: or dies)?", "combat_damage", "self"),
    (r"^when(?:ever)? cardname dies", "dies", "self"),
    (rf"^whenever (?:equipped|enchanted) creature deals (?:combat )?damage to {PLAYER}", "combat_damage", "equipped"),
    (r"^whenever (?:equipped|enchanted) creature attacks", "attacks", "equipped"),
    (r"^whenever you attack", "attack", "self"),
    (r"^whenever one or more creatures you control attack", "attack", "self"),
    (rf"^whenever {WHAT} you control{WITH} attacks", "attacks", "any"),
    (rf"^whenever {WHAT} you control{WITH} deals combat damage to {PLAYER}", "combat_damage", "any"),
    (rf"^whenever one or more (?P<what>[a-z ,]+?) you control deal combat damage to {PLAYER}", "combat_damage_group", "any"),
    (rf"^whenever {WHAT} (?:you control )?enters(?: the battlefield)?(?: under your control)?", "enters", "any"),
    (r"^whenever cardname (?:or|and/or one or more) (?:another |other )?(?P<nontoken>nontoken )?(?P<what>[a-z ,]+?) "
     r"(?:you control )?enters?(?: the battlefield)?(?: under your control)?", "enters", "any"),
    (rf"^whenever {WHAT} (?:you control )?dies", "dies", "any"),
    (r"^whenever cardname or another (?P<nontoken>nontoken )?(?P<what>[a-z ,]+?) (?:you control )?dies", "dies", "any"),
    (r"^when you cast cardname", "cast", "self"),
    (r"^whenever you cast a spell", "cast", "any"),
    (r"^whenever you cast (?:a|an) (?P<what>[a-z ,]+?) spell", "cast", "any"),
    (r"^whenever you gain life(?P<once> for the first time (?:each|during each of your) turns?)?", "gain_life", "self"),
    (r"^whenever an opponent loses life", "opponent_loses_life", "self"),
    (r"^whenever you draw a card", "draw", "self"),
    (r"^whenever an opponent draws a card", "opponent_draws", "self"),
    (r"^whenever you proliferate", "proliferate", "self"),
    (r"^whenever one or more \+1/\+1 counters are put on (?P<another>another |a )(?P<what>creature|permanent) you control",
     "counters", "any"),
    (r"^whenever one or more \+1/\+1 counters are put on cardname", "counters", "self"),
    (r"^when(?:ever)? cardname has (?P<n>\w+) or more (?P<counter>[a-z]+) counters on it", "counters", "self"),
)
HEAD_RES = tuple((re.compile(rx), event, source) for rx, event, source in HEADS)
# What an opponent does: never happens in a goldfish.
OPPONENT_HEAD = re.compile(r"^when(?:ever)? (?:an opponent|a player|each opponent|target opponent|an? [a-z ]+ an opponent controls|"
                           r"a source an opponent controls|a source deals damage to you|you're dealt damage)")
ABILITY_WORD = re.compile(rf"^[a-z0-9' \-]+ {EM_DASH} (?=when|whenever|at the beginning|at end)")  # "landfall", then a dash
TRAILING = ("this ability triggers only once each turn", "this ability triggers only once")


def is_trigger_line(line: str) -> bool:
    return line.startswith(("when", "whenever", "at the beginning", "at end"))


def read_triggers(lines: list[str], notes: list[str]) -> tuple[list[Trigger], set[int]]:
    """The triggers of a permanent's lines, and the lines used."""
    triggers: list[Trigger] = []
    used: set[int] = set()
    for i, line in enumerate(lines):
        line = ABILITY_WORD.sub("", line)
        if not is_trigger_line(line):
            continue
        if re.match(r"^when(?:ever)? cardname enters(?! or attacks)", line):
            continue  # its own entering: read as part of resolving it
        trig = _read_one(line, notes)
        used.add(i)
        if trig is not None:
            triggers.append(trig)
    return triggers, used


def _read_one(line: str, notes: list[str]) -> Trigger | None:
    for rx, event, source in HEAD_RES:
        m = rx.match(line)
        if not m:
            continue
        rest = line[m.end():]
        fields = _head_fields(m, event, source) if rest.startswith(", ") else None
        if fields is None:
            break
        reading = read_effects(rest[2:], resolving=False, x_ok=False, line=line)
        notes.extend(reading.notes)
        effects = reading.effects
        if not effects:
            break
        once = fields.pop("once", False) or any(t in line for t in TRAILING)
        for s in reading.unread:
            if not s.startswith(TRAILING):
                notes.append(f"part of a trigger not modelled: '{s[:60]}'")
        state = fields.pop("state", None)
        if state is not None:  # "when it has N or more counters on it, ..."
            effects = [replace(e, condition=state) for e in effects]
        head = m.group(0).replace("cardname", "it")
        return Trigger(event, tuple(effects), head, source=source, once=once, **fields)
    if OPPONENT_HEAD.match(line):
        notes.append(f"triggers on something an opponent does, which never happens in a goldfish: '{line[:70]}'")
    else:
        notes.append(f"trigger not modelled: '{line[:70]}'")
    return None


def _head_fields(m, event: str, source: str) -> dict | None:
    """The Trigger fields a head's groups give, or None when its filter
    names something the engine cannot match (a colour, "historic")."""
    g = m.groupdict()
    fields: dict = {}
    if g.get("whose"):
        fields["whose"] = {"your": "you", "each": "each", "each player's": "each", "the": "each", "each opponent's": "opponent"}[g["whose"]]
    if g.get("once"):
        fields["once"] = True
    if g.get("another") == "another ":
        fields["another"] = True
    if g.get("nontoken"):
        fields["nontoken"] = True
    if g.get("with"):  # "a creature you control with deathtouch"
        fields["requires"] = frozenset({"kw:" + g["with"]})
    if g.get("what"):
        filt = _filter(g["what"])
        if filt is None:
            return None
        fields["filter"], fields["exclude"] = filt
    if event == "counters" and g.get("counter"):
        n = count_word(g["n"])
        if n is None:
            return None
        fields["state"] = Condition("counters", n, counter=g["counter"])
        return fields
    if event == "counters":
        fields["counter"] = "+1/+1"
    return fields


def _filter(what: str) -> tuple[frozenset[str], frozenset[str]] | None:
    """(types any of which the subject must have, types it must not have)."""
    words = [w.strip() for w in re.split(r",? or |, |,? and/or ", what) if w.strip()]
    want, exclude = set(), set()
    for w in words:
        w = w.removesuffix(" card").removesuffix(" spell").strip()
        if w.startswith("non"):
            exclude.add(singular(w[3:].strip("-")))
            continue
        parts = w.split()
        if len(parts) == 2 and parts[1] in ("creature", "creatures"):
            want.add(singular(parts[0]))  # "elf creature"
            continue
        if len(parts) != 1:
            return None
        word = singular(parts[0])
        if word in ("permanent", "spell", "card"):
            continue
        if word in ("white", "blue", "black", "red", "green", "colorless", "multicolored", "monocolored", "historic"):
            return None
        want.add(word)
    return frozenset(want), frozenset(exclude)
