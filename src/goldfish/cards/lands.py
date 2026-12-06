"""Land faces: mana, entering tapped, fetching and bouncing."""

from __future__ import annotations

import re

from goldfish.cards.activated import read_activated
from goldfish.cards.cost_reduction import read_cost_reductions
from goldfish.cards.cycling import CYCLING_RE
from goldfish.cards.kill_effects import read_kill_effects
from goldfish.cards.mana_abilities import fallback_profile, parse_mana_lines
from goldfish.cards.mana_statics import read_mana_statics
from goldfish.cards.model import LandFace, LandFilter
from goldfish.cards.opponent_only import set_aside
from goldfish.cards.text import (
    BASIC_TYPE_BITS,
    basic_types_in,
    count_word,
    is_keyword_line,
    normalise_text,
    singular,
    split_type_line,
)
from goldfish.mana.sources import ManaOption, describe_profile, make_profile

# A fetch land's "sacrifice: search ... put it onto the battlefield" (Evolving Wilds, Polluted Delta), or
# one that sacrifices itself as it enters ("when cardname enters, sacrifice it. when you do, search", Riveteers Overlook).
FETCH_RE = re.compile(
    r"(?:sacrifice cardname: |when cardname enters, sacrifice it\. when you do, )search your library for (?P<what>[^.]*?) cards?, "
    r"put (?:it|them) onto the battlefield(?P<t> tapped)?"
)


def parse_land_face(face: dict, rec: dict, identity: int) -> LandFace:
    name = face.get("name", rec["name"])
    type_words, subtypes = split_type_line(face.get("type_line", ""))
    notes: list[str] = []
    lines = set_aside(normalise_text(face.get("oracle_text", ""), name), notes)[0]

    ml = parse_mana_lines(lines, identity)
    notes.extend(ml.notes)
    options, used = ml.options, ml.used
    for t, bit in BASIC_TYPE_BITS.items():
        if t in subtypes:
            options.append(ManaOption(0, (bit,)))
    mana = make_profile(options, sacrifice=ml.sacrifice) if options else None
    statics = read_mana_statics(lines, notes)  # Urborg: what it gives your other lands (also kept on the card model)
    used |= statics.used

    etb: tuple = ("untapped",)
    fetch = None
    fetch_untap = 0
    bounce = False
    for i, line in enumerate(lines):
        if "enters tapped" in line or "enters the battlefield tapped" in line:
            used.add(i)
            if re.search(r"you may pay \d+ life\. if you don't", line):
                etb = ("untapped",)
                notes.append("pays life to enter untapped (life not modelled)")
            elif m := re.search(r"you may reveal an? (.+?) card from your hand", line):
                etb = ("reveal_type", basic_types_in(m[1]))
            elif "unless" in line:
                cond = line.split("unless", 1)[1]
                if re.search(r"you control two or more other lands", cond):
                    etb = ("min_other_lands", 2)
                elif re.search(r"you control two or fewer other lands", cond):
                    etb = ("max_other_lands", 2)
                elif re.search(r"you control two or more basic lands", cond):
                    etb = ("min_basic_lands", 2)
                elif re.search(r"you have two or more opponents", cond):
                    etb = ("opponents", 2)
                elif re.search(r"you control a legendary creature", cond):
                    etb = ("legendary_creature", None)
                elif (m := re.search(r"you control (\w+) or more other (\w+)", cond)) and count_word(m[1]) and basic_types_in(singular(m[2])):
                    etb = ("min_type", (count_word(m[1]), basic_types_in(singular(m[2]))))  # Mystic Sanctuary
                elif re.match(r"\s*you control an? ", cond) and basic_types_in(cond):
                    etb = ("control_type", basic_types_in(cond))
                else:
                    etb = ("tapped",)
                    notes.append(f"enters-tapped condition not understood, always tapped: '{cond.strip()[:60]}'")
            else:
                etb = ("tapped",)
        if fm := FETCH_RE.search(line):
            used.add(i)
            what = fm["what"]
            types = basic_types_in(what)
            filt = LandFilter(types, "basic" in what)
            fetch = (filt, bool(fm["t"]))
            if um := re.search(r"then if you control (\w+) or more lands, untap that land", line):
                fetch_untap = count_word(um[1]) or 0
            elif "untap that land" in line:
                notes.append("conditional untap of the fetched land ignored (stays tapped)")
            if gm := re.search(r"and you gain (\w+) life", line):
                notes.append(f"the {gm[1]} life it gains is not modelled (your own life matters little in a goldfish)")
        if re.search(r"when cardname enters, return a land you control to its owner's hand", line):
            used.add(i)
            bounce = True

    if mana is None and fetch is None and not ml.board:
        if ml.unsupported:
            mana = fallback_profile(face if "produced_mana" in face else rec)
            if mana is not None:
                notes.append("mana ability only partly understood: treated as {T}: " + describe_profile(mana))
        if mana is None and fetch is None and not statics.grants:
            notes.append("land with no modelled mana ability")

    # Abilities such as Myriad Landscape's fetch are read, and noted, with the
    # card's other abilities (goldfish.cards.build._read_land_abilities).
    used |= read_activated(lines, used, False, [], quiet=True)[1]
    # What it does as it enters ("when it enters, scry 1"), from the lines not read above.
    effects, eused = read_kill_effects([ln if i not in used else "" for i, ln in enumerate(lines)], False, False, notes)
    used |= eused
    if any("chosen type" in ln for ln in lines):  # Cavern of Souls: the type is the deck's most common creature type
        used |= {i for i, ln in enumerate(lines) if re.match(r"^as cardname enters, choose a creature type\.?$", ln)}
    used |= {i for i, ln in enumerate(lines) if CYCLING_RE.match(ln)}  # cycling is read with the card (goldfish.cards.build)
    used |= read_cost_reductions(lines, notes)[1]  # Eye of Ugin: read with the card too
    ignored = [ln for i, ln in enumerate(lines) if i not in used and not is_keyword_line(ln)]
    for ln in ignored:
        notes.append(f"ignored: '{ln[:70]}'")
    return LandFace(
        name=name,
        mana=mana,
        etb=etb,
        fetch=fetch,
        bounce=bounce,
        subtypes=frozenset(s for s in subtypes if s in BASIC_TYPE_BITS),
        basic="basic" in type_words,
        notes=notes,
        effects=tuple(effects),
        board_mana=tuple(ml.board),
        fetch_untap=fetch_untap,
        grants=tuple(g for g in statics.grants if g.scope == "lands"),
    )
