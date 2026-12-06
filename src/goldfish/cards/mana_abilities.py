"""Mana abilities in oracle text: "{T}: Add ..."."""

from __future__ import annotations

import re

from goldfish.cards.text import NUMBERS
from goldfish.mana.colours import COLOUR_BITS, LETTER_BIT, WUBRG, mask_of
from goldfish.mana.sources import ManaOption, ManaProfile, simple_source

MANA_LINE = re.compile(r'^(?P<cost>[^:"]+):\s*add (?P<prod>.+)$')


def parse_production(prod: str, identity: int):
    """Parse what follows "Add". Returns (alternatives, rest_of_text) or (None, reason)."""
    prod = prod.strip()
    main, _, rest = prod.partition(". ")
    main = main.rstrip(".").strip()
    rest = rest.strip()
    groups = re.split(r",\s*or\s+|\s+or\s+|,\s*", main)
    if groups and all(re.fullmatch(r"(\{[wubrgc]\})+", g) for g in groups):
        alts = [tuple(mask_of(s) for s in re.findall(r"\{([wubrgc])\}", g)) for g in groups]
        return alts, rest
    m = re.fullmatch(
        r"(one|two|three|four|five) mana of any (one )?colou?r( in your commander's colou?r identity)?",
        main,
    )
    if m:
        n = NUMBERS[m[1]]
        mask = identity if m[3] else WUBRG
        if mask == 0:
            return [], rest
        if n == 1:
            return [(mask,)], rest
        if m[2]:
            return [tuple([bit] * n) for bit in COLOUR_BITS if mask & bit], rest
        return [tuple([mask] * n)], rest
    m = re.fullmatch(r"(one|two|three|four|five) mana in any combination of colou?rs", main)
    if m:
        return [tuple([WUBRG] * NUMBERS[m[1]])], rest
    return None, main


def parse_mana_lines(lines: list[str], identity: int):
    """Find {T} mana abilities. Returns (options, sacrifice, used_lines, notes, unsupported)."""
    options: list[ManaOption] = []
    sacrifice = False
    used: set[int] = set()
    notes: list[str] = []
    unsupported = False
    for i, line in enumerate(lines):
        m = MANA_LINE.match(line)
        if not m:
            continue
        cost_text = m["cost"]
        if "{t}" not in cost_text:
            notes.append(f"mana ability without {{T}} not modelled: '{line[:70]}'")
            unsupported = True
            used.add(i)
            continue
        inp = 0
        ok = True
        this_sac = False
        for part in (p.strip() for p in cost_text.split(",")):
            if part == "{t}":
                continue
            gm = re.fullmatch(r"\{(\d+)\}", part)
            if gm:
                inp += int(gm[1])
                continue
            if re.fullmatch(r"pay \d+ life", part):
                continue
            if part == "sacrifice cardname":
                this_sac = True
                continue
            ok = False
            break
        if not ok or inp > 1:
            notes.append(f"mana ability cost not supported, ability ignored: '{line[:70]}'")
            unsupported = True
            used.add(i)
            continue
        alts, rest = parse_production(m["prod"], identity)
        if alts is None:
            notes.append(f"mana ability output not understood, ability ignored: '{line[:70]}'")
            unsupported = True
            used.add(i)
            continue
        if rest:
            if rest.startswith("spend this mana only") or "activate only" in rest:
                notes.append(f"mana restriction ignored: '{rest[:70]}'")
            elif "damage to you" in rest or "lose" in rest:
                pass  # life is not modelled; covered by the README non-goals
            else:
                notes.append(f"text after mana ability ignored: '{rest[:70]}'")
        sacrifice = sacrifice or this_sac
        for a in alts:
            options.append(ManaOption(inp, a))
        used.add(i)
    return options, sacrifice, used, notes, unsupported


def fallback_profile(rec: dict) -> ManaProfile | None:
    # Only real mana symbols: an Un-card can "produce" {T} (Sole Performer).
    produced = [p for p in rec.get("produced_mana") or [] if p.upper() in LETTER_BIT]
    if not produced:
        return None
    return simple_source(mask_of(produced))
