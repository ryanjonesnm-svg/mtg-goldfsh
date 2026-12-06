"""Modal text ("choose one", a dash, and its bullets): which modes a goldfish uses.

Each mode is read on its own and scored for a goldfish: a mode toward a win
(damage, poison, milling) first, then cards (draws, searches, returns), then
mana and the board (rituals, Treasure, tokens, counters, pumps), then
anything else it does; a mode that does nothing in a goldfish (removal,
opponents' graveyards) scores nothing. "Choose one" keeps the best mode,
"choose two" the best two, and "choose one or more", "one or both" or "any
number" keep every mode. "You may choose both instead if you control a
commander" (Akroma's Will) keeps both, as the commander is usually out by
the time it is cast. The modes not kept are left out of the reading, so
their effects never happen. An ability word before a trigger's modes
("landfall" and a dash) is passed over.

When no mode does anything in a goldfish (every mode is removal) the card is
read as before, so its removal is still held. A mode of an entering or a
"beginning of" trigger becomes that trigger with the mode's text, so it is
read like any other."""

from __future__ import annotations

import re

from goldfish.cards.effect_model import BUILD_KINDS, KILL_KINDS
from goldfish.cards.effects import classify_spell_text
from goldfish.cards.kill_effects import read_kill_effects
from goldfish.cards.text import EM_DASH
from goldfish.cards.triggers import strip_ability_word

MODE_HEAD = re.compile(
    rf"^(?:(?P<when>(?:when|whenever|at the beginning)[^,]*), )?choose (?P<k>one or both|one or more|any number|one|two|three)"
    rf"(?: that hasn't been chosen this turn)?(?: {EM_DASH}|(?P<both>\. if you control a commander as you cast cardname, you may "
    rf"choose both instead\.))$")
MODE_NAME = re.compile(rf"^[a-z' ,\-]+ {EM_DASH} ")  # a mode's name, a dash, its text ("sell contraband", "create a treasure token")
COUNT = {"one": 1, "two": 2, "three": 3}
CARD_KINDS = frozenset({"draw", "tutor", "land_search", "impulse", "dig", "regrow", "wheel", "discard_hand"})
BOARD_KINDS = BUILD_KINDS | frozenset({"treasure", "copy_token", "add_mana", "pump", "land_from_hand", "extra_land_now",
                                       "untap_lands", "copy_spell"})


def _score(text: str, is_spell: bool, identity: int, x_ok: bool) -> int:
    effects, ritual, _used, removal = classify_spell_text([text], is_spell, identity, [])
    effects = effects + read_kill_effects([text], is_spell, x_ok, [])[0]
    kinds = {e.kind for e in effects}
    if kinds & (KILL_KINDS - BUILD_KINDS):
        return 4
    if kinds & CARD_KINDS:
        return 3
    if ritual or kinds & BOARD_KINDS:
        return 2
    return 1 if kinds and not removal else 0


def choose_modes(lines: list[str], is_spell: bool, identity: int, x_ok: bool,
                 notes: list[str]) -> tuple[list[str], set[int]]:
    """The lines with the modes not used blanked (and a trigger's modes made
    lines of that trigger), and the line indices this has read: each mode
    header and the modes left out."""
    out = list(lines)
    used: set[int] = set()
    for h, head in enumerate(lines):
        m = MODE_HEAD.match(strip_ability_word(head))
        if not m:
            continue
        modes = []
        for j in range(h + 1, len(lines)):
            if not lines[j].startswith("•"):
                break
            modes.append(j)
        if not modes:
            continue
        texts = {j: MODE_NAME.sub("", lines[j].lstrip("• ").strip()) for j in modes}
        when = m["when"]
        reads = {j: (f"{when}, {texts[j]}" if when else texts[j]) for j in modes}
        scores = {j: _score(f"• {texts[j]}", True, identity, x_ok) for j in modes}  # what the mode does, wherever it is
        used.add(h)
        if max(scores.values()) == 0:
            continue  # nothing a goldfish would choose: read as it is (its removal is held)
        out[h] = ""  # the header is read here
        k = len(modes) if m["k"] in ("one or both", "one or more", "any number") or m["both"] else COUNT[m["k"]]
        keep = sorted(sorted(modes, key=lambda j: (-scores[j], j))[:k])
        for j in modes:
            if j in keep:
                out[j] = reads[j] if when else lines[j]
            else:
                out[j] = ""
                used.add(j)
        if k < len(modes):
            chosen = "; ".join(texts[j][:50] for j in keep)
            notes.append(f"modal, choose {m['k']}: uses '{chosen}', the mode{'s' if k > 1 else ''} most useful in a goldfish")
        elif m["both"]:
            notes.append("modal: both modes are used, as your commander is usually on the battlefield by then")
        elif len(modes) > 1:
            notes.append(f"modal, choose {m['k']}: every mode is used each time")
    return out, used
