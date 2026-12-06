"""Triggered abilities (Tier 2): the opening words of a trigger ("whenever a
creature you control attacks") as a Trigger, with the effects that follow.

A card's own "when this enters" is read as part of resolving it
(goldfish.cards.kill_effects and goldfish.cards.effects), not here. A trigger
whose opening words or effects cannot be read is noted, never guessed."""

from __future__ import annotations

import re
from dataclasses import replace

from goldfish.cards.effect_model import CHOSEN_TYPE, Condition, Trigger
from goldfish.cards.effect_text import read_effects
from goldfish.cards.text import EM_DASH, count_word, singular

# Longest first: a regex alternation takes the first that matches.
PLAYER = (r"(?:a player or planeswalker|an opponent or planeswalker|a player or battle|one or more players|"
          r"one or more opponents|a player|an opponent)")
WHOSE = r"(?P<whose>your|each|each player's|each opponent's|the)"
WHAT = r"(?P<another>another |a |an )(?P<nontoken>nontoken )?(?P<what>[a-z ,]+?)"
WITH = (r"(?: with power (?P<power>\d+) or greater| with power (?P<pmax>\d+) or less| with mana value (?P<mvmax>\d+) or less|"
        r" with (?P<with>[a-z]+(?: [a-z]+)?))?")
CHOSEN = r"(?P<chosen> of the chosen type)?"
AT_MOST = r"(?:(?:each )?with (?:power (?P<pmax>\d+) or less|mana value (?P<mvmax>\d+) or less) )?"
SOME = r"one or more (?P<another>other )?(?P<what>[a-z ,]+?) "  # "one or more other creatures you control with power 2 or less"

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
    (r"^whenever cardname attacks(?: or blocks)?(?: and isn't blocked)?(?: a player| an opponent| each combat)?"
     r"(?P<targeted> or becomes the target of a spell)?", "attacks", "self"),
    (rf"^whenever cardname deals (?:combat )?damage to {PLAYER}(?: or dies)?", "combat_damage", "self"),
    (r"^when(?:ever)? cardname dies", "dies", "self"),
    (rf"^whenever (?:equipped|enchanted) creature deals (?:combat )?damage to {PLAYER}", "combat_damage", "equipped"),
    (r"^whenever (?:equipped|enchanted) creature attacks", "attacks", "equipped"),
    (r"^whenever (?:equipped|enchanted) creature dies", "dies", "equipped"),  # Skullclamp
    (r"^whenever you attack", "attack", "self"),
    (r"^whenever one or more creatures you control attack", "attack", "self"),
    (rf"^whenever {WHAT} you control{CHOSEN}{WITH} attacks", "attacks", "any"),
    (rf"^whenever {WHAT} you control{WITH} deals combat damage to {PLAYER}", "combat_damage", "any"),
    (rf"^whenever one or more (?P<what>[a-z ,]+?) you control deal combat damage to {PLAYER}", "combat_damage_group", "any"),
    (rf"^whenever {SOME}(?:you control )?{AT_MOST}enter(?: the battlefield)?(?: under your control)?", "enters", "any"),
    (rf"^whenever {SOME}(?:you control )?{AT_MOST}die", "dies", "any"),
    (rf"^whenever {WHAT} (?:you control{CHOSEN}{WITH} )?enters(?: the battlefield)?(?: under your control)?", "enters", "any"),
    (r"^whenever cardname (?:or|and/or one or more) (?:another |other )?(?P<nontoken>nontoken )?(?P<what>[a-z ,]+?) "
     r"(?:you control )?enters?(?: the battlefield)?(?: under your control)?", "enters", "any"),
    (rf"^whenever {WHAT} (?:you control )?dies", "dies", "any"),
    (r"^whenever cardname or another (?P<nontoken>nontoken )?(?P<what>[a-z ,]+?) (?:you control )?dies", "dies", "any"),
    (r"^when you cast cardname", "cast", "self"),
    (r"^whenever you cast a spell(?P<chosen> of the chosen type)", "cast", "any"),  # Reflections of Littjara
    (r"^whenever you cast a spell", "cast", "any"),
    (r"^whenever you cast (?:a|an) (?P<what>creature) spell(?P<chosen> of the chosen type)", "cast", "any"),
    (r"^whenever you cast or copy an? (?P<what>instant or sorcery) spell", "cast", "any"),  # magecraft: copies are not counted
    (r"^whenever you cast (?:a|an) (?P<what>[a-z ,]+?) spell(?: with mana value (?:(?P<mvmin>\d+) or greater|"
     r"(?P<mvmax>\d+) or less|(?P<mvset>\d+(?:, \d+)*,? or \d+)))?", "cast", "any"),
    (r"^whenever you gain life(?P<once> for the first time (?:each|during each of your) turns?)?", "gain_life", "self"),
    (r"^whenever an opponent loses life", "opponent_loses_life", "self"),
    (r"^whenever you draw a card", "draw", "self"),
    (r"^whenever an opponent draws a card", "opponent_draws", "self"),
    (r"^whenever you proliferate", "proliferate", "self"),
    (r"^whenever one or more \+1/\+1 counters are put on (?P<another>another |a )(?P<what>creature|permanent) you control",
     "counters", "any"),
    (r"^whenever (?:a|one or more) \+1/\+1 counters? (?:is|are) put on cardname", "counters", "self"),
    (r"^whenever you put one or more (?:\+1/\+1 counters|(?P<anykind>counters)) on (?P<another>another |a )(?P<what>creature|permanent)"
     r"(?: or player)?(?: you control)?", "counters", "any"),
    (r"^whenever you put one or more \+1/\+1 counters on cardname", "counters", "self"),
    (r"^when(?:ever)? cardname has (?P<n>\w+) or more (?P<counter>[a-z]+) counters on it", "counters", "self"),
)
HEAD_RES = tuple((re.compile(rx), event, source) for rx, event, source in HEADS)
# What an opponent does: never happens in a goldfish.
OPPONENT_HEAD = re.compile(r"^when(?:ever)? (?:an opponent|a player|each opponent|target opponent|an? [a-z ]+ an opponent controls|"
                           r"a source an opponent controls|a source deals damage to you|you're dealt damage)")
