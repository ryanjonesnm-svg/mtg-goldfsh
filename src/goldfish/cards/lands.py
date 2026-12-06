"""Land faces: mana, entering tapped, fetching and bouncing."""

from __future__ import annotations

import re

from goldfish.cards.activated import read_activated
from goldfish.cards.mana_abilities import fallback_profile, parse_mana_lines
from goldfish.cards.model import LandFace, LandFilter
from goldfish.cards.text import (
    BASIC_TYPE_BITS,
    basic_types_in,
    is_keyword_line,
    normalise_text,
    split_type_line,
)
from goldfish.mana.sources import ManaOption, describe_profile, make_profile

# A fetch land's "sacrifice: search ... put it onto the battlefield" (Evolving Wilds, Polluted Delta).
FETCH_RE = re.compile(
    r"sacrifice cardname: search your library for (?P<what>[^.]*?) cards?, put (?:it|them) onto the battlefield(?P<t> tapped)?"
)


def parse_land_face(face: dict, rec: dict, identity: int) -> LandFace:
    name = face.get("name", rec["name"])
    type_words, subtypes = split_type_line(face.get("type_line", ""))
    lines = normalise_text(face.get("oracle_text", ""), name)
    notes: list[str] = []

    options, sacrifice, used, mnotes, unsupported = parse_mana_lines(lines, identity)
    notes.extend(mnotes)
    for t, bit in BASIC_TYPE_BITS.items():
        if t in subtypes:
            options.append(ManaOption(0, (bit,)))
    mana = make_profile(options, sacrifice=sacrifice) if options else None

    etb: tuple = ("untapped",)
    fetch = None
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
            if "untap that land" in line:
                notes.append("conditional untap of the fetched land ignored (stays tapped)")
        if re.search(r"when cardname enters, return a land you control to its owner's hand", line):
            used.add(i)
            bounce = True

    if mana is None and fetch is None:
        if unsupported:
            mana = fallback_profile(face if "produced_mana" in face else rec)
            if mana is not None:
                notes.append("mana ability only partly understood: treated as {T}: " + describe_profile(mana))
        if mana is None and fetch is None:
            notes.append("land with no modelled mana ability")

    # Abilities such as Myriad Landscape's fetch are read, and noted, with the
    # card's other abilities (goldfish.cards.build._read_land_abilities).
    used |= read_activated(lines, used, False, [], quiet=True)[1]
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
    )
