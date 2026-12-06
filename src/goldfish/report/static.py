"""Static deck statistics: no simulation at all."""

from __future__ import annotations

from collections import Counter

from goldfish.cards import roles
from goldfish.cards.fidelity import FULL, NONE, PARTIAL, text_read
from goldfish.cards.model import CardModel, LandFilter
from goldfish.deck.model import Deck
from goldfish.mana.colours import LETTER_BIT
from goldfish.mana.cost import pip_counts

TYPE_ORDER = ("creature", "artifact", "enchantment", "instant", "sorcery", "planeswalker", "battle", "land")
COLOURS = "WUBRGC"


def _source_mask(deck: Deck, card: CardModel) -> int:
    """Colours this card can produce as a repeatable source, or 0."""
    mask = 0
    if card.is_land or card.is_mdfc_land:
        for lf in card.lands:
            if lf.mana is not None:
                mask |= lf.mana.all_mask
            for bm in lf.board_mana:  # Gaea's Cradle, Temple of the False God
                mask |= bm.colours_made
            if lf.fetch is not None:
                filt, _ = lf.fetch
                for other in deck.cards:
                    if other.is_land and other is not card and _fetchable(other, filt):
                        for of in other.lands:
                            if of.mana is not None:
                                mask |= of.mana.all_mask
    elif card.mana is not None and not card.mana.sacrifice:
        mask |= card.mana.all_mask
    if not card.is_land and not card.is_mdfc_land:
        for bm in card.board_mana:  # Elvish Archdruid, Mox Opal
            mask |= bm.colours_made
    return mask


def text_read_line(tr: dict) -> str:
    """One sentence on how much of the deck's card text is read."""
    return (f"Card text read: {tr['full']} of {tr['cards']} non-basic cards in full, {tr['partial']} in part, "
            f"{tr['none']} not at all (cast as generic stand-ins), counting copies.")


def _fetchable(card: CardModel, filt: LandFilter) -> bool:
    if filt.basic_only and "basic" not in card.types:
        return False
    if filt.subtypes:
        return any(lf.subtypes & filt.subtypes for lf in card.lands)
    return True


def static_stats(deck: Deck) -> dict:
    qty = deck.counts
    curve = Counter()
    pips = {c: 0.0 for c in COLOURS}
    sources = {c: 0 for c in COLOURS}
    land_sources = {c: 0 for c in COLOURS}
    types = Counter()
    role_counts = Counter()
    tiers = Counter()
    read = Counter()
    read_names: dict[str, list[str]] = {PARTIAL: [], NONE: []}
    lands = mdfc = nonland = 0
    mv_total = 0.0

    for card in deck.cards:
        n = qty.get(card.name, 0)
        if n == 0:
            continue
        role_counts[card.role] += n
        tiers[card.tier] += n
        if not (card.is_land and "basic" in card.types):
            how = text_read(card)
            read[how] += n
            if how in read_names:
                read_names[how].append(card.name)
        for t in TYPE_ORDER:
            if t in card.types:
                types[t] += n
        if card.is_land:
            lands += n
        elif card.is_mdfc_land:
            mdfc += n
        if not card.is_land and not card.is_mdfc_land and card.role != roles.UNMATCHED:
            nonland += n
            mv = int(card.mana_value)
            curve["7+" if mv >= 7 else str(mv)] += n
            mv_total += card.mana_value * n
            for sp in card.spells[:1]:
                for c, v in pip_counts(sp.cost).items():
                    pips[c] += v * n
        mask = _source_mask(deck, card)
        for c in COLOURS:
            if mask & LETTER_BIT[c]:
                sources[c] += n
                if card.is_land or card.is_mdfc_land:
                    land_sources[c] += n

    curve_keys = [str(i) for i in range(7)] + ["7+"]
    return {
        "total_cards": sum(qty.values()),
        "library_size": len(deck.library),
        "commanders": [deck.cards[c].name for c in deck.commanders],
        "lands": lands,
        "mdfc_lands": mdfc,
        "nonland": nonland,
        "average_mana_value": round(mv_total / nonland, 2) if nonland else 0.0,
        "curve": {k: curve.get(k, 0) for k in curve_keys},
        "pips": {c: round(v, 2) for c, v in pips.items()},
        "sources": sources,
        "land_sources": land_sources,
        "types": {t: types.get(t, 0) for t in TYPE_ORDER},
        "roles": dict(sorted(role_counts.items(), key=lambda kv: -kv[1])),
        "tiers": {str(k): tiers[k] for k in sorted(tiers)},
        # Non-basic cards, counting copies: all their text read, part of it, or none (Tier 1).
        "text_read": {
            "cards": sum(read.values()),
            "full": read[FULL],
            "partial": read[PARTIAL],
            "none": read[NONE],
            "partial_names": sorted(read_names[PARTIAL]),
            "none_names": sorted(read_names[NONE]),
        },
        "notes": [
            "curve and pips count every nonland card including commanders; modal double faced lands count as lands",
            "hybrid pips count a fraction to each colour",
            "sources count lands, modal double faced lands and repeatable mana rocks and dorks; fetches count the colours they can find in this deck",
        ],
    }