ABILITY_WORD = re.compile(rf"^[a-z0-9' \-]+ {EM_DASH} (?=when|whenever|at the beginning|at end)")  # "landfall", then a dash
TRAILING = ("this ability triggers only once each turn", "this ability triggers only once")


def strip_ability_word(line: str) -> str:
    """The line without an ability word before a trigger ("landfall", a dash, then "whenever ...")."""
    return ABILITY_WORD.sub("", line)


def is_trigger_line(line: str) -> bool:
    return line.startswith(("when", "whenever", "at the beginning", "at end"))


def read_triggers(lines: list[str], notes: list[str], skip: set[int] = frozenset()) -> tuple[list[Trigger], set[int]]:
    """The triggers of a permanent's lines, and the lines used. skip: lines
    already read (a mana Aura's "whenever enchanted land is tapped")."""
    triggers: list[Trigger] = []
    used: set[int] = set()
    for i, line in enumerate(lines):
        if i in skip:
            continue
        line = strip_ability_word(line)
        if not is_trigger_line(line):
            continue
        if also := re.match(r"^when cardname enters and (whenever [^,]+, .*)$", line):
            line = also[1]  # "when it enters and whenever you cast a big spell": the entering is read with resolving it
        elif re.match(r"^when(?:ever)? cardname enters(?! or attacks)", line):
            continue  # its own entering: read as part of resolving it
        used.add(i)
        # "whenever a creature you control enters or attacks": one trigger for each event
        both = re.match(r"^(whenever (?!cardname)[^,]+?) enters or attacks(, .*)$", line)
        for one in ((f"{both[1]} enters{both[2]}", f"{both[1]} attacks{both[2]}") if both else (line,)):
            trig = _read_one(one, notes)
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
        if line.startswith("whenever one or more") and event in ("enters", "dies") and not once:
            notes.append("'one or more' fires for each one, not once for each batch")
        for s in reading.unread:
            if not s.startswith(TRAILING):
                notes.append(f"part of a trigger not modelled: '{s[:60]}'")
        if m.groupdict().get("targeted"):
            notes.append("only its attacks trigger it: becoming the target of your own spell matters little in a goldfish")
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
    if g.get("another") in ("another ", "other "):
        fields["another"] = True
    if g.get("pmax"):
        fields["max_power"] = int(g["pmax"])
    if g.get("mvmax"):
        fields["max_mv"] = int(g["mvmax"])
    if g.get("mvmin"):
        fields["min_mv"] = int(g["mvmin"])
    if g.get("mvset"):  # "with mana value 4, 5, or 6": a run of values
        values = sorted(int(v) for v in re.findall(r"\d+", g["mvset"]))
        if values != list(range(values[0], values[-1] + 1)):
            return None
        fields["min_mv"], fields["max_mv"] = values[0], values[-1]
    if g.get("what") in ("tokens", "creature tokens"):
        fields["token_only"] = True
        g = {**g, "what": "creature" if g["what"] == "creature tokens" else ""}
    if g.get("nontoken"):
        fields["nontoken"] = True
    if g.get("with"):  # "a creature you control with deathtouch"
        fields["requires"] = frozenset({"kw:" + g["with"]})
    if g.get("power"):  # "a creature you control with power 4 or greater"
        fields["min_power"] = int(g["power"])
    if g.get("what"):
        filt = _filter(g["what"])
        if filt is None:
            return None
        fields["filter"], fields["exclude"] = filt
    if g.get("chosen"):  # "of the chosen type": the deck's most common creature type, set when the deck is prepared
        fields["requires"] = fields.get("requires", frozenset()) | {CHOSEN_TYPE}
    if event == "counters" and g.get("counter"):
        n = count_word(g["n"])
        if n is None:
            return None
        fields["state"] = Condition("counters", n, counter=g["counter"])
        return fields
    if event == "counters":
        fields["counter"] = "" if g.get("anykind") else "+1/+1"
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
        if word == "historic":
            return None
        want.add(word)
    return frozenset(want), frozenset(exclude)
